#!/usr/bin/env python3
"""Generate agent.md from CLAUDE.md by removing interactive-only content.

Usage:
    python scripts/fusion_ops/gen_agent_md.py
"""
import re
from pathlib import Path

TEAM_DIR = Path(__file__).resolve().parent.parent.parent / "teams" / "ascendc-ascendc-fusion-ops-team"


def generate():
    source = (TEAM_DIR / "CLAUDE.md").read_text()

    # Remove INTERACTIVE_ONLY blocks
    output = re.sub(
        r"<!-- INTERACTIVE_ONLY_BEGIN -->.*?<!-- INTERACTIVE_ONLY_END -->\n?",
        "",
        source,
        flags=re.DOTALL,
    )

    # Replace title with headless variant
    output = output.replace(
        "# Ascend C 算子开发多智能体系统",
        "# Ascend C 算子开发多智能体系统（Headless 模式）\n\n"
        "> **全自动模式**：本会话为无人值守运行，使用默认值，不需要用户确认。"
        "prompt 中已给出算子参数，跳过 Step 1.1（用户交互确认），直接从 Step 1.2 开始执行。"
        "遇到决策点时选择最保守的默认方案，不要等待用户输入。",
        1,
    )

    header = "<!-- Auto-generated from CLAUDE.md by gen_agent_md.py. Do not edit manually. -->\n"
    (TEAM_DIR / "agent.md").write_text(header + output)
    print(f"Generated {TEAM_DIR / 'agent.md'}")


if __name__ == "__main__":
    generate()
