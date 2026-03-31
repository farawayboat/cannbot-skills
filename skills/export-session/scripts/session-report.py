#!/usr/bin/env python3
"""
session-report.py v2.0 - 算子维度会话分析报告生成器
依赖: Python 3.8+ (仅标准库)

以算子为粒度，支持跨多 session 聚合，输出独立 markdown 报告文件。
"""

import json, re, os, sys, argparse
from pathlib import Path
from datetime import datetime
from dataclasses import dataclass, field
from collections import defaultdict
from typing import List, Dict, Optional, Tuple

# ═══════════════════════════════════════════════════════════════════════════════
# 配置
# ═══════════════════════════════════════════════════════════════════════════════

CONFIG_DIR = os.environ.get("CLAUDE_CONFIG_DIR", os.path.expanduser("~/.claude"))
DEFAULT_OUTPUT_DIR = "./session-exports"

# ═══════════════════════════════════════════════════════════════════════════════
# 数据结构
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class Msg:
    idx: int
    mtype: str          # user | assistant | system
    ts: str             # ISO timestamp
    text: str           # 扁平化文本(截断)
    usage: Dict         # {in, out, cache_r, cache_w}
    tools: List[Dict]   # [{name, input_json}]
    is_meta: bool
    dur_ms: int         # system/turn_duration only

@dataclass
class PhaseStat:
    pid: str
    name: str
    reqs: int = 0           # Opus 模型请求次数 (assistant 消息数)
    inp: int = 0            # input tokens
    out: int = 0            # output tokens
    cache_r: int = 0        # cache read tokens
    dur_ms: int = 0         # 耗时
    req_reasons: Dict = field(default_factory=dict)     # {reason: count} 请求原因
    agent_durations: List = field(default_factory=list)  # [(agent_desc, dur_ms)] subagent 耗时

    @property
    def total(self) -> int:
        return self.inp + self.out + self.cache_r

@dataclass
class Intervention:
    ts: str
    phase: str
    pre_model_text: str     # 介入前模型返回摘要
    user_text: str          # 介入内容
    root_cause: str
    suggestion: str
    fix_dur_ms: int         # 修复耗时(到下一次正常流程消息)

@dataclass
class SkillScore:
    name: str
    display: str
    count: int = 0
    success: int = 0
    fail: int = 0
    accuracy: int = 0       # 1-5
    completeness: int = 0
    efficiency: int = 0
    eff_def: str = ""       # 效率定义说明
    suggestions: List[str] = field(default_factory=list)

# ═══════════════════════════════════════════════════════════════════════════════
# 模块一: Session 定位
# ═══════════════════════════════════════════════════════════════════════════════

def find_current_session_id() -> Optional[str]:
    """PPID匹配 > JSONL mtime > sessions/*.json mtime"""
    ppid = str(os.getppid())
    pf = Path(CONFIG_DIR) / "sessions" / f"{ppid}.json"
    if pf.is_file():
        try:
            return json.loads(pf.read_text()).get("sessionId")
        except: pass
    # JSONL mtime
    best, best_mt = None, 0
    pdir = Path(CONFIG_DIR) / "projects"
    if pdir.is_dir():
        for f in pdir.rglob("*.jsonl"):
            if f.stat().st_mtime > best_mt:
                best_mt = f.stat().st_mtime
                best = f.stem
    if best:
        return best
    # fallback
    sdir = Path(CONFIG_DIR) / "sessions"
    if sdir.is_dir():
        for f in sorted(sdir.glob("*.json"), key=lambda x: x.stat().st_mtime, reverse=True):
            try:
                return json.loads(f.read_text()).get("sessionId")
            except: pass
    return None

def find_session_jsonl(sid: str) -> Optional[Path]:
    pdir = Path(CONFIG_DIR) / "projects"
    if not pdir.is_dir():
        return None
    for f in pdir.rglob(f"{sid}.jsonl"):
        return f
    return None

def find_all_sessions_for_operator(op_name: str) -> List[str]:
    """在所有 session JSONL 和 subagent meta 中搜索包含算子名的 session"""
    pdir = Path(CONFIG_DIR) / "projects"
    if not pdir.is_dir():
        return []
    matched = set()
    for jsonl in pdir.rglob("*.jsonl"):
        if jsonl.parent.name == "subagents":
            continue
        sid = jsonl.stem
        # 快速 grep: 检查 JSONL 和 subagent metas
        try:
            text = jsonl.read_text(errors="ignore")[:50000]
            if op_name in text:
                matched.add(sid)
                continue
        except: pass
        sa_dir = jsonl.parent / sid / "subagents"
        if sa_dir.is_dir():
            for meta in sa_dir.glob("*.meta.json"):
                try:
                    if op_name in meta.read_text():
                        matched.add(sid)
                        break
                except: pass
    return sorted(matched)

