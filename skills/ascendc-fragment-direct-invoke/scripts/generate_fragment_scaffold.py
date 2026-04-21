#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re


REQUIRED_CASE_FIELDS = ("case_id", "shape", "seed", "dtype", "layout", "tolerances")


def parse_tensor(spec: str) -> dict[str, str]:
    name, dtype, layout = spec.split(":", 2)
    return {"name": name, "dtype": dtype, "layout": layout}


def sanitize_identifier(name: str) -> str:
    identifier = re.sub(r"\W+", "_", name)
    if not identifier:
        return "tensor"
    if identifier[0].isdigit():
        return f"tensor_{identifier}"
    return identifier


def validate_case(label: str, case: dict[str, object]) -> None:
    missing = [field for field in REQUIRED_CASE_FIELDS if field not in case]
    if missing:
        raise ValueError(f"{label} missing required case fields: {', '.join(missing)}")
    if not isinstance(case["shape"], dict) or not case["shape"]:
        raise ValueError(f"{label} shape must be a non-empty object")
    if not isinstance(case["tolerances"], dict) or not case["tolerances"]:
        raise ValueError(f"{label} tolerances must be a non-empty object")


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


def build_cpp_blocks(fragment_name: str, inputs: list[dict[str, str]], outputs: list[dict[str, str]]) -> dict[str, str]:
    input_reads: list[str] = []
    payload_terms: list[str] = []
    output_writes: list[str] = []
    for tensor in inputs:
        var_name = sanitize_identifier(tensor["name"])
        input_reads.append(
            f'        const std::string input_{var_name} = ReadTextFile("input/{tensor["name"]}.txt");'
        )
        payload_terms.append(f'            std::string("{tensor["name"]}=") + input_{var_name}')
    for tensor in outputs:
        output_writes.append(
            f'        WriteTextFile("output/{tensor["name"]}.txt", '
            f'{fragment_name}_kernel_render_output("{tensor["name"]}", combined_payload));'
        )
    return {
        "kernel_render_decl": (
            f"std::string {fragment_name}_kernel_render_output("
            "const std::string& output_name, const std::string& combined_payload);"
        ),
        "input_read_block": "\n".join(input_reads),
        "combined_payload_terms": ",\n".join(payload_terms),
        "output_write_block": "\n".join(output_writes),
    }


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
    validate_case("smoke_case", smoke_case)
    validate_case("target_case", target_case)
    inputs = [parse_tensor(item) for item in args.inputs]
    outputs = [parse_tensor(item) for item in args.outputs]
    context = {
        "op_name": args.op_name,
        "fragment_name": args.fragment_name,
        "fragment_kind": args.fragment_kind,
        "kernel_style": args.kernel_style,
        "inputs": inputs,
        "outputs": outputs,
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
    }
    context.update(build_cpp_blocks(args.fragment_name, inputs, outputs))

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
