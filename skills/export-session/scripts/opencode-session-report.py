#!/usr/bin/env python3
"""
opencode-session-report.py v2.0 - OpenCode 算子会话分析报告生成器

数据源: ~/.local/share/opencode/opencode.db (SQLite)

改进:
- 只保留有明确开发阶段的 session
- 过滤掉 phase 为 unknown 的会话
- 从 session title 和消息内容双重检测阶段
"""

import json, re, os, sys, argparse, sqlite3
from pathlib import Path
from datetime import datetime
from dataclasses import dataclass, field
from collections import defaultdict, Counter
from typing import List, Dict, Optional, Tuple

DB_PATH = Path.home() / ".local/share/opencode/opencode.db"
DEFAULT_OUTPUT_DIR = "./session-exports"

@dataclass
class SessionInfo:
    id: str
    title: str
    directory: str
    time_created: int
    time_updated: int
    operator: str = ""
    phase: str = ""

@dataclass
class MessageInfo:
    id: str
    session_id: str
    role: str
    time_created: int
    time_completed: int
    tokens_input: int
    tokens_output: int
    tokens_cache_read: int
    tokens_total: int
    model_id: str
    provider_id: str
    finish_reason: str
    parts: List[Dict] = field(default_factory=list)

@dataclass
class PhaseStat:
    pid: str
    name: str
    turns: int = 0
    inp: int = 0
    out: int = 0
    cache_r: int = 0
    dur_ms: int = 0
    user_prompts: List = field(default_factory=list)

    @property
    def total(self):
        return self.inp + self.out + self.cache_r

@dataclass
class Intervention:
    ts: str
    phase: str
    user_text: str
    root_cause: str
    suggestion: str

_PHASE_PAT = [
    (r"实现.*算子|开发.*算子|帮我.*实现", "1.3"),
    (r"环境检查|env.?check|开发准备", "1.1"),
    (r"需求分析", "1.2"),
    (r"方案设计|设计.*方案|architect", "1.3"),
    (r"测试设计", "1.4"),
    (r"迭代.*主线|主线开发|iter.*main", "iter1-main"),
    (r"迭代.*穿刺|穿刺验证|probe", "iter1-probe"),
    (r"迭代.*ST|ST开发|ST.*直调", "iter1-st"),
    (r"迭代.*UT|UT开发", "iter1-ut"),
    (r"迭代.*汇合|汇合验证", "iter1-merge"),
    (r"迭代.*验收|验收", "iter1-accept"),
    (r"主线开发|开发.*主线|developer", "iter-main"),
    (r"修复.*精度|修复.*问题|fix|修复.*代码", "fix"),
    (r"验收|验收.*精度|precision.*accept", "3.1"),
    (r"文档.*示例|README", "4.1"),
    (r"代码检视|review|检视", "4.2"),
    (r"开发总结|总结|总结.*问题", "4.3"),
]

_PHASE_NAMES = {
    "1.1": "1.1 开发准备",
    "1.2": "1.2 需求分析",
    "1.3": "1.3 方案设计",
    "1.4": "1.4 测试设计",
    "iter1-main": "迭代一 主线开发",
    "iter1-probe": "迭代一 穿刺验证",
    "iter1-st": "迭代一 ST开发",
    "iter1-ut": "迭代一 UT开发",
    "iter1-merge": "迭代一 汇合验证",
    "iter1-accept": "迭代一 验收",
    "iter-main": "主线开发",
    "fix": "修复阶段",
    "3.1": "3.1 精度验收",
    "4.1": "4.1 文档与示例",
    "4.2": "4.2 代码检视",
    "4.3": "4.3 开发总结",
    "unknown": "其他",
}

_STAGE_GROUPS = {
    "阶段一 (设计)": ["1.1", "1.2", "1.3", "1.4"],
    "阶段二 (开发)": ["iter1-main", "iter1-probe", "iter1-st", "iter1-ut", "iter1-merge", "iter1-accept", "iter-main", "fix"],
    "阶段三 (验收)": ["3.1"],
    "阶段四 (上库)": ["4.1", "4.2", "4.3"],
}

