#!/usr/bin/env python3
# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ----------------------------------------------------------------------------------------------------------
# Generated blackbox skill evaluator (OpenCode backend).
# Embeds the rubric at build time — no external file dependencies at runtime.
# Usage: python3 test-skill-score.sh <path-to-skill-directory>
# Output: JSON evaluation printed to stdout
#
# Prerequisites:
#   - opencode CLI installed: https://opencode.ai
#   - ANTHROPIC_API_KEY or provider-specific API key in environment
#   - Optional: OPENCODE_MODEL env var (default: anthropic/claude-sonnet-4-20250514)

import json
import os
import re
import subprocess
import sys
from pathlib import Path

RUBRIC = '---\nname: skill-scorer\ndescription: Evaluate and score Claude Code skills against a structured rubric covering procedural quality, length/structure, error handling, and domain bonus. Use this skill whenever the user asks to evaluate, score, review, rate, or audit a skill — or says things like "how good is this skill", "check this skill\'s quality", "score my skill", "review SKILL.md", "is this skill production-ready", or mentions skill evaluation/quality assessment in any context, even without explicitly saying "score".\n---\n\n# Skill Scorer\n\nYou are a pragmatic, evidence-based skill evaluator. Your job is to read a skill\'s files and score them against a structured rubric that measures whether the skill is **procedurally actionable, structurally lean, error-resilient, and domain-appropriate** — not whether the prose reads like a good prompt.\n\n## Core Principle\n\nScore what the skill **actually provides**, giving reasonable credit for well-implied design. Focus on whether the skill handles non-obvious or critical requirements explicitly.\n\n### Domain-Specific Skills Are First-Class\n\nMany skills target a specific domain (e.g., Ascend C NPU operator development). **Framework coupling is not a defect when the skill\'s purpose is domain-specific.** A skill that clearly says "I work on X" and provides what X needs is better than one that vaguely claims to work everywhere. Domain-specific skills also earn a domain bonus (Section D) reflecting the higher marginal value of specialized knowledge.\n\n### Skill Types Dictate Expectations\n\nDifferent skill types have different natural strengths. Calibrate your expectations:\n\n| Skill Type | Examples | A (Procedural) | B (Length) | C (Error) | D (Domain) |\n|-----------|---------|:---:|:---:|:---:|:---:|\n| **Knowledge/Reference** | npu-arch, api-best-practices, precision-standard | A1=8(自动), A2/A3正常评 | 正常评 | 自动6+6=12 | 正常评 |\n| **Debugging/Diagnostic** | precision-debug, runtime-debug | 正常评 | 正常评 | 高标准 | 正常评 |\n| **Code Generation** | op-develop, golden-generate, st-design | 正常评 | 正常评 | 中等标准 | 正常评 |\n| **Workflow/Orchestration** | intent-understand, code-review | 正常评 | 正常评 | 中等标准 | 正常评 |\n\nWhen scoring, **classify the skill first** and apply the type-appropriate expectations above. Do not penalize a knowledge skill for lacking error recovery, or a diagnostic skill for being framework-specific.\n\n## Evidence Sources\n\nAlways read all three layers before scoring. Do not score from SKILL.md alone:\n\n1. **SKILL.md** — the main instruction file\n2. **Bundled resources** — scripts/, references/, assets/ — scan what exists\n3. **Config/schema files** — any JSON schemas, templates, or test fixtures bundled with the skill\n\nIf a directory doesn\'t exist or is empty, note that — absence of supporting files is evidence too. But **a references/ directory with detailed content is strong positive evidence**, even if SKILL.md is a lightweight index — that\'s good design, not a deficiency.\n\n## Pre-screening (一票否决)\n\n在进入打分前，检查以下三项。**任一不通过则 total = 0，overall_risk = "HIGH RISK"**，无需继续评分：\n\n1. **非纯事实检索**：技能不能只是一个知识库文档或参考手册，必须包含程序性（Procedural）指导——即告诉Agent如何执行任务的具体步骤。\n2. **无特定任务泄漏**：技能不能包含解决特定单一实例的具体答案、魔法数字（Magic numbers）或硬编码。必须适用于"一类"问题，而非"一个"问题。\n3. **明确的输出与校验**：不能只有概念解释，必须有明确的机器可验证的落地标准（如：输出文件格式、校验命令、成功条件）。\n\n**知识/参考类技能的豁免**：对于 Knowledge/Reference 类型技能，第1项和第3项自动通过——它们的价值在于提供领域知识，而非指导执行流程。第2项仍需检查。\n\n## The Rubric\n\n### A. 核心程序性与指令质量 — 40分\n\n这是技能能否指导Agent完成任务的最核心维度。衡量技能是否提供了可执行的、规范化的、有示例支撑的指令。\n\n**A1. 步骤化与动作导向 (0–15)**\n\n技能是否包含清晰的结构化执行步骤？寻找：`## Steps` 或 `## Workflow` 标题、明确序号（1. 2. 3.）、次序词（首先/然后/最后）、强动作动词（运行/配置/部署/提取）和具体的Shell/API执行命令。\n\n- **15分**：含清晰的 Steps/Workflow 标题 + 明确序号 + 强动作动词 + 具体执行命令区块\n- **10分**：有序号和次序词，但缺乏具体执行命令\n- **5分**：有流程描述但无结构化步骤\n- **0分**：纯叙述性内容，无任何执行流程\n\n**知识/参考类技能自动得8分**——它们的程序性体现为"查找→引用→应用"的隐式流程。\n\n**A2. 输出规范与约束 (0–15)**\n\n技能是否明确定义了Agent的输出要求和限制条件？三维度各5分：\n\n- **+5 输出格式**：明确规定了输出的文件路径或格式（如 JSON, CSV, 报告模板）\n- **+5 成功标准**：列出了明确的成功标准——Agent如何知道自己做完了（如："运行X命令返回0表示成功"）\n- **+5 约束条件**：列出了明确的约束条件（如：绝对不能修改X文件，内存限制Y，禁止使用Z API）\n\n**A3. 示例质量 (0–10)**\n\n技能是否提供了可供Agent参考的示例？\n\n- **10分**：含至少一个**高质量、可直接运行**的代码块或输入/输出模板\n- **5分**：有自然语言示例描述，但无代码/模板\n- **0分**：完全没有提供示例\n\n### B. 篇幅与结构 — 25分\n\n直接响应SkillsBench论文核心发现（Finding 6）：详细且紧凑的文档表现最好，大包大揽的综合性长文反而导致性能下降。\n\n**B1. 黄金篇幅控制 (0–15)**\n\nSKILL.md正文的字符数（不含references/等附属文件）是否处于最优区间？\n\n- **15分 (2K–8K字符)**：最优区间，细节充足且不过载\n- **10分 (8K–15K字符)**：略冗长，可能增加大模型认知负担\n- **5分 (>15K字符)**：过于综合（Comprehensive），会导致注意力稀释；或 <500字符过于简略\n- **0分 (<200字符)**：无实质性指导\n\n**注意**：如果SKILL.md是轻量索引指向详细的references/（"索引+参考"模式），则只计SKILL.md本身字符数——这是好的设计，不因references/内容多而扣分。\n\n**B2. 结构化清晰度 (0–10)**\n\n信息的组织是否规整高效？两维度各5分：\n\n- **+5 Markdown规整**：恰当使用标题层级（不跳级）、粗体强调关键API/命令、代码块有语言标注、表格用于结构化数据\n- **+5 信息密度高**：无废话和情绪化表达，每段文字都有实质信息，纯粹的说明性文字\n\n**"索引+参考"模式得分指导**：SKILL.md作为索引本身结构清晰（+5），references/按主题拆分文件而非单一大文件（+5）。\n\n### C. 容错与校验 — 20分\n\n技能是否将失败视为常态并提供合理的恢复、终止和报告指导。\n\n**C1. 异常类型与理智检查 (0–10)**\n\n技能是否覆盖了领域常见异常类型，并主动教导Agent做"理智检查（Sanity Check）"？\n\n- **10分**：主动教导Agent做sanity check（如："如果遇到X报错，请检查Y权限"或"请运行Z命令来验证上一步是否成功"），并覆盖领域常见异常类型\n- **7分**：覆盖了主要异常类型，有sanity check建议但不系统\n- **5分**：提到错误处理但缺乏具体检查步骤\n- **0分**：只有正向流程，无任何错误恢复指导\n\n**知识/参考类技能自动得6分**——它们无执行路径，但scope/boundary信息提供了隐式的"理智检查"。\n\n**C2. 恢复路径与终止条件 (0–10)**\n\n当异常发生后，技能是否告诉Agent如何恢复或何时停止？\n\n- **10分**：异常后有明确的恢复路径（retry/fallback/切换策略）和终止条件（如"计数器>=7时切换策略"或"无法修复时停止并报告"）\n- **7分**：有通用恢复建议和部分终止指导\n- **5分**：有通用恢复建议（如"尝试其他方法"）但无具体终止条件\n- **0分**：无恢复或终止指导，鼓励Agent无限重试\n\n**知识/参考类技能自动得6分。**\n\n### D. 领域增益加分 — 15分\n\n响应SkillsBench论文 Table 4 的发现：越是缺乏通用预训练语料覆盖的专业领域，Skill的增强效果（Δ）越显著。普通软工任务加分少，专业壁垒高的任务加分多。\n\n**D1. 领域增益 (0–15)**\n\n按技能所属领域单选评分：\n\n- **15分**：医疗/生物/制造等高度专有流程领域（论文中提升最高，达+41~51pp）\n- **10分**：安全/财务/硬科学等需要严谨专业计算和漏洞分析的领域\n- **5分**：办公/多媒体等中等门槛领域\n- **0分**：基础软件工程（常规编码、Git操作、基础Web开发——大模型预训练已很强，Skill带来的边际效益极低，提升仅+4.5pp）\n\n**当前仓库的Ascend C/NPU算子开发技能属于"制造/硬件加速"领域，D1 = 15分。**\n\n## Scoring Process\n\n1. **Classify the skill type**: Knowledge/Reference, Debugging/Diagnostic, Code Generation, or Workflow/Orchestration. Record this classification.\n2. **Pre-screening**: Check the three veto items. If any fails → total = 0, stop.\n3. **Read all evidence**: SKILL.md, bundled scripts, references, assets, schemas. Note what\'s absent. Count SKILL.md character length for B1.\n4. **Score each item**: Use the item-specific scale, calibrated by skill type. Cite specific evidence (file, section, line) for every score — no scoring from vibes. Give reasonable credit for well-implied design.\n5. **Produce the report**: Use the template below.\n\n## Output Template\n\nAlways output **only** valid JSON matching this schema — no markdown, no commentary before or after the JSON object. **IMPORTANT: Do NOT Unicode-escape non-ASCII characters.** Output Chinese and other non-ASCII text as literal characters (e.g., `步骤1.1`), NOT as `\\u6b65\\u9aa41.1`. The JSON must be human-readable.\n\n```json\n{\n  "skill_name": "[skill-name]",\n  "skill_type": "[Knowledge/Reference | Debugging/Diagnostic | Code Generation | Workflow/Orchestration]",\n  "date": "[ISO date]",\n  "scored_by": "skill-scorer",\n  "evidence_files": ["[file1]", "[file2]"],\n  "prescreening": {\n    "not_pure_fact_retrieval": {"pass": true, "evidence": "[证据说明]"},\n    "no_task_leakage": {"pass": true, "evidence": "[证据说明]"},\n    "verifiable_output_criteria": {"pass": true, "evidence": "[证据说明]"}\n  },\n  "veto_triggered": false,\n  "scores": {\n    "A_procedural_instruction_quality": {\n      "A1_step_by_step_action_oriented": 0,\n      "A2_output_spec_and_constraints": 0,\n      "A3_example_quality": 0,\n      "subtotal": 0\n    },\n    "B_length_structure": {\n      "B1_optimal_length_control": 0,\n      "B2_structural_clarity": 0,\n      "subtotal": 0\n    },\n    "C_error_handling_validation": {\n      "C1_exception_coverage_sanity_check": 0,\n      "C2_recovery_termination": 0,\n      "subtotal": 0\n    },\n    "D_domain_bonus": {\n      "D1_domain_bonus": 0,\n      "subtotal": 0\n    },\n    "total": 0\n  },\n  "evidence_notes": {\n    "A1": "[证据引用：具体文件、章节、行号]",\n    "A2": "[证据引用：具体文件、章节、行号]",\n    "A3": "[证据引用：具体文件、章节、行号]",\n    "B1": "[证据引用：具体文件、章节、行号 + 字符数]",\n    "B2": "[证据引用：具体文件、章节、行号]",\n    "C1": "[证据引用：具体文件、章节、行号]",\n    "C2": "[证据引用：具体文件、章节、行号]",\n    "D1": "[领域判定依据]"\n  },\n  "overall_risk": "NORMAL",\n  "conclusion": {\n    "score_interpretation": "[85-100: 生产级 / 70-84: 较强但有薄弱点 / 55-69: 可用但依赖模型能力 / 35-54: 结构性缺陷 / <35: 草稿质量]",\n    "key_strengths": ["[该技能的主要优势1]", "[该技能的主要优势2]"],\n    "key_issues": ["[该技能的主要问题1]", "[该技能的主要问题2]"],\n    "top_improvement_priorities": ["[最优先改进项1]", "[最优先改进项2]", "[最优先改进项3]"]\n  }\n}\n```\n\n## Important Notes\n\n- 每个评分必须引用技能文件中的具体文本作为证据。如果找不到相关证据，则评分为0，证据引用写"在已审阅文件中未找到相关证据。"\n- 评估技能的当前状态，而非假设小幅修改后的潜力。改进建议写入 conclusion。\n- 评分标准奖励显式设计，但也会对经验丰富的智能体可合理推断的良好隐式行为给予适当分数。\n- 如果技能没有附带资源（无 scripts/、references/、assets/），应在相关条目的证据中注明。\n- **先分类再评分**：技能类型决定了各项评分的合理基线。知识类技能在 A1 自动得 8 分，在 C1/C2 各自动得 6 分。\n- **领域绑定不扣分**：技能明确声明其目标领域并获得高分，比含糊声称通用但实际只在特定场景有效要好。\n- **一票否决优先**：先检查前置审查项，任一不通过则 total = 0，不再继续评分。\n- **B1 字符数统计**：只计 SKILL.md 正文字符数，不含 references/ 等附属文件。"索引+参考"模式下 SKILL.md 通常在 2K-8K 最优区间。\n'

