#!/usr/bin/env python3
"""
session-report-unified.py v3.0 - 统一的算子会话分析报告生成器

支持平台:
- OpenCode: 数据源 ~/.local/share/opencode/opencode.db (SQLite)
- Claude Code: 数据源 ~/.claude/projects/*.jsonl (JSONL)

报告结构与 session-report.py 一致:
- 一、各阶段 Token 消耗
- 二、人工介入分析
- 三、技能评估
- 四、总结
"""

import json, re, os, sys, argparse
from pathlib import Path
from datetime import datetime
from dataclasses import dataclass, field
from collections import defaultdict, Counter
from typing import List, Dict, Optional, Tuple, Union
import sqlite3

DEFAULT_OUTPUT_DIR = "./session-exports"

# ═══════════════════════════════════════════════════════════════════════════════
# 数据结构 (与 session-report.py 一致)
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class Msg:
    idx: int
    mtype: str
    ts: str
    text: str
    full_text: str
    usage: Dict
    tools: List[Dict]
    is_meta: bool
    dur_ms: int
    is_op_related: bool = True
    content_is_string: bool = False
    session_id: str = ""

@dataclass
class PhaseStat:
    pid: str
    name: str
    turns: int = 0
    inp: int = 0
    out: int = 0
    cache_r: int = 0
    dur_ms: int = 0
    req_reasons: Dict = field(default_factory=dict)
    user_prompts: List = field(default_factory=list)
    agent_durations: List = field(default_factory=list)

    @property
    def total(self):
        return self.inp + self.out + self.cache_r

@dataclass
class Intervention:
    ts: str
    phase: str
    pre_model_full: str
    user_text: str
    root_cause: str
    suggestion: str
    fix_dur_ms: int

@dataclass
class SkillScore:
    name: str
    display: str
    count: int = 0
    intervention_count: int = 0
    first_pass_count: int = 0
    retry_count: int = 0
    total_tokens: int = 0
    avg_dur_ms: int = 0
    suggestions: List[str] = field(default_factory=list)

# ═══════════════════════════════════════════════════════════════════════════════
# 阶段定义 (与 session-report.py 一致)
# ═══════════════════════════════════════════════════════════════════════════════

_PHASE_PAT = [
    (r"实现.*算子|开发.*算子|帮我.*实现", "1.3"),
    (r"开发准备|env.?check|准备.*开发", "1.1"),
    (r"需求分析", "1.2"),
    (r"方案设计|设计.*方案|architect", "1.3"),
    (r"测试设计", "1.4"),
    (r"迭代.?[一1].*主线|iter.?1.*main|骨架", "iter1-main"),
    (r"迭代.?[一1].*穿刺|A1.?P", "iter1-probe"),
    (r"迭代.?[一1].*ST|迭代.?[一1].*B", "iter1-st"),
    (r"迭代.?[一1].*UT|迭代.?[一1].*A2", "iter1-ut"),
    (r"迭代.?[一1].*汇合", "iter1-merge"),
    (r"迭代.?[一1].*验收", "iter1-accept"),
    (r"迭代.?[二2].*(?:主线|整合)", "iter2-main"),
    (r"迭代.?[二2].*穿刺|iter2.*probe", "iter2-probe"),
    (r"迭代.?[二2].*ST", "iter2-st"),
    (r"迭代.?[二2].*UT", "iter2-ut"),
    (r"迭代.?[二2].*汇合", "iter2-merge"),
    (r"迭代.?[二2].*验收", "iter2-accept"),
    (r"迭代.?[三3].*(?:主线|全量)", "iter3-main"),
    (r"迭代.?[三3].*ST", "iter3-st"),
    (r"迭代.?[三3].*UT", "iter3-ut"),
    (r"迭代.?[三3].*汇合", "iter3-merge"),
    (r"迭代.?[三3].*验收", "iter3-accept"),
    (r"主线开发|开发.*主线|developer", "iter-main"),
    (r"穿刺验证|probe", "iter-probe"),
    (r"ST.*开发|ST开发|ST.*直调", "iter-st"),
    (r"UT.*开发|UT开发", "iter-ut"),
    (r"汇合验证|汇合.*验证", "iter-merge"),
    (r"验收|验收.*精度|精度验收|最终.*验收", "3.1"),
    (r"修复.*编译|compile.*blocker|编译.*失败", "fix-compile"),
    (r"修复.*UT|op_api.*UT", "fix-ut"),
    (r"修复.*ST|ST.*直调", "fix-st"),
    (r"修复.*精度|精度.*修复", "fix-precision"),
    (r"修复.*死锁|修复.*锁|死锁", "fix-sync"),
    (r"修复.*问题|fix|修复.*代码|修复|报错|错误|bug|Bug", "fix"),
    (r"优化.*性能|性能.*优化", "perf-opt"),
    (r"优化|改进|重构", "optimize"),
    (r"分析.*kernel|kernel.*分析|分析.*代码|代码.*分析", "analysis"),
    (r"文档.*示例|README", "4.1"),
    (r"代码检视|review|检视", "4.2"),
    (r"开发总结|总结|总结.*问题", "4.3"),
]

_PHASE_NAMES = {
    "1.1": "1.1 开发准备", "1.2": "1.2 需求分析", "CP1": "CP1 确认",
    "1.3": "1.3 方案设计", "1.4": "1.4 测试设计", "CP2": "CP2 确认",
    "iter1-main": "迭代一 主线开发", "iter1-probe": "迭代一 穿刺验证",
    "iter1-st": "迭代一 ST开发", "iter1-ut": "迭代一 UT开发",
    "iter1-merge": "迭代一 汇合验证", "iter1-accept": "迭代一 验收",
    "iter2-main": "迭代二 主线开发", "iter2-probe": "迭代二 穿刺验证",
    "iter2-st": "迭代二 ST开发", "iter2-ut": "迭代二 UT开发",
    "iter2-merge": "迭代二 汇合验证", "iter2-accept": "迭代二 验收",
    "iter3-main": "迭代三 主线开发", "iter3-st": "迭代三 ST开发",
    "iter3-ut": "迭代三 UT开发", "iter3-merge": "迭代三 汇合验证", "iter3-accept": "迭代三 验收",
    "iter-main": "主线开发", "iter-probe": "穿刺验证", "iter-st": "ST开发", "iter-ut": "UT开发", "iter-merge": "汇合验证",
    "3.1": "3.1 精度验收",
    "fix": "修复阶段", "fix-compile": "编译修复", "fix-ut": "UT修复", "fix-st": "ST修复",
    "fix-precision": "精度修复", "fix-sync": "同步修复",
    "perf-opt": "性能优化", "optimize": "优化改进", "analysis": "代码分析",
    "4.1": "4.1 文档与示例", "4.2": "4.2 代码检视", "CP5": "CP5 确认", "4.3": "4.3 开发总结",
    "unknown": "其他",
}