_CAUSE_MAP = {
    "model_capability": "模型能力问题",
    "skill_issue": "技能问题",
    "reference_issue": "参考资料问题",
    "environment_issue": "环境问题",
    "workflow_design": "流程设计问题",
}

_DEV_PHASE_KEYWORDS = [
    "设计", "开发", "验证", "测试", "验收", "检视", "总结",
    "architect", "developer", "tester", "reviewer", "fix", "probe",
    "ST", "UT", "iter", "迭代"
]


def detect_phase(text: str) -> Optional[str]:
    if not text:
        return None
    for pat, pid in _PHASE_PAT:
        if re.search(pat, text, re.I):
            return pid
    return None


def has_dev_phase_keyword(text: str) -> bool:
    if not text:
        return False
    text_lower = text.lower()
    for kw in _DEV_PHASE_KEYWORDS:
        if kw.lower() in text_lower:
            return True
    return False


def find_sessions_for_op(conn: sqlite3.Connection, op: str) -> List[SessionInfo]:
    cursor = conn.cursor()
    op_lower = op.lower()
    op_nospace = op_lower.replace("_", "").replace("_", "")
    op_parts = []
    if "_" in op_lower:
        op_parts = op_lower.split("_")
    elif len(op_lower) > 4:
        op_parts = [op_lower[:4], op_lower[4:]]
    else:
        op_parts = [op_lower]
    query_parts = []
    params = []
    for part in op_parts:
        query_parts.append("LOWER(title) LIKE ?")
        params.append(f"%{part}%")
    query_parts.append("LOWER(title) LIKE ?")
    params.append(f"%{op_nospace}%")
    query_parts.append("LOWER(directory) LIKE ?")
    params.append(f"%/{op_lower}%")
    query = "SELECT id, title, directory, time_created, time_updated FROM session WHERE " + " OR ".join(query_parts)
    cursor.execute(query, params)
    sessions = []
    seen_ids = set()
    for row in cursor.fetchall():
        sid, title, directory, tc, tu = row
        if sid in seen_ids:
            continue
        title_lower = title.lower().replace("_", "").replace(" ", "")
        has_op = op_nospace in title_lower
        if has_op:
            seen_ids.add(sid)
            phase = detect_phase(title)
            sessions.append(SessionInfo(
                id=sid, title=title, directory=directory,
                time_created=tc, time_updated=tu, operator=op, phase=phase or ""
            ))
    return sessions


def filter_sessions_by_phase(sessions: List[SessionInfo]) -> List[SessionInfo]:
    valid_sessions = []
    skipped = []
    for s in sessions:
        if s.phase and s.phase != "unknown":
            valid_sessions.append(s)
        elif has_dev_phase_keyword(s.title):
            phase = detect_phase(s.title)
            if phase:
                s.phase = phase
                valid_sessions.append(s)
            else:
                skipped.append(s)
        else:
            skipped.append(s)
    if skipped:
        print(f"[filter] 跳过无明确阶段的 session: {len(skipped)} 个", file=sys.stderr)
        for s in skipped[:5]:
            print(f"  - {s.id}: {s.title[:50]}...", file=sys.stderr)
    return valid_sessions


def parse_messages(conn: sqlite3.Connection, session_id: str) -> List[MessageInfo]:
    cursor = conn.cursor()
    cursor.execute(
        "SELECT id, session_id, data FROM message WHERE session_id = ? ORDER BY time_created",
        (session_id,)
    )
    messages = []
    for row in cursor.fetchall():
        try:
            data = json.loads(row[2])
            tokens = data.get("tokens", {})
            time_info = data.get("time", {})
            msg = MessageInfo(
                id=row[0], session_id=row[1],
                role=data.get("role", ""),
                time_created=time_info.get("created", 0),
                time_completed=time_info.get("completed", 0),
                tokens_input=tokens.get("input", 0),
                tokens_output=tokens.get("output", 0),
                tokens_cache_read=tokens.get("cache", {}).get("read", 0),
                tokens_total=tokens.get("total", 0),
                model_id=data.get("modelID", ""),
                provider_id=data.get("providerID", ""),
                finish_reason=data.get("finish", ""),
            )
            cursor2 = conn.cursor()
            cursor2.execute("SELECT data FROM part WHERE message_id = ? ORDER BY time_created", (msg.id,))
            for part_row in cursor2.fetchall():
                try:
                    msg.parts.append(json.loads(part_row[0]))
                except:
                    pass
            messages.append(msg)
        except:
            pass
    return messages