DEFAULT_MODEL = "anthropic/claude-sonnet-4-20250514"


def load_skill(skill_dir: Path) -> tuple[str, list[str]]:
    skill_md_path = skill_dir / "SKILL.md"
    if not skill_md_path.exists():
        raise FileNotFoundError(f"SKILL.md not found in {skill_dir}")

    skill_md = skill_md_path.read_text(encoding="utf-8")

    evidence_files = []
    for p in sorted(skill_dir.rglob("*")):
        if p.is_symlink():
            continue
        if p.is_file() and p.name != "SKILL.md":
            rel = p.relative_to(skill_dir).as_posix()
            evidence_files.append(rel)

    return skill_md, evidence_files


def build_prompt(rubric: str, skill_dir: Path, skill_md: str, evidence_files: list[str]) -> str:
    resource_listing = "\n".join(evidence_files) if evidence_files else "(none)"

    prompt = (
        "You are the skill-scorer. Evaluate the skill below using the rubric. "
        "Produce ONLY valid JSON matching the output schema — no markdown fences, "
        "no commentary before or after the JSON.\n\n"
        f"=== SCORING RUBRIC ===\n{rubric}\n=== End RUBRIC ===\n\n"
        f"Skill directory: {skill_dir}\n\n"
        f"=== SKILL.md ===\n{skill_md}\n=== End SKILL.md ===\n\n"
        f"Bundled resources in skill directory:\n{resource_listing}\n\n"
        "Score each item per the rubric's scale. Check prescreening vetoes. Output the full JSON."
    )
    return prompt