_STAGE_GROUPS = {
    "阶段一 (设计)": ["1.1", "1.2", "CP1", "1.3", "1.4", "CP2", "analysis"],
    "阶段二 (开发)": [k for k in _PHASE_NAMES if k.startswith("iter") or k.startswith("fix")] + ["iter-main", "iter-probe", "iter-st", "iter-ut", "iter-merge", "perf-opt", "optimize"],
    "阶段三 (验收)": ["3.1"],
    "阶段四 (上库)": ["4.1", "4.2", "CP5", "4.3"],
}

_CAUSE_MAP = {
    "model_capability": "模型能力问题",
    "skill_issue": "技能问题",
    "reference_issue": "参考资料问题",
    "environment_issue": "环境问题",
    "workflow_design": "流程设计问题",
}

# ═══════════════════════════════════════════════════════════════════════════════
# 算子相关性检测 - 基于实际开发活动的通用过滤逻辑
# ═══════════════════════════════════════════════════════════════════════════════

# 算子开发相关的 Agent/Skill 名称 - 排除本工具自身的 skill
_OP_DEV_AGENTS = [
    "ascendc-ops-developer", "ascendc-ops-architect", "ascendc-ops-tester",
    "ascendc-ops-reviewer", "ascendc-precision-standard", "ascendc-tiling-design",
    "ascendc-npu-arch", "ascendc-api-best-practices", "ascendc-env-check",
    "ascendc-runtime-debug", "ascendc-precision-debug", "ascendc-docs-search",
    "ascendc-direct-invoke-template", "ascendc-code-review",
    "ascendc-kernel-architect", "ascendc-kernel-developer", "ascendc-kernel-reviewer",
]

# 本工具相关的 skill/agent - 用于排除
_SELF_SKILLS = ["export-session", "session-export", "session-report"]


def _is_self_skill(name: str) -> bool:
    """检查是否是本工具自身的 skill/agent"""
    name_lower = name.lower()
    for sk in _SELF_SKILLS:
        if sk in name_lower:
            return True
    return False

# 算子代码路径模式 - 用于判断实际是否操作算子代码
_OP_CODE_PATHS = [
    r"ops/[a-z_]+/", r"op_kernel/", r"kernel_impl/", r"host_tiling/",
    r"host/", r"device/", r"tiling_data/", r"\.cpp$", r"\.h$",
]

# 算子开发相关的通用关键词 - 仅包含 Ascend C 特有的技术术语，排除通用词汇
_OP_DEV_KEYWORDS = [
    r"AscendC", r"UB切分", r"多核切分",
    r"host侧", r"device侧", r"GM", r"UB", r"kernel_impl",
    r"op_kernel", r"host_tiling", r"tiling_data", r"Ascend\s*C",
    r"<<<>>>", r"aclnn", r"GetTilingData", r"SetTilingData",
]


def _is_op_dev_agent_skill(name: str) -> bool:
    """检查 Agent/Skill 名称是否属于算子开发相关"""
    name_lower = name.lower()
    for ag in _OP_DEV_AGENTS:
        if ag.lower() in name_lower:
            return True
    return False


def _has_op_code_path(text: str, op_name: str = "") -> bool:
    """检查文本中是否包含算子代码路径"""
    if not text:
        return False
    text_lower = text.lower()

    # 包含算子名路径
    if op_name and f"ops/{op_name.lower()}" in text_lower:
        return True

    # 包含通用算子代码路径
    for pat in _OP_CODE_PATHS:
        if re.search(pat, text, re.I):
            return True

    return False


def _is_op_related_agent_skill(tools: List[Dict], op_name: str = "") -> bool:
    """检查消息中的 Agent/Skill 调用是否实际涉及算子开发"""
    for t in tools:
        name = t.get("name", "").lower()
        inp = t.get("input", {})

        # Agent/Task 调用
        if name in ("agent", "task"):
            desc = inp.get("description", "") or inp.get("subagent_type", "")
            prompt = inp.get("prompt", "")

            # 排除本工具自身的 agent/skill 讨论
            if _is_self_skill(desc) or _is_self_skill(prompt):
                return False

            # 检查是否是算子开发 Agent
            if _is_op_dev_agent_skill(desc):
                return True

            # 检查描述/prompt 是否包含算子名或算子代码路径
            if op_name and op_name.lower() in (desc + prompt).lower():
                return True
            if _has_op_code_path(desc + prompt, op_name):
                return True

        # Skill 调用
        if name == "skill":
            skill_name = inp.get("skill", "") or inp.get("name", "")
            args = inp.get("args", "") or ""

            # 排除本工具自身的 skill 讨论
            if _is_self_skill(skill_name) or _is_self_skill(args):
                return False

            # 检查是否是算子开发 Skill
            if _is_op_dev_agent_skill(skill_name):
                return True

            # 检查参数是否包含算子名或代码路径
            if op_name and op_name.lower() in (skill_name + args).lower():
                return True
            if _has_op_code_path(skill_name + args, op_name):
                return True

        # Read/Glob/Grep - 检查是否读取算子代码 (必须包含具体路径)
        if name in ("read", "glob", "grep"):
            path = inp.get("file_path", "") or inp.get("path", "") or inp.get("pattern", "")
            # 必须是具体的算子代码路径，排除通用搜索
            if op_name and f"ops/{op_name.lower()}" in path.lower():
                return True
            if _has_op_code_path(path, op_name) and not _is_self_skill(path):
                return True

        # Write/Edit - 检查是否写入算子代码 (必须包含具体路径)
        if name in ("write", "edit"):
            path = inp.get("file_path", "")
            content_preview = str(inp.get("new_string", "") or inp.get("content", ""))[:200]
            # 必须是具体的算子代码路径
            if op_name and f"ops/{op_name.lower()}" in path.lower():
                return True
            if _has_op_code_path(path, op_name) and not _is_self_skill(path):
                return True
            # 排除 skill 开发相关内容
            if _is_self_skill(content_preview):
                return False

        # Bash - 检查是否执行算子相关命令
        if name == "bash":
            cmd = inp.get("command", "")
            # 排除 skill 开发相关命令
            if _is_self_skill(cmd):
                return False
            # 检查是否操作 ops/ 目录或算子相关命令
            if op_name and f"ops/{op_name.lower()}" in cmd.lower():
                return True
            if _has_op_code_path(cmd, op_name):
                return True
            # 检查是否包含算子开发相关命令关键词
            op_cmd_keywords = ["compile", "build", "run", "test", "ut", "st", "npu-smi", "ascend"]
            if any(kw in cmd.lower() for kw in op_cmd_keywords) and not _is_self_skill(cmd):
                return True

    return False