# ═══════════════════════════════════════════════════════════════════════════════
# 模块二: JSONL 解析
# ═══════════════════════════════════════════════════════════════════════════════

def parse_jsonl(path: Path) -> List[Msg]:
    msgs = []
    idx = 0
    for line in path.open("r", encoding="utf-8", errors="ignore"):
        line = line.strip()
        if not line:
            continue
        try:
            o = json.loads(line)
        except:
            continue
        mt = o.get("type", "")
        if mt not in ("user", "assistant", "system"):
            continue
        st = o.get("subtype", "")
        ts = o.get("timestamp", "")
        im = o.get("isMeta", False)
        dur = o.get("durationMs", 0) if st == "turn_duration" else 0
        text = ""
        tools = []
        usage = {"in": 0, "out": 0, "cache_r": 0, "cache_w": 0}

        if mt == "user":
            c = o.get("message", {}).get("content", "")
            if isinstance(c, str):
                text = c[:2000]
            elif isinstance(c, list):
                parts = []
                for b in c:
                    if isinstance(b, dict):
                        if b.get("type") == "text":
                            parts.append(b.get("text", "")[:500])
                        elif b.get("type") == "tool_result":
                            parts.append(str(b.get("content", ""))[:200])
                text = "\n".join(parts)[:2000]

        elif mt == "assistant":
            u = o.get("message", {}).get("usage", {})
            usage = {
                "in": u.get("input_tokens", 0) or 0,
                "out": u.get("output_tokens", 0) or 0,
                "cache_r": u.get("cache_read_input_tokens", 0) or 0,
                "cache_w": u.get("cache_creation_input_tokens", 0) or 0,
            }
            for b in (o.get("message", {}).get("content", []) or []):
                if isinstance(b, dict):
                    if b.get("type") == "text":
                        text += b.get("text", "")[:500]
                    elif b.get("type") == "tool_use":
                        tools.append({"name": b.get("name", ""), "input": b.get("input", {})})

        msgs.append(Msg(idx, mt, ts, text, usage, tools, im, dur))
        idx += 1
    return msgs

def parse_subagent_tokens(session_dir: Path) -> Tuple[Dict[str, Dict], Dict[str, List[Tuple[str, int]]]]:
    """返回 ({phase_id: {in, out, cache_r, reqs, dur_ms}}, {phase_id: [(desc, dur_ms)]})"""
    sa_dir = session_dir / "subagents"
    result = defaultdict(lambda: {"in": 0, "out": 0, "cache_r": 0, "reqs": 0, "dur_ms": 0})
    activities = defaultdict(list)  # phase -> [(description, dur_ms)]
    if not sa_dir.is_dir():
        return result, activities
    for meta_path in sorted(sa_dir.glob("agent-*.meta.json")):
        try:
            meta = json.loads(meta_path.read_text())
        except:
            continue
        desc = meta.get("description", "")
        pid = _detect_phase(desc) or "unknown"
        jl = sa_dir / f"{meta_path.stem.replace('.meta', '')}.jsonl"
        if not jl.is_file():
            continue
        first_ts = last_ts = ""
        for line in jl.open("r", encoding="utf-8", errors="ignore"):
            try:
                o = json.loads(line.strip())
            except:
                continue
            if o.get("type") == "assistant":
                u = o.get("message", {}).get("usage", {})
                result[pid]["in"] += u.get("input_tokens", 0) or 0
                result[pid]["out"] += u.get("output_tokens", 0) or 0
                result[pid]["cache_r"] += u.get("cache_read_input_tokens", 0) or 0
                result[pid]["reqs"] += 1
                if not first_ts:
                    first_ts = o.get("timestamp", "")
                last_ts = o.get("timestamp", "")
        # 估算 duration
        if first_ts and last_ts:
            try:
                t0 = datetime.fromisoformat(first_ts.replace("Z", "+00:00"))
                t1 = datetime.fromisoformat(last_ts.replace("Z", "+00:00"))
                result[pid]["dur_ms"] += int((t1 - t0).total_seconds() * 1000)
            except: pass
        agent_dur = result[pid]["dur_ms"]  # this agent's total duration
        activities[pid].append((desc[:40], agent_dur))
    return result, activities

# ═══════════════════════════════════════════════════════════════════════════════
# 模块三: 阶段检测
# ═══════════════════════════════════════════════════════════════════════════════