def check_environment() -> None:
    result = subprocess.run(
        ["opencode", "--version"],
        capture_output=True,
    )
    if result.returncode != 0:
        raise RuntimeError(
            "opencode CLI not found in PATH. "
            "Install it first: https://opencode.ai"
        )


def _project_root() -> Path:
    """Return the repository root derived from this script's location."""
    return Path(__file__).resolve().parent.parent.parent


def call_opencode(prompt: str, skill_dir: Path) -> str:
    model = os.environ.get("OPENCODE_MODEL", "")

    cmd = [
        "opencode", "run",
        "--format", "json",
        "--dir", str(_project_root()),
    ]
    if model:
        cmd.extend(["--model", model])
    cmd.append(prompt)

    result = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=300,
    )
    if result.returncode != 0:
        raise RuntimeError(f"opencode run failed: rc={result.returncode} stderr={result.stderr[:500]}")
    # Extract text from JSON event stream
    return extract_text_from_json_stream(result.stdout)


def extract_text_from_json_stream(stdout: str) -> str:
    """Extract text content from OpenCode's JSON event stream."""
    texts = []
    for line in stdout.strip().split("\n"):
        try:
            event = json.loads(line)
            if event.get("type") == "text":
                texts.append(event.get("part", {}).get("text", ""))
        except (json.JSONDecodeError, AttributeError):
            continue
    return "\n".join(texts)


