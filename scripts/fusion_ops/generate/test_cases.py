#!/usr/bin/env python3
"""Pattern-aware test case generator.

Generates comprehensive test cases based on operator pattern_type.
Reads spec.json and produces test_cases.json with infershape, tiling, and optest cases.

Usage:
    python scripts/generate/test_cases.py --spec output/<op>/spec.json --output output/<op>/test_cases.json
"""

import argparse
import json
import itertools
import math
from pathlib import Path
from typing import List, Dict, Any


# ──────────────────────────────────────────────────────────────────
# Shape strategies by pattern_type
# ──────────────────────────────────────────────────────────────────

ELEMENTWISE_SHAPES = {
    "standard": [
        {"name": "scalar", "shape": [1], "tag": "smoke"},
        {"name": "small_1d", "shape": [64], "tag": "smoke"},
        {"name": "medium_1d", "shape": [1024], "tag": "smoke"},
        {"name": "large_1d", "shape": [65536], "tag": "full"},
        {"name": "small_2d", "shape": [4, 16], "tag": "smoke"},
        {"name": "medium_2d", "shape": [32, 256], "tag": "full"},
        {"name": "large_2d", "shape": [128, 4096], "tag": "full"},
        {"name": "small_3d", "shape": [2, 4, 16], "tag": "full"},
        {"name": "medium_3d", "shape": [4, 32, 256], "tag": "full"},
        {"name": "small_4d", "shape": [2, 3, 4, 16], "tag": "full"},
        {"name": "medium_4d", "shape": [2, 8, 32, 64], "tag": "full"},
    ],
    "edge": [
        {"name": "single_element", "shape": [1], "tag": "edge"},
        {"name": "align_boundary_32", "shape": [32], "tag": "edge"},
        {"name": "align_boundary_256", "shape": [256], "tag": "edge"},
        {"name": "non_aligned_33", "shape": [33], "tag": "edge"},
        {"name": "non_aligned_257", "shape": [257], "tag": "edge"},
        {"name": "power_of_2", "shape": [512], "tag": "edge"},
    ],
    "negative": [
        {"name": "empty_tensor", "shape": [0], "tag": "negative", "expect_fail": True},
    ],
}

BROADCAST_SHAPES = {
    "standard": [
        {"name": "same_shape", "shapes": {"x": [32, 64], "y": [32, 64]}, "tag": "smoke"},
        {"name": "scalar_tensor", "shapes": {"x": [1], "y": [32, 64]}, "tag": "smoke"},
        {"name": "row_broadcast", "shapes": {"x": [1, 64], "y": [32, 64]}, "tag": "smoke"},
        {"name": "col_broadcast", "shapes": {"x": [32, 1], "y": [32, 64]}, "tag": "smoke"},
        {"name": "mutual_broadcast", "shapes": {"x": [1, 64], "y": [32, 1]}, "tag": "full"},
        {"name": "3d_broadcast", "shapes": {"x": [1, 32, 64], "y": [4, 1, 64]}, "tag": "full"},
        {"name": "4d_broadcast", "shapes": {"x": [2, 1, 32, 64], "y": [1, 3, 1, 64]}, "tag": "full"},
        {"name": "large_broadcast", "shapes": {"x": [1, 4096], "y": [128, 4096]}, "tag": "full"},
    ],
    "edge": [
        {"name": "scalar_scalar", "shapes": {"x": [1], "y": [1]}, "tag": "edge"},
        {"name": "high_dim_broadcast", "shapes": {"x": [2, 1, 1, 64], "y": [1, 3, 32, 1]}, "tag": "edge"},
    ],
    "negative": [
        {"name": "incompatible_shapes", "shapes": {"x": [3, 4], "y": [5, 4]}, "tag": "negative", "expect_fail": True},
    ],
}

