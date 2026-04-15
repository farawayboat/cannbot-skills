#!/usr/bin/env python3
"""
session-report.py v5.1 - 算子维度会话分析报告生成器
依赖: Python 3.8+ (仅标准库)
平台: Claude Code (~/.claude) 和 OpenCode (~/.opencode)

变更记录:
v5.1 - 注释明确支持双平台(Claude Code / OpenCode)
v5.0 - 交互=介入统一(每次人工输入即为一次介入); 介入分析改为表格;
       算子相关性过滤增强(基于上下文Agent调用判定); 跨session阶段重置;
       每个算子独立流水线
v4.0 - 交互次数=user→assistant对话轮数; Token统计锁定快照; 介入前模型完整输出;
       技能评估多维度; 算子名/session-id 自动区分; 输出路径明确
"""

import json, re, os, sys, argparse
from pathlib import Path
from datetime import datetime
from dataclasses import dataclass, field
from collections import defaultdict, Counter
from typing import List, Dict, Optional, Tuple

def _detect_config_dir() -> str:
    """智能检测: 优先检查有 projects 目录且有 jsonl 文件的配置目录
    
    检测顺序:
    1. OPENCODE_CONFIG_DIR 环境变量 (且该目录下有 projects 子目录)
    2. CLAUDE_CONFIG_DIR 环境变量 (且该目录下有 projects 子目录)
    3. 检查 ~/.opencode/projects 是否存在且有 jsonl 文件
    4. 检查 ~/.claude/projects 是否存在且有 jsonl 文件
    5. 兜底返回 ~/.claude (即使没有 projects，避免报错)
    """
    candidates = []
    
    # 环境变量优先
    if os.environ.get("OPENCODE_CONFIG_DIR"):
        candidates.append(os.environ["OPENCODE_CONFIG_DIR"])
    if os.environ.get("CLAUDE_CONFIG_DIR"):
        candidates.append(os.environ["CLAUDE_CONFIG_DIR"])
    
    # 默认路径
    opencode_dir = str(Path("~/.opencode").expanduser())
    claude_dir = str(Path("~/.claude").expanduser())
    candidates.extend([opencode_dir, claude_dir])
    
    # 检查每个候选目录是否有实际的 session 数据
    for config_dir in candidates:
        projects_dir = Path(config_dir) / "projects"
        if projects_dir.is_dir():
            # 检查是否有 jsonl 文件
            try:
                if any(projects_dir.rglob("*.jsonl")):
                    return config_dir
            except:
                pass
    
    # 兜底: 返回第一个存在的目录，避免后续报错
    for config_dir in candidates:
        if Path(config_dir).is_dir():
            return config_dir
    
    # 最后兜底
    return claude_dir

CONFIG_DIR = _detect_config_dir()
DEFAULT_OUTPUT_DIR = "./session-exports"

# ═══════════════════════════════════════════════════════════════════════════════
# 数据结构
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class Msg:
    idx: int; mtype: str; ts: str; text: str; full_text: str
    usage: Dict; tools: List[Dict]; is_meta: bool; dur_ms: int
    is_op_related: bool = True
    content_is_string: bool = False  # True = content 是 string (人输入), False = list (tool_result)
    session_id: str = ""  # 标记所属 session, 用于跨 session 阶段重置

@dataclass
class PhaseStat:
    pid: str; name: str
    turns: int = 0          # 人手动输入次数（排除 tool_result/notification/command 等自动消息）
    inp: int = 0; out: int = 0; cache_r: int = 0; dur_ms: int = 0
    req_reasons: Dict = field(default_factory=dict)     # 保留给 assistant 分析
    user_prompts: List = field(default_factory=list)     # 每次 user 输入的 prompt 摘要
    agent_durations: List = field(default_factory=list)
    @property
    def total(self): return self.inp + self.out + self.cache_r

@dataclass
class Intervention:
    ts: str; phase: str; pre_model_full: str; user_text: str
    root_cause: str; suggestion: str; fix_dur_ms: int

@dataclass
class SkillScore:
    name: str; display: str; count: int = 0
    intervention_count: int = 0  # 需要人工介入的次数
    first_pass_count: int = 0    # 一次通过次数
    retry_count: int = 0         # 重试次数
    total_tokens: int = 0        # 消耗总 token
    avg_dur_ms: int = 0          # 平均耗时
    suggestions: List[str] = field(default_factory=list)

# ═══════════════════════════════════════════════════════════════════════════════
# 模块一: Session/算子 定位与区分
# ═══════════════════════════════════════════════════════════════════════════════