def extract_user_text(parts: List[Dict]) -> str:
    for part in parts:
        if part.get("type") == "text":
            return part.get("text", "")
    return ""


def extract_tool_calls(parts: List[Dict]) -> List[Dict]:
    tools = []
    for part in parts:
        if part.get("type") == "tool-call":
            tools.append({"name": part.get("name", ""), "input": part.get("input", {})})
    return tools


def detect_phase_from_msg(msg: MessageInfo) -> Optional[str]:
    """从单条消息内容检测阶段"""
    if msg.role == "assistant":
        tools = extract_tool_calls(msg.parts)
        for tool in tools:
            if tool.get("name") in ("Task", "Agent"):
                desc = tool.get("input", {}).get("description", "")
                prompt = tool.get("input", {}).get("prompt", "")[:300]
                phase = detect_phase(desc) or detect_phase(prompt)
                if phase:
                    return phase
            if tool.get("name") == "Skill":
                skill_name = tool.get("input", {}).get("skill", "")
                phase = detect_phase(skill_name)
                if phase:
                    return phase
        text = ""
        for part in msg.parts:
            if part.get("type") == "text":
                text = part.get("text", "")
                break
        if text:
            phase = detect_phase(text[:500])
            if phase:
                return phase
    elif msg.role == "user":
        text = extract_user_text(msg.parts)
        phase = detect_phase(text)
        if phase:
            return phase
    return None


def compute_stats(messages: List[MessageInfo], session: SessionInfo) -> Tuple[Dict[str, PhaseStat], List[Intervention], int]:
    """动态检测阶段，每条消息根据内容分配到不同阶段"""
    stats: Dict[str, PhaseStat] = {}
    interventions = []
    total_dur = 0
    current_phase = session.phase or ""
    phase_history: List[Tuple[int, str]] = []

    for i, msg in enumerate(messages):
        detected_phase = detect_phase_from_msg(msg)
        if detected_phase:
            current_phase = detected_phase
        if not current_phase:
            current_phase = "unknown"
        phase_history.append((i, current_phase))

    for i, msg in enumerate(messages):
        phase_id = phase_history[i][1]
        if phase_id == "unknown":
            continue

        if phase_id not in stats:
            stats[phase_id] = PhaseStat(pid=phase_id, name=_PHASE_NAMES.get(phase_id, phase_id), user_prompts=[])

        stat = stats[phase_id]

        if msg.role == "user":
            stat.turns += 1
            user_text = extract_user_text(msg.parts)
            if user_text:
                clean_text = re.sub(r'<[^>]+>', '', user_text)[:120]
                stat.user_prompts.append(clean_text)
            interventions.append(Intervention(
                ts=datetime.fromtimestamp(msg.time_created/1000).strftime("%Y-%m-%d %H:%M:%S"),
                phase=_PHASE_NAMES.get(phase_id, "其他"),
                user_text=user_text[:200],
                root_cause=_classify_intervention(user_text),
                suggestion=_get_suggestion(_classify_intervention(user_text))
            ))
        elif msg.role == "assistant":
            stat.inp += msg.tokens_input
            stat.out += msg.tokens_output
            stat.cache_r += msg.tokens_cache_read
            if msg.time_created and msg.time_completed:
                dur = msg.time_completed - msg.time_created
                if dur > 0:
                    total_dur += dur
                    stat.dur_ms += dur
    return stats, interventions, total_dur


