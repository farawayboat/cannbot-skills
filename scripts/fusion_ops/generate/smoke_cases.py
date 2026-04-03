#!/usr/bin/env python3
"""Generate TTK-compatible op_api smoke test CSV from spec.json.

Produces 3-5 cases per dtype covering key shape patterns for quick end-to-end
validation before full precision testing.

Output CSV uses op_api mode (has api_name column) compatible with
precision_test.py::_is_op_api_csv().

Usage:
    python scripts/generate/smoke_cases.py --spec output/inv/spec.json --output output/inv/smoke_testcases.csv
"""

import argparse
import csv
import json
import sys
from pathlib import Path

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

# Shape templates for smoke cases (name_suffix, shape_tuple, purpose)
SMOKE_SHAPES = [
    ("small",     (64,),      "per-dtype sanity"),
    ("2d",        (32, 128),  "multi-dim"),
    ("unaligned", (33, 17),   "non-aligned tiling"),
    ("large",     (65536,),   "multi-block"),
    ("scalar",    (1,),       "boundary"),
]

# Precision tolerances per dtype (rtol, atol)
PRECISION_TOLERANCES = {
    "fp16":  ((0.001, 0.001),),
    "bf16":  ((0.01, 0.01),),
    "fp32":  ((0.0001, 0.0001),),
    "fp64":  ((0.00001, 0.00001),),
    "int8":  ((0, 0),),
    "int16": ((0, 0),),
    "int32": ((0, 0),),
    "int64": ((0, 0),),
    "uint8": ((0, 0),),
    "bool":  ((0, 0),),
}

# TTK tensor dtype name mapping (spec key → TTK dtype string)
TTK_DTYPE_MAP = {
    "fp16": "float16",
    "bf16": "bfloat16",
    "fp32": "float32",
    "fp64": "float64",
    "int8": "int8",
    "int16": "int16",
    "int32": "int32",
    "int64": "int64",
    "uint8": "uint8",
    "bool": "bool",
}


def _to_class_name(op_name: str) -> str:
    """Convert snake_case to PascalCase."""
    return "".join(word.capitalize() for word in op_name.split("_"))


def load_spec(spec_path: str) -> dict:
    with open(spec_path) as f:
        return json.load(f)


def _build_tensor_view_shapes(shape: tuple, num_inputs: int, num_outputs: int) -> str:
    """Build tensor_view_shapes string for op_api CSV.

    Format: "((shape), (shape), ...)" — num_inputs input shapes + num_outputs output shapes.
    For elementwise ops, all shapes are identical.
    """
    shape_str = f"({', '.join(str(d) for d in shape)},)" if len(shape) == 1 else f"({', '.join(str(d) for d in shape)})"
    parts = [shape_str] * (num_inputs + num_outputs)
    return f"({', '.join(parts)})"


def _build_tensor_dtypes(ttk_dtype: str, num_tensors: int) -> str:
    """Build tensor_dtypes string: "('float16', 'float16')" for all tensors."""
    parts = [f"'{ttk_dtype}'"] * num_tensors
    return f"({', '.join(parts)})"


def _build_precision_tolerances(dtype_key: str, num_outputs: int) -> str:
    """Build precision_tolerances string for the given dtype."""
    tol = PRECISION_TOLERANCES.get(dtype_key, ((0.001, 0.001),))
    # Each output gets one tolerance tuple
    parts = [f"({tol[0][0]},{tol[0][1]})"] * num_outputs
    return f"({', '.join(parts)},)"


def generate_smoke_csv(spec: dict) -> list:
    """Generate smoke test case rows as list of dicts.

    Returns list of row dicts with CSV column keys.
    """
    op_name = spec["op_name"]
    class_name = spec.get("class_name") or _to_class_name(op_name)
    api_name = f"aclnn{class_name}"
    dtypes = spec.get("dtypes", ["fp16", "fp32"])
    inputs = spec.get("inputs", [{"name": "x"}])
    outputs = spec.get("outputs", [{"name": "y"}])
    num_inputs = len(inputs)
    num_outputs = len(outputs)
    num_tensors = num_inputs + num_outputs

    rows = []
    for dtype_key in dtypes:
        ttk_dtype = TTK_DTYPE_MAP.get(dtype_key, dtype_key)
        for suffix, shape, _purpose in SMOKE_SHAPES:
            testcase_name = f"{op_name}_smoke_{dtype_key}_{suffix}"

            row = {
                "testcase_name": testcase_name,
                "api_name": api_name,
                "tensor_view_shapes": _build_tensor_view_shapes(shape, num_inputs, num_outputs),
                "tensor_dtypes": _build_tensor_dtypes(ttk_dtype, num_tensors),
                "precision_tolerances": _build_precision_tolerances(dtype_key, num_outputs),
                "absolute_precision": "0",
            }
            rows.append(row)

    return rows


def write_csv(rows: list, output_path: Path):
    """Write rows to CSV file."""
    if not rows:
        return

    fieldnames = ["testcase_name", "api_name", "tensor_view_shapes",
                  "tensor_dtypes", "precision_tolerances", "absolute_precision"]

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(
        description="Generate TTK-compatible op_api smoke test CSV from spec.json"
    )
    parser.add_argument("--spec", required=True, help="Path to spec.json")
    parser.add_argument("--output", required=True, help="Output path for smoke CSV")

    args = parser.parse_args()

    if not Path(args.spec).exists():
        print(f"Error: spec.json not found: {args.spec}", file=sys.stderr)
        sys.exit(1)

    spec = load_spec(args.spec)
    rows = generate_smoke_csv(spec)

    output_path = Path(args.output)
    write_csv(rows, output_path)

    print(f"Generated smoke test CSV: {output_path}")
    print(f"  Operator: {spec['op_name']}")
    print(f"  Cases: {len(rows)}")
    print(f"  Dtypes: {spec.get('dtypes', [])}")
    print(f"  Shapes: {[s[0] for s in SMOKE_SHAPES]}")


if __name__ == "__main__":
    main()