_UUID_RE = re.compile(r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$')
_OP_RE = re.compile(r'^[a-z][a-z0-9_]{2,}$')

def is_session_id(s: str) -> bool: return bool(_UUID_RE.match(s))
def is_operator_name(s: str) -> bool: return bool(_OP_RE.match(s)) and not is_session_id(s)

def find_current_session_id() -> Optional[str]:
    ppid = str(os.getppid())
    pf = Path(CONFIG_DIR)/"sessions"/f"{ppid}.json"
    if pf.is_file():
        try: return json.loads(pf.read_text()).get("sessionId")
        except: pass
    best, best_mt = None, 0
    pdir = Path(CONFIG_DIR)/"projects"
    if pdir.is_dir():
        for f in pdir.rglob("*.jsonl"):
            if f.parent.name == "subagents": continue
            if f.stat().st_mtime > best_mt: best_mt = f.stat().st_mtime; best = f.stem
    return best

def find_session_jsonl(sid: str) -> Optional[Path]:
    for f in (Path(CONFIG_DIR)/"projects").rglob(f"{sid}.jsonl"):
        if f.parent.name != "subagents": return f
    return None

def find_sessions_for_op(op: str) -> List[str]:
    matched = set()
    for jl in (Path(CONFIG_DIR)/"projects").rglob("*.jsonl"):
        if jl.parent.name == "subagents": continue
        sid = jl.stem
        try:
            if op in jl.read_text(errors="ignore")[:50000]: matched.add(sid); continue
        except: pass
        sa = jl.parent/sid/"subagents"
        if sa.is_dir():
            for m in sa.glob("*.meta.json"):
                try:
                    if op in m.read_text(): matched.add(sid); break
                except: pass
    return sorted(matched)

# ═══════════════════════════════════════════════════════════════════════════════
# 模块二: JSONL 解析 (确定性: 读取后锁定快照)
# ═══════════════════════════════════════════════════════════════════════════════

def parse_jsonl(path: Path, op_filter: str = "") -> Tuple[List[Msg], int]:
    """返回 (消息列表, JSONL行数) — 行数用于确认快照一致性"""
    sid = path.stem  # session ID from filename
    msgs = []; idx = 0; line_count = 0
    raw_lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
    line_count = len(raw_lines)
    for line in raw_lines:
        line = line.strip()
        if not line: continue
        try: o = json.loads(line)
        except: continue
        mt = o.get("type","")
        if mt not in ("user","assistant","system"): continue
        st = o.get("subtype",""); ts = o.get("timestamp","")
        im = o.get("isMeta",False)
        dur = o.get("durationMs",0) if st == "turn_duration" else 0
        text = full_text = ""; tools = []
        usage = {"in":0,"out":0,"cache_r":0}
        content_is_str = False
        if mt == "user":
            c = o.get("message",{}).get("content","")
            if isinstance(c, str):
                content_is_str = True
                text = c[:2000]
            elif isinstance(c, list):
                content_is_str = False
                parts = []
                for b in c:
                    if isinstance(b, dict):
                        if b.get("type")=="text": parts.append(b.get("text","")[:500])
                        elif b.get("type")=="tool_result": parts.append(str(b.get("content",""))[:200])
                text = "\n".join(parts)[:2000]
        elif mt == "assistant":
            u = o.get("message",{}).get("usage",{})
            usage = {"in":u.get("input_tokens",0)or 0,"out":u.get("output_tokens",0)or 0,
                     "cache_r":u.get("cache_read_input_tokens",0)or 0}
            tp = []
            for b in (o.get("message",{}).get("content",[]) or []):
                if isinstance(b,dict):
                    if b.get("type")=="text": tp.append(b.get("text",""))
                    elif b.get("type")=="tool_use":
                        tools.append({"name":b.get("name",""),"input":b.get("input",{})})
            full_text = "\n".join(tp); text = full_text[:500]
        msgs.append(Msg(idx,mt,ts,text,full_text,usage,tools,im,dur,True,content_is_str,sid))
        idx += 1

    # 二次遍历: 上下文感知的算子相关性过滤
    if op_filter:
        _mark_op_relevance(msgs, op_filter)

    return msgs, line_count


# 明确排除的非算子开发话题关键词
_EXCLUDE_TOPICS = [
    r"export-session", r"skill.*优化", r"优化.*skill", r"优化.*bash",
    r"优化/export", r"session.*报告", r"导出会话", r"交互次数",
    r"请求次数", r"token统计", r"乱字符", r"乱码", r"格式错乱",
    r"介入分析", r"技能评估", r"人为介入", r"人工介入.*表格",
    r"过滤.*不纯净", r"划分阶段.*偏差", r"报告内容",
]

def _mark_op_relevance(msgs: List[Msg], op_filter: str):
    """基于上下文判定每条消息是否与目标算子开发相关。

    核心策略: 以 Agent 工具调用为锚点判定
    - assistant 消息: 检查 Agent 调用的 subagent_type 是否为算子开发类型,
      且 description/prompt 是否包含算子名
    - user 消息: 跟随前后 assistant 的相关性判定
    - 明确排除非算子开发话题(export-session优化等)
    """
    op_lower = op_filter.lower()
    op_nouscore = op_lower.replace("_","")

    # Pass 1: 标记 assistant 消息 (基于 Agent 调用)
    for msg in msgs:
        if msg.mtype == "assistant":
            has_op_agent = False
            for t in msg.tools:
                if t["name"] == "Agent":
                    stype = t["input"].get("subagent_type","").lower()
                    desc = t["input"].get("description","").lower()
                    prompt = t["input"].get("prompt","")[:500].lower()
                    # 算子开发类型的 subagent 且涉及目标算子
                    is_dev_agent = any(at in stype for at in (
                        "ascendc-ops-", "architect", "developer", "tester", "reviewer"))
                    is_general_for_op = stype in ("general","general-purpose") and (
                        op_lower in desc or op_nouscore in desc)
                    has_op_in_ctx = (op_lower in desc or op_nouscore in desc or
                                     op_lower in prompt or op_nouscore in prompt)
                    if (is_dev_agent and has_op_in_ctx) or is_general_for_op:
                        has_op_agent = True; break
            has_op_text = op_lower in msg.text.lower() or op_nouscore in msg.text.lower()
            msg.is_op_related = has_op_agent or has_op_text

    # Pass 2: 标记 user 消息
    for i, msg in enumerate(msgs):
        if msg.mtype != "user" or msg.is_meta: continue
        if not msg.content_is_string:
            # tool_result: 跟随最近的 assistant 相关性
            for j in range(i-1, max(0,i-3), -1):
                if msgs[j].mtype == "assistant":
                    msg.is_op_related = msgs[j].is_op_related; break
            continue

        txt = msg.text.strip().lower()
        has_op = op_lower in txt or op_nouscore in txt

        # 明确排除的话题 — 即使包含算子名也排除 (因为算子名只是作为举例出现)
        has_exclude = any(re.search(p, txt, re.I) for p in _EXCLUDE_TOPICS)
        if has_exclude:
            msg.is_op_related = False
            continue

        if has_op:
            msg.is_op_related = True
            continue

        # 无明确算子名的消息: 看紧邻的前后 assistant 是否调用了算子开发 agent
        ctx_related = False
        # 优先向后看: 这条 user 消息直接触发的下一个 assistant
        for j in range(i+1, min(len(msgs), i+3)):
            if msgs[j].mtype == "assistant":
                ctx_related = msgs[j].is_op_related; break
        # 如果紧邻的后续 assistant 不相关, 向前看紧邻的
        if not ctx_related:
            for j in range(i-1, max(0, i-3), -1):
                if msgs[j].mtype == "assistant":
                    ctx_related = msgs[j].is_op_related; break
        msg.is_op_related = ctx_related

def parse_subagents(session_dir: Path, op_filter: str = "") -> Tuple[Dict,Dict]:
    """返回 (phase_tokens, phase_agent_durations)"""
    sa_dir = session_dir/"subagents"
    tok = defaultdict(lambda:{"in":0,"out":0,"cache_r":0,"turns":0,"dur_ms":0})
    acts = defaultdict(list)
    if not sa_dir.is_dir(): return tok, acts
    for mp in sorted(sa_dir.glob("agent-*.meta.json")):
        try: meta = json.loads(mp.read_text())
        except: continue
        desc = meta.get("description","")
        if op_filter and op_filter not in desc.lower() and not _detect_phase(desc): continue
        pid = _detect_phase(desc) or "unknown"
        jl = sa_dir/f"{mp.stem.replace('.meta','')}.jsonl"
        if not jl.is_file(): continue
        first_ts = last_ts = ""; user_count = asst_count = 0
        for line in jl.open("r",encoding="utf-8",errors="ignore"):
            try: o = json.loads(line.strip())
            except: continue
            if o.get("type")=="assistant":
                u = o.get("message",{}).get("usage",{})
                tok[pid]["in"] += u.get("input_tokens",0)or 0
                tok[pid]["out"] += u.get("output_tokens",0)or 0
                tok[pid]["cache_r"] += u.get("cache_read_input_tokens",0)or 0
                asst_count += 1
                if not first_ts: first_ts = o.get("timestamp","")
                last_ts = o.get("timestamp","")
            elif o.get("type")=="user" and not o.get("isMeta",False):
                user_count += 1
        tok[pid]["turns"] += 0  # subagent 内部无人输入，不计交互次数
        dur = 0
        if first_ts and last_ts:
            try:
                t0=datetime.fromisoformat(first_ts.replace("Z","+00:00"))
                t1=datetime.fromisoformat(last_ts.replace("Z","+00:00"))
                dur = int((t1-t0).total_seconds()*1000)
                tok[pid]["dur_ms"] += dur
            except: pass
        acts[pid].append((desc[:50], dur))
    return tok, acts

# ═══════════════════════════════════════════════════════════════════════════════
# 模块三: 阶段检测
# ═══════════════════════════════════════════════════════════════════════════════

_PHASE_PAT = [
    (r"开发准备|env.?check|准备.*开发",  "1.1"),(r"需求分析","1.2"),
    (r"方案设计","1.3"),(r"测试设计","1.4"),
    (r"迭代.?[一1].*主线|iter.?1.*main|骨架","iter1-main"),
    (r"迭代.?[一1].*穿刺|A1.?P","iter1-probe"),
    (r"迭代.?[一1].*ST|迭代.?[一1].*B","iter1-st"),
    (r"迭代.?[一1].*UT|迭代.?[一1].*A2","iter1-ut"),
    (r"迭代.?[一1].*汇合","iter1-merge"),(r"迭代.?[一1].*验收","iter1-accept"),
    (r"迭代.?[二2].*(?:主线|整合)","iter2-main"),
    (r"迭代.?[二2].*穿刺|iter2.*probe|穿刺.*[Ii]nt|穿刺.*bf16|穿刺.*空","iter2-probe"),
    (r"迭代.?[二2].*ST","iter2-st"),(r"迭代.?[二2].*UT","iter2-ut"),
    (r"迭代.?[二2].*汇合","iter2-merge"),(r"迭代.?[二2].*验收","iter2-accept"),
    (r"迭代.?[三3].*(?:主线|全量)","iter3-main"),
    (r"迭代.?[三3].*ST","iter3-st"),(r"迭代.?[三3].*UT","iter3-ut"),
    (r"迭代.?[三3].*汇合","iter3-merge"),(r"迭代.?[三3].*验收","iter3-accept"),
    (r"精度验收|最终.*验收","3.1"),(r"文档.*示例|README","4.1"),
    (r"代码检视|review","4.2"),(r"开发总结","4.3"),
    (r"修复.*编译|compile.*blocker","fix-compile"),
    (r"修复.*UT|op_api.*UT","fix-ut"),(r"修复.*ST|ST.*直调","fix-st"),
]
_PHASE_NAMES = {
    "1.1":"1.1 开发准备","1.2":"1.2 需求分析","CP1":"CP1 确认",
    "1.3":"1.3 方案设计","1.4":"1.4 测试设计","CP2":"CP2 确认",
    "iter1-main":"迭代一 主线开发","iter1-probe":"迭代一 穿刺验证",
    "iter1-st":"迭代一 ST开发","iter1-ut":"迭代一 UT开发",
    "iter1-merge":"迭代一 汇合验证","iter1-accept":"迭代一 验收",
    "iter2-main":"迭代二 主线开发","iter2-probe":"迭代二 穿刺验证",
    "iter2-st":"迭代二 ST开发","iter2-ut":"迭代二 UT开发",
    "iter2-merge":"迭代二 汇合验证","iter2-accept":"迭代二 验收",
    "iter3-main":"迭代三 主线开发","iter3-st":"迭代三 ST开发",
    "iter3-ut":"迭代三 UT开发","iter3-merge":"迭代三 汇合验证","iter3-accept":"迭代三 验收",
    "3.1":"3.1 精度验收","4.1":"4.1 文档与示例",
    "4.2":"4.2 代码检视","CP5":"CP5 确认","4.3":"4.3 开发总结",
    "fix-compile":"编译修复","fix-ut":"UT修复","fix-st":"ST修复","unknown":"其他",
}
_STAGE_GROUPS = {
    "阶段一 (设计)":["1.1","1.2","CP1","1.3","1.4","CP2"],
    "阶段二 (开发)":[k for k in _PHASE_NAMES if k.startswith("iter") or k.startswith("fix")],
    "阶段三 (验收)":["3.1"],
    "阶段四 (上库)":["4.1","4.2","CP5","4.3"],
}

def _detect_phase(text: str) -> Optional[str]:
    for p,pid in _PHASE_PAT:
        if re.search(p, text, re.I): return pid
    return None

# subagent_type 到大阶段的映射 — 用于判定算子开发相关性
_OP_DEV_AGENT_TYPES = {
    "ascendc-ops-architect", "ascendc-ops-developer",
    "ascendc-ops-tester", "ascendc-ops-reviewer",
}

def assign_phases(msgs: List[Msg]) -> Dict[int,str]:
    """阶段划分策略:
    1. assistant 消息: 从 Agent/Skill/AskUserQuestion 工具调用的 description 匹配阶段
    2. user 消息: 看它之后紧邻的 assistant 调用了什么 Agent/Skill → 归属该阶段
       (因为 user 输入触发的是后续的 Agent 调用, 而非之前的)
    3. 跨 session 边界重置
    """
    n = len(msgs)

    # Pass 1: 标记所有 assistant 消息的阶段 (从工具调用检测)
    asst_phase = {}  # msg.idx -> phase_id
    for msg in msgs:
        if msg.mtype != "assistant": continue
        det = None
        for t in msg.tools:
            if t["name"] == "Agent":
                desc = t["input"].get("description","")
                prompt = t["input"].get("prompt","")[:300]
                det = _detect_phase(desc) or _detect_phase(prompt)
            elif t["name"] == "Skill":
                skill_name = t["input"].get("skill","")
                det = _detect_phase(skill_name)
            elif t["name"] == "AskUserQuestion":
                for q in t["input"].get("questions",[]):
                    cp = re.search(r"CP\d", q.get("header",""), re.I)
                    if cp: det = cp.group()
            if det: break
        if det:
            asst_phase[msg.idx] = det

    # Pass 2: 为每条消息分配阶段
    m = {}; prev_sid = ""
    for i, msg in enumerate(msgs):
        # 跨 session 边界时重置
        if msg.session_id and msg.session_id != prev_sid:
            prev_sid = msg.session_id

        if msg.idx in asst_phase:
            # assistant 自身有明确阶段
            m[msg.idx] = asst_phase[msg.idx]
        elif msg.mtype == "user" and not msg.is_meta:
            # user 消息: 向后找紧邻的有阶段的 assistant (扩大窗口到50条, 因为中间可能有很多 Read/Bash 等工具调用)
            found = None
            for j in range(i+1, min(n, i+50)):
                if msgs[j].mtype == "assistant" and msgs[j].idx in asst_phase:
                    # 确保不跨 session
                    if msgs[j].session_id == msg.session_id or not msg.session_id:
                        found = asst_phase[msgs[j].idx]
                    break
            if found:
                m[msg.idx] = found
            else:
                # 向后没找到, 向前找最近的有阶段的 assistant
                for j in range(i-1, max(-1, i-50), -1):
                    if msgs[j].mtype == "assistant" and msgs[j].idx in asst_phase:
                        if msgs[j].session_id == msg.session_id or not msg.session_id:
                            found = asst_phase[msgs[j].idx]
                        break
                m[msg.idx] = found if found else "unknown"
        else:
            # 其他消息(system/meta等): 向前找最近有阶段的
            found = None
            for j in range(i-1, max(-1, i-10), -1):
                if msgs[j].idx in m:
                    found = m[msgs[j].idx]; break
            m[msg.idx] = found if found else "unknown"

    # Pass 3: 填充没有阶段的 assistant 消息 (没有 Agent 调用的 assistant)
    # 使用向前/向后最近有阶段的消息
    for i, msg in enumerate(msgs):
        if msg.idx in m: continue
        # 向前找
        found = None
        for j in range(i-1, -1, -1):
            if msgs[j].idx in m:
                found = m[msgs[j].idx]; break
        m[msg.idx] = found if found else "unknown"

    return m

# ═══════════════════════════════════════════════════════════════════════════════
# 模块四: 统计 (交互次数 = user→assistant 对话轮数)
# ═══════════════════════════════════════════════════════════════════════════════

def _is_human_input(msg: Msg) -> bool:
    """人在对话框输入的消息:
    - JSONL content 是 string 类型 = 人输入或 AskUserQuestion 回答
    - JSONL content 是 list 类型 = tool_result 自动回传 (不算)
    - 排除 task-notification/command 等系统消息
    """
    if msg.mtype != "user" or msg.is_meta or not msg.content_is_string:
        return False
    t = msg.text.strip()
    if not t:
        return False
    if t.startswith("<task-notification>") or t.startswith("<command-") or t.startswith("<local-command-"):
        return False
    # 排除 system-reminder 注入的消息
    if "<system-reminder>" in t and len(t) > 500:
        return False
    return True

def compute_stats(msgs: List[Msg], pmap: Dict, sa_tok: Dict, sa_acts: Dict) -> List[PhaseStat]:
    stats = defaultdict(lambda: PhaseStat("","",req_reasons=defaultdict(int),user_prompts=[],agent_durations=[]))
    for msg in msgs:
        if not msg.is_op_related: continue
        pid = pmap.get(msg.idx,"unknown")
        s = stats[pid]; s.pid=pid; s.name=_PHASE_NAMES.get(pid,pid)
        if _is_human_input(msg):
            s.turns += 1
            # 收集每条 user 消息的 prompt 内容
            prompt = msg.text.strip()
            if prompt:
                prompt = re.sub(r'\[[\d;]*m','',prompt)           # 去 ANSI
                prompt = re.sub(r'<[^>]{0,50}>','',prompt).strip() # 去 XML tags
            s.user_prompts.append(prompt[:120] if prompt else "(tool_result/空消息)")
        if msg.mtype=="assistant":
            s.inp+=msg.usage["in"]; s.out+=msg.usage["out"]; s.cache_r+=msg.usage["cache_r"]
            reason=_infer_reason(msg); s.req_reasons[reason]+=1
    for pid,t in sa_tok.items():
        s=stats[pid]; s.pid=pid; s.name=_PHASE_NAMES.get(pid,pid)
        s.inp+=t["in"]; s.out+=t["out"]; s.cache_r+=t["cache_r"]
        s.turns+=t["turns"]; s.dur_ms+=t.get("dur_ms",0)
    for pid,items in sa_acts.items():
        s=stats[pid]
        for d,dur in items: s.agent_durations.append((d,dur))
    td=sum(m.dur_ms for m in msgs if m.dur_ms>0)
    tt=sum(s.turns for s in stats.values()) or 1
    for s in stats.values():
        sa_d=sum(d for _,d in s.agent_durations)
        if s.dur_ms<sa_d: s.dur_ms=sa_d
        if s.dur_ms==0: s.dur_ms=int(td*s.turns/tt)
    order=list(_PHASE_NAMES.keys())
    return sorted(stats.values(), key=lambda s: order.index(s.pid) if s.pid in order else 999)

def _infer_reason(msg: Msg) -> str:
    for t in msg.tools:
        n=t["name"]
        if n=="Agent": return f"启动subagent({t['input'].get('description','')[:20]})"
        if n=="AskUserQuestion": return "请求用户确认"
        if n=="Bash": return "执行命令"
        if n in ("Read","Glob","Grep"): return "读取/搜索文件"
        if n in ("Write","Edit"): return "写入/编辑文件"
        if n=="Skill": return f"调用skill({t['input'].get('skill','')[:12]})"
        if n in ("TaskCreate","TaskUpdate"): return "管理任务"
    if "✅" in msg.text or "通过" in msg.text: return "报告结果"
    return "生成回复"

# ═══════════════════════════════════════════════════════════════════════════════
# 模块五: 人工介入检测 (每次人工输入 = 一次介入, 与交互次数统一)
# ═══════════════════════════════════════════════════════════════════════════════

_CAUSE_MAP={"model_capability":"模型能力问题","skill_issue":"技能问题",
            "reference_issue":"参考资料问题","environment_issue":"环境问题","workflow_design":"流程设计问题"}

def _classify(u:str,a:str)->str:
    c=u+" "+a
    if re.search(r"环境|Docker|GE.*core|aclnn.*Runtime|安装|驱动",c,re.I): return "environment_issue"
    if re.search(r"编译.*失败|compile.*error|Select.*not.*support|Adds.*not",c,re.I): return "model_capability"
    if re.search(r"精度.*标准|双万分|atol|rtol",c,re.I): return "reference_issue"
    if re.search(r"skill|模板|template",c,re.I): return "skill_issue"
    if re.search(r"task.*没有|status.*in_progress",c,re.I): return "workflow_design"
    if re.search(r"继续|接着|还在",u,re.I): return "workflow_design"
    return "model_capability"

def _suggestion(cause:str,u:str)->str:
    m={"environment_issue":"增加环境预检,自动检测并提供替代方案",
       "model_capability":"建立错误模式库,优化prompt或参考样例",
       "skill_issue":"补充skill模板覆盖度","reference_issue":"在CP1前锁定规格,完善参考资料",
       "workflow_design":"优化流程自动化,减少等待人工推进"}
    return m.get(cause,"待分析")

def _clean(t:str)->str:
    t=re.sub(r'\[[\d;]*m','',t)  # ANSI
    t=re.sub(r'<[^>]{0,50}>','',t)  # tags
    return t.replace("|","｜").replace("\n"," ").strip()

def detect_interventions(msgs:List[Msg], pmap:Dict)->List[Intervention]:
    """每次人工输入 = 一次介入。与 _is_human_input 统一判定标准。"""
    result=[]
    for i,msg in enumerate(msgs):
        if not _is_human_input(msg): continue
        if not msg.is_op_related: continue
        # 介入前模型完整输出
        pre=""
        for j in range(i-1, max(0,i-5), -1):
            if msgs[j].mtype=="assistant":
                pre=msgs[j].full_text  # 完整不截断
                break
        fix_ms=0
        try:
            t0=datetime.fromisoformat(msg.ts.replace("Z","+00:00"))
            for j in range(i+1,min(i+20,len(msgs))):
                if msgs[j].mtype=="user" and not msgs[j].is_meta:
                    t1=datetime.fromisoformat(msgs[j].ts.replace("Z","+00:00"))
                    fix_ms=int((t1-t0).total_seconds()*1000); break
        except: pass
        cause=_classify(msg.text,pre[:500])
        result.append(Intervention(
            ts=msg.ts, phase=_PHASE_NAMES.get(pmap.get(msg.idx,"unknown"),"其他"),
            pre_model_full=pre, user_text=_clean(msg.text[:200]),
            root_cause=cause, suggestion=_suggestion(cause,msg.text), fix_dur_ms=fix_ms))
    return result

# ═══════════════════════════════════════════════════════════════════════════════
# 模块六: 技能评估 (核心维度: 需要人工介入次数)
# ═══════════════════════════════════════════════════════════════════════════════

def evaluate_skills(msgs:List[Msg], pmap:Dict, ivs:List[Intervention],
                    sa_tok:Dict, sa_acts:Dict) -> List[SkillScore]:
    data = defaultdict(lambda:{"count":0,"iv":0,"first_pass":0,"retry":0,"tokens":0,"durs":[]})
    iv_ts = {iv.ts for iv in ivs}
    # 主会话 Skill/Agent 调用
    for msg in msgs:
        if not msg.is_op_related: continue
        for t in msg.tools:
            key=None
            if t["name"]=="Skill": key=t["input"].get("skill","?")
            elif t["name"]=="Agent": key=t["input"].get("subagent_type",t["input"].get("description","?")[:30])
            if not key: continue
            data[key]["count"]+=1
            data[key]["tokens"]+=msg.usage.get("in",0)+msg.usage.get("out",0)+msg.usage.get("cache_r",0)
            # 紧随其后是否有人工介入
            hit=False
            for j in range(msg.idx+1,min(msg.idx+6,len(msgs))):
                if j<len(msgs) and msgs[j].ts in iv_ts: hit=True; break
            if hit: data[key]["iv"]+=1; data[key]["retry"]+=1
            else: data[key]["first_pass"]+=1
    # subagent token 加入
    for pid, items in sa_acts.items():
        for desc, dur in items:
            # 找到对应的 key
            for key in data:
                if key in desc or desc in key:
                    data[key]["durs"].append(dur); break
    result=[]
    for name,d in sorted(data.items(), key=lambda x:-x[1]["count"]):
        if d["count"]==0: continue
        disp=name
        for kw,dn in [("architect","ascendc-ops-architect"),("developer","ascendc-ops-developer"),
                       ("tester","ascendc-ops-tester"),("reviewer","ascendc-ops-reviewer")]:
            if kw in name: disp=dn; break
        avg_dur=int(sum(d["durs"])/len(d["durs"])) if d["durs"] else 0
        sugg=[]
        if d["iv"]>0: sugg.append(f"{d['iv']}次需人工介入")
        if d["count"]>8: sugg.append("调用频次高,考虑合并")
        if avg_dur>600000: sugg.append("平均耗时>10min,考虑优化")
        result.append(SkillScore(name,disp,d["count"],d["iv"],d["first_pass"],
                                 d["retry"],d["tokens"],avg_dur,sugg))
    return result

# ═══════════════════════════════════════════════════════════════════════════════
# 模块七: 算子检测
# ═══════════════════════════════════════════════════════════════════════════════

def detect_operators(msgs:List[Msg], cwd:str) -> List[str]:
    ops=set()
    ops_dir=Path(cwd)/"ops"
    if ops_dir.is_dir():
        for d in ops_dir.iterdir():
            if d.is_dir() and (d/"docs"/"LOG.md").exists(): ops.add(d.name)
    for msg in msgs:
        for t in msg.tools:
            if t["name"]=="Agent":
                m=re.match(r"([a-z][a-z0-9_]+)",t["input"].get("description",""))
                if m and len(m.group(1))>3: ops.add(m.group(1))
    return sorted(ops)

# ═══════════════════════════════════════════════════════════════════════════════
# 模块八: 报告渲染
# ═══════════════════════════════════════════════════════════════════════════════

def _fd(ms:int)->str:
    if ms<=0: return "-"
    s=ms//1000
    if s<60: return f"{s}s"
    m=s//60; s=s%60
    if m<60: return f"{m}m{s}s"
    h=m//60; m=m%60; return f"{h}h{m}m"
def _fn(n:int)->str: return f"{n:,}"
def _pct(a:int,b:int)->str: return f"{a/max(b,1)*100:.1f}%" if b>0 else "0%"

def _req_a(s:PhaseStat)->str:
    """列出每次 user 输入的 prompt"""
    if not s.user_prompts: return "-"
    seen = {}
    for p in s.user_prompts:
        short = p.replace("｜","/")[:50]
        seen[short] = seen.get(short, 0) + 1
    parts = []
    for p, cnt in seen.items():
        if cnt > 1:
            parts.append(f"{p}(×{cnt})")
        else:
            parts.append(p)
    return "; ".join(parts[:5])

def _dur_a(s:PhaseStat)->str:
    if not s.agent_durations:
        return f"主会话处理 {_fd(s.dur_ms)}" if s.dur_ms>0 else "-"
    top=sorted(s.agent_durations,key=lambda x:-x[1])[:3]
    return "; ".join(f"{d} {_fd(ms)}" if ms>0 else d for d,ms in top)

def render(op:str, sids:List[str], stats:List[PhaseStat], ivs:List[Intervention],
           skills:List[SkillScore], total_dur:int, snapshot_info:str) -> str:
    now=datetime.now().strftime("%Y-%m-%d %H:%M:%S"); L=[]

    L.append(f"# 会话分析报告\n")
    L.append(f"> 会话ID: `{'`, `'.join(sids)}`")
    L.append(f"> 算子名: {op}")
    L.append(f"> 生成时间: {now}")
    L.append(f"> 总耗时: {_fd(total_dur)}")
    L.append(f"> 数据快照: {snapshot_info}\n")

    # ── 一、各阶段 Token 消耗 ──
    L.append("---\n## 一、各阶段 Token 消耗\n")
    L.append("| 阶段 | 交互次数 | InputTokens | OutputTokens | CacheReadTokens | TotalToken | 耗时 | 耗时分析 |")
    L.append("|------|---------|-------------|--------------|-----------------|------------|------|---------|")
    ti=to=tc=tt=tturns=0
    visible_stats = []
    for s in stats:
        if s.total==0 and s.turns==0: continue
        ti+=s.inp;to+=s.out;tc+=s.cache_r;tt+=s.total;tturns+=s.turns
        visible_stats.append(s)
        L.append(f"| {s.name} | {s.turns} | {_fn(s.inp)} | {_fn(s.out)} | {_fn(s.cache_r)} | {_fn(s.total)} | {_fd(s.dur_ms)} | {_dur_a(s)} |")
    L.append(f"| **合计** | **{tturns}** | **{_fn(ti)}** | **{_fn(to)}** | **{_fn(tc)}** | **{_fn(tt)}** | **{_fd(total_dur)}** | |")
    L.append(f"\n> **数据口径**: 交互次数 = 人在对话框输入的消息数 (JSONL 中 content 为 string 类型的 user 消息, 排除 tool_result 自动回传和系统通知); Token = 主会话 + 全部 subagent 合计。\n")

    # 阶段占比
    L.append("### 阶段 Token 占比\n")
    L.append("| 大阶段 | Input占比 | Output占比 | CacheRead占比 | Total占比 | 交互占比 |")
    L.append("|--------|----------|-----------|--------------|----------|---------|")
    for sn,pids in _STAGE_GROUPS.items():
        si=sum(s.inp for s in stats if s.pid in pids)
        so=sum(s.out for s in stats if s.pid in pids)
        sc=sum(s.cache_r for s in stats if s.pid in pids)
        st=sum(s.total for s in stats if s.pid in pids)
        sr=sum(s.turns for s in stats if s.pid in pids)
        L.append(f"| {sn} | {_pct(si,ti)} | {_pct(so,to)} | {_pct(sc,tc)} | {_pct(st,tt)} | {_pct(sr,tturns)} |")
    L.append("")

    # 交互内容明细 — 每个阶段逐条列出 user prompt
    L.append("### 各阶段交互内容明细\n")
    for s in visible_stats:
        if not s.user_prompts: continue
        L.append(f"**{s.name}** ({s.turns}次交互, {len(s.user_prompts)}条prompt):\n")
        for i, p in enumerate(s.user_prompts, 1):
            clean = p.replace("|","｜").replace("\n"," ")[:120]
            L.append(f"{i}. `{clean}`")
        L.append("")

    # ── 二、人工介入分析 (=交互内容, 每次人工输入即为一次介入) ──
    L.append(f"---\n## 二、人工介入分析\n\n共检测到 **{len(ivs)}** 次人工介入 (= 交互次数)。\n")
    if ivs:
        L.append("| # | 时间 | 阶段 | 介入内容 | 根因分类 | 修复耗时 | 优化建议 |")
        L.append("|---|------|------|---------|---------|---------|---------|")
        for i,iv in enumerate(ivs,1):
            ts=iv.ts[:19].replace("T"," ") if iv.ts else "-"
            cn=_CAUSE_MAP.get(iv.root_cause,iv.root_cause)
            user_short = iv.user_text[:80] + ("..." if len(iv.user_text)>80 else "")
            L.append(f"| {i} | {ts} | {iv.phase} | {user_short} | {cn} | {_fd(iv.fix_dur_ms)} | {iv.suggestion} |")
        L.append("")
        L.append("### 根因分布\n\n| 根因分类 | 次数 | 占比 |\n|---------|------|------|")
        cc=Counter(iv.root_cause for iv in ivs)
        for c,n in cc.most_common(): L.append(f"| {_CAUSE_MAP.get(c,c)} | {n} | {_pct(n,len(ivs))} |")
        L.append("")
    L.append(f"\n> **数据口径**: 人工介入次数 = 交互次数 = 人在对话框输入的消息数 (在自动化开发流程中, 理想状态为零人工输入)。\n")

    # ── 三、技能评估 ──
    L.append("---\n## 三、技能评估\n")
    L.append("| 技能名称 | 调用次数 | 人工介入次数 | 一次通过率 | 平均耗时 | 消耗Token | 优化建议 |")
    L.append("|---------|---------|------------|----------|---------|---------|---------|")
    for se in skills:
        fp_rate = _pct(se.first_pass_count, se.count)
        L.append(f"| {se.display} | {se.count} | {se.intervention_count} | {fp_rate} | {_fd(se.avg_dur_ms)} | {_fn(se.total_tokens)} | {'; '.join(se.suggestions) if se.suggestions else '-'} |")
    L.append("")

    # ── 四、总结 ──
    L.append(f"---\n## 四、总结\n\n### 开发效率\n")
    L.append(f"- 总耗时: {_fd(total_dur)}")
    L.append(f"- 总Token: {_fn(tt)} (Input: {_fn(ti)}, Output: {_fn(to)}, CacheRead: {_fn(tc)})")
    L.append(f"- 总交互次数(=人工介入次数): {tturns}")
    L.append(f"- 人工介入占比: {_pct(tturns,tturns)} (自动化流程中理想值为0)\n")
    L.append("### 关键发现\n")
    if ivs:
        cc=Counter(iv.root_cause for iv in ivs)
        top=cc.most_common(1)[0]
        L.append(f"1. 最主要介入原因: **{_CAUSE_MAP.get(top[0],top[0])}** ({top[1]}次)")
    heavy=max(stats,key=lambda s:s.total) if stats else None
    if heavy and heavy.total>0: L.append(f"2. Token消耗最大阶段: **{heavy.name}** ({_fn(heavy.total)} tokens)")
    L.append("\n### 改进建议\n")
    causes={iv.root_cause for iv in ivs}
    if "environment_issue" in causes: L.append("1. 增加环境预检skill,在开发开始前检测运行时可用性")
    if "model_capability" in causes: L.append("2. 建立常见编译错误模式库(如arch32 API限制),减少试错")
    if any(se.intervention_count>0 for se in skills): L.append("3. 优化介入率高的skill/agent,补充边界处理")
    L.append("")
    return "\n".join(L)

# ═══════════════════════════════════════════════════════════════════════════════
# Main
# ═══════════════════════════════════════════════════════════════════════════════

def main():
    p=argparse.ArgumentParser(description="算子维度会话分析报告")
    p.add_argument("args",nargs="*",help="session-id 或 算子名(逗号分隔)")
    p.add_argument("--current",action="store_true")
    p.add_argument("--dir","-d",default=DEFAULT_OUTPUT_DIR)
    p.add_argument("--cwd",default=".")
    a=p.parse_args()

    # 展开逗号分隔的参数
    raw_args = []
    for arg in a.args:
        if ',' in arg and not is_session_id(arg):
            raw_args.extend(part.strip() for part in arg.split(',') if part.strip())
        else:
            raw_args.append(arg)

    # 区分 session-id 和算子名
    session_ids=[]; op_names=[]
    for arg in raw_args:
        if is_session_id(arg): session_ids.append(arg)
        elif is_operator_name(arg): op_names.append(arg)
        elif not arg.startswith("-"): op_names.append(arg)  # fallback

    # 无显式 session-id 时定位当前 session（仅用于无算子名的兜底场景）
    fallback_sids = []
    if not session_ids:
        sid=find_current_session_id()
        if sid: fallback_sids=[sid]

    # 无显式算子名时，从 fallback session 自动检测
    if not op_names:
        sids_for_detect = session_ids if session_ids else fallback_sids
        for sid in sids_for_detect:
            jl=find_session_jsonl(sid)
            if jl:
                msgs,_=parse_jsonl(jl)
                op_names=detect_operators(msgs,a.cwd); break
    if not op_names: op_names=["unknown"]

    os.makedirs(a.dir, exist_ok=True)

    # 为每个算子独立执行完整流水线
    for op in op_names:
        op_filter = op if op != "unknown" else ""

        # 收集该算子关联的 session IDs
        op_sids = list(session_ids)  # 显式指定的 session 始终包含
        if op != "unknown":
            for sid in find_sessions_for_op(op):
                if sid not in op_sids: op_sids.append(sid)
        if not op_sids:
            op_sids = list(fallback_sids)
        if not op_sids:
            print(f"[error] 算子 {op}: 无法定位关联session",file=sys.stderr)
            continue

        # 解析该算子所有关联 session (锁定快照)
        all_msgs=[]; total_lines=0
        all_sa_tok=defaultdict(lambda:{"in":0,"out":0,"cache_r":0,"turns":0,"dur_ms":0})
        all_sa_acts=defaultdict(list)
        for sid in op_sids:
            jl=find_session_jsonl(sid)
            if not jl: print(f"[warn] Session {sid} 未找到",file=sys.stderr); continue
            print(f"[report] [{op}] 解析session: {sid}",file=sys.stderr)
            msgs,lc=parse_jsonl(jl,op_filter)
            all_msgs.extend(msgs); total_lines+=lc
            sd=jl.parent/jl.stem
            st,sa=parse_subagents(sd,op_filter)
            for pid,t in st.items():
                for k in t: all_sa_tok[pid][k]+=t[k]
            for pid,items in sa.items(): all_sa_acts[pid].extend(items)

        if not all_msgs:
            print(f"[warn] 算子 {op}: 无可解析消息",file=sys.stderr)
            continue

        snapshot_info = f"主会话 {total_lines} 行, {len(all_sa_tok)} 个subagent阶段, {len(op_sids)} 个session"
        pmap=assign_phases(all_msgs)
        total_dur=sum(m.dur_ms for m in all_msgs if m.dur_ms>0)

        stats=compute_stats(all_msgs,pmap,all_sa_tok,all_sa_acts)
        ivs=detect_interventions(all_msgs,pmap)
        skills=evaluate_skills(all_msgs,pmap,ivs,all_sa_tok,all_sa_acts)
        report=render(op,op_sids,stats,ivs,skills,total_dur,snapshot_info)
        out=Path(a.dir)/f"{op}-report.md"
        out.write_text(report,encoding="utf-8")
        print(f"[report] 报告已生成: {out} ({len(report)} bytes)",file=sys.stderr)

    # 输出路径说明
    print(f"\n[report] 输出目录: {a.dir}/",file=sys.stderr)
    print(f"[report] 会话记录: <session-id>.md (由 session-export.sh 生成)",file=sys.stderr)
    print(f"[report] 分析报告: <算子名>-report.md (由 session-report.py 生成, 每个算子独立)",file=sys.stderr)

if __name__ == "__main__":
    main()