def _is_op_related_content(text: str, op_name: str = "") -> bool:
    """检查消息文本内容是否与算子开发相关"""
    if not text:
        return False

    # 排除本工具自身的讨论
    if _is_self_skill(text):
        return False

    text_lower = text.lower()

    # 排除 skill/工具开发讨论（即使包含算子关键词）
    skill_dev_keywords = ["skill", "脚本", "分析报告", "统计逻辑", "交互次数", "export-session",
                          "人工介入分析", "阶段划分有误", "过滤.*内容", "token.*统计"]
    if any(kw in text_lower for kw in skill_dev_keywords):
        # 只有当明确涉及算子代码路径时才认为相关
        if not (op_name and f"ops/{op_name.lower()}" in text_lower):
            return False

    # 包含算子名路径 - 最直接的判断
    if op_name and f"ops/{op_name.lower()}" in text_lower:
        return True

    # 包含算子代码路径
    if _has_op_code_path(text, op_name):
        return True

    # 包含 Ascend C 特有技术术语
    for kw in _OP_DEV_KEYWORDS:
        if re.search(kw, text, re.I):
            return True

    # 包含算子名且包含开发相关动词（如"开发"、"实现"、"编译"）
    if op_name and op_name.lower() in text_lower:
        dev_verbs = ["开发", "实现", "编译", "测试", "tiling", "kernel"]
        if any(v in text_lower for v in dev_verbs):
            return True

    return False


def mark_op_related(msgs: List[Msg], op_name: str = "") -> List[Msg]:
    """标记每条消息是否与算子开发相关 - 基于实际开发活动"""
    n = len(msgs)

    # 第一步：标记 assistant 消息 - 基于 Agent/Skill 调用的实际操作
    for msg in msgs:
        if msg.mtype == "assistant":
            # 先检查是否是 self-skill 相关内容
            if _is_self_skill(msg.text) or _is_self_skill(msg.full_text):
                msg.is_op_related = False
            else:
                msg.is_op_related = _is_op_related_agent_skill(msg.tools, op_name)

    # 第二步：标记 user 消息 - 基于内容和后续 assistant 的响应
    for i, msg in enumerate(msgs):
        if msg.mtype == "user" and not msg.is_meta:
            # 先检查是否是 self-skill 相关讨论
            if _is_self_skill(msg.text):
                msg.is_op_related = False
                continue

            # 检查内容是否涉及算子开发
            content_related = _is_op_related_content(msg.text, op_name)

            # 检查后续是否有算子开发相关的 assistant 消息（跳过 self-skill 相关）
            triggers_op_dev = False
            for j in range(i + 1, min(n, i + 15)):
                if msgs[j].mtype == "assistant" and msgs[j].is_op_related:
                    triggers_op_dev = True
                    break

            msg.is_op_related = content_related or triggers_op_dev

    # 第三步：传播相关性 - 相关 user 后的 assistant 也标记为相关（排除已标记为 False 的）
    for i, msg in enumerate(msgs):
        if msg.mtype == "assistant" and not msg.is_op_related:
            # 检查前面的 user 是否相关（跳过 self-skill）
            for j in range(i - 1, max(-1, i - 5), -1):
                if msgs[j].mtype == "user" and msgs[j].is_op_related:
                    msg.is_op_related = True
                    break

    return msgs

# ═══════════════════════════════════════════════════════════════════════════════
# OpenCode SQLite 数据源
# ═══════════════════════════════════════════════════════════════════════════════

class OpenCodeParser:
    DB_PATH = Path.home() / ".local/share/opencode/opencode.db"

    def __init__(self):
        self.conn = sqlite3.connect(str(self.DB_PATH))

    def find_sessions(self, op: str) -> List[str]:
        cursor = self.conn.cursor()
        op_lower = op.lower().replace("_", "")
        query = (
            "SELECT id FROM session "
            "WHERE LOWER(title) LIKE ? OR LOWER(title) LIKE ? OR LOWER(directory) LIKE ?"
        )
        params = [f"%{op.lower()}%", f"%{op_lower}%", f"%/{op.lower()}%"]
        cursor.execute(query, params)
        return [row[0] for row in cursor.fetchall()]

    def parse_messages(self, session_id: str, op_filter: str = "") -> Tuple[List[Msg], int]:
        cursor = self.conn.cursor()
        cursor.execute(
            "SELECT id, data FROM message WHERE session_id = ? ORDER BY time_created",
            (session_id,)
        )
        msgs = []
        idx = 0
        line_count = 0
        for row in cursor.fetchall():
            msg_id = row[0]
            line_count += 1
            try:
                data = json.loads(row[1])
            except:
                continue
            role = data.get("role", "")
            if role not in ("user", "assistant", "system"):
                continue
            time_info = data.get("time", {})
            ts = datetime.fromtimestamp(time_info.get("created", 0) / 1000).isoformat() if time_info.get("created") else ""
            dur_ms = (time_info.get("completed", 0) - time_info.get("created", 0)) if time_info.get("completed") else 0
            usage = {
                "in": data.get("tokens", {}).get("input", 0) or 0,
                "out": data.get("tokens", {}).get("output", 0) or 0,
                "cache_r": data.get("tokens", {}).get("cache", {}).get("read", 0) or 0,
            }
            tools = []
            text = ""
            full_text = ""
            content_is_string = False
            is_meta = False
            if role == "user":
                cursor2 = self.conn.cursor()
                cursor2.execute("SELECT data FROM part WHERE message_id = ? ORDER BY time_created", (msg_id,))
                parts = []
                for part_row in cursor2.fetchall():
                    try:
                        part_data = json.loads(part_row[0])
                        parts.append(part_data)
                    except:
                        pass
                for part in parts:
                    if part.get("type") == "text":
                        content_is_string = True
                        text = part.get("text", "")[:2000]
                        full_text = part.get("text", "")
                        break
            elif role == "assistant":
                cursor2 = self.conn.cursor()
                cursor2.execute("SELECT data FROM part WHERE message_id = ? ORDER BY time_created", (msg_id,))
                parts = []
                for part_row in cursor2.fetchall():
                    try:
                        part_data = json.loads(part_row[0])
                        parts.append(part_data)
                    except:
                        pass
                text_parts = []
                for part in parts:
                    if part.get("type") == "text":
                        text_parts.append(part.get("text", ""))
                    elif part.get("type") == "tool":
                        # OpenCode 格式: {"type": "tool", "tool": "skill", "state": {"input": {...}}}
                        tool_name = part.get("tool", "")
                        state = part.get("state", {})
                        inp = state.get("input", {})
                        tools.append({"name": tool_name, "input": inp})
                    elif part.get("type") == "tool-call" or part.get("type") == "tool_use":
                        # Claude Code 格式
                        tools.append({
                            "name": part.get("name", ""),
                            "input": part.get("input", {}),
                        })
                full_text = "\n".join(text_parts)
                text = full_text[:500]
            msgs.append(Msg(
                idx=idx, mtype=role, ts=ts, text=text, full_text=full_text,
                usage=usage, tools=tools, is_meta=is_meta, dur_ms=dur_ms,
                is_op_related=True, content_is_string=content_is_string, session_id=session_id
            ))
            idx += 1
        return msgs, line_count

    def close(self):
        self.conn.close()

