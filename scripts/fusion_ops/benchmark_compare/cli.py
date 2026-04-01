#!/usr/bin/env python3
"""CLI entry point for benchmark comparison.

Usage:
    python -m scripts.benchmark_compare                        # default: all manifest operators
    python -m scripts.benchmark_compare --code-only            # all operators, code diff only
    python -m scripts.benchmark_compare --compile-only         # all operators, code + build
    python -m scripts.benchmark_compare softmax_v2             # single operator
    python -m scripts.benchmark_compare softmax_v2 --code-only
    python -m scripts.benchmark_compare --run benchmarks/run_002
    python -m scripts.benchmark_compare --summary benchmarks/run_002
"""

import argparse
from pathlib import Path

from scripts.fusion_ops.config import cfg

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent
CANN_BENCHMARK = cfg.cann_benchmark or cfg.cann_home
OUTPUT_DIR = cfg.output_dir
DEFAULT_MANIFEST = None  # No default manifest; user must pass --manifest or op_name


def parse_shapes(shapes_str: str) -> list[list[int]]:
    """Parse shapes string like '[2,1024],[16,4096]' into list of lists."""
    if not shapes_str:
        return []
    shapes = []
    for part in shapes_str.strip("[]").split("],["):
        shape = [int(x.strip()) for x in part.split(",")]
        shapes.append(shape)
    return shapes


def main():
    parser = argparse.ArgumentParser(description="Compare AI-generated vs original operators")
    parser.add_argument("op_name", nargs="?", help="Operator name to compare (omit for all)")
    parser.add_argument("--code-only", action="store_true", help="Only do code structure diff (skip build and cannsim)")
    parser.add_argument("--compile-only", action="store_true", help="Code diff + build only (skip cannsim)")
    parser.add_argument("--no-generate", action="store_true", help="Skip generation, compare existing code only")
    parser.add_argument("--shapes", default="", help='Test shapes, e.g. "[2,1024],[16,4096]"')
    parser.add_argument("--dtypes", default="fp16,bf16,fp32", help="Comma-separated dtypes")
    parser.add_argument("--manifest", default=None, help="Manifest JSON (default: benchmark_manifest.json)")
    parser.add_argument("--run", default=None, help="Compare all operators in a benchmark run dir")
    parser.add_argument("--summary", default=None, help="Generate cross-operator summary for a run")
    parser.add_argument("--output-dir", default=None, help="Output directory for results")
    parser.add_argument("--cann", default=str(CANN_BENCHMARK), help="CANN path (default: cann-9.0.0-benchmark)")
    parser.add_argument("--parallel", action="store_true", help="Run repos in parallel (repo-internal ops stay serial)")
    parser.add_argument("--max-workers", type=int, default=4, help="Max parallel workers (default: 4)")
    args = parser.parse_args()

    if args.summary:
        from .report import generate_summary
        generate_summary(Path(args.summary))
        return

    if args.run:
        from .runner import compare_run
        compare_run(Path(args.run), code_only=args.code_only,
                    compile_only=args.compile_only, cann=Path(args.cann))
        return

    if args.op_name:
        from .runner import compare_single
        shapes = parse_shapes(args.shapes)
        dtypes = [d.strip() for d in args.dtypes.split(",")]
        out_dir = Path(args.output_dir) if args.output_dir else OUTPUT_DIR / args.op_name
        compare_single(
            args.op_name,
            shapes=shapes,
            dtypes=dtypes,
            code_only=args.code_only,
            compile_only=args.compile_only,
            output_dir=out_dir,
            cann=Path(args.cann),
        )
        return

    # Default: run all operators from manifest
    if not args.manifest:
        parser.error("No op_name specified. Use: benchmark_compare <op_name> or --manifest <path>")
    manifest = Path(args.manifest)
    if not manifest.exists():
        parser.error(f"Manifest not found: {manifest}")
    if args.parallel:
        from .runner import compare_manifest_parallel
        compare_manifest_parallel(manifest, code_only=args.code_only,
                                  compile_only=args.compile_only,
                                  generate=not args.no_generate,
                                  cann=Path(args.cann),
                                  max_workers=args.max_workers)
    else:
        from .runner import compare_manifest
        compare_manifest(manifest, code_only=args.code_only,
                         compile_only=args.compile_only, generate=not args.no_generate,
                         cann=Path(args.cann))


if __name__ == "__main__":
    main()
