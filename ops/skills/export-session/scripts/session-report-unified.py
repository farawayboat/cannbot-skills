#!/usr/bin/env python3
"""
session-report-unified.py v5.0 - 统一的算子会话分析报告生成器

支持平台:
- OpenCode: 数据源 ~/.local/share/opencode/opencode.db (SQLite)
- Claude Code: 数据源 ~/.claude/projects/*.jsonl (JSONL)

报告结构:
- 模块一：收集各阶段任务
- 模块二：Agent和Skill 使用统计
- 模块三：人工介入分析
- 模块四：Agent和Skill 评估
- 模块五：总结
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
    phase: str              # 大阶段名称
    triggered_skill: str    # 触发的 Agent/Skill 名称（如果有）
    pre_model_full: str
    user_text: str
    root_cause: str
    suggestion: str
    fix_dur_ms: int
    intervention_type: str = "被动"  # "主动" (agent asks) or "被动" (user interrupts)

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

@dataclass
class AgentSkillStat:
    """Agent/Skill 使用统计"""
    name: str                   # Agent/Skill 名称
    phase: str                  # 所属阶段
    call_count: int = 0         # 调用次数
    input_tokens: int = 0       # Input Token
    output_tokens: int = 0      # Output Token
    avg_dur_ms: int = 0         # 平均耗时
    intervention_count: int = 0 # 人工介入次数
    first_call_phase: str = ""  # 首次调用阶段
    last_call_phase: str = ""   # 最后调用阶段
    call_phases: List[str] = field(default_factory=list)  # 调用所在阶段列表

@dataclass
class PhaseAgentSkillUsage:
    """每阶段 Agent/Skill 使用情况（包含已使用和未使用）"""
    phase: str                      # 阶段名称
    used_count: int = 0             # 使用 Agent/Skill 的消息数
    used_input_tokens: int = 0      # 使用 Skill 的 Input Token
    used_output_tokens: int = 0     # 使用 Skill 的 Output Token
    used_dur_ms: int = 0            # 使用 Skill 的耗时
    unused_count: int = 0           # 未使用 Agent/Skill 的消息数
    unused_input_tokens: int = 0    # 未使用 Skill 的 Input Token
    unused_output_tokens: int = 0   # 未使用 Skill 的 Output Token
    unused_dur_ms: int = 0          # 未使用 Skill 的耗时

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
    "需求分析&设计": ["1.1", "1.2", "CP1", "1.3", "1.4", "CP2"],
    "编码": [
        "iter1-main", "iter1-probe", "iter1-st", "iter1-merge", "iter1-accept",
        "iter2-main", "iter2-probe", "iter2-st", "iter2-merge", "iter2-accept",
        "iter3-main", "iter3-st", "iter3-merge", "iter3-accept",
        "fix", "fix-compile", "fix-st", "fix-precision", "perf-opt", "optimize",
        "iter-main", "iter-probe", "iter-st", "iter-merge", "analysis"
    ],
    "UT": ["iter1-ut", "iter2-ut", "iter3-ut", "fix-ut", "iter-ut"],
    "Review": ["4.1", "4.2", "CP5", "4.3"],
    "ST": ["3.1", "3.2"],
}

# Agent 阶段映射
AGENT_PHASE_MAP = {
    "ascendc-ops-architect": "需求分析&设计",
    "ascendc-ops-developer": "编码",
    "ascendc-ops-tester": "ST",
    "ascendc-ops-reviewer": "Review",
    "architect": "需求分析&设计",
    "developer": "编码",
    "tester": "ST",
    "reviewer": "Review",
    "explore": "全阶段",
    "general-purpose": "全阶段",
    "plan": "全阶段",
    "claude-code-guide": "全阶段",
    "statusline-setup": "全阶段",
    "general": "全阶段",
    "ascendc-atvoss-operator-generator": "编码",
    "ascendc-custom-op-template": "编码",
    "compare build configs": "编码",
}

# Skill 阶段映射
SKILL_PHASE_MAP = {
    "ascendc-npu-arch": "需求分析&设计",
    "ascendc-env-check": "需求分析&设计",
    "ascendc-tiling-design": "需求分析&设计",
    "ascendc-atvoss-design": "需求分析&设计",
    "ascendc-st-design": "需求分析&设计",
    "ascendc-api-best-practices": "编码",
    "ascendc-registry-invoke-template": "编码",
    "ascendc-direct-invoke-template": "编码",
    "ascendc-atvoss-devkit": "编码",
    "ascendc-runtime-debug": "编码",
    "ascendc-precision-debug": "编码",
    "ascendc-regbase-best-practice": "编码",
    "ascendc-ut-develop": "UT",
    "ascendc-code-review": "Review",
    "ascendc-performance-analysis": "ST",
    "ascendc-performance-optimization": "ST",
    "ascendc-performance-best-practices": "ST",
    "ops-precision-standard": "ST",
    "ascendc-docs-gen": "全阶段通用",
    "ascendc-docs-search": "全阶段通用",
}

# 子阶段ID/名称 → 5大阶段映射（用于人工介入分析）
def _substage_to_major_stage(substage: str) -> str:
    """将子阶段ID或名称映射到5大阶段名称"""
    # 1. 直接尝试用子阶段ID映射
    for major_stage, substage_ids in _STAGE_GROUPS.items():
        if substage in substage_ids:
            return major_stage
    # 2. 通过子阶段名称反向查找
    # 构建名称→ID反向映射
    name_to_id = {}
    for pid, name in _PHASE_NAMES.items():
        # 提取核心名称（去掉数字前缀）
        core_name = name
        if " " in name:
            core_name = name.split(" ", 1)[1]
        name_to_id[core_name] = pid
        name_to_id[name] = pid
    # 查找对应的ID
    if substage in name_to_id:
        pid = name_to_id[substage]
        for major_stage, substage_ids in _STAGE_GROUPS.items():
            if pid in substage_ids:
                return major_stage
    # 3. 检查是否已是大阶段名称
    if substage in _STAGE_GROUPS.keys():
        return substage
    return "其他"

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

    def find_subagent_jsonls(self, sid: str) -> List[Path]:
        """查找指定session的所有subagent JSONL文件"""
        subagent_dir = Path(self.config_dir) / "projects" / sid / "subagents"
        if not subagent_dir.is_dir():
            return []
        return list(subagent_dir.glob("*.jsonl"))

    def _parse_single_jsonl(self, jl_path: Path, session_id: str, base_idx: int, is_subagent: bool = False) -> Tuple[List[Msg], int]:
        """解析单个JSONL文件"""
        msgs = []
        idx = base_idx
        raw_lines = jl_path.read_text(encoding="utf-8", errors="ignore").splitlines()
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

    def parse_messages(self, session_id: str, op_filter: str = "") -> Tuple[List[Msg], int]:
        """解析主会话和所有subagent的消息"""
        jl = self.find_session_jsonl(session_id)
        if not jl:
            return [], 0
        all_msgs = []
        total_lines = 0

        # 1. 解析主会话
        main_msgs, main_lines = self._parse_single_jsonl(jl, session_id, 0, is_subagent=False)
        all_msgs.extend(main_msgs)
        total_lines += main_lines

        # 2. 解析所有subagent
        subagent_files = self.find_subagent_jsonls(session_id)
        base_idx = len(main_msgs)
        for sub_jl in subagent_files:
            # 使用subagent的agentId作为标识
            agent_id = sub_jl.stem.replace("agent-", "").replace("aside_question-", "aside_")
            sub_msgs, sub_lines = self._parse_single_jsonl(sub_jl, f"{session_id}/subagent/{agent_id}", base_idx, is_subagent=True)
            all_msgs.extend(sub_msgs)
            total_lines += sub_lines
            base_idx += len(sub_msgs)

        return all_msgs, total_lines

# ═══════════════════════════════════════════════════════════════════════════════
# 阶段检测与统计 (与 session-report.py 一致)
# ═══════════════════════════════════════════════════════════════════════════════

def _detect_phase(text: str) -> Optional[str]:
    for pat, pid in _PHASE_PAT:
        if re.search(pat, text, re.I):
            return pid
    return None


def _detect_todo_phases(msgs: List[Msg]) -> List[Tuple[int, str, str]]:
    """从主Session的TODO List中检测阶段划分

    扫描 assistant 消息中的 TaskCreate/TaskUpdate 调用和带有步骤编号的文本，
    提取阶段信息。返回 [(msg_idx, phase_id, phase_label), ...]
    """
    todo_phases = []
    todo_pat = re.compile(
        r'(?:^|\n)\s*(?:[-*]|\d+[.、)）])\s*'
        r'(?:(?:步骤|阶段|Step)\s*\d+[.:：]?\s*)?'
        r'(.+?)(?:\n|$)',
        re.M
    )
    task_create_phases = []

    for msg in msgs:
        if msg.mtype != "assistant":
            continue

        for t in msg.tools:
            name = t.get("name", "")
            inp = t.get("input", {})
            if name in ("TaskCreate", "TodoWrite"):
                subject = inp.get("subject", "") or inp.get("title", "")
                if subject:
                    det = _detect_phase(subject)
                    if det:
                        task_create_phases.append((msg.idx, det, subject))

        if not task_create_phases:
            matches = todo_pat.findall(msg.full_text[:3000])
            for m_text in matches:
                m_text = m_text.strip()
                if len(m_text) < 4 or len(m_text) > 100:
                    continue
                det = _detect_phase(m_text)
                if det:
                    todo_phases.append((msg.idx, det, m_text))

    return task_create_phases if task_create_phases else todo_phases

def assign_phases(msgs: List[Msg]) -> Dict[int, str]:
    n = len(msgs)
    asst_phase = {}
    user_phase = {}
    todo_phase_list = _detect_todo_phases(msgs)
    todo_phase_ranges = []
    for idx, pid, label in todo_phase_list:
        todo_phase_ranges.append((idx, pid))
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

    def _todo_phase_for(idx: int) -> Optional[str]:
        """从TODO List阶段中查找适用于该索引的阶段"""
        best = None
        for t_idx, t_pid in todo_phase_ranges:
            if t_idx <= idx:
                best = t_pid
        return best

    for i, msg in enumerate(msgs):
        if msg.session_id and msg.session_id != prev_sid:
            prev_sid = msg.session_id
        if msg.idx in asst_phase:
            m[msg.idx] = asst_phase[msg.idx]
        elif msg.idx in user_phase:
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
                det = _detect_phase(msg.text)
                if not det:
                    det = _todo_phase_for(msg.idx)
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

def _infer_phase_from_content(content: str) -> str:
    """根据内容关键词推断所属大阶段（用于未触发 Agent/Skill 的情况）"""
    c = content.lower()

    # 阶段一（需求分析&设计）关键词
    if any(kw in c for kw in ["需求", "设计", "方案", "规格", "tiling", "架构", "npu架构", "开发准备", "env", "测试设计", "st设计"]):
        return "需求分析&设计"

    # UT 关键词
    if any(kw in c for kw in ["ut", "单元测试", "ut开发", "ut修复", "覆盖率", "op_api"]):
        return "UT"

    # Review 关键词
    if any(kw in c for kw in ["review", "检视", "文档", "示例", "readme", "开发总结"]):
        return "Review"

    # ST 关键词
    if any(kw in c for kw in ["st", "验收", "精度验收", "性能验收", "测试执行", "测试报告", "性能分析"]):
        return "ST"

    # 编码关键词
    if any(kw in c for kw in ["编译", "代码", "kernel", "实现", "调试", "bug", "修复",
                               "性能", "精度", "搬移", "tiling", "同步", "cast",
                               "datapad", "reduce", "计算", "搬运", "pipeline",
                               "template", "模板", "直调", "穿刺", "主线"]):
        return "编码"

    # 根据子阶段模式推断
    for pat, pid in _PHASE_PAT:
        if re.search(pat, c, re.I):
            return _substage_to_major_stage(pid)

    return "其他"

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

def _get_triggered_agent_skill_for_user(msgs: List[Msg], user_idx: int) -> Tuple[str, str]:
    """获取 user 消息触发的 Agent/Skill（通过检查后续 assistant 消息）"""
    # 检查 user 消息之后的 assistant 消息
    for j in range(user_idx + 1, min(user_idx + 10, len(msgs))):
        msg = msgs[j]
        if msg.mtype == "user":
            break  # 下一个 user 消息，停止检查
        if msg.mtype != "assistant":
            continue

        for t in msg.tools:
            name = t.get("name", "").lower()
            inp = t.get("input", {})

            key = None
            if name == "skill":
                key = inp.get("skill", "") or inp.get("name", "")
            elif name in ("agent", "task"):
                key = inp.get("subagent_type", "") or inp.get("description", "")[:30]

            if not key or _is_self_skill(key):
                continue

            # 查找该 Agent/Skill 所属阶段
            phase = "未分类"
            for ag, ph in AGENT_PHASE_MAP.items():
                if ag.lower() in key.lower():
                    phase = ph
                    break
            if phase == "未分类":
                for sk, ph in SKILL_PHASE_MAP.items():
                    if sk.lower() in key.lower():
                        phase = ph
                        break

            return key, phase

    return "", ""

def _detect_intervention_type(msgs: List[Msg], user_idx: int) -> str:
    """判断人工介入类型：主动 or 被动
    主动介入：Agent主动要求用户提供信息（AskUserQuestion、提问、选项）
    被动介入：用户主动打断Agent运行（interrupt、停止等）
    """
    for j in range(user_idx - 1, max(0, user_idx - 5), -1):
        if msgs[j].mtype != "assistant":
            continue
        # 检查是否有 AskUserQuestion 工具调用
        for t in msgs[j].tools:
            if t.get("name", "") in ("AskUserQuestion", "askUserQuestion"):
                return "主动"
        # 检查 assistant 文本是否包含提问/选择模式
        text = msgs[j].full_text
        if re.search(r'请选择|请确认|你希望|哪[个种]|是否需要|请提供|需要你.*(?:选择|确认|输入|提供)', text):
            return "主动"
        if re.search(r'\?\s*$', text.strip()) or re.search(r'？\s*$', text.strip()):
            return "主动"
        break
    return "被动"


def detect_interventions(msgs: List[Msg], pmap: Dict) -> List[Intervention]:
    """检测人工介入，根据触发的 Agent/Skill 或内容推断所属阶段"""
    result = []
    for i, msg in enumerate(msgs):
        if not _is_human_input(msg):
            continue
        if not msg.is_op_related:
            continue

        # 获取前一条 assistant 消息作为上下文
        pre = ""
        for j in range(i - 1, max(0, i - 5), -1):
            if msgs[j].mtype == "assistant":
                pre = msgs[j].full_text
                break

        # 计算修复耗时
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

        # 确定阶段归属
        triggered_skill, phase_from_skill = _get_triggered_agent_skill_for_user(msgs, i)

        if triggered_skill and phase_from_skill != "未分类":
            phase = phase_from_skill
        else:
            phase = _infer_phase_from_content(msg.text)

        # 判断介入类型
        iv_type = _detect_intervention_type(msgs, i)

        cause = _classify(msg.text, pre[:500])
        result.append(Intervention(
            ts=msg.ts,
            phase=phase,
            triggered_skill=triggered_skill,
            pre_model_full=pre,
            user_text=_clean(msg.text[:200]),
            root_cause=cause,
            suggestion=_suggestion(cause),
            fix_dur_ms=fix_ms,
            intervention_type=iv_type,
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
# Agent/Skill 使用统计
# ═══════════════════════════════════════════════════════════════════════════════

def collect_agent_skill_stats(msgs: List[Msg], pmap: Dict, ivs: List[Intervention]) -> List[AgentSkillStat]:
    """收集 Agent/Skill 使用统计，按阶段分组"""
    data = defaultdict(lambda: {
        "count": 0, "inp": 0, "out": 0, "durs": [],
        "iv_count": 0, "phases": []
    })
    iv_ts = {iv.ts for iv in ivs}

    for msg in msgs:
        if not msg.is_op_related:
            continue
        msg_phase = pmap.get(msg.idx, "unknown")

        for t in msg.tools:
            key = None
            tool_type = ""
            name = t.get("name", "").lower()
            inp = t.get("input", {})

            # Skill 调用
            if name == "skill":
                key = inp.get("skill", "") or inp.get("name", "?")
                tool_type = "skill"
            # Agent/Task 调用
            elif name in ("agent", "task"):
                key = inp.get("subagent_type", "") or inp.get("description", "?")[:30]
                tool_type = "agent"

            if not key or key == "?" or _is_self_skill(key):
                continue

            data[key]["count"] += 1
            data[key]["inp"] += msg.usage.get("in", 0)
            data[key]["out"] += msg.usage.get("out", 0)
            data[key]["durs"].append(msg.dur_ms)
            data[key]["phases"].append(msg_phase)

            # 检查是否触发人工介入
            hit_iv = False
            for j in range(msg.idx + 1, min(msg.idx + 6, len(msgs))):
                if j < len(msgs) and msgs[j].ts in iv_ts:
                    hit_iv = True
                    break
            if hit_iv:
                data[key]["iv_count"] += 1

    result = []
    for name, d in data.items():
        if d["count"] == 0:
            continue

        # 确定所属阶段
        phase = "未分类"
        # 先检查是否是 Agent
        for ag, ph in AGENT_PHASE_MAP.items():
            if ag.lower() in name.lower():
                phase = ph
                break
        # 再检查是否是 Skill
        if phase == "未分类":
            for sk, ph in SKILL_PHASE_MAP.items():
                if sk.lower() in name.lower():
                    phase = ph
                    break

        # 显示名称规范化
        display = name
        for kw, dn in [("architect", "ascendc-ops-architect"), ("developer", "ascendc-ops-developer"),
                       ("tester", "ascendc-ops-tester"), ("reviewer", "ascendc-ops-reviewer")]:
            if kw in name.lower():
                display = dn
                break

        avg_dur = int(sum(d["durs"]) / len(d["durs"])) if d["durs"] else 0

        result.append(AgentSkillStat(
            name=name,
            phase=phase,
            call_count=d["count"],
            input_tokens=d["inp"],
            output_tokens=d["out"],
            avg_dur_ms=avg_dur,
            intervention_count=d["iv_count"],
            first_call_phase=_PHASE_NAMES.get(d["phases"][0], "其他") if d["phases"] else "",
            last_call_phase=_PHASE_NAMES.get(d["phases"][-1], "其他") if d["phases"] else "",
            call_phases=[_PHASE_NAMES.get(p, "其他") for p in d["phases"]]
        ))

    return sorted(result, key=lambda x: -x.call_count)


def compute_phase_usage(msgs: List[Msg], ivs: List[Intervention]) -> List[PhaseAgentSkillUsage]:
    """计算每阶段的 Agent/Skill 使用情况（使用Skill和未使用Skill的Token消耗及耗时）

    按对话轮次统计：user消息 → 其后的assistant消息(可能多条)作为一个整体
    耗时计算：使用消息时间戳差值估算（当前user消息到下一条user消息的时间差）
    """
    # 构建 ts → iv 的映射
    iv_map = {iv.ts: iv for iv in ivs}

    # 按阶段统计
    phase_data = defaultdict(lambda: {
        "used_count": 0, "used_inp": 0, "used_out": 0, "used_dur": 0,
        "unused_count": 0, "unused_inp": 0, "unused_out": 0, "unused_dur": 0
    })

    # 辅助函数：从时间戳计算时间差（毫秒）
    def parse_ts(ts: str) -> datetime:
        try:
            return datetime.fromisoformat(ts.replace("Z", "+00:00"))
        except:
            return datetime.now()

    # 先找到所有 turn_duration 记录（system 类型，subtype = turn_duration）
    turn_dur_map = {}  # parentUuid -> durationMs
    for msg in msgs:
        if msg.mtype == "system" and msg.dur_ms > 0:
            # 尝试从 full_text 解析 parentUuid
            try:
                data = json.loads(msg.full_text) if msg.full_text else {}
                if data.get("subtype") == "turn_duration":
                    parent_uuid = data.get("parentUuid", "")
                    turn_dur_map[parent_uuid] = msg.dur_ms
            except:
                pass

    # 按对话轮次分组统计
    n = len(msgs)
    for i, msg in enumerate(msgs):
        if msg.mtype != "user" or not msg.is_op_related or msg.is_meta:
            continue

        # 获取阶段：从对应的人工介入或内容推断
        phase = "其他"
        # 先检查是否有对应的人工介入
        for iv in ivs:
            if iv.ts == msg.ts:
                phase = iv.phase
                break

        # 如果没找到，从内容推断
        if phase == "其他":
            phase = _infer_phase_from_content(msg.text)

        # 收集该 user 消息后的所有 assistant 消息（直到下一个 user 消息）
        turn_assistants = []
        has_skill_in_turn = False

        for j in range(i + 1, n):
            if msgs[j].mtype == "user":
                break  # 遇到下一个 user 消息，本轮结束
            if msgs[j].mtype == "assistant" and msgs[j].is_op_related:
                turn_assistants.append(msgs[j])

                # 检查是否使用了 Agent/Skill
                for t in msgs[j].tools:
                    name = t.get("name", "").lower()
                    if name in ("skill", "agent", "task"):
                        inp = t.get("input", {})
                        key = inp.get("skill", "") or inp.get("subagent_type", "") or inp.get("description", "")[:30]
                        if key and not _is_self_skill(key):
                            has_skill_in_turn = True
                            break

        # 计算本轮的 token 消耗（所有 assistant 消息的总和）
        turn_inp = sum(m.usage.get("in", 0) for m in turn_assistants)
        turn_out = sum(m.usage.get("out", 0) for m in turn_assistants)

        # 计算本轮耗时：使用时间戳差值（user消息到下一条user消息）
        turn_dur = 0
        if i + 1 < n:
            start_ts = parse_ts(msg.ts)
            # 找下一条 user 消息的时间
            for j in range(i + 1, n):
                if msgs[j].mtype == "user" and not msgs[j].is_meta:
                    end_ts = parse_ts(msgs[j].ts)
                    dur = (end_ts - start_ts).total_seconds() * 1000
                    # 限制最大耗时为 10 分钟（600000ms），避免跨 session 异常值
                    turn_dur = min(int(dur), 600000) if dur > 0 else 1000
                    break

        # 如果计算失败，使用默认值 1秒
        if turn_dur == 0:
            turn_dur = 1000

        # 统计到对应阶段
        if has_skill_in_turn:
            phase_data[phase]["used_count"] += 1
            phase_data[phase]["used_inp"] += turn_inp
            phase_data[phase]["used_out"] += turn_out
            phase_data[phase]["used_dur"] += turn_dur
        else:
            phase_data[phase]["unused_count"] += 1
            phase_data[phase]["unused_inp"] += turn_inp
            phase_data[phase]["unused_out"] += turn_out
            phase_data[phase]["unused_dur"] += turn_dur

    # 构建结果
    result = []
    for phase in list(_STAGE_GROUPS.keys()) + ["全阶段", "其他"]:
        d = phase_data.get(phase, {})
        if d.get("used_count", 0) > 0 or d.get("unused_count", 0) > 0:
            result.append(PhaseAgentSkillUsage(
                phase=phase,
                used_count=d.get("used_count", 0),
                used_input_tokens=d.get("used_inp", 0),
                used_output_tokens=d.get("used_out", 0),
                used_dur_ms=d.get("used_dur", 0),
                unused_count=d.get("unused_count", 0),
                unused_input_tokens=d.get("unused_inp", 0),
                unused_output_tokens=d.get("unused_out", 0),
                unused_dur_ms=d.get("unused_dur", 0),
            ))

    return result

# ═══════════════════════════════════════════════════════════════════════════════
# 报告渲染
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
           skills: List[SkillScore], agent_skill_stats: List[AgentSkillStat],
           phase_usage: List[PhaseAgentSkillUsage],
           total_dur: int, snapshot_info: str, platform: str) -> str:
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    L = []

    L.append(f"# 会话分析报告\n")
    L.append(f"> 平台: {platform}")
    L.append(f"> 会话ID: `{'`, `'.join(sids)}`")
    L.append(f"> 算子名: {op}")
    L.append(f"> 生成时间: {now}")
    L.append(f"> 总耗时: {_fd(total_dur)}")
    L.append(f"> 数据快照: {snapshot_info}\n")

    # ═══════════════════════════════════════════════════════════
    # 模块一：收集各阶段任务
    # ═══════════════════════════════════════════════════════════
    L.append("---\n## 一、收集各阶段任务\n")

    ti = to = tc = tt = tturns = 0
    for s in stats:
        if s.total == 0 and s.turns == 0:
            continue
        ti += s.inp
        to += s.out
        tc += s.cache_r
        tt += s.total
        tturns += s.turns

    # 检测是否为单阶段/独立任务
    active_stages = []
    for sn, pids in _STAGE_GROUPS.items():
        stage_stats = [s for s in stats if s.pid in pids and (s.total > 0 or s.turns > 0)]
        if stage_stats:
            active_stages.append(sn)
    is_single_phase = len(active_stages) <= 1

    if is_single_phase and active_stages:
        L.append(f"> 本次为单阶段任务（**{active_stages[0]}**），以主体流程输出。\n")

    # 阶段汇总表
    L.append("### 阶段汇总\n")
    L.append("| 主体流程 | 交互次数 | InputTokens | OutputTokens | CacheReadTokens | TotalToken | 耗时 |")
    L.append("|--------|---------|-------------|--------------|-----------------|------------|------|")

    for sn, pids in _STAGE_GROUPS.items():
        stage_stats = [s for s in stats if s.pid in pids]
        si = sum(s.inp for s in stage_stats)
        so = sum(s.out for s in stage_stats)
        sc = sum(s.cache_r for s in stage_stats)
        st = sum(s.total for s in stage_stats)
        sr = sum(s.turns for s in stage_stats)
        sd = sum(s.dur_ms for s in stage_stats)
        if st == 0 and sr == 0:
            continue
        L.append(f"| {sn} | {sr} | {_fn(si)} | {_fn(so)} | {_fn(sc)} | {_fn(st)} | {_fd(sd)} |")

    L.append(f"| **合计** | **{tturns}** | **{_fn(ti)}** | **{_fn(to)}** | **{_fn(tc)}** | **{_fn(tt)}** | **{_fd(total_dur)}** |")
    L.append(f"\n> **数据口径**: 交互次数 = 人在对话框输入的消息数; Token = 主会话合计。\n")

    # 各阶段工作总结
    L.append("### 各阶段工作总结\n")
    for sn, pids in _STAGE_GROUPS.items():
        stage_stats = [s for s in stats if s.pid in pids and (s.total > 0 or s.turns > 0)]
        if not stage_stats:
            continue
        sub_names = [s.name for s in stage_stats]
        L.append(f"- **{sn}**: {', '.join(sub_names)}")
    L.append("")

    # 子阶段明细
    L.append("### 子阶段明细\n")
    for sn, pids in _STAGE_GROUPS.items():
        stage_stats = [s for s in stats if s.pid in pids and (s.total > 0 or s.turns > 0)]
        if not stage_stats:
            continue
        L.append(f"**{sn}**:\n")
        L.append("| 子阶段 | 交互次数 | InputTokens | OutputTokens | TotalToken | 耗时 |")
        L.append("|--------|---------|-------------|------------|------------|------|")
        for s in stage_stats:
            L.append(f"| {s.name} | {s.turns} | {_fn(s.inp)} | {_fn(s.out)} | {_fn(s.total)} | {_fd(s.dur_ms)} |")
        L.append("")

    # 阶段 Token 占比
    L.append("### 阶段 Token 占比\n")
    L.append("| 主体流程 | Input占比 | Output占比 | CacheRead占比 | Total占比 | 交互占比 |")
    L.append("|--------|----------|-----------|--------------|----------|---------|")
    for sn, pids in _STAGE_GROUPS.items():
        stage_stats = [s for s in stats if s.pid in pids]
        si = sum(s.inp for s in stage_stats)
        so = sum(s.out for s in stage_stats)
        sc = sum(s.cache_r for s in stage_stats)
        st = sum(s.total for s in stage_stats)
        sr = sum(s.turns for s in stage_stats)
        if st == 0 and sr == 0:
            continue
        L.append(f"| {sn} | {_pct(si, ti)} | {_pct(so, to)} | {_pct(sc, tc)} | {_pct(st, tt)} | {_pct(sr, tturns)} |")
    L.append("")

    # 耗时分析
    L.append("### 耗时分析\n")
    for sn, pids in _STAGE_GROUPS.items():
        stage_stats = [s for s in stats if s.pid in pids and (s.total > 0 or s.turns > 0)]
        if not stage_stats:
            continue
        sd = sum(s.dur_ms for s in stage_stats)
        L.append(f"- **{sn}**: {_fd(sd)} ({_pct(sd, total_dur)})")
    L.append("")

    # 交互内容明细（折叠）
    L.append("### 各阶段交互内容明细\n")
    L.append("> 点击各阶段标题可展开查看完整交互内容。\n\n")
    for sn, pids in _STAGE_GROUPS.items():
        stage_stats = [s for s in stats if s.pid in pids and s.user_prompts]
        if not stage_stats:
            continue
        all_prompts = []
        total_turns = 0
        for s in stage_stats:
            total_turns += s.turns
            for p in s.user_prompts:
                if p and len(p) > 5:
                    all_prompts.append(p)
        if not all_prompts:
            continue
        L.append(f"<details>")
        L.append(f"<summary><b>{sn}</b> ({total_turns}次交互)</summary>\n\n")
        for i, p in enumerate(all_prompts, 1):
            clean = p.replace("|", "｜").replace("\n", " ")
            L.append(f"{i}. `{clean}`")
        L.append("\n</details>\n")

    # ═══════════════════════════════════════════════════════════
    # 模块二：Agent和Skill 使用统计
    # ═══════════════════════════════════════════════════════════
    L.append(f"---\n## 二、Agent和Skill 使用统计\n\n")

    # 按阶段分组显示具体 Agent和Skill
    L.append("### 按阶段统计\n\n")
    all_phases = list(_STAGE_GROUPS.keys()) + ["全阶段", "全阶段通用"]
    for phase in all_phases:
        phase_stats_list = [s for s in agent_skill_stats if s.phase == phase]
        if not phase_stats_list:
            continue
        L.append(f"**{phase}**:\n")
        L.append("| Agent/Skill | 调用次数 | InputToken | OutputToken | 平均耗时 | 人工介入次数 |")
        L.append("|------------|---------|-----------|------------|---------|------------|")
        for s in phase_stats_list:
            display = s.name
            for kw, dn in [("ascendc-ops-architect", "architect"), ("ascendc-ops-developer", "developer"),
                          ("ascendc-ops-tester", "tester"), ("ascendc-ops-reviewer", "reviewer")]:
                if dn in s.name.lower():
                    display = kw
                    break
            L.append(f"| {display} | {s.call_count} | {_fn(s.input_tokens)} | {_fn(s.output_tokens)} | {_fd(s.avg_dur_ms)} | {s.intervention_count} |")
        L.append("")

    if not agent_skill_stats:
        L.append("> 本会话未检测到 Agent/Skill 调用。\n")

    # 各阶段 Skill 使用与未使用对比
    L.append("### 各阶段 Skill 使用对比\n")
    L.append("| 阶段 | 使用Skill轮次 | 未使用Skill轮次 | 使用Skill耗时 | 未使用Skill耗时 | 使用Skill的InputToken | 使用Skill的OutputToken | 未使用Skill的InputToken | 未使用Skill的OutputToken |")
    L.append("|------|--------------|----------------|--------------|----------------|---------------------|----------------------|---------------------|----------------------|")
    total_used_count = sum(pu.used_count for pu in phase_usage)
    total_unused_count = sum(pu.unused_count for pu in phase_usage)
    total_used_dur = sum(pu.used_dur_ms for pu in phase_usage)
    total_unused_dur = sum(pu.unused_dur_ms for pu in phase_usage)
    total_used_inp = sum(pu.used_input_tokens for pu in phase_usage)
    total_used_out = sum(pu.used_output_tokens for pu in phase_usage)
    total_unused_inp = sum(pu.unused_input_tokens for pu in phase_usage)
    total_unused_out = sum(pu.unused_output_tokens for pu in phase_usage)
    for pu in phase_usage:
        if pu.used_count + pu.unused_count == 0:
            continue
        L.append(f"| {pu.phase} | {pu.used_count} | {pu.unused_count} | {_fd(pu.used_dur_ms)} | {_fd(pu.unused_dur_ms)} | {_fn(pu.used_input_tokens)} | {_fn(pu.used_output_tokens)} | {_fn(pu.unused_input_tokens)} | {_fn(pu.unused_output_tokens)} |")
    L.append(f"| **合计** | {total_used_count} | {total_unused_count} | {_fd(total_used_dur)} | {_fd(total_unused_dur)} | {_fn(total_used_inp)} | {_fn(total_used_out)} | {_fn(total_unused_inp)} | {_fn(total_unused_out)} |")
    total_all_count = total_used_count + total_unused_count
    total_all_dur = total_used_dur + total_unused_dur
    total_all_inp = total_used_inp + total_unused_inp
    total_all_out = total_used_out + total_unused_out
    L.append(f"| **占比** | {_pct(total_used_count, total_all_count)} | {_pct(total_unused_count, total_all_count)} | {_pct(total_used_dur, total_all_dur)} | {_pct(total_unused_dur, total_all_dur)} | {_pct(total_used_inp, total_all_inp)} | {_pct(total_used_out, total_all_out)} | {_pct(total_unused_inp, total_all_inp)} | {_pct(total_unused_out, total_all_out)} |")
    L.append("")

    # ═══════════════════════════════════════════════════════════
    # 模块三：人工介入统计 + 人工介入分析
    # ═══════════════════════════════════════════════════════════
    L.append(f"---\n## 三、人工介入分析\n\n共检测到 **{len(ivs)}** 次人工介入。\n")

    if ivs:
        # 3.1 人工介入统计（只做统计不做分析）
        L.append("### 1、人工介入统计\n")
        active_ivs = [iv for iv in ivs if iv.intervention_type == "主动"]
        passive_ivs = [iv for iv in ivs if iv.intervention_type == "被动"]
        L.append(f"- 主动介入（Agent要求用户提供信息）: **{len(active_ivs)}** 次")
        L.append(f"- 被动介入（用户主动打断Agent）: **{len(passive_ivs)}** 次\n")

        L.append("| 阶段 | 触发Agent或Skill的名称 | 介入类型 | 介入内容 | 修复耗时 |")
        L.append("|------|----------------------|---------|---------|---------|")
        for iv in ivs:
            skill_short = iv.triggered_skill[:20] if iv.triggered_skill else "-"
            user_short = iv.user_text[:80] + ("..." if len(iv.user_text) > 80 else "")
            L.append(f"| {iv.phase} | {skill_short} | {iv.intervention_type} | {user_short} | {_fd(iv.fix_dur_ms)} |")
        L.append("")

        # 3.2 人工介入分析
        L.append("### 2、人工介入分析\n")
        L.append("| 阶段 | 介入原因 | 根因分类 | 优化建议 |")
        L.append("|------|---------|---------|---------|")
        for iv in ivs:
            cn = _CAUSE_MAP.get(iv.root_cause, iv.root_cause)
            user_short = iv.user_text[:80] + ("..." if len(iv.user_text) > 80 else "")
            L.append(f"| {iv.phase} | {user_short} | {cn} | {iv.suggestion} |")
        L.append("")

        # 按阶段分布
        L.append("### 按阶段分布\n\n| 阶段 | 介入次数 | 主动 | 被动 | 占比 |\n|------|---------|------|------|------|")
        iv_by_phase = Counter(iv.phase for iv in ivs)
        for phase, count in iv_by_phase.most_common():
            active_count = sum(1 for iv in ivs if iv.phase == phase and iv.intervention_type == "主动")
            passive_count = count - active_count
            L.append(f"| {phase} | {count} | {active_count} | {passive_count} | {_pct(count, len(ivs))} |")
        L.append("")

        # 根因分布
        L.append("### 根因分布\n")
        L.append("| 根因分类 | 次数 | 占比 |\n|---------|------|------|")
        cc = Counter(iv.root_cause for iv in ivs)
        for c, n in cc.most_common():
            L.append(f"| {_CAUSE_MAP.get(c, c)} | {n} | {_pct(n, len(ivs))} |")
        L.append("")

    L.append(f"\n> **数据口径**: 人工介入次数 = 交互次数 = 人在对话框输入的消息数 (在自动化开发流程中, 理想状态为零人工输入)。\n")

    # ═══════════════════════════════════════════════════════════
    # 模块四：总结
    # ═══════════════════════════════════════════════════════════
    L.append(f"---\n## 四、总结\n\n### 开发效率\n")
    L.append(f"- 总耗时: {_fd(total_dur)}")
    L.append(f"- 总Token: {_fn(tt)} (Input: {_fn(ti)}, Output: {_fn(to)}, CacheRead: {_fn(tc)})")
    L.append(f"- 总交互次数(=人工介入次数): {tturns}")
    active_count_total = sum(1 for iv in ivs if iv.intervention_type == "主动")
    passive_count_total = len(ivs) - active_count_total
    L.append(f"- 主动介入: {active_count_total}次, 被动介入: {passive_count_total}次")
    L.append(f"- 人工介入占比: {_pct(tturns, tturns)} (自动化流程中理想值为0)\n")

    # 关键发现
    L.append("### 关键发现\n")
    if ivs:
        cc = Counter(iv.root_cause for iv in ivs)
        top = cc.most_common(1)[0]
        L.append(f"1. 最主要介入原因: **{_CAUSE_MAP.get(top[0], top[0])}** ({top[1]}次)")
    heavy = max(stats, key=lambda s: s.total) if stats else None
    if heavy and heavy.total > 0:
        L.append(f"2. Token消耗最大阶段: **{heavy.name}** ({_fn(heavy.total)} tokens)")
    if agent_skill_stats:
        total_calls = sum(s.call_count for s in agent_skill_stats)
        L.append(f"3. Agent/Skill 总调用次数: {total_calls}")

    # 改进建议
    L.append("\n### 改进建议\n")
    causes = {iv.root_cause for iv in ivs}
    if "environment_issue" in causes:
        L.append("1. 增加环境预检skill,在开发开始前检测运行时可用性")
    if "model_capability" in causes:
        L.append("2. 建立常见编译错误模式库(如arch32 API限制),减少试错")
    if any(se.intervention_count > 0 for se in skills):
        L.append("3. 优化介入率高的skill/agent,补充边界处理")
    if "skill_issue" in causes:
        L.append("4. 补充skill模板覆盖度,减少因技能缺陷导致的人工介入")
    if "reference_issue" in causes:
        L.append("5. 完善参考资料库,减少信息不足导致的介入")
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
    p.add_argument("--compact", action="store_true", help="精简导出, 省略 tool 参数 (仅 cc)")
    p.add_argument("--no-thinking", action="store_true", help="排除 thinking blocks (仅 cc)")
    p.add_argument("--no-agents", action="store_true", help="排除 subagent 内容 (仅 cc)")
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
                extra_flags = []
                if a.compact:
                    extra_flags.append("--compact")
                if a.no_thinking:
                    extra_flags.append("--no-thinking")
                if a.no_agents:
                    extra_flags.append("--no-agents")
                bash_cmd = f"bash {export_sh} -d {a.dir} {' '.join(extra_flags)} {' '.join(export_args)}"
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
        # 计算总耗时：优先使用首尾消息时间戳差值
        total_dur = 0
        ts_msgs = [m for m in all_msgs if m.ts]
        if len(ts_msgs) >= 2:
            try:
                t0 = datetime.fromisoformat(ts_msgs[0].ts.replace("Z", "+00:00"))
                t1 = datetime.fromisoformat(ts_msgs[-1].ts.replace("Z", "+00:00"))
                total_dur = int((t1 - t0).total_seconds() * 1000)
            except:
                pass
        if total_dur <= 0:
            total_dur = sum(m.dur_ms for m in all_msgs if m.dur_ms > 0)

        stats = compute_stats(all_msgs, pmap)
        ivs = detect_interventions(all_msgs, pmap)
        skills = evaluate_skills(all_msgs, pmap, ivs)

        # 新增 Agent/Skill 分析
        agent_skill_stats = collect_agent_skill_stats(all_msgs, pmap, ivs)
        phase_usage = compute_phase_usage(all_msgs, ivs)

        report = render(op, op_sids, stats, ivs, skills, agent_skill_stats,
                       phase_usage, total_dur, snapshot_info, platform_name)

        suffix = "-opencode" if a.platform == "opencode" else ""
        out = Path(a.dir) / f"{op}{suffix}-report.md"
        out.write_text(report, encoding="utf-8")
        print(f"[report] 报告已生成: {out} ({len(report)} bytes)", file=sys.stderr)

    if isinstance(parser, OpenCodeParser):
        parser.close()


if __name__ == "__main__":
    main()