_PHASE_PAT = [
    (r"开发准备|env.?check", "1.1"),
    (r"需求分析", "1.2"),
    (r"方案设计", "1.3"),
    (r"测试设计", "1.4"),
    (r"迭代.?[一1].*主线|iter.?1.*main|骨架", "iter1-main"),
    (r"迭代.?[一1].*穿刺|A1.?P", "iter1-probe"),
    (r"迭代.?[一1].*ST|迭代.?[一1].*B", "iter1-st"),
    (r"迭代.?[一1].*UT|迭代.?[一1].*A2", "iter1-ut"),
    (r"迭代.?[一1].*汇合", "iter1-merge"),
    (r"迭代.?[一1].*验收", "iter1-accept"),
    (r"迭代.?[二2].*(?:主线|整合)", "iter2-main"),
    (r"迭代.?[二2].*穿刺|iter2.*probe|穿刺.*[Ii]nt|穿刺.*bf16|穿刺.*空", "iter2-probe"),
    (r"迭代.?[二2].*ST", "iter2-st"),
    (r"迭代.?[二2].*UT", "iter2-ut"),
    (r"迭代.?[二2].*汇合", "iter2-merge"),
    (r"迭代.?[二2].*验收", "iter2-accept"),
    (r"迭代.?[三3].*(?:主线|全量)", "iter3-main"),
    (r"迭代.?[三3].*ST", "iter3-st"),
    (r"迭代.?[三3].*UT", "iter3-ut"),
    (r"迭代.?[三3].*汇合", "iter3-merge"),
    (r"迭代.?[三3].*验收", "iter3-accept"),
    (r"精度验收|最终.*验收", "3.1"),
    (r"文档.*示例|README", "4.1"),
    (r"代码检视|review", "4.2"),
    (r"开发总结", "4.3"),
    (r"修复.*编译|compile.*blocker", "fix-compile"),
    (r"修复.*UT|op_api.*UT", "fix-ut"),
    (r"修复.*ST|ST.*直调", "fix-st"),
]

_PHASE_NAMES = {
    "1.1": "1.1 开发准备", "1.2": "1.2 需求分析",
    "CP1": "CP1 确认", "1.3": "1.3 方案设计", "1.4": "1.4 测试设计", "CP2": "CP2 确认",
    "iter1-main": "迭代一 主线开发", "iter1-probe": "迭代一 穿刺验证",
    "iter1-st": "迭代一 ST开发", "iter1-ut": "迭代一 UT开发",
    "iter1-merge": "迭代一 汇合验证", "iter1-accept": "迭代一 验收",
    "iter2-main": "迭代二 主线开发", "iter2-probe": "迭代二 穿刺验证",
    "iter2-st": "迭代二 ST开发", "iter2-ut": "迭代二 UT开发",
    "iter2-merge": "迭代二 汇合验证", "iter2-accept": "迭代二 验收",
    "iter3-main": "迭代三 主线开发", "iter3-st": "迭代三 ST开发",
    "iter3-ut": "迭代三 UT开发", "iter3-merge": "迭代三 汇合验证",
    "iter3-accept": "迭代三 验收",
    "3.1": "3.1 精度验收", "4.1": "4.1 文档与示例",
    "4.2": "4.2 代码检视", "CP5": "CP5 确认", "4.3": "4.3 开发总结",
    "fix-compile": "编译修复", "fix-ut": "UT修复", "fix-st": "ST修复",
    "unknown": "其他",
}

_STAGE_GROUPS = {
    "阶段一 (设计)": ["1.1","1.2","CP1","1.3","1.4","CP2"],
    "阶段二 (开发)": [k for k in _PHASE_NAMES if k.startswith("iter") or k.startswith("fix")],
    "阶段三 (验收)": ["3.1"],
    "阶段四 (上库)": ["4.1","4.2","CP5","4.3"],
}

def _detect_phase(text: str) -> Optional[str]:
    for pat, pid in _PHASE_PAT:
        if re.search(pat, text, re.I):
            return pid
    return None

def assign_phases(msgs: List[Msg]) -> Dict[int, str]:
    """为每条消息分配 phase_id"""
    m = {}
    cur = "unknown"
    for msg in msgs:
        det = None
        for t in msg.tools:
            if t["name"] == "Agent":
                det = _detect_phase(t["input"].get("description", "")) or _detect_phase(t["input"].get("prompt", "")[:300])
            elif t["name"] == "AskUserQuestion":
                for q in t["input"].get("questions", []):
                    h = q.get("header", "")
                    if re.search(r"CP\d", h, re.I):
                        det = re.search(r"CP\d", h, re.I).group()
            if det:
                break
        if not det and msg.mtype == "user" and not msg.is_meta and not msg.text.startswith("<"):
            det = _detect_phase(msg.text[:300])
        if not det and msg.mtype == "assistant":
            det = _detect_phase(msg.text[:200])
        if det:
            cur = det
        m[msg.idx] = cur
    return m