REDUCTION_SHAPES = {
    "standard": [
        {"name": "reduce_1d", "shape": [1024], "axes": [0], "keepdim": False, "tag": "smoke"},
        {"name": "reduce_2d_axis0", "shape": [32, 256], "axes": [0], "keepdim": False, "tag": "smoke"},
        {"name": "reduce_2d_axis1", "shape": [32, 256], "axes": [1], "keepdim": False, "tag": "smoke"},
        {"name": "reduce_2d_keepdim", "shape": [32, 256], "axes": [1], "keepdim": True, "tag": "smoke"},
        {"name": "reduce_3d_axis0", "shape": [4, 32, 64], "axes": [0], "keepdim": False, "tag": "full"},
        {"name": "reduce_3d_axis1", "shape": [4, 32, 64], "axes": [1], "keepdim": False, "tag": "full"},
        {"name": "reduce_3d_axis2", "shape": [4, 32, 64], "axes": [2], "keepdim": False, "tag": "full"},
        {"name": "reduce_3d_multi_axes", "shape": [4, 32, 64], "axes": [0, 2], "keepdim": False, "tag": "full"},
        {"name": "reduce_all", "shape": [4, 32, 64], "axes": [0, 1, 2], "keepdim": False, "tag": "full"},
        {"name": "reduce_4d", "shape": [2, 4, 8, 16], "axes": [2], "keepdim": True, "tag": "full"},
    ],
    "edge": [
        {"name": "single_row", "shape": [1, 256], "axes": [1], "keepdim": False, "tag": "edge"},
        {"name": "single_col", "shape": [256, 1], "axes": [0], "keepdim": False, "tag": "edge"},
        {"name": "ub_boundary", "shape": [32, 8192], "axes": [1], "keepdim": False, "tag": "edge"},
    ],
    "negative": [
        {"name": "invalid_axis", "shape": [32, 64], "axes": [3], "keepdim": False, "tag": "negative", "expect_fail": True},
    ],
}

NORMALIZATION_SHAPES = {
    "standard": [
        {"name": "small_hidden", "shape": [4, 64], "tag": "smoke"},
        {"name": "medium_hidden", "shape": [8, 256], "tag": "smoke"},
        {"name": "large_hidden", "shape": [4, 1024], "tag": "smoke"},
        {"name": "bert_base", "shape": [16, 768], "tag": "full"},
        {"name": "bert_large", "shape": [8, 1024], "tag": "full"},
        {"name": "gpt2", "shape": [4, 1600], "tag": "full"},
        {"name": "llama_7b", "shape": [2, 4096], "tag": "full"},
        {"name": "batch_3d", "shape": [2, 16, 256], "tag": "full"},
        {"name": "batch_4d", "shape": [2, 4, 16, 64], "tag": "full"},
    ],
    "edge": [
        {"name": "tiny_hidden", "shape": [1, 8], "tag": "edge"},
        {"name": "hidden_lt_256", "shape": [32, 128], "tag": "edge"},
        {"name": "single_batch", "shape": [1, 256], "tag": "edge"},
    ],
}

LOSS_SHAPES = {
    "standard": [
        {"name": "small_none", "shape": [32, 10], "reduction": "none", "tag": "smoke"},
        {"name": "small_mean", "shape": [32, 10], "reduction": "mean", "tag": "smoke"},
        {"name": "small_sum", "shape": [32, 10], "reduction": "sum", "tag": "smoke"},
        {"name": "medium_none", "shape": [128, 100], "reduction": "none", "tag": "full"},
        {"name": "medium_mean", "shape": [128, 100], "reduction": "mean", "tag": "full"},
        {"name": "large_mean", "shape": [512, 1000], "reduction": "mean", "tag": "full"},
        {"name": "binary", "shape": [64, 2], "reduction": "mean", "tag": "full"},
        {"name": "multi_class", "shape": [32, 50], "reduction": "mean", "tag": "full"},
    ],
    "edge": [
        {"name": "single_sample", "shape": [1, 10], "reduction": "mean", "tag": "edge"},
        {"name": "single_class", "shape": [32, 1], "reduction": "mean", "tag": "edge"},
    ],
}

