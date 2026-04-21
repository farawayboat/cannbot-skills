#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path


def parse_tensor(spec: str) -> dict[str, str]:
    name, dtype, layout = spec.split(":", 2)
    return {"name": name, "dtype": dtype, "layout": layout}


def render_value(value: object) -> str:
    if isinstance(value, (dict, list)):
        return json.dumps(value, indent=2)
    return str(value)


def render_text(template_path: Path, context: dict[str, object]) -> str:
    text = template_path.read_text(encoding="utf-8")
    for key, value in context.items():
        text = text.replace(f"{{{{ {key} }}}}", render_value(value))
    return text


def write_file(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def mark_executable(path: Path) -> None:
    mode = path.stat().st_mode
    path.chmod(mode | 0o111)


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate a fragment direct-invoke scaffold")
    parser.add_argument("--output-root", required=True)
    parser.add_argument("--op-name", required=True)
    parser.add_argument("--fragment-name", required=True)
    parser.add_argument(
        "--fragment-kind",
        choices=("existing-fragment", "synthetic-fragment"),
        required=True,
    )
    parser.add_argument(
        "--kernel-style",
        choices=("asc-single-file", "split-main-kernel"),
        required=True,
    )
    parser.add_argument("--inputs", action="append", required=True)
    parser.add_argument("--outputs", action="append", required=True)
    parser.add_argument("--smoke-case", required=True)
    parser.add_argument("--target-case", required=True)
    args = parser.parse_args()

    skill_root = Path(__file__).resolve().parents[1]
    templates_root = skill_root / "assets" / "templates"
    fragment_root = Path(args.output_root) / args.fragment_name

    smoke_case = json.loads(args.smoke_case)
    target_case = json.loads(args.target_case)
    context = {
        "op_name": args.op_name,
        "fragment_name": args.fragment_name,
        "fragment_kind": args.fragment_kind,
        "kernel_style": args.kernel_style,
        "inputs": [parse_tensor(item) for item in args.inputs],
        "outputs": [parse_tensor(item) for item in args.outputs],
        "smoke_case": smoke_case,
        "target_case": target_case,
        "smoke_case_id": smoke_case["case_id"],
        "target_case_id": target_case["case_id"],
        "kernel_build_source": f"\n  {args.fragment_name}_kernel.cpp"
        if args.kernel_style == "split-main-kernel"
        else "",
        "main_extra_include": f'#include "{args.fragment_name}.asc"'
        if args.kernel_style == "asc-single-file"
        else "",
        "kernel_forward_decl": (
            f"std::string {args.fragment_name}_kernel_runtime_tag();"
            if args.kernel_style == "split-main-kernel"
            else ""
        ),
        "runtime_tag_expr": (
            f'{args.fragment_name}_kernel_runtime_tag()'
            if args.kernel_style == "split-main-kernel"
            else '"asc-single-file"'
        ),
    }

    files = {
        "CMakeLists.txt": "CMakeLists.txt.j2",
        "build.sh": "build.sh.j2",
        "main.cpp": "main.cpp.j2",
        "data_utils.h": "data_utils.h.j2",
        "scripts/gen_data.py": "gen_data.py.j2",
        "scripts/verify_result.py": "verify_result.py.j2",
        "validation_report.md": "validation_report.md.j2",
        "unit_manifest.json": "unit_manifest.json.j2",
        "case_registry.json": "case_registry.json.j2",
        "cases/smoke.json": "cases/smoke.json.j2",
        "cases/target.json": "cases/target.json.j2",
    }
    for relative_path, template_name in files.items():
        output_path = fragment_root / relative_path
        write_file(output_path, render_text(templates_root / template_name, context))
        if output_path.name in {"build.sh", "gen_data.py", "verify_result.py"}:
            mark_executable(output_path)

    if args.kernel_style == "split-main-kernel":
        write_file(
            fragment_root / f"{args.fragment_name}_kernel.cpp",
            render_text(templates_root / "kernel.cpp.j2", context),
        )
    else:
        write_file(
            fragment_root / f"{args.fragment_name}.asc",
            render_text(templates_root / "kernel.asc.j2", context),
        )

    (fragment_root / "input").mkdir(parents=True, exist_ok=True)
    (fragment_root / "output").mkdir(parents=True, exist_ok=True)
    print(fragment_root)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