# ═══════════════════════════════════════════════════════════════════════════════
# 模块四: 统计计算
# ═══════════════════════════════════════════════════════════════════════════════

def compute_phase_stats(msgs: List[Msg], pmap: Dict[int, str],
                        sa_tok: Dict[str, Dict],
                        sa_activities: Dict[str, List[Tuple[str, int]]]) -> List[PhaseStat]:
    stats = defaultdict(lambda: PhaseStat("", "", req_reasons=defaultdict(int), agent_durations=[]))
    # 主会话: 统计 Opus 请求次数 + 请求原因
    for msg in msgs:
        pid = pmap.get(msg.idx, "unknown")
        s = stats[pid]; s.pid = pid; s.name = _PHASE_NAMES.get(pid, pid)
        if msg.mtype == "assistant" and (msg.usage.get("out", 0) > 0 or msg.usage.get("in", 0) > 0):
            s.reqs += 1
            s.inp += msg.usage["in"]; s.out += msg.usage["out"]; s.cache_r += msg.usage["cache_r"]
            # 分析请求原因: 看这条 assistant 做了什么
            reason = _infer_request_reason(msg)
            s.req_reasons[reason] += 1
    # subagent token + 耗时明细
    for pid, t in sa_tok.items():
        s = stats[pid]; s.pid = pid; s.name = _PHASE_NAMES.get(pid, pid)
        s.inp += t["in"]; s.out += t["out"]; s.cache_r += t["cache_r"]
        s.reqs += t["reqs"]  # subagent 中每个 assistant 消息也是一次 Opus 请求
        s.dur_ms += t.get("dur_ms", 0)
    # subagent 活动明细 -> agent_durations
    for pid, items in sa_activities.items():
        s = stats[pid]
        for desc, dur in items:
            s.agent_durations.append((desc, dur))
    # turn duration 分配
    total_dur = sum(m.dur_ms for m in msgs if m.dur_ms > 0)
    total_reqs = sum(s.reqs for s in stats.values())
    for s in stats.values():
        sa_dur = sum(d for _, d in s.agent_durations)
        if s.dur_ms < sa_dur:
            s.dur_ms = sa_dur
        if s.dur_ms == 0 and total_reqs > 0:
            s.dur_ms = int(total_dur * s.reqs / max(total_reqs, 1))
    order = list(_PHASE_NAMES.keys())
    return sorted(stats.values(), key=lambda s: order.index(s.pid) if s.pid in order else 999)

def _infer_request_reason(msg: Msg) -> str:
    """从 assistant 消息推断这次 Opus 请求的原因"""
    # 优先看 tool_use
    for t in msg.tools:
        if t["name"] == "Agent":
            desc = t["input"].get("description", "")[:25]
            return f"启动subagent({desc})"
        if t["name"] == "AskUserQuestion":
            return "请求用户确认"
        if t["name"] == "Bash":
            return "执行命令"
        if t["name"] in ("Read", "Glob", "Grep"):
            return "读取/搜索文件"
        if t["name"] in ("Write", "Edit"):
            return "写入/编辑文件"
        if t["name"] == "Skill":
            return f"调用skill({t['input'].get('skill','')[:15]})"
        if t["name"] in ("TaskCreate", "TaskUpdate"):
            return "管理任务"
    # 没有 tool_use, 看文本
    txt = msg.text[:100]
    if not txt:
        return "生成回复"
    if "编译" in txt or "build" in txt.lower():
        return "编译分析"
    if "修复" in txt or "fix" in txt.lower():
        return "修复问题"
    if "通过" in txt or "✅" in txt:
        return "报告结果"
    return "生成回复"

# ═══════════════════════════════════════════════════════════════════════════════
# 模块五: 人工介入检测
# ═══════════════════════════════════════════════════════════════════════════════

_INTERVENTION_PAT = [
    (r"^继续$|^继续开发|^继续执行|^接着$", "模型停滞"),
    (r"继续.*修复|继续进入", "前置步骤未完成"),
    (r"重试|再试|重新", "执行失败需重试"),
    (r"不对|错了|修改|调整|改一下", "输出有误"),
    (r"精度.*标准|双万分", "规格修正"),
    (r"还在.*继续|还在继续吗", "状态不确定"),
    (r"为什么.*没有|为什么.*还有", "产出质量质疑"),
]
_NORMAL_PAT = [r"^<task-notification>", r"^<command-", r"^<local-command-",
               r"批准|通过$|确认|可以$|好$|好的$"]