# ═══════════════════════════════════════════════════════════════════════════════
# Claude Code JSONL 数据源
# ═══════════════════════════════════════════════════════════════════════════════

class ClaudeCodeParser:
    def __init__(self, config_dir: str = None):
        self.config_dir = config_dir or self._detect_config_dir()

    def _detect_config_dir(self) -> str:
        if os.environ.get("CLAUDE_CONFIG_DIR"):
            return os.environ["CLAUDE_CONFIG_DIR"]
        claude_dir = str(Path("~/.claude").expanduser())
        if Path(claude_dir).is_dir():
            return claude_dir
        return claude_dir

    def find_sessions(self, op: str) -> List[str]:
        matched = set()
        pdir = Path(self.config_dir) / "projects"
        if not pdir.is_dir():
            return []
        for jl in pdir.rglob("*.jsonl"):
            if jl.parent.name == "subagents":
                continue
            sid = jl.stem
            try:
                if op.lower() in jl.read_text(errors="ignore")[:50000]:
                    matched.add(sid)
            except:
                pass
        return sorted(matched)

    def find_session_jsonl(self, sid: str) -> Optional[Path]:
        for f in (Path(self.config_dir) / "projects").rglob(f"{sid}.jsonl"):
            if f.parent.name != "subagents":
                return f
        return None

    def parse_messages(self, session_id: str, op_filter: str = "") -> Tuple[List[Msg], int]:
        jl = self.find_session_jsonl(session_id)
        if not jl:
            return [], 0
        msgs = []
        idx = 0
        line_count = 0
        raw_lines = jl.read_text(encoding="utf-8", errors="ignore").splitlines()
        line_count = len(raw_lines)
        for line in raw_lines:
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
            text = full_text = ""
            tools = []
            usage = {"in": 0, "out": 0, "cache_r": 0}
            content_is_string = False
            if mt == "user":
                c = o.get("message", {}).get("content", "")
                if isinstance(c, str):
                    content_is_string = True
                    text = c[:2000]
                    full_text = c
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
                }
                tp = []
                for b in (o.get("message", {}).get("content", []) or []):
                    if isinstance(b, dict):
                        if b.get("type") == "text":
                            tp.append(b.get("text", ""))
                        elif b.get("type") == "tool_use":
                            tools.append({"name": b.get("name", ""), "input": b.get("input", {})})
                full_text = "\n".join(tp)
                text = full_text[:500]
            msgs.append(Msg(
                idx=idx, mtype=mt, ts=ts, text=text, full_text=full_text,
                usage=usage, tools=tools, is_meta=im, dur_ms=dur,
                is_op_related=True, content_is_string=content_is_string, session_id=session_id
            ))
            idx += 1
        return msgs, line_count

# ═══════════════════════════════════════════════════════════════════════════════
# 阶段检测与统计 (与 session-report.py 一致)
# ═══════════════════════════════════════════════════════════════════════════════

def _detect_phase(text: str) -> Optional[str]:
    for pat, pid in _PHASE_PAT:
        if re.search(pat, text, re.I):
            return pid
    return None

def assign_phases(msgs: List[Msg]) -> Dict[int, str]:
    n = len(msgs)
    asst_phase = {}
    user_phase = {}  # 新增：记录从用户消息中检测的阶段
    for msg in msgs:
        if msg.mtype == "user" and not msg.is_meta and msg.text:
            # 从用户消息内容中检测阶段（对于直接提问调试的场景）
            det = _detect_phase(msg.text)
            if det:
                user_phase[msg.idx] = det
        if msg.mtype != "assistant":
            continue
        det = None
        for t in msg.tools:
            name = t.get("name", "")
            inp = t.get("input", {})
            # OpenCode 格式: tool="task", input={"description": "开发准备"}
            if name in ("Agent", "Task", "task"):
                desc = inp.get("description", "")
                prompt = inp.get("prompt", "")[:300]
                det = _detect_phase(desc) or _detect_phase(prompt)
            # OpenCode 格式: tool="skill", input={"name": "ascendc-xxx"}
            elif name in ("Skill", "skill"):
                skill_name = inp.get("skill", "") or inp.get("name", "")
                det = _detect_phase(skill_name)
            if det:
                break
        if det:
            asst_phase[msg.idx] = det
    m = {}
    prev_sid = ""
    for i, msg in enumerate(msgs):
        if msg.session_id and msg.session_id != prev_sid:
            prev_sid = msg.session_id
        if msg.idx in asst_phase:
            m[msg.idx] = asst_phase[msg.idx]
        elif msg.idx in user_phase:  # 新增：优先使用从用户消息检测的阶段
            m[msg.idx] = user_phase[msg.idx]
        elif msg.mtype == "user" and not msg.is_meta:
            found = None
            for j in range(i + 1, min(n, i + 50)):
                if msgs[j].mtype == "assistant" and msgs[j].idx in asst_phase:
                    found = asst_phase[msgs[j].idx]
                    break
            if found:
                m[msg.idx] = found
            else:
                # 新增：尝试从用户消息内容检测
                det = _detect_phase(msg.text)
                m[msg.idx] = det if det else "unknown"
        else:
            found = None
            for j in range(i - 1, max(-1, i - 10), -1):
                if msgs[j].idx in m:
                    found = m[msgs[j].idx]
                    break
            m[msg.idx] = found if found else "unknown"
    for i, msg in enumerate(msgs):
        if msg.idx in m:
            continue
        found = None
        for j in range(i - 1, -1, -1):
            if msgs[j].idx in m:
                found = m[msgs[j].idx]
                break
        m[msg.idx] = found if found else "unknown"
    return m