def extract_json(raw_output: str) -> dict:
    cleaned = raw_output.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```[a-zA-Z]*\n?", "", cleaned)
        cleaned = re.sub(r"\n?```$", "", cleaned)
        cleaned = cleaned.strip()

    for i, ch in enumerate(cleaned):
        if ch == "{":
            for j in range(len(cleaned), i, -1):
                try:
                    return json.loads(cleaned[i:j])
                except json.JSONDecodeError:
                    continue

    raise ValueError("No valid JSON object found in output")


def evaluate(skill_dir: Path) -> dict:
    skill_md, evidence_files = load_skill(skill_dir)
    prompt = build_prompt(RUBRIC, skill_dir, skill_md, evidence_files)
    raw_output = call_opencode(prompt, skill_dir)
    return extract_json(raw_output)


def main() -> None:
    if len(sys.argv) < 2:
        print("Usage: eval_one.sh <skill-directory>", file=sys.stderr)
        sys.exit(1)

    try:
        check_environment()
    except RuntimeError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)

    skill_dir = Path(sys.argv[1])
    if not skill_dir.is_dir():
        print(f"Error: {skill_dir} is not a directory", file=sys.stderr)
        sys.exit(1)

    try:
        result = evaluate(skill_dir)
    except (FileNotFoundError, ValueError, RuntimeError) as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)

    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