_CAUSE_MAP = {
    "model_capability": "模型能力问题", "skill_issue": "技能问题",
    "reference_issue": "参考资料问题", "environment_issue": "环境问题",
    "workflow_design": "流程设计问题",
}

def _is_normal(t: str) -> bool:
    t = t.strip()
    if not t or t.startswith("[") or t.startswith("{"):
        return True
    return any(re.search(p, t, re.I) for p in _NORMAL_PAT)

def _classify(utxt: str, atxt: str) -> str:
    c = utxt + " " + atxt
    if re.search(r"环境|Docker|GE.*core|aclnn.*Runtime|安装|驱动", c, re.I):
        return "environment_issue"
    if re.search(r"编译.*失败|compile.*error|Select.*not.*support|Adds.*not.*support", c, re.I):
        return "model_capability"
    if re.search(r"精度.*标准|双万分|atol|rtol", c, re.I):
        return "reference_issue"
    if re.search(r"skill|模板|template", c, re.I):
        return "skill_issue"
    if re.search(r"task.*没有|status.*in_progress", c, re.I):
        return "workflow_design"
    return "model_capability"

def _suggestion(cause: str, utxt: str) -> str:
    m = {
        "environment_issue": "增加环境预检, 自动检测并提供替代方案",
        "model_capability": "建立错误模式库, 优化 prompt 或参考样例",
        "skill_issue": "补充 skill 模板覆盖度",
        "reference_issue": "在 CP1 前锁定规格, 完善参考资料",
        "workflow_design": "优化流程自动化, 减少等待人工推进",
    }
    if "继续" in utxt and "修复" not in utxt:
        return "模型应主动推进, 优化流程控制逻辑"
    return m.get(cause, "待分析")

def detect_interventions(msgs: List[Msg], pmap: Dict[int, str]) -> List[Intervention]:
    result = []
    for i, msg in enumerate(msgs):
        if msg.mtype != "user" or msg.is_meta:
            continue
        t = msg.text.strip()
        if not t or _is_normal(t):
            continue
        matched = any(re.search(p, t, re.I) for p, _ in _INTERVENTION_PAT)
        if not matched:
            continue
        # 介入前模型返回
        pre = ""
        for j in range(i-1, max(0, i-5), -1):
            if msgs[j].mtype == "assistant":
                pre = msgs[j].text[:150]
                break
        # 修复耗时: 到下一个非介入 user 消息的时间差
        fix_ms = 0
        try:
            t0 = datetime.fromisoformat(msg.ts.replace("Z", "+00:00"))
            for j in range(i+1, min(i+20, len(msgs))):
                if msgs[j].mtype == "user" and not msgs[j].is_meta:
                    t1 = datetime.fromisoformat(msgs[j].ts.replace("Z", "+00:00"))
                    fix_ms = int((t1 - t0).total_seconds() * 1000)
                    break
        except: pass
        cause = _classify(t, pre)
        result.append(Intervention(
            ts=msg.ts, phase=_PHASE_NAMES.get(pmap.get(msg.idx, "unknown"), "其他"),
            pre_model_text=pre.replace("|","/").replace("\n"," ")[:80],
            user_text=t.replace("|","/").replace("\n"," ")[:80],
            root_cause=cause, suggestion=_suggestion(cause, t), fix_dur_ms=fix_ms,
        ))
    return result

# ═══════════════════════════════════════════════════════════════════════════════
# 模块六: 技能评估
# ═══════════════════════════════════════════════════════════════════════════════

def evaluate_skills(msgs: List[Msg], pmap: Dict[int, str],
                    interventions: List[Intervention]) -> List[SkillScore]:
    data = defaultdict(lambda: {"count":0,"success":0,"fail":0,"phases":[]})
    iv_indices = {iv.ts for iv in interventions}

    for msg in msgs:
        for t in msg.tools:
            key = None
            if t["name"] == "Skill":
                key = t["input"].get("skill", "?")
            elif t["name"] == "Agent":
                key = t["input"].get("subagent_type", t["input"].get("description","?")[:30])
            if not key:
                continue
            data[key]["count"] += 1
            data[key]["phases"].append(pmap.get(msg.idx, "unknown"))
            # 后续是否有介入 -> 失败
            failed = False
            for j in range(msg.idx+1, min(msg.idx+6, len(msgs))):
                if j < len(msgs) and msgs[j].ts in iv_indices:
                    failed = True; break
            if failed:
                data[key]["fail"] += 1
            else:
                data[key]["success"] += 1

    result = []
    for name, d in sorted(data.items(), key=lambda x: -x[1]["count"]):
        if d["count"] == 0:
            continue
        sr = d["success"] / max(d["count"], 1)
        acc = min(5, max(1, int(5 * sr)))
        comp = min(5, max(1, 5 - d["fail"]))
        eff = min(5, max(1, 5 if d["count"] <= 3 else 4 if d["count"] <= 8 else 3))
        eff_def = f"调用≤3次=5分, ≤8次=4分, >8次=3分 (实际{d['count']}次)"
        sugg = []
        if d["fail"] > 0:
            sugg.append(f"{d['fail']}次需人工修正")
        if d["count"] > 8:
            sugg.append("考虑合并调用")
        # normalize display name
        disp = name
        for kw, dn in [("architect","ascendc-ops-architect"),("developer","ascendc-ops-developer"),
                        ("tester","ascendc-ops-tester"),("reviewer","ascendc-ops-reviewer")]:
            if kw in name:
                disp = dn; break
        result.append(SkillScore(name, disp, d["count"], d["success"], d["fail"],
                                 acc, comp, eff, eff_def, sugg))
    return result