# Pattern to shape strategy mapping
PATTERN_SHAPES = {
    "elementwise": ELEMENTWISE_SHAPES,
    "activation": ELEMENTWISE_SHAPES,  # Same as elementwise
    "conversion": ELEMENTWISE_SHAPES,
    "comparison": ELEMENTWISE_SHAPES,
    "broadcast": BROADCAST_SHAPES,
    "reduction": REDUCTION_SHAPES,
    "normalization": NORMALIZATION_SHAPES,
    "loss": LOSS_SHAPES,
}


# ──────────────────────────────────────────────────────────────────
# Dtype strategies
# ──────────────────────────────────────────────────────────────────

DTYPE_MAP = {
    "fp16": "float16",
    "fp32": "float32",
    "bf16": "bfloat16",
    "int8": "int8",
    "int16": "int16",
    "int32": "int32",
    "int64": "int64",
    "uint8": "uint8",
}

# Unsupported dtypes for negative tests
NEGATIVE_DTYPES = {
    "fp16": ["int8", "uint8"],
    "fp32": ["int8"],
    "bf16": ["int8", "uint8"],
}


# ──────────────────────────────────────────────────────────────────
# Test case generation
# ──────────────────────────────────────────────────────────────────

def load_spec(spec_path: str) -> dict:
    with open(spec_path) as f:
        return json.load(f)


def _compute_output_shape(input_shape: list, spec: dict, case: dict = None) -> list:
    """Compute expected output shape based on operator semantics."""
    constraint = spec.get("shape_constraint", "elementwise")

    if constraint == "elementwise":
        return input_shape[:]
    elif constraint == "reduction":
        axes = case.get("axes", [-1]) if case else [-1]
        keepdim = case.get("keepdim", False) if case else False
        out = list(input_shape)
        for ax in sorted(axes, reverse=True):
            if ax < 0:
                ax = len(out) + ax
            if 0 <= ax < len(out):
                if keepdim:
                    out[ax] = 1
                else:
                    out.pop(ax)
        return out if out else [1]
    elif constraint == "broadcast":
        # For broadcast ops, output shape is the broadcast result
        return input_shape[:]  # Simplified; real broadcast handled separately
    elif constraint == "normalization":
        return input_shape[:]  # Output same shape
    elif constraint == "loss":
        reduction = case.get("reduction", "mean") if case else "mean"
        if reduction == "none":
            return input_shape[:]
        else:
            return [1]  # scalar

    return input_shape[:]


def generate_infershape_cases(spec: dict, shape_cases: list) -> List[Dict]:
    """Generate InferShape test cases."""
    cases = []
    num_inputs = len(spec.get("inputs", [{"name": "x"}]))
    num_outputs = len(spec.get("outputs", [{"name": "y"}]))
    pattern = spec.get("pattern_type", "elementwise")

    for sc in shape_cases:
        if sc.get("expect_fail"):
            # Negative case: expect InferShape to reject
            if "shapes" in sc:
                # broadcast pattern with named shapes
                input_shapes = [sc["shapes"].get(f"x", sc["shapes"].get(inp["name"], [1]))
                               for inp in spec.get("inputs", [{"name": "x"}])]
            else:
                input_shapes = [sc["shape"]] * num_inputs

            cases.append({
                "name": f"infershape_{sc['name']}",
                "tag": sc["tag"],
                "input_shapes": input_shapes,
                "input_dtypes": [spec.get("dtypes", ["fp32"])[0]] * num_inputs,
                "expect_success": False,
            })
        else:
            for dtype in spec.get("dtypes", ["fp32"]):
                if "shapes" in sc:
                    # broadcast pattern
                    inputs_list = list(spec.get("inputs", [{"name": "x"}, {"name": "y"}]))
                    input_shapes = []
                    for inp in inputs_list:
                        name = inp.get("name", "x")
                        input_shapes.append(sc["shapes"].get(name, sc["shapes"].get("x", [1])))
                    output_shapes = [input_shapes[0]] * num_outputs  # Simplified
                else:
                    input_shapes = [sc["shape"]] * num_inputs
                    output_shapes = [_compute_output_shape(sc["shape"], spec, sc)] * num_outputs

                cases.append({
                    "name": f"infershape_{sc['name']}_{dtype}",
                    "tag": sc["tag"],
                    "input_shapes": input_shapes,
                    "output_shapes": output_shapes,
                    "input_dtypes": [dtype] * num_inputs,
                    "output_dtypes": [dtype] * num_outputs,
                    "expect_success": True,
                })

    return cases