def _classify_intervention(user_text: str) -> str:
    text = user_text.lower()
    if re.search(r"环境|docker|驱动|安装|runtime", text):
        return "environment_issue"
    if re.search(r"编译.*失败|compile.*error|精度.*不达标", text):
        return "model_capability"
    if re.search(r"skill|模板|template", text):
        return "skill_issue"
    if re.search(r"继续|接着|还在", text):
        return "workflow_design"
    return "model_capability"


def _get_suggestion(cause: str) -> str:
    suggestions = {
        "environment_issue": "增加环境预检,自动检测并提供替代方案",
        "model_capability": "建立错误模式库,优化prompt或参考样例",
        "skill_issue": "补充skill模板覆盖度",
        "reference_issue": "在CP1前锁定规格,完善参考资料",
        "workflow_design": "优化流程自动化,减少等待人工推进",
    }
    return suggestions.get(cause, "待分析")


def evaluate_skills(messages: List[MessageInfo]) -> Dict[str, Dict]:
    skills = defaultdict(lambda: {"count": 0, "tokens": 0})
    for msg in messages:
        if msg.role == "assistant":
            tools = extract_tool_calls(msg.parts)
            for tool in tools:
                name = tool.get("name", "unknown")
                if name in ("Bash", "Read", "Write", "Edit", "Glob", "Grep"):
                    skills[name]["count"] += 1
                    skills[name]["tokens"] += msg.tokens_total
                elif name == "Skill":
                    skill_name = tool.get("input", {}).get("skill", "unknown")
                    skills[skill_name]["count"] += 1
                    skills[skill_name]["tokens"] += msg.tokens_total
                elif name in ("Task", "Agent"):
                    subagent = tool.get("input", {}).get("subagent_type", "unknown")
                    skills[subagent]["count"] += 1
                    skills[subagent]["tokens"] += msg.tokens_total
    return dict(skills)


def _fd(ms: int) -> str:
    if ms <= 0: return "-"
    s = ms // 1000
    if s < 60: return f"{s}s"
    m, s = s // 60, s % 60
    if m < 60: return f"{m}m{s}s"
    h, m = m // 60, m % 60
    return f"{h}h{m}m"


def _fn(n: int) -> str:
    return f"{n:,}"


def _pct(a: int, b: int) -> str:
    return f"{a/max(b,1)*100:.1f}%" if b > 0 else "0%"