# ═══════════════════════════════════════════════════════════════════════════════
# 模块七: 算子检测
# ═══════════════════════════════════════════════════════════════════════════════

def detect_operators(msgs: List[Msg], cwd: str) -> List[str]:
    """从消息和文件系统检测算子名"""
    ops = set()
    # 从 ops/ 目录检测
    ops_dir = Path(cwd) / "ops"
    if ops_dir.is_dir():
        for d in ops_dir.iterdir():
            if d.is_dir() and (d / "docs" / "LOG.md").exists():
                ops.add(d.name)
    # 从 subagent description 检测
    for msg in msgs:
        for t in msg.tools:
            if t["name"] == "Agent":
                desc = t["input"].get("description", "")
                # 提取算子名: "selu_grad需求分析" -> "selu_grad"
                m = re.match(r"([a-z][a-z0-9_]+)", desc)
                if m and len(m.group(1)) > 3:
                    ops.add(m.group(1))
    return sorted(ops)

# ═══════════════════════════════════════════════════════════════════════════════
# 模块八: 报告渲染
# ═══════════════════════════════════════════════════════════════════════════════

def _fmt_dur(ms: int) -> str:
    if ms <= 0: return "-"
    s = ms // 1000
    if s < 60: return f"{s}s"
    m = s // 60; s = s % 60
    if m < 60: return f"{m}m{s}s"
    h = m // 60; m = m % 60
    return f"{h}h{m}m"

def _fmt_n(n: int) -> str:
    return f"{n:,}"

def _req_analysis(s: PhaseStat) -> str:
    """分析请求 Opus 的原因: 每次请求在做什么"""
    if not s.req_reasons:
        return "-"
    top = sorted(s.req_reasons.items(), key=lambda x: -x[1])[:3]
    return "; ".join(f"{r}×{c}" for r, c in top)

def _dur_analysis(s: PhaseStat) -> str:
    """分析耗时: 哪个 subagent 干了什么花了多久"""
    if not s.agent_durations:
        if s.dur_ms > 0:
            return f"主会话直接处理 {_fmt_dur(s.dur_ms)}"
        return "-"
    # 按耗时排序, 展示 top 3
    top = sorted(s.agent_durations, key=lambda x: -x[1])[:3]
    parts = []
    for desc, ms in top:
        if ms > 0:
            parts.append(f"{desc} {_fmt_dur(ms)}")
        else:
            parts.append(desc)
    return "; ".join(parts) if parts else "-"