def generate_tiling_cases(spec: dict, shape_cases: list) -> List[Dict]:
    """Generate Tiling test cases (focus on different data sizes and UB fit)."""
    cases = []
    num_inputs = len(spec.get("inputs", [{"name": "x"}]))

    for sc in shape_cases:
        if sc.get("expect_fail"):
            continue

        shape = sc.get("shape", [64])
        if "shapes" in sc:
            shape = list(sc["shapes"].values())[0]

        # Calculate total elements
        total_elements = 1
        for d in shape:
            total_elements *= d

        for dtype in spec.get("dtypes", ["fp32"])[:2]:  # Limit dtypes for tiling
            cases.append({
                "name": f"tiling_{sc['name']}_{dtype}",
                "tag": sc["tag"],
                "input_shapes": [shape] * num_inputs if "shapes" not in sc else
                                [sc["shapes"].get(inp.get("name", "x"), shape)
                                 for inp in spec.get("inputs", [{"name": "x"}])],
                "dtype": dtype,
                "total_elements": total_elements,
            })

    return cases


def generate_optest_cases(spec: dict, shape_cases: list) -> List[Dict]:
    """Generate optest functional test cases."""
    cases = []
    num_inputs = len(spec.get("inputs", [{"name": "x"}]))
    num_outputs = len(spec.get("outputs", [{"name": "y"}]))

    for sc in shape_cases:
        if sc.get("expect_fail"):
            continue

        for dtype in spec.get("dtypes", ["fp32"]):
            np_dtype = DTYPE_MAP.get(dtype, dtype)

            if "shapes" in sc:
                input_shapes = list(sc["shapes"].values())[:num_inputs]
                while len(input_shapes) < num_inputs:
                    input_shapes.append(input_shapes[-1])
                output_shapes = [input_shapes[0]] * num_outputs  # Simplified
            else:
                input_shapes = [sc["shape"]] * num_inputs
                output_shapes = [_compute_output_shape(sc["shape"], spec, sc)] * num_outputs

            cases.append({
                "name": f"{dtype}_{sc['name']}",
                "tag": sc["tag"],
                "dtypes": [np_dtype] * num_inputs,
                "shapes": {
                    "inputs": input_shapes,
                    "outputs": output_shapes,
                },
            })

    return cases


def generate_dtype_negative_cases(spec: dict) -> List[Dict]:
    """Generate negative test cases for unsupported dtypes."""
    cases = []
    supported = set(spec.get("dtypes", []))
    num_inputs = len(spec.get("inputs", [{"name": "x"}]))

    all_dtypes = {"fp16", "fp32", "bf16", "int8", "int16", "int32"}
    unsupported = all_dtypes - supported

    for dtype in list(unsupported)[:2]:  # Max 2 negative dtype tests
        cases.append({
            "name": f"infershape_unsupported_{dtype}",
            "tag": "negative",
            "input_shapes": [[32, 64]] * num_inputs,
            "input_dtypes": [dtype] * num_inputs,
            "expect_success": False,
        })

    return cases