def _is_human_input(msg: Msg) -> bool:
    if msg.mtype != "user" or msg.is_meta or not msg.content_is_string:
        return False
    t = msg.text.strip()
    if not t:
        return False
    if t.startswith("<task-notification>") or t.startswith("<command-") or t.startswith("<local-command-"):
        return False
    if "<system-reminder>" in t and len(t) > 500:
        return False
    return True

def compute_stats(msgs: List[Msg], pmap: Dict) -> List[PhaseStat]:
    stats = defaultdict(lambda: PhaseStat("", "", req_reasons=defaultdict(int), user_prompts=[], agent_durations=[]))
    for msg in msgs:
        if not msg.is_op_related:
            continue
        pid = pmap.get(msg.idx, "unknown")
        s = stats[pid]
        s.pid = pid
        s.name = _PHASE_NAMES.get(pid, pid)
        if _is_human_input(msg):
            s.turns += 1
            prompt = msg.text.strip()
            if prompt:
                prompt = re.sub(r'\[[\d;]*m', '', prompt)
                prompt = re.sub(r'<[^>]{0,50}>', '', prompt).strip()
            s.user_prompts.append(prompt[:120] if prompt else "(tool_result/空消息)")
        if msg.mtype == "assistant":
            s.inp += msg.usage["in"]
            s.out += msg.usage["out"]
            s.cache_r += msg.usage["cache_r"]
            reason = _infer_reason(msg)
            s.req_reasons[reason] += 1
    td = sum(m.dur_ms for m in msgs if m.dur_ms > 0)
    tt = sum(s.turns for s in stats.values()) or 1
    for s in stats.values():
        if s.dur_ms == 0:
            s.dur_ms = int(td * s.turns / tt) if s.turns > 0 else 0
    order = list(_PHASE_NAMES.keys())
    return sorted(stats.values(), key=lambda s: order.index(s.pid) if s.pid in order else 999)

def _infer_reason(msg: Msg) -> str:
    for t in msg.tools:
        n = t["name"]
        if n in ("Agent", "Task"):
            return f"启动subagent({t['input'].get('description', '')[:20]})"
        if n == "AskUserQuestion":
            return "请求用户确认"
        if n == "Bash":
            return "执行命令"
        if n in ("Read", "Glob", "Grep"):
            return "读取/搜索文件"
        if n in ("Write", "Edit"):
            return "写入/编辑文件"
        if n == "Skill":
            return f"调用skill({t['input'].get('skill', '')[:12]})"
        if n in ("TaskCreate", "TaskUpdate"):
            return "管理任务"
    if "✅" in msg.text or "通过" in msg.text:
        return "报告结果"
    return "生成回复"

# ═══════════════════════════════════════════════════════════════════════════════
# 人工介入检测 (与 session-report.py 一致)
# ═══════════════════════════════════════════════════════════════════════════════

def _classify(u: str, a: str) -> str:
    c = u + " " + a
    if re.search(r"环境|Docker|GE.*core|aclnn.*Runtime|安装|驱动", c, re.I):
        return "environment_issue"
    if re.search(r"编译.*失败|compile.*error|Select.*not.*support|Adds.*not", c, re.I):
        return "model_capability"
    if re.search(r"精度.*标准|双万分|atol|rtol", c, re.I):
        return "reference_issue"
    if re.search(r"skill|模板|template", c, re.I):
        return "skill_issue"
    if re.search(r"task.*没有|status.*in_progress", c, re.I):
        return "workflow_design"
    if re.search(r"继续|接着|还在", u, re.I):
        return "workflow_design"
    return "model_capability"

def _suggestion(cause: str) -> str:
    m = {
        "environment_issue": "增加环境预检,自动检测并提供替代方案",
        "model_capability": "建立错误模式库,优化prompt或参考样例",
        "skill_issue": "补充skill模板覆盖度",
        "reference_issue": "在CP1前锁定规格,完善参考资料",
        "workflow_design": "优化流程自动化,减少等待人工推进",
    }
    return m.get(cause, "待分析")

def _clean(t: str) -> str:
    t = re.sub(r'\[[\d;]*m', '', t)
    t = re.sub(r'<[^>]{0,50}>', '', t)
    return t.replace("|", "｜").replace("\n", " ").strip()

def detect_interventions(msgs: List[Msg], pmap: Dict) -> List[Intervention]:
    result = []
    for i, msg in enumerate(msgs):
        if not _is_human_input(msg):
            continue
        if not msg.is_op_related:
            continue
        pre = ""
        for j in range(i - 1, max(0, i - 5), -1):
            if msgs[j].mtype == "assistant":
                pre = msgs[j].full_text
                break
        fix_ms = 0
        try:
            t0 = datetime.fromisoformat(msg.ts.replace("Z", "+00:00"))
            for j in range(i + 1, min(i + 20, len(msgs))):
                if msgs[j].mtype == "user" and not msgs[j].is_meta:
                    t1 = datetime.fromisoformat(msgs[j].ts.replace("Z", "+00:00"))
                    fix_ms = int((t1 - t0).total_seconds() * 1000)
                    break
        except:
            pass
        cause = _classify(msg.text, pre[:500])
        result.append(Intervention(
            ts=msg.ts,
            phase=_PHASE_NAMES.get(pmap.get(msg.idx, "unknown"), "其他"),
            pre_model_full=pre,
            user_text=_clean(msg.text[:200]),
            root_cause=cause,
            suggestion=_suggestion(cause),
            fix_dur_ms=fix_ms,
        ))
    return result

# ═══════════════════════════════════════════════════════════════════════════════
# 技能评估 (与 session-report.py 一致)
# ═══════════════════════════════════════════════════════════════════════════════