def render_report(op_name: str, session_ids: List[str], stats: List[PhaseStat],
                  interventions: List[Intervention], skills: List[SkillScore],
                  total_dur: int) -> str:
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    L = []

    L.append("# 会话分析报告\n")
    L.append(f"> 会话ID: `{'`, `'.join(session_ids)}`")
    L.append(f"> 算子名: {op_name}")
    L.append(f"> 生成时间: {now}")
    L.append(f"> 总耗时: {_fmt_dur(total_dur)}")
    L.append("")

    # ── 一、各阶段 Token 消耗 ──
    L.append("---\n")
    L.append("## 一、各阶段 Token 消耗\n")
    L.append("| 阶段 | 请求次数(QA次数) | InputTokens | OutputTokens | CacheReadTokens | TotalToken | 耗时 | 请求次数分析 | 耗时分析 |")
    L.append("|------|-----------------|-------------|--------------|-----------------|------------|------|-------------|---------|")

    tr = ti = to = tc = tt = 0
    td = total_dur
    for s in stats:
        if s.total == 0 and s.reqs == 0:
            continue
        tr += s.reqs; ti += s.inp; to += s.out; tc += s.cache_r; tt += s.total
        L.append(f"| {s.name} | {s.reqs} | {_fmt_n(s.inp)} | {_fmt_n(s.out)} | {_fmt_n(s.cache_r)} | {_fmt_n(s.total)} | {_fmt_dur(s.dur_ms)} | {_req_analysis(s)} | {_dur_analysis(s)} |")

    L.append(f"| **合计** | **{tr}** | **{_fmt_n(ti)}** | **{_fmt_n(to)}** | **{_fmt_n(tc)}** | **{_fmt_n(tt)}** | **{_fmt_dur(td)}** | | |")
    L.append("")

    # 数据口径说明
    L.append("> **数据口径**: InputTokens = 主会话+subagent 的 input_tokens 之和; OutputTokens = output_tokens 之和; CacheReadTokens = cache_read_input_tokens 之和; 请求次数 = 阶段内 user 消息数 + subagent QA 对数; 耗时 = subagent 时间跨度 + 按消息比例分配的 turn_duration。")
    L.append("")

    # 阶段占比
    L.append("### 阶段 Token 占比\n")
    L.append("| 大阶段 | Token 占比 | 请求占比 |")
    L.append("|--------|-----------|---------|")
    for sn, pids in _STAGE_GROUPS.items():
        st = sum(s.total for s in stats if s.pid in pids)
        sr = sum(s.reqs for s in stats if s.pid in pids)
        L.append(f"| {sn} | {st/max(tt,1)*100:.1f}% | {sr/max(tr,1)*100:.1f}% |")
    unk = sum(s.total for s in stats if s.pid == "unknown")
    if unk > 0:
        L.append(f"| 其他 | {unk/max(tt,1)*100:.1f}% | - |")
    L.append("")

    # ── 二、人工介入分析 ──
    L.append("---\n")
    L.append(f"## 二、人工介入分析\n")
    L.append(f"共检测到 **{len(interventions)}** 次人工介入。\n")
    if interventions:
        L.append("| # | 时间 | 阶段 | 介入前模型返回 | 介入内容 | 根因分类 | 改进建议 | 修复耗时 |")
        L.append("|---|------|------|---------------|---------|---------|---------|---------|")
        for i, iv in enumerate(interventions, 1):
            ts = iv.ts[:19].replace("T"," ") if iv.ts else "-"
            cn = _CAUSE_MAP.get(iv.root_cause, iv.root_cause)
            L.append(f"| {i} | {ts} | {iv.phase} | {iv.pre_model_text} | {iv.user_text} | {cn} | {iv.suggestion} | {_fmt_dur(iv.fix_dur_ms)} |")
        L.append("")
        L.append("### 根因分布\n")
        L.append("| 根因分类 | 次数 | 占比 |")
        L.append("|---------|------|------|")
        cc = defaultdict(int)
        for iv in interventions:
            cc[iv.root_cause] += 1
        for c, n in sorted(cc.items(), key=lambda x: -x[1]):
            L.append(f"| {_CAUSE_MAP.get(c,c)} | {n} | {n/len(interventions)*100:.0f}% |")
        L.append("")

    # ── 三、技能评估 ──
    L.append("---\n")
    L.append("## 三、技能评估\n")
    L.append("| 技能名称 | 使用次数 | 成功率 | 准确性 | 完整性 | 效率定义 | 效率 | 优化建议 |")
    L.append("|---------|---------|--------|--------|--------|---------|------|---------|")
    for se in skills:
        sr = f"{se.success}/{se.count}"
        su = "; ".join(se.suggestions) if se.suggestions else "-"
        L.append(f"| {se.display} | {se.count} | {sr} | {se.accuracy}/5 | {se.completeness}/5 | {se.eff_def} | {se.efficiency}/5 | {su} |")
    L.append("")

    # ── 四、总结 ──
    L.append("---\n")
    L.append("## 四、总结\n")
    L.append("### 开发效率\n")
    L.append(f"- 总耗时: {_fmt_dur(td)}")
    L.append(f"- 总 Token: {_fmt_n(tt)}")
    L.append(f"- 总请求数: {tr}")
    iv_rate = f"{len(interventions)/max(tr,1)*100:.1f}%"
    L.append(f"- 人工介入率: {iv_rate}")
    L.append("")
    L.append("### 关键发现\n")
    if interventions:
        cc = defaultdict(int)
        for iv in interventions:
            cc[iv.root_cause] += 1
        top = max(cc.items(), key=lambda x: x[1])
        L.append(f"1. 最主要人工介入原因: **{_CAUSE_MAP.get(top[0],top[0])}** ({top[1]}次)")
    heavy = max(stats, key=lambda s: s.total) if stats else None
    if heavy and heavy.total > 0:
        L.append(f"2. Token 消耗最大阶段: **{heavy.name}** ({_fmt_n(heavy.total)} tokens)")
    L.append("")
    L.append("### 改进建议\n")
    if any(iv.root_cause == "environment_issue" for iv in interventions):
        L.append("1. 增加环境预检 skill, 自动检测 aclnn Runtime 可用性")
    if any(iv.root_cause == "model_capability" for iv in interventions):
        L.append("2. 建立 arch32 API 限制错误模式库, 减少试错")
    if any(se.fail > 0 for se in skills):
        L.append("3. 优化失败率较高的 skill/agent")
    L.append("")

    return "\n".join(L)