def generate_test_cases(spec: dict) -> Dict[str, Any]:
    """Generate all test cases for an operator.

    Returns a dict with infershape_cases, tiling_cases, optest_cases, and quality metrics.
    """
    pattern = spec.get("pattern_type", "elementwise")
    shapes_config = PATTERN_SHAPES.get(pattern, ELEMENTWISE_SHAPES)

    # Gather all shape cases
    all_shape_cases = []
    for category in ["standard", "edge", "negative"]:
        all_shape_cases.extend(shapes_config.get(category, []))

    # Generate test suites
    infershape_cases = generate_infershape_cases(spec, all_shape_cases)
    tiling_cases = generate_tiling_cases(spec, all_shape_cases)
    optest_cases = generate_optest_cases(spec, all_shape_cases)

    # Add dtype negative cases
    dtype_neg = generate_dtype_negative_cases(spec)
    infershape_cases.extend(dtype_neg)

    # Quality metrics
    total_cases = len(infershape_cases) + len(tiling_cases) + len(optest_cases)
    has_edge = any(c.get("tag") == "edge" for c in infershape_cases + tiling_cases + optest_cases)
    has_negative = any(c.get("tag") == "negative" for c in infershape_cases + tiling_cases + optest_cases)

    supported_dtypes = set(spec.get("dtypes", []))
    tested_dtypes = set()
    for c in infershape_cases:
        for dt in c.get("input_dtypes", []):
            tested_dtypes.add(dt)
    dtype_coverage = len(tested_dtypes & supported_dtypes) / max(len(supported_dtypes), 1)

    return {
        "op_name": spec.get("op_name", "unknown"),
        "pattern_type": pattern,
        "infershape_cases": infershape_cases,
        "tiling_cases": tiling_cases,
        "optest_cases": optest_cases,
        "quality": {
            "total_cases": total_cases,
            "infershape_count": len(infershape_cases),
            "tiling_count": len(tiling_cases),
            "optest_count": len(optest_cases),
            "has_edge_cases": has_edge,
            "has_negative_tests": has_negative,
            "dtype_coverage": round(dtype_coverage, 2),
            "meets_minimum": total_cases >= 15 and dtype_coverage >= 0.8,
        },
    }


def main():
    parser = argparse.ArgumentParser(description="Generate pattern-aware test cases")
    parser.add_argument("--spec", required=True, help="Path to spec.json")
    parser.add_argument("--output", required=True, help="Output path for test_cases.json")
    parser.add_argument("--tags", nargs="*", default=None,
                        help="Filter by tags (smoke, full, edge, negative)")
    args = parser.parse_args()

    spec = load_spec(args.spec)
    result = generate_test_cases(spec)

    # Optional tag filter
    if args.tags:
        tags = set(args.tags)
        for key in ["infershape_cases", "tiling_cases", "optest_cases"]:
            result[key] = [c for c in result[key] if c.get("tag") in tags]
        # Recompute quality
        total = sum(len(result[k]) for k in ["infershape_cases", "tiling_cases", "optest_cases"])
        result["quality"]["total_cases"] = total
        result["quality"]["infershape_count"] = len(result["infershape_cases"])
        result["quality"]["tiling_count"] = len(result["tiling_cases"])
        result["quality"]["optest_count"] = len(result["optest_cases"])

    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w") as f:
        json.dump(result, f, indent=2, ensure_ascii=False)

    q = result["quality"]
    print(f"Generated test cases for: {result['op_name']} ({result['pattern_type']})")
    print(f"  InferShape: {q['infershape_count']}")
    print(f"  Tiling:     {q['tiling_count']}")
    print(f"  Optest:     {q['optest_count']}")
    print(f"  Total:      {q['total_cases']}")
    print(f"  Edge cases: {'yes' if q['has_edge_cases'] else 'no'}")
    print(f"  Negative:   {'yes' if q['has_negative_tests'] else 'no'}")
    print(f"  Dtype coverage: {q['dtype_coverage']}")
    print(f"  Meets minimum: {'YES' if q['meets_minimum'] else 'NO'}")


if __name__ == "__main__":
    main()