def evaluate_skills(msgs: List[Msg], pmap: Dict, ivs: List[Intervention]) -> List[SkillScore]:
    data = defaultdict(lambda: {"count": 0, "iv": 0, "first_pass": 0, "retry": 0, "tokens": 0, "durs": []})
    iv_ts = {iv.ts for iv in ivs}
    for msg in msgs:
        if not msg.is_op_related:
            continue
        for t in msg.tools:
            key = None
            name = t.get("name", "").lower()
            inp = t.get("input", {})
            # 兼容 OpenCode (skill/task) 和 Claude Code (Skill/Task/Agent)
            if name == "skill":
                key = inp.get("skill", "") or inp.get("name", "?")
            elif name in ("agent", "task"):
                key = inp.get("subagent_type", "") or inp.get("description", "?")[:30]
            if not key or key == "?":
                continue
            data[key]["count"] += 1
            data[key]["tokens"] += msg.usage.get("in", 0) + msg.usage.get("out", 0) + msg.usage.get("cache_r", 0)
            hit = False
            for j in range(msg.idx + 1, min(msg.idx + 6, len(msgs))):
                if j < len(msgs) and msgs[j].ts in iv_ts:
                    hit = True
                    break
            if hit:
                data[key]["iv"] += 1
                data[key]["retry"] += 1
            else:
                data[key]["first_pass"] += 1
    result = []
    for name, d in sorted(data.items(), key=lambda x: -x[1]["count"]):
        if d["count"] == 0:
            continue
        disp = name
        for kw, dn in [("architect", "ascendc-ops-architect"), ("developer", "ascendc-ops-developer"),
                       ("tester", "ascendc-ops-tester"), ("reviewer", "ascendc-ops-reviewer"),
                       ("registry", "ascendc-registry-invoke")]:
            if kw in name.lower():
                disp = dn
                break
        avg_dur = int(sum(d["durs"]) / len(d["durs"])) if d["durs"] else 0
        sugg = []
        if d["iv"] > 0:
            sugg.append(f"{d['iv']}次需人工介入")
        if d["count"] > 8:
            sugg.append("调用频次高,考虑合并")
        if avg_dur > 600000:
            sugg.append("平均耗时>10min,考虑优化")
        result.append(SkillScore(
            name, disp, d["count"], d["iv"], d["first_pass"],
            d["retry"], d["tokens"], avg_dur, sugg
        ))
    return result

# ═══════════════════════════════════════════════════════════════════════════════
# 报告渲染 (与 session-report.py 一致)
# ═══════════════════════════════════════════════════════════════════════════════

def _fd(ms: int) -> str:
    if ms <= 0:
        return "-"
    s = ms // 1000
    if s < 60:
        return f"{s}s"
    m = s // 60
    s = s % 60
    if m < 60:
        return f"{m}m{s}s"
    h = m // 60
    m = m % 60
    return f"{h}h{m}m"

def _fn(n: int) -> str:
    return f"{n:,}"

def _pct(a: int, b: int) -> str:
    return f"{a/max(b,1)*100:.1f}%" if b > 0 else "0%"

def _req_a(s: PhaseStat) -> str:
    if not s.user_prompts:
        return "-"
    seen = {}
    for p in s.user_prompts:
        short = p.replace("｜", "/")[:50]
        seen[short] = seen.get(short, 0) + 1
    parts = []
    for p, cnt in seen.items():
        if cnt > 1:
            parts.append(f"{p}(×{cnt})")
        else:
            parts.append(p)
    return "; ".join(parts[:5])

def _dur_a(s: PhaseStat) -> str:
    if not s.agent_durations:
        return f"主会话处理 {_fd(s.dur_ms)}" if s.dur_ms > 0 else "-"
    top = sorted(s.agent_durations, key=lambda x: -x[1])[:3]
    return "; ".join(f"{d} {_fd(ms)}" if ms > 0 else d for d, ms in top)