# ═══════════════════════════════════════════════════════════════════════════════
# Main
# ═══════════════════════════════════════════════════════════════════════════════

def main():
    p = argparse.ArgumentParser(description="算子维度会话分析报告")
    p.add_argument("args", nargs="*", help="session-id 或算子名")
    p.add_argument("--current", action="store_true")
    p.add_argument("--dir", "-d", default=DEFAULT_OUTPUT_DIR)
    p.add_argument("--cwd", default=".")
    a = p.parse_args()

    # 分离 session_ids 和 operator names
    session_ids = []
    op_names = []
    for arg in a.args:
        if re.match(r"^[0-9a-f]{8}-", arg):
            session_ids.append(arg)
        elif arg.startswith("-"):
            pass  # skip flags
        else:
            op_names.append(arg)

    # 若无指定 session, 用当前
    if not session_ids:
        sid = find_current_session_id()
        if sid:
            session_ids = [sid]
        else:
            print("[error] 无法定位当前 session", file=sys.stderr)
            sys.exit(1)

    # 解析所有 session
    all_msgs = []
    all_sa_tok = defaultdict(lambda: {"in":0,"out":0,"cache_r":0,"reqs":0,"dur_ms":0})
    all_sa_acts = defaultdict(list)
    for sid in session_ids:
        jl = find_session_jsonl(sid)
        if not jl:
            print(f"[warn] Session {sid} 未找到, 跳过", file=sys.stderr)
            continue
        print(f"[report] 解析 session: {sid}", file=sys.stderr)
        msgs = parse_jsonl(jl)
        all_msgs.extend(msgs)
        sd = jl.parent / jl.stem
        sa_tok, sa_acts = parse_subagent_tokens(sd)
        for pid, tok in sa_tok.items():
            for k in ("in","out","cache_r","reqs","dur_ms"):
                all_sa_tok[pid][k] += tok[k]
        for pid, descs in sa_acts.items():
            all_sa_acts[pid].extend(descs)

    if not all_msgs:
        print("[error] 无可解析消息", file=sys.stderr)
        sys.exit(1)

    # 检测算子
    if not op_names:
        op_names = detect_operators(all_msgs, a.cwd)
    if not op_names:
        op_names = ["unknown"]
    # 若指定了算子名, 搜索所有相关 session
    for op in op_names:
        extra = find_all_sessions_for_operator(op)
        for sid in extra:
            if sid not in session_ids:
                jl = find_session_jsonl(sid)
                if jl:
                    print(f"[report] 追加关联 session: {sid} (算子 {op})", file=sys.stderr)
                    session_ids.append(sid)
                    msgs = parse_jsonl(jl)
                    all_msgs.extend(msgs)
                    sd = jl.parent / jl.stem
                    sa_tok, sa_acts = parse_subagent_tokens(sd)
                    for pid, tok in sa_tok.items():
                        for k in ("in","out","cache_r","reqs","dur_ms"):
                            all_sa_tok[pid][k] += tok[k]
                    for pid, descs in sa_acts.items():
                        all_sa_acts[pid].extend(descs)

    # 阶段检测
    pmap = assign_phases(all_msgs)
    total_dur = sum(m.dur_ms for m in all_msgs if m.dur_ms > 0)

    # 为每个算子生成独立报告
    os.makedirs(a.dir, exist_ok=True)
    for op in op_names:
        stats = compute_phase_stats(all_msgs, pmap, all_sa_tok, all_sa_acts)
        interventions = detect_interventions(all_msgs, pmap)
        skills = evaluate_skills(all_msgs, pmap, interventions)
        report = render_report(op, session_ids, stats, interventions, skills, total_dur)

        out = Path(a.dir) / f"{op}-report.md"
        out.write_text(report, encoding="utf-8")
        print(f"[report] 报告已生成: {out} ({len(report)} bytes)", file=sys.stderr)

if __name__ == "__main__":
    main()
