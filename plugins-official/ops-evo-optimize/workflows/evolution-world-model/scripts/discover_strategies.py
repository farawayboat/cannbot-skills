#!/usr/bin/env python3
"""
discover_strategies.py — v3.2 Phase D3: 从 lineage.jsonl 自动提炼创新策略组合

扫描 evo 输出的 lineage.jsonl，找出满足以下条件的节点：
  (1) precision_passed = true
  (2) speedup ≥ threshold × baseline_speedup (默认 threshold=1.10)
  (3) strategy_combination 不在 known combos 中（"创新组合"标识）

对每个候选自动生成 discovered/disc_X.md 草稿模板，LLM 在下一轮 refine 时
确认补充 frontmatter（complexity、conflicts_with 等）并撰写正文。

用法：
    # 扫描单文件
    python3 discover_strategies.py --lineage output/X/artifacts/lineage.jsonl

    # 扫所有 evo 输出
    python3 discover_strategies.py --scan-all

    # 调阈值（speedup ≥ 1.20 × baseline）
    python3 discover_strategies.py --lineage ... --threshold 1.20

    # 不写文件，只列候选
    python3 discover_strategies.py --lineage ... --dry-run
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Iterable

DEFAULT_THRESHOLD = 1.10


def _find_discovered_dir() -> Path:
    """探测 ascendc-performance-best-practices 的 discovered 目录（支持多种工具配置目录）。"""
    for root in [
        ".claude/skills", ".opencode/skills", ".trae/skills", ".trae-cn/skills",
        ".marscode/skills", ".cursor/skills", ".codex/skills", ".copilot/skills",
    ]:
        p = Path(root) / "ascendc-performance-best-practices/references/discovered"
        if p.exists():
            return p
    return Path(".claude/skills/ascendc-performance-best-practices/references/discovered")


DEFAULT_DISCOVERED_DIR = _find_discovered_dir()


def iter_lineage(lineage_path: Path) -> Iterable[dict]:
    """Yield each entry of a lineage.jsonl file."""
    with open(lineage_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                yield json.loads(line)
            except json.JSONDecodeError:
                continue


def find_innovation_candidates(
    entries: Iterable[dict],
    baseline_speedup: float = 1.0,
    threshold: float = DEFAULT_THRESHOLD,
    known_combos: set[frozenset] | None = None,
) -> list[dict]:
    """从 lineage 条目中筛选创新候选。

    创新条件：
    - precision_passed = true（兼容 null：用 speedup > baseline 兜底）
    - speedup ≥ baseline_speedup × threshold
    - strategy_combination (frozenset) 不在 known_combos
    """
    known_combos = known_combos or set()
    candidates: list[dict] = []
    for e in entries:
        # v3.2 C8-T2: precision_passed=null 时用 speedup > baseline 兜底
        precision_ok = e.get("precision_passed")
        speedup = e.get("speedup") or 0
        if precision_ok is None:
            precision_ok = speedup > baseline_speedup
        if not precision_ok:
            continue
        if speedup < baseline_speedup * threshold:
            continue
        strategies = e.get("strategies") or []
        if len(strategies) < 2:
            # 单策略不算"组合创新"
            continue
        combo = frozenset(strategies)
        if combo in known_combos:
            continue
        candidates.append(e)
        known_combos.add(combo)
    return candidates


def load_known_combos(discovered_dir: Path) -> set[frozenset]:
    """disc_X.md 机制已弃用，直接返回空集合。"""
    return set()


def render_discovery_json(candidate: dict) -> dict:
    """渲染 discovery 记录（JSON 格式，写入 world_model.json 的 discovered_optimizations）。"""
    strategies = candidate.get("strategies") or []
    speedup = candidate.get("speedup", 0)
    node_id = candidate.get("node_id", "unknown")
    round_n = candidate.get("round", "?")
    parallel = candidate.get("parallel", "?")
    parent_id = candidate.get("parent_id", "root")
    diagnosis = candidate.get("diagnosis") or {}
    bottleneck_labels = diagnosis.get("bottleneck_labels", []) or []
    diagnosis_text = diagnosis.get("diagnosis_text", "")

    return {
        "id": f"disc_r{round_n}_p{parallel}_{node_id}",
        "origin": "discovered",
        "discovered_round": round_n,
        "discovered_from": f"round_{round_n}/parallel_{parallel}",
        "base_speedup": speedup,
        "op_family": "general",
        "name": " discovered combo",
        "core_idea": f"组合优化: {', '.join(strategies)}。{diagnosis_text[:200] if diagnosis_text else '详见 implementation_note'}",
        "applicable_scenarios": f"瓶颈标签: {', '.join(bottleneck_labels) if bottleneck_labels else 'TBD'}",
        "implementation_keypoints": "从 lineage.jsonl 和 modified_files/ 提取",
        "source_code_ref": f"round_{round_n}/parallel_{parallel}",
        "strategy_combination": strategies,
        "diagnosis_text": diagnosis_text,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="自动提炼 discovered optimizations（输出 JSON）")
    src = parser.add_mutually_exclusive_group(required=True)
    src.add_argument("--lineage", type=Path,
                     help="单个 lineage.jsonl 路径")
    src.add_argument("--scan-all", action="store_true",
                     help="扫所有 output/*_evo_*/artifacts/lineage.jsonl")
    parser.add_argument("--threshold", type=float, default=DEFAULT_THRESHOLD,
                        help=f"speedup 必须 ≥ baseline × threshold (默认 {DEFAULT_THRESHOLD})")
    parser.add_argument("--baseline-speedup", type=float, default=1.0,
                        help="baseline 加速比基准（默认 1.0）")
    parser.add_argument("--discovered-dir", type=Path,
                        default=DEFAULT_DISCOVERED_DIR,
                        help="discovered/ 输出目录（已弃用，保留兼容）")
    parser.add_argument("--dry-run", action="store_true",
                        help="只列候选，不写文件")
    parser.add_argument("--summary", action="store_true",
                        help="人类友好摘要")
    parser.add_argument("--output", type=Path, default=None,
                        help="输出 JSON 文件路径（默认 stdout）")
    args = parser.parse_args()

    # 收集 lineage 文件
    if args.lineage:
        lineage_files = [args.lineage]
    else:
        project_root = Path.cwd()
        lineage_files = list(project_root.glob("output/*_evo_*/artifacts/lineage.jsonl"))
        if not lineage_files:
            print("No lineage.jsonl found under output/*_evo_*/artifacts/", file=sys.stderr)
            return 0

    # 加载已知组合避免重复（disc_X.md 机制已弃用，始终返回空）
    known_combos = load_known_combos(args.discovered_dir)

    # 扫描
    all_candidates: list[dict] = []
    for f in lineage_files:
        if not f.exists():
            print(f"WARN: {f} not found, skip")
            continue
        entries = list(iter_lineage(f))
        candidates = find_innovation_candidates(
            entries,
            baseline_speedup=args.baseline_speedup,
            threshold=args.threshold,
            known_combos=known_combos,
        )
        if candidates:
            print(f"{f}: {len(candidates)} candidate(s)", file=sys.stderr)
            all_candidates.extend(candidates)

    if not all_candidates:
        print(f"\n✓ No new innovation candidates found "
              f"(threshold={args.threshold}, baseline={args.baseline_speedup})", file=sys.stderr)
        return 0

    print(f"\nTotal new candidates: {len(all_candidates)}", file=sys.stderr)

    if args.dry_run:
        for c in all_candidates:
            print(f"  - {c.get('strategies')} | speedup={c.get('speedup')} | "
                  f"node={c.get('node_id')}")
        return 0

    # 输出 JSON 格式 discoveries（不再写 disc_X.md）
    discoveries = [render_discovery_json(c) for c in all_candidates]
    output_json = json.dumps(discoveries, ensure_ascii=False, indent=2)

    if args.output:
        args.output.write_text(output_json, encoding="utf-8")
        print(f"\nWrote {len(discoveries)} discovery record(s) to {args.output}", file=sys.stderr)
    else:
        print(output_json)

    return 0


if __name__ == "__main__":
    sys.exit(main())