def render_report(op: str, sessions: List[SessionInfo], stats_by_phase: Dict[str, PhaseStat],
                  interventions: List[Intervention], skills: Dict[str, Dict],
                  total_dur: int, total_messages: int, skipped_count: int) -> str:
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    lines = []

    lines.append(f"# OpenCode 会话分析报告\n")
    lines.append(f"> 算子名: {op}")
    lines.append(f"> 生成时间: {now}")
    lines.append(f"> 有效会话: {len(sessions)} 个 (跳过无阶段会话: {skipped_count} 个)")
    lines.append(f"> 总耗时: {_fd(total_dur)}")
    lines.append(f"> 数据源: SQLite ({total_messages} 条消息)\n")

    lines.append("---\n## 一、各阶段 Token 消耗\n")
    lines.append("| 阶段 | 交互次数 | InputTokens | OutputTokens | CacheReadTokens | TotalToken | 耗时 |")
    lines.append("|------|---------|-------------|--------------|-----------------|------------|------|")

    ti = to = tc = tt = tturns = 0
    phase_order = list(_PHASE_NAMES.keys())
    sorted_stats = sorted(stats_by_phase.values(), key=lambda s: phase_order.index(s.pid) if s.pid in phase_order else 999)

    for stat in sorted_stats:
        if stat.pid == "unknown" or (stat.total == 0 and stat.turns == 0):
            continue
        ti += stat.inp
        to += stat.out
        tc += stat.cache_r
        tt += stat.total
        tturns += stat.turns
        lines.append(f"| {stat.name} | {stat.turns} | {_fn(stat.inp)} | {_fn(stat.out)} | {_fn(stat.cache_r)} | {_fn(stat.total)} | {_fd(stat.dur_ms)} |")

    lines.append(f"| **合计** | **{tturns}** | **{_fn(ti)}** | **{_fn(to)}** | **{_fn(tc)}** | **{_fn(tt)}** | **{_fd(total_dur)}** |")
    lines.append(f"\n> **数据口径**: 只统计有明确开发阶段的会话。\n")

    lines.append("### 阶段 Token 占比\n")
    lines.append("| 大阶段 | Input占比 | Output占比 | CacheRead占比 | Total占比 | 交互占比 |")
    lines.append("|--------|----------|-----------|--------------|----------|---------|")
    for stage_name, pids in _STAGE_GROUPS.items():
        si = sum(s.inp for s in sorted_stats if s.pid in pids)
        so = sum(s.out for s in sorted_stats if s.pid in pids)
        sc = sum(s.cache_r for s in sorted_stats if s.pid in pids)
        st = sum(s.total for s in sorted_stats if s.pid in pids)
        sr = sum(s.turns for s in sorted_stats if s.pid in pids)
        lines.append(f"| {stage_name} | {_pct(si,ti)} | {_pct(so,to)} | {_pct(sc,tc)} | {_pct(st,tt)} | {_pct(sr,tturns)} |")
    lines.append("")

    lines.append("### 各阶段交互内容明细\n")
    for stat in sorted_stats:
        if stat.pid == "unknown" or not stat.user_prompts:
            continue
        lines.append(f"**{stat.name}** ({stat.turns}次交互):\n")
        for i, p in enumerate(stat.user_prompts[:5], 1):
            clean = p.replace("|", "｜").replace("\n", " ")[:100]
            lines.append(f"{i}. `{clean}`")
        lines.append("")

    if interventions:
        valid_ivs = [iv for iv in interventions if iv.phase != "其他"]
        lines.append(f"---\n## 二、人工介入分析\n\n共检测到 **{len(valid_ivs)}** 次人工介入。\n")
        if valid_ivs:
            lines.append("| # | 时间 | 阶段 | 介入内容 | 根因分类 | 优化建议 |")
            lines.append("|---|------|------|---------|---------|---------|")
            for i, iv in enumerate(valid_ivs[:15], 1):
                user_short = iv.user_text[:60] + ("..." if len(iv.user_text) > 60 else "")
                cn = _CAUSE_MAP.get(iv.root_cause, iv.root_cause)
                lines.append(f"| {i} | {iv.ts} | {iv.phase} | {user_short} | {cn} | {iv.suggestion} |")
            lines.append("")
            lines.append("### 根因分布\n")
            lines.append("| 根因分类 | 次数 | 占比 |\n|---------|------|------|")
            cc = Counter(iv.root_cause for iv in valid_ivs)
            for cause, count in cc.most_common():
                lines.append(f"| {_CAUSE_MAP.get(cause, cause)} | {count} | {_pct(count, len(valid_ivs))} |")
            lines.append("")

    if skills:
        lines.append("---\n## 三、技能评估\n")
        lines.append("| 技能名称 | 调用次数 | 消耗Token |")
        lines.append("|---------|---------|---------|")
        for name, data in sorted(skills.items(), key=lambda x: -x[1]["count"])[:10]:
            lines.append(f"| {name} | {data['count']} | {_fn(data['tokens'])} |")
        lines.append("")

    lines.append("---\n## 四、总结\n\n### 开发效率\n")
    lines.append(f"- 总耗时: {_fd(total_dur)}")
    lines.append(f"- 总Token: {_fn(tt)} (Input: {_fn(ti)}, Output: {_fn(to)}, CacheRead: {_fn(tc)})")
    lines.append(f"- 总交互次数: {tturns}")
    lines.append(f"- 有效会话数: {len(sessions)}\n")

    lines.append("### 会话列表\n")
    for s in sessions:
        ts = datetime.fromtimestamp(s.time_created/1000).strftime("%Y-%m-%d %H:%M:%S")
        phase_name = _PHASE_NAMES.get(s.phase, s.phase)
        lines.append(f"- `{s.id}`: **[{phase_name}]** {s.title} ({ts})")
    lines.append("")

    if tturns > 0:
        lines.append("### 改进建议\n")
        cc = Counter(iv.root_cause for iv in interventions if iv.phase != "其他")
        if "model_capability" in cc:
            lines.append("1. 建立常见错误模式库,减少试错成本")
        if "workflow_design" in cc:
            lines.append("2. 优化流程自动化,减少'继续'类人工推进")
        if "environment_issue" in cc:
            lines.append("3. 增加环境预检skill,提前检测运行时可用性")
        lines.append("")

    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="OpenCode 算子会话分析报告 (只统计有明确阶段的会话)")
    parser.add_argument("operator", nargs="?", help="算子名称 (如 hardshrink)")
    parser.add_argument("--dir", "-d", default=DEFAULT_OUTPUT_DIR, help="输出目录")
    parser.add_argument("--session", "-s", help="指定 session ID")
    parser.add_argument("--all", action="store_true", help="包含无明确阶段的会话")
    args = parser.parse_args()

    if not DB_PATH.exists():
        print(f"[error] 数据库不存在: {DB_PATH}", file=sys.stderr)
        sys.exit(1)

    conn = sqlite3.connect(str(DB_PATH))
    op = args.operator or "unknown"
    cursor = conn.cursor()

    all_sessions = []
    skipped_count = 0
    if args.session:
        cursor.execute(
            "SELECT id, title, directory, time_created, time_updated FROM session WHERE id = ?",
            (args.session,)
        )
        row = cursor.fetchone()
        if row:
            phase = detect_phase(row[1])
            sessions = [SessionInfo(row[0], row[1], row[2], row[3], row[4], op, phase or "")]
        else:
            print(f"[error] Session {args.session} 不存在", file=sys.stderr)
            sys.exit(1)
    else:
        all_sessions = find_sessions_for_op(conn, op)
        if args.all:
            sessions = all_sessions
            skipped_count = 0
        else:
            sessions = filter_sessions_by_phase(all_sessions)
            skipped_count = len(all_sessions) - len(sessions)
        if not sessions:
            print(f"[warn] 未找到算子 {op} 相关的有效 session", file=sys.stderr)
            sys.exit(0)

    os.makedirs(args.dir, exist_ok=True)

    stats_by_phase: Dict[str, PhaseStat] = {}
    all_interventions: List[Intervention] = []
    all_skills: Dict[str, Dict] = {}
    total_dur = 0
    total_messages = 0

    for session in sessions:
        print(f"[report] 解析 session: {session.id} - [{session.phase}] {session.title[:40]}...", file=sys.stderr)
        messages = parse_messages(conn, session.id)
        total_messages += len(messages)
        session_stats, interventions, dur = compute_stats(messages, session)
        for phase_id, stat in session_stats.items():
            if phase_id == "unknown":
                continue
            if phase_id in stats_by_phase:
                existing = stats_by_phase[phase_id]
                existing.turns += stat.turns
                existing.inp += stat.inp
                existing.out += stat.out
                existing.cache_r += stat.cache_r
                existing.dur_ms += stat.dur_ms
                existing.user_prompts.extend(stat.user_prompts)
            else:
                stats_by_phase[phase_id] = stat
        all_interventions.extend(interventions)
        skill_data = evaluate_skills(messages)
        for name, data in skill_data.items():
            if name not in all_skills:
                all_skills[name] = {"count": 0, "tokens": 0}
            all_skills[name]["count"] += data["count"]
            all_skills[name]["tokens"] += data["tokens"]
        total_dur += dur

    skipped_count = 0 if args.all else (len(all_sessions) - len(sessions)) if not args.session else 0
    report = render_report(op, sessions, stats_by_phase, all_interventions, all_skills, total_dur, total_messages, skipped_count)

    out_path = Path(args.dir) / f"{op}-opencode-report.md"
    out_path.write_text(report, encoding="utf-8")
    print(f"[report] 报告已生成: {out_path} ({len(report)} bytes)", file=sys.stderr)

    conn.close()


if __name__ == "__main__":
    main()