def render(op: str, sids: List[str], stats: List[PhaseStat], ivs: List[Intervention],
           skills: List[SkillScore], total_dur: int, snapshot_info: str, platform: str) -> str:
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    L = []

    L.append(f"# 会话分析报告\n")
    L.append(f"> 平台: {platform}")
    L.append(f"> 会话ID: `{'`, `'.join(sids)}`")
    L.append(f"> 算子名: {op}")
    L.append(f"> 生成时间: {now}")
    L.append(f"> 总耗时: {_fd(total_dur)}")
    L.append(f"> 数据快照: {snapshot_info}\n")

    # 一、各阶段 Token 消耗
    L.append("---\n## 一、各阶段 Token 消耗\n")
    L.append("| 阶段 | 交互次数 | InputTokens | OutputTokens | CacheReadTokens | TotalToken | 耗时 | 耗时分析 |")
    L.append("|------|---------|-------------|--------------|-----------------|------------|------|---------|")
    ti = to = tc = tt = tturns = 0
    visible_stats = []
    for s in stats:
        if s.total == 0 and s.turns == 0:
            continue
        ti += s.inp
        to += s.out
        tc += s.cache_r
        tt += s.total
        tturns += s.turns
        visible_stats.append(s)
        L.append(f"| {s.name} | {s.turns} | {_fn(s.inp)} | {_fn(s.out)} | {_fn(s.cache_r)} | {_fn(s.total)} | {_fd(s.dur_ms)} | {_dur_a(s)} |")
    L.append(f"| **合计** | **{tturns}** | **{_fn(ti)}** | **{_fn(to)}** | **{_fn(tc)}** | **{_fn(tt)}** | **{_fd(total_dur)}** | |")
    L.append(f"\n> **数据口径**: 交互次数 = 人在对话框输入的消息数; Token = 主会话合计。\n")

    # 各阶段工作总结
    L.append("### 各阶段工作总结\n")
    L.append("| 大阶段 | 主要工作内容 | 关键操作 |\n")
    L.append("|--------|------------|--------|\n")

    # 定义阶段工作描述模板
    phase_work_templates = {
        "阶段一 (设计)": "需求分析、方案设计、测试设计",
        "阶段二 (开发)": "代码实现、编译调试、功能验证",
        "阶段三 (验收)": "精度验证、性能测试",
        "阶段四 (上库)": "文档编写、代码检视、上库提交",
    }

    for sn, pids in _STAGE_GROUPS.items():
        stage_stats = [s for s in stats if s.pid in pids and s.turns > 0]
        if not stage_stats:
            continue

        # 提取该阶段的关键 prompts
        key_prompts = []
        for s in stage_stats:
            for p in s.user_prompts[:3]:
                if p and len(p) > 5:
                    # 简化 prompt 显示
                    short = p.replace("｜", "/")[:50]
                    if short not in key_prompts:
                        key_prompts.append(short)

        # 提取该阶段调用的 skills
        skills_used = []
        for s in stage_stats:
            for reason in s.req_reasons.keys():
                if "skill" in reason.lower() or "agent" in reason.lower():
                    skills_used.append(reason)

        work_desc = phase_work_templates.get(sn, "")
        key_ops = "; ".join(key_prompts[:3]) if key_prompts else "-"
        L.append(f"| {sn} | {work_desc} | {key_ops} |\n")

    # 阶段占比
    L.append("### 阶段 Token 占比\n")
    L.append("| 大阶段 | Input占比 | Output占比 | CacheRead占比 | Total占比 | 交互占比 |")
    L.append("|--------|----------|-----------|--------------|----------|---------|")
    for sn, pids in _STAGE_GROUPS.items():
        si = sum(s.inp for s in stats if s.pid in pids)
        so = sum(s.out for s in stats if s.pid in pids)
        sc = sum(s.cache_r for s in stats if s.pid in pids)
        st = sum(s.total for s in stats if s.pid in pids)
        sr = sum(s.turns for s in stats if s.pid in pids)
        L.append(f"| {sn} | {_pct(si, ti)} | {_pct(so, to)} | {_pct(sc, tc)} | {_pct(st, tt)} | {_pct(sr, tturns)} |")
    L.append("")

    # 交互内容明细
    L.append("### 各阶段交互内容明细\n")
    for s in visible_stats:
        if not s.user_prompts:
            continue
        L.append(f"**{s.name}** ({s.turns}次交互, {len(s.user_prompts)}条prompt):\n")
        for i, p in enumerate(s.user_prompts, 1):
            clean = p.replace("|", "｜").replace("\n", " ")[:120]
            L.append(f"{i}. `{clean}`")
        L.append("")

    # 二、人工介入分析
    L.append(f"---\n## 二、人工介入分析\n\n共检测到 **{len(ivs)}** 次人工介入 (= 交互次数)。\n")
    if ivs:
        L.append("| # | 时间 | 阶段 | 介入内容 | 根因分类 | 修复耗时 | 优化建议 |")
        L.append("|---|------|------|---------|---------|---------|---------|")
        for i, iv in enumerate(ivs, 1):
            ts = iv.ts[:19].replace("T", " ") if iv.ts else "-"
            cn = _CAUSE_MAP.get(iv.root_cause, iv.root_cause)
            user_short = iv.user_text[:80] + ("..." if len(iv.user_text) > 80 else "")
            L.append(f"| {i} | {ts} | {iv.phase} | {user_short} | {cn} | {_fd(iv.fix_dur_ms)} | {iv.suggestion} |")
        L.append("")
        L.append("### 根因分布\n\n| 根因分类 | 次数 | 占比 |\n|---------|------|------|")
        cc = Counter(iv.root_cause for iv in ivs)
        for c, n in cc.most_common():
            L.append(f"| {_CAUSE_MAP.get(c, c)} | {n} | {_pct(n, len(ivs))} |")
        L.append("")
    L.append(f"\n> **数据口径**: 人工介入次数 = 交互次数 = 人在对话框输入的消息数 (在自动化开发流程中, 理想状态为零人工输入)。\n")

    # 三、技能评估
    L.append("---\n## 三、技能评估\n")
    L.append("| 技能名称 | 调用次数 | 人工介入次数 | 一次通过率 | 平均耗时 | 消耗Token | 优化建议 |")
    L.append("|---------|---------|------------|----------|---------|---------|---------|")
    for se in skills:
        fp_rate = _pct(se.first_pass_count, se.count)
        L.append(f"| {se.display} | {se.count} | {se.intervention_count} | {fp_rate} | {_fd(se.avg_dur_ms)} | {_fn(se.total_tokens)} | {'; '.join(se.suggestions) if se.suggestions else '-'} |")
    L.append("")

    # 四、总结
    L.append(f"---\n## 四、总结\n\n### 开发效率\n")
    L.append(f"- 总耗时: {_fd(total_dur)}")
    L.append(f"- 总Token: {_fn(tt)} (Input: {_fn(ti)}, Output: {_fn(to)}, CacheRead: {_fn(tc)})")
    L.append(f"- 总交互次数(=人工介入次数): {tturns}")
    L.append(f"- 人工介入占比: {_pct(tturns, tturns)} (自动化流程中理想值为0)\n")
    L.append("### 关键发现\n")
    if ivs:
        cc = Counter(iv.root_cause for iv in ivs)
        top = cc.most_common(1)[0]
        L.append(f"1. 最主要介入原因: **{_CAUSE_MAP.get(top[0], top[0])}** ({top[1]}次)")
    heavy = max(stats, key=lambda s: s.total) if stats else None
    if heavy and heavy.total > 0:
        L.append(f"2. Token消耗最大阶段: **{heavy.name}** ({_fn(heavy.total)} tokens)")
    L.append("\n### 改进建议\n")
    causes = {iv.root_cause for iv in ivs}
    if "environment_issue" in causes:
        L.append("1. 增加环境预检skill,在开发开始前检测运行时可用性")
    if "model_capability" in causes:
        L.append("2. 建立常见编译错误模式库(如arch32 API限制),减少试错")
    if any(se.intervention_count > 0 for se in skills):
        L.append("3. 优化介入率高的skill/agent,补充边界处理")
    L.append("")
    return "\n".join(L)

# ═══════════════════════════════════════════════════════════════════════════════
# Main
# ═══════════════════════════════════════════════════════════════════════════════

_UUID_RE = re.compile(r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$')
_OP_RE = re.compile(r'^[a-z][a-z0-9_]{2,}$')
_SES_RE = re.compile(r'^ses_[a-f0-9]{10}[a-zA-Z0-9]{10,}$')

def is_session_id(s: str) -> bool:
    return bool(_UUID_RE.match(s)) or bool(_SES_RE.match(s))

def is_operator_name(s: str) -> bool:
    return bool(_OP_RE.match(s)) and not is_session_id(s)

def detect_operators(msgs: List[Msg], cwd: str) -> List[str]:
    """从消息内容和工作目录检测算子名"""
    ops = set()
    ops_dir = Path(cwd) / "ops"
    if ops_dir.is_dir():
        for d in ops_dir.iterdir():
            if d.is_dir() and (d / "docs" / "LOG.md").exists():
                ops.add(d.name)
    for msg in msgs:
        for t in msg.tools:
            if t["name"] in ("Agent", "Task"):
                m = re.match(r"([a-z][a-z0-9_]+)", t["input"].get("description", ""))
                if m and len(m.group(1)) > 3:
                    ops.add(m.group(1))
        text = msg.text.lower()
        for pattern in [r"ops/([a-z][a-z0-9_]+)", r"算子[:\s]*([a-z][a-z0-9_]+)", r"实现([a-z][a-z0-9_]+)算子"]:
            m = re.search(pattern, text, re.I)
            if m:
                ops.add(m.group(1).lower())
    return sorted(ops)

def main():
    p = argparse.ArgumentParser(description="统一的算子会话分析报告生成器")
    p.add_argument("args", nargs="*", help="session-id 或 算子名(逗号分隔)")
    p.add_argument("-p", "--platform", choices=["oc", "cc", "opencode", "claudecode"], required=True,
                   help="指定平台: oc=OpenCode, cc=Claude Code")
    p.add_argument("--current", action="store_true", help="使用当前 session")
    p.add_argument("--list", action="store_true", help="列出所有可用 session")
    p.add_argument("--no-report", action="store_true", help="仅导出会话记录, 不生成分析报告 (仅 cc)")
    p.add_argument("--dir", "-d", default=DEFAULT_OUTPUT_DIR, help="输出目录")
    p.add_argument("--cwd", default=".", help="工作目录")
    a = p.parse_args()

    # 平台简写映射
    platform_map = {"oc": "opencode", "cc": "claudecode"}
    platform = platform_map.get(a.platform, a.platform)

    # 初始化平台解析器
    if platform == "opencode":
        parser = OpenCodeParser()
        platform_name = "OpenCode (SQLite)"
    else:
        parser = ClaudeCodeParser()
        platform_name = "Claude Code (JSONL)"

    # --list 功能
    if a.list:
        print(f"[list] 平台: {platform_name}", file=sys.stderr)
        if platform == "opencode":
            cursor = parser.conn.cursor()
            cursor.execute("SELECT id, title, time_created FROM session ORDER BY time_updated DESC LIMIT 50")
            for row in cursor.fetchall():
                ts = datetime.fromtimestamp(row[2]/1000).strftime("%Y-%m-%d %H:%M")
                print(f"{row[0]}: {row[1][:50]} ({ts})")
            parser.close()
        else:
            pdir = Path(parser.config_dir) / "projects"
            if pdir.is_dir():
                for jl in sorted(pdir.rglob("*.jsonl"), key=lambda x: x.stat().st_mtime, reverse=True)[:50]:
                    if jl.parent.name != "subagents":
                        print(f"{jl.stem}")
        sys.exit(0)

    # --no-report 功能 (仅 cc 支持, 使用 session-export.sh)
    if a.no_report:
        if platform == "opencode":
            print("[warn] OpenCode 不支持 --no-report, 请使用 /export 功能导出会话记录", file=sys.stderr)
            sys.exit(0)
        else:
            sk_dir = Path(__file__).parent
            export_sh = sk_dir / "session-export.sh"
            if export_sh.exists():
                export_args = a.args if a.args else ["--current"]
                os.makedirs(a.dir, exist_ok=True)
                bash_cmd = f"bash {export_sh} -d {a.dir} {' '.join(export_args)}"
                print(f"[export] 执行: {bash_cmd}", file=sys.stderr)
                os.system(bash_cmd)
            sys.exit(0)

    # 展开逗号分隔的参数
    raw_args = []
    for arg in a.args:
        if ',' in arg and not is_session_id(arg):
            raw_args.extend(part.strip() for part in arg.split(',') if part.strip())
        else:
            raw_args.append(arg)

    # 区分 session-id 和算子名
    session_ids = []
    op_names = []
    for arg in raw_args:
        if is_session_id(arg):
            session_ids.append(arg)
        elif is_operator_name(arg):
            op_names.append(arg)
        elif not arg.startswith("-"):
            op_names.append(arg)

    # 无显式 session-id 时定位相关 session
    if not session_ids and op_names:
        for op in op_names:
            found = parser.find_sessions(op)
            for sid in found:
                if sid not in session_ids:
                    session_ids.append(sid)

    if not session_ids:
        print(f"[error] 未找到相关 session", file=sys.stderr)
        sys.exit(1)

    os.makedirs(a.dir, exist_ok=True)

    # 如果没有指定算子名，先解析 session 然后检测算子名
    if not op_names:
        all_msgs_temp = []
        for sid in session_ids:
            msgs, lc = parser.parse_messages(sid, "")
            all_msgs_temp.extend(msgs)
        if all_msgs_temp:
            detected_ops = detect_operators(all_msgs_temp, a.cwd)
            if detected_ops:
                op_names = detected_ops
                print(f"[info] 从内容检测到算子: {', '.join(detected_ops)}", file=sys.stderr)
            else:
                op_names = ["unknown"]
        else:
            op_names = ["unknown"]

    # 为每个算子独立执行完整流水线
    for op in op_names:
        op_filter = op if op != "unknown" else ""
        op_sids = list(session_ids)

        # 解析该算子所有关联 session
        all_msgs = []
        total_lines = 0
        for sid in op_sids:
            print(f"[report] [{op}] 解析session: {sid}", file=sys.stderr)
            msgs, lc = parser.parse_messages(sid, op_filter)
            all_msgs.extend(msgs)
            total_lines += lc

        if not all_msgs:
            print(f"[warn] 算子 {op}: 无可解析消息", file=sys.stderr)
            continue

        # 标记算子相关性 - 过滤无关内容
        all_msgs = mark_op_related(all_msgs, op)
        related_count = sum(1 for m in all_msgs if m.is_op_related)
        print(f"[report] [{op}] 算子相关消息: {related_count}/{len(all_msgs)}", file=sys.stderr)

        snapshot_info = f"主会话 {total_lines} 行, {len(op_sids)} 个session, 相关消息 {related_count} 条"
        pmap = assign_phases(all_msgs)
        total_dur = sum(m.dur_ms for m in all_msgs if m.dur_ms > 0)

        stats = compute_stats(all_msgs, pmap)
        ivs = detect_interventions(all_msgs, pmap)
        skills = evaluate_skills(all_msgs, pmap, ivs)
        report = render(op, op_sids, stats, ivs, skills, total_dur, snapshot_info, platform_name)

        suffix = "-opencode" if a.platform == "opencode" else ""
        out = Path(a.dir) / f"{op}{suffix}-report.md"
        out.write_text(report, encoding="utf-8")
        print(f"[report] 报告已生成: {out} ({len(report)} bytes)", file=sys.stderr)

    if isinstance(parser, OpenCodeParser):
        parser.close()


if __name__ == "__main__":
    main()