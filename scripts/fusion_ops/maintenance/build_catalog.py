#!/usr/bin/env python3
"""
build_catalog.py — Parse _def.cpp files from ops-* repos and generate operator_catalog.json.

Scans ops-math, ops-nn, ops-cv, ops-transformer for *_def.cpp files, extracts operator
metadata (inputs, outputs, attributes, dtypes, kernel file, associated files), and writes
a structured JSON catalog for lightweight operator discovery.
"""

import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

from scripts.fusion_ops.config import cfg

# Workspace root containing ops-* repos
WORKSPACE = cfg.workspace_root
REPOS = ["ops-math", "ops-nn", "ops-cv", "ops-transformer"]
OUTPUT_FILE = cfg.project_root / "docs" / "operator_catalog.json"


def pascal_to_snake(name: str) -> str:
    """Convert PascalCase to snake_case.

    Handles tricky cases like:
      Conv2DV2 -> conv2d_v2  (not conv2_dv2)
      ExtendConv2D -> extend_conv2d  (not extend_conv2_d)
      LeakyRelu -> leaky_relu
      FlashAttentionScore -> flash_attention_score
      NMSWithMask -> nms_with_mask
    """
    # Step 1: Insert underscore between lowercase/digit and uppercase: "a|2" + "A" -> "a_A" / "2_A"
    # But NOT between digit and uppercase that forms a known abbreviation like "2D", "3D"
    # Strategy: handle digit+uppercase specially
    s = re.sub(r'([a-z])([A-Z])', r'\1_\2', name)
    # Step 2: Between digit and uppercase, only split if not followed by lowercase (i.e. "2D" stays, "2V" splits)
    # "2D" -> keep, "2DV" -> "2D_V", "3DV" -> "3D_V"
    s = re.sub(r'(\d[A-Z])([A-Z][a-z])', r'\1_\2', s)
    # Step 3: Between consecutive uppercase letters where the last is followed by lowercase
    # "NMS" + "With" -> "NMS_With", but not within "2DV" -> already handled
    s = re.sub(r'([A-Z]+)([A-Z][a-z])', r'\1_\2', s)
    # Step 4: Split digit from following uppercase that starts a new word
    # "2D_V2" is fine, but "Conv2_DV2" needs fixing -> actually let's handle "digit + uppercase not followed by digit/lowercase"
    # "3DV2" should be "3D_V2", "2DV2" should be "2D_V2"
    # After step 2, "Conv2DV2" -> "Conv2D_V2" which is correct
    # But "2D" alone at end: "ExtendConv2D" -> step1: "Extend_Conv2D" -> step2: no match -> step3: no match
    # Need: split between lowercase and digit only when digit starts abbreviation? No, just keep digit+uppercase together.
    # Actually the remaining issue is ([a-z])(\d) which we DON'T want to split (conv2d should stay),
    # and (\d)([A-Z]) which we want to split ONLY when it's a new word.
    # Let's try: split between a digit and an uppercase letter, UNLESS the uppercase is part of "D" dimension suffix
    # Simpler approach: split (\d)([A-Z]) when [A-Z] is NOT followed by a digit or end-of-string dimension letter
    # Actually after steps 1-3 on "Conv2DV2": "Conv_2DV_2" ... no that's wrong too.

    # Let me rethink. Apply all at once on original:
    # Restart with a different strategy.
    s = name
    # Insert _ between: lowercase letter and uppercase letter
    s = re.sub(r'([a-z])([A-Z])', r'\1_\2', s)
    # Insert _ between: a dimension pattern (digit+D) and a following uppercase
    # e.g. "2DV2" -> "2D_V2", "2DBackprop" -> "2D_Backprop"
    s = re.sub(r'(\d[A-Z])([A-Z])', r'\1_\2', s)
    # Insert _ between: run of uppercase and uppercase+lowercase (standard camel split)
    # e.g. "NMS_With" already handled, "FFN" stays
    s = re.sub(r'([A-Z]{2,})([A-Z][a-z])', r'\1_\2', s)
    return s.lower()


# Mapping from ge::DT_* to short dtype names
DTYPE_MAP = {
    "DT_FLOAT": "fp32",
    "DT_FLOAT16": "fp16",
    "DT_BF16": "bf16",
    "DT_INT8": "int8",
    "DT_INT16": "int16",
    "DT_INT32": "int32",
    "DT_INT64": "int64",
    "DT_UINT8": "uint8",
    "DT_UINT16": "uint16",
    "DT_UINT32": "uint32",
    "DT_UINT64": "uint64",
    "DT_BOOL": "bool",
    "DT_DOUBLE": "fp64",
    "DT_COMPLEX64": "complex64",
    "DT_COMPLEX128": "complex128",
    "DT_INT4": "int4",
    "DT_UINT1": "uint1",
    "DT_UINT2": "uint2",
    "DT_INT2": "int2",
    "DT_BF8": "bf8",
    "DT_FP8_E4M3": "fp8_e4m3",
    "DT_FP8_E5M2": "fp8_e5m2",
    "DT_FLOAT8_E4M3FN": "fp8_e4m3fn",
    "DT_FLOAT8_E5M2": "fp8_e5m2",
    "DT_FLOAT8_E8M0": "fp8_e8m0",
    "DT_HIFLOAT8": "hifloat8",
    "DT_MAX": None,  # placeholder, skip
}


def normalize_dtype(dt_str: str) -> str | None:
    """Convert ge::DT_FLOAT16 -> 'fp16', etc."""
    dt_str = dt_str.strip()
    # Remove ge:: prefix
    if dt_str.startswith("ge::"):
        dt_str = dt_str[4:]
    if dt_str in DTYPE_MAP:
        return DTYPE_MAP[dt_str]  # May return None for DT_MAX
    # Fallback: strip DT_ prefix and lowercase
    if dt_str.startswith("DT_"):
        return dt_str[3:].lower()
    return None


def extract_class_name(content: str) -> str | None:
    """Extract class name from OP_ADD(ClassName)."""
    m = re.search(r'OP_ADD\((\w+)\)', content)
    return m.group(1) if m else None


def resolve_static_dtypes(content: str) -> dict[str, list[str]]:
    """Find static DataType vectors/maps defined at file scope and return name->dtypes mapping.

    Handles two patterns:
    1. static const std::vector<ge::DataType> varName = {ge::DT_X, ...};
    2. static const std::map<std::string, std::vector<ge::DataType>> varName = {
           {"ascend950", {ge::DT_X, ...}}
       };
    """
    results = {}

    # Pattern 1: vector<ge::DataType>
    vec_pattern = re.compile(
        r'static\s+const\s+std::vector<ge::DataType>\s+(\w+)\s*=\s*\{([^}]+)\}',
        re.DOTALL
    )
    for m in vec_pattern.finditer(content):
        var_name = m.group(1)
        dtype_str = m.group(2)
        dtypes = _extract_unique_dtypes(dtype_str)
        results[var_name] = dtypes

    # Pattern 2: map<std::string, std::vector<ge::DataType>>
    # Grab the entire map definition (may have nested braces)
    map_pattern = re.compile(
        r'static\s+const\s+std::map<std::string,\s*std::vector<ge::DataType>>\s+(\w+)\s*=\s*\{',
        re.DOTALL
    )
    for m in map_pattern.finditer(content):
        var_name = m.group(1)
        # Find matching closing brace for the outer map
        start = m.end()
        depth = 1
        pos = start
        while pos < len(content) and depth > 0:
            if content[pos] == '{':
                depth += 1
            elif content[pos] == '}':
                depth -= 1
            pos += 1
        map_body = content[start:pos - 1]
        # Extract all dtypes from the entire map body (all hardware variants)
        dtypes = _extract_unique_dtypes(map_body)
        results[var_name] = dtypes

    return results


def _extract_unique_dtypes(text: str) -> list[str]:
    """Extract deduplicated dtype list from text containing ge::DT_* tokens."""
    dtypes = []
    for dt in re.findall(r'ge::(DT_\w+)', text):
        short = normalize_dtype(dt)
        if short and short not in dtypes:
            dtypes.append(short)
    return dtypes


def extract_inline_dtypes(dtype_expr: str) -> list[str]:
    """Extract dtype list from a DataType({...}) expression content."""
    dtypes = []
    for dt in re.findall(r'ge::(DT_\w+)', dtype_expr):
        short = normalize_dtype(dt)
        if short and short not in dtypes:
            dtypes.append(short)
    return dtypes


def parse_inputs_outputs(content: str, static_dtypes: dict) -> tuple[list[dict], list[dict], list[str]]:
    """Parse Input/Output definitions. Returns (inputs, outputs, all_dtypes)."""
    inputs = []
    outputs = []
    all_dtypes = set()

    # We need to handle multi-line chained calls. First, collapse the content to make
    # each this->Input(...) or this->Output(...) chain a single logical line.
    # Strategy: find each this->Input or this->Output and capture until the next
    # this-> or Attr or OpAICoreConfig or closing brace.

    # Remove comments
    clean = re.sub(r'//[^\n]*', '', content)
    clean = re.sub(r'/\*.*?\*/', '', clean, flags=re.DOTALL)

    for kind, store in [("Input", inputs), ("Output", outputs)]:
        # Find all this->Input("name") or this->Output("name") blocks
        pattern = re.compile(
            rf'this->{kind}\("(\w+)"\)(.*?)(?=this->(?:Input|Output|Attr)|OpAICoreConfig|'
            rf'this->AICore|this->AICPU|this->SetInferShape|'
            rf'OpAICpuConfig|\}}\s*;)',
            re.DOTALL
        )
        for m in pattern.finditer(clean):
            name = m.group(1)
            chain = m.group(2)

            # Extract ParamType
            param_type = "REQUIRED"
            pt_m = re.search(r'\.ParamType\((\w+)\)', chain)
            if pt_m:
                param_type = pt_m.group(1)

            # Extract DataType - could be inline {ge::DT_X, ...} or variable reference
            dt_m = re.search(r'\.DataType\(\{([^}]+)\}\)', chain)
            if dt_m:
                dtypes = extract_inline_dtypes(dt_m.group(1))
                all_dtypes.update(dtypes)
            else:
                # Variable reference: .DataType(varName)
                dt_var = re.search(r'\.DataType\((\w+)\)', chain)
                if dt_var and dt_var.group(1) in static_dtypes:
                    dtypes = static_dtypes[dt_var.group(1)]
                    all_dtypes.update(dtypes)

            store.append({"name": name, "param_type": param_type})

    return inputs, outputs, sorted(all_dtypes)


def parse_attrs(content: str) -> list[dict]:
    """Parse Attr definitions from the constructor."""
    attrs = []
    clean = re.sub(r'//[^\n]*', '', content)
    clean = re.sub(r'/\*.*?\*/', '', clean, flags=re.DOTALL)

    # Pattern for attribute chains, which may span multiple lines:
    # this->Attr("name").AttrType(OPTIONAL).Float(1.0);
    # this->Attr("name").AttrType(REQUIRED).ListInt();
    # this->Attr("name").AttrType(OPTIONAL).ListInt({0, 0, 0, 0});
    # this->Attr("name").AttrType(OPTIONAL).String("constant");
    # this->Attr("name").AttrType(OPTIONAL).Bool(false);
    pattern = re.compile(
        r'this->Attr\("(\w+)"\)\s*\.AttrType\((\w+)\)\s*\.'
        r'(Float|Int|Bool|String|ListInt|ListFloat|ListListInt)\(([^)]*)\)',
        re.DOTALL
    )
    for m in pattern.finditer(clean):
        attr_name = m.group(1)
        attr_required = m.group(2) == "REQUIRED"
        attr_type = m.group(3)
        default_val = m.group(4).strip()

        attr_entry = {
            "name": attr_name,
            "type": attr_type,
            "required": attr_required,
        }
        if default_val:
            attr_entry["default"] = default_val
        attrs.append(attr_entry)

    return attrs


def extract_kernel_file(content: str) -> str | None:
    """Extract kernel file name from ExtendCfgInfo("opFile.value", "xxx")."""
    m = re.search(r'ExtendCfgInfo\("opFile\.value",\s*"([^"]+)"\)', content)
    return m.group(1) if m else None


def scan_op_files(op_dir: Path, repo_name: str) -> dict[str, str]:
    """Scan operator directory for all relevant files, categorized by type."""
    files = {}
    op_dir_abs = op_dir.resolve()

    for root, dirs, filenames in os.walk(op_dir_abs):
        # Skip build directories
        dirs[:] = [d for d in dirs if d not in ("build", "__pycache__", ".git")]
        for fname in filenames:
            fpath = Path(root) / fname
            # Make path relative to workspace
            try:
                rel = fpath.relative_to(WORKSPACE)
            except ValueError:
                continue
            rel_str = str(rel)

            # Categorize
            if fname.endswith("_def.cpp"):
                files["def"] = rel_str
            elif "tiling" in fname.lower() and fname.endswith((".cpp", ".h")):
                if "tiling_data" in fname.lower() or "tiling_struct" in fname.lower():
                    files.setdefault("tiling_data", rel_str)
                elif "tiling_key" in fname.lower():
                    files.setdefault("tiling_key", rel_str)
                else:
                    files.setdefault("tiling", rel_str)
            elif fname.endswith("_dag.h"):
                files.setdefault("dag", rel_str)
            elif fname.endswith("_struct.h"):
                files.setdefault("struct", rel_str)
            elif fname.endswith("_infershape.cpp"):
                files.setdefault("infershape", rel_str)
            elif "op_kernel" in str(root) and fname.endswith((".cpp", ".h")):
                if "aicpu" in str(root):
                    files.setdefault("kernel_aicpu", rel_str)
                elif fname.endswith(".cpp"):
                    files.setdefault("kernel", rel_str)
            elif "op_api" in str(root) and fname.endswith((".cpp", ".h")):
                files.setdefault("api", rel_str)
            elif fname == "README.md":
                files.setdefault("readme", rel_str)

    return files


def extract_target_socs(content: str) -> list[str]:
    """Extract target SoC list from AddConfig("ascendXXX", ...) calls."""
    socs = []
    for m in re.finditer(r'\.AddConfig\("([^"]+)"', content):
        soc = m.group(1)
        if soc not in socs:
            socs.append(soc)
    return sorted(socs)


def classify_pattern_type(op_data: dict) -> str:
    """Heuristic classification of operator pattern type.

    Returns one of: elementwise, broadcast, reduction, normalization, activation,
    loss, index_scatter, foreach, matmul, convolution, attention, rnn, pooling,
    conversion, optimizer, random, embedding, quantization, host_only, unknown.
    """
    category = op_data.get("category", "").lower()
    class_name = op_data.get("class_name", "").lower()
    n_in = len(op_data.get("inputs", []))
    n_out = len(op_data.get("outputs", []))
    n_attr = len(op_data.get("attrs", []))

    # Category-based classification (highest confidence)
    if "foreach" in category:
        return "foreach"
    if "attention" in category or "flash_attention" in class_name:
        return "attention"
    if "norm" in category:
        return "normalization"
    if "activation" in category:
        return "activation"
    if "loss" in category:
        return "loss"
    if "matmul" in category or "gemm" in class_name.lower():
        return "matmul"
    if "conv" in category:
        return "convolution"
    if "rnn" in category or "lstm" in class_name.lower() or "gru" in class_name.lower():
        return "rnn"
    if "pooling" in category or "pool" in category:
        return "pooling"
    if "index" in category or any(kw in class_name for kw in ("scatter", "gather", "index")):
        return "index_scatter"
    if "conversion" in category or "cast" in class_name:
        return "conversion"
    if "optim" in category or any(kw in class_name for kw in ("adam", "sgd", "lamb", "adagrad")):
        return "optimizer"
    if "random" in category or "random" in class_name:
        return "random"
    if "embedding" in category or "embed" in class_name:
        return "embedding"
    if "posembedding" in category or "rotary" in class_name:
        return "embedding"
    if "moe" in category:
        return "moe"
    if any(kw in class_name for kw in ("quant", "dequant")):
        return "quantization"

    # Shape-based heuristics for math operators
    if category == "math":
        if n_in == 1 and n_out == 1:
            return "elementwise"
        if n_in == 2 and n_out == 1:
            return "broadcast"
        if n_out == 1 and n_in >= 1 and any(
            kw in class_name for kw in ("reduce", "sum", "prod", "mean", "max", "min", "amax", "amin")
        ):
            return "reduction"

    # Generic heuristics
    if n_in == 1 and n_out == 1 and n_attr == 0:
        return "elementwise"
    if n_in == 1 and n_out == 1 and n_attr > 0:
        return "elementwise"
    if n_in == 2 and n_out == 1:
        return "broadcast"

    return "unknown"


def parse_def_file(def_path: Path, repo_name: str) -> dict | None:
    """Parse a single _def.cpp file and return operator metadata."""
    try:
        content = def_path.read_text(encoding="utf-8", errors="replace")
    except Exception as e:
        print(f"  Warning: cannot read {def_path}: {e}", file=sys.stderr)
        return None

    class_name = extract_class_name(content)
    if not class_name:
        return None

    op_name = pascal_to_snake(class_name)

    # Determine category from directory structure
    # Path pattern: ops-repo/category/.../op_name/op_host/xxx_def.cpp
    # The op directory is the parent of op_host
    op_host_dir = def_path.parent
    op_dir = op_host_dir.parent
    # Get relative path from repo root
    try:
        rel = op_dir.relative_to(WORKSPACE / repo_name)
    except ValueError:
        return None

    parts = rel.parts
    is_experimental = "experimental" in parts

    # Category is the first non-experimental directory component
    category = None
    for p in parts:
        if p != "experimental":
            category = p
            break

    if not category:
        return None

    # Parse file content
    static_dtypes = resolve_static_dtypes(content)
    inputs, outputs, dtypes = parse_inputs_outputs(content, static_dtypes)

    # If dtypes is empty or only contains placeholder values (e.g. DT_MAX -> "max"),
    # fall back to collecting all dtypes from static definitions
    meaningful_dtypes = [d for d in dtypes if d not in ("max", "end")]
    if not meaningful_dtypes and static_dtypes:
        all_dt = set()
        for dt_list in static_dtypes.values():
            all_dt.update(dt_list)
        dtypes = sorted(all_dt)

    attrs = parse_attrs(content)
    kernel_file = extract_kernel_file(content)
    target_socs = extract_target_socs(content)

    # Scan files in operator directory
    files = scan_op_files(op_dir, repo_name)

    result = {
        "class_name": class_name,
        "repo": repo_name,
        "category": category,
        "inputs": inputs,
        "outputs": outputs,
        "attrs": attrs,
        "dtypes": dtypes,
        "kernel_file": kernel_file,
        "target_socs": target_socs,
        "files": files,
    }
    if is_experimental:
        result["experimental"] = True

    # Classify pattern type (after all fields are populated)
    result["pattern_type"] = classify_pattern_type(result)

    return result


def find_def_files(repo_path: Path) -> list[Path]:
    """Find all *_def.cpp files in a repo, sorted."""
    # Directories to skip entirely
    skip_dirs = {"build", "build_out", "__pycache__", ".git"}
    # Path components that indicate template/generated/example files
    skip_path_patterns = {"scripts/opgen", "scripts/template", "scripts/fusion_ops/opgen", "scripts/fusion_ops/template", "examples/"}

    results = []
    for root, dirs, files in os.walk(repo_path):
        dirs[:] = [d for d in dirs if d not in skip_dirs]
        root_rel = str(Path(root).relative_to(repo_path))
        # Skip template directories
        if any(pat in root_rel for pat in skip_path_patterns):
            continue
        for f in files:
            if f.endswith("_def.cpp"):
                results.append(Path(root) / f)
    return sorted(results)


def build_catalog() -> dict:
    """Build the complete operator catalog."""
    operators = {}
    repo_stats = {}
    skipped = 0

    for repo_name in REPOS:
        repo_path = WORKSPACE / repo_name
        if not repo_path.is_dir():
            print(f"Warning: {repo_path} not found, skipping", file=sys.stderr)
            continue

        def_files = find_def_files(repo_path)
        repo_count = 0
        print(f"Processing {repo_name}: {len(def_files)} _def.cpp files found")

        for def_path in def_files:
            result = parse_def_file(def_path, repo_name)
            if result is None:
                skipped += 1
                print(f"  Skipped: {def_path.name} (no OP_ADD found)")
                continue

            op_name = pascal_to_snake(result["class_name"])
            # Handle duplicate op names across repos by prefixing
            key = op_name
            if key in operators:
                key = f"{repo_name.replace('ops-', '')}_{op_name}"
            operators[key] = result
            repo_count += 1

        repo_stats[repo_name] = repo_count
        print(f"  -> {repo_count} operators parsed")

    catalog = {
        "metadata": {
            "total_operators": len(operators),
            "generated_at": datetime.now().isoformat(),
            "repos": repo_stats,
            "skipped": skipped,
        },
        "operators": operators,
    }
    return catalog


def main():
    print("=" * 60)
    print("Building operator catalog from _def.cpp files")
    print("=" * 60)

    catalog = build_catalog()

    # Write output
    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(catalog, f, ensure_ascii=False, indent=2)

    total = catalog["metadata"]["total_operators"]
    print(f"\nCatalog written to: {OUTPUT_FILE}")
    print(f"Total operators: {total}")
    print(f"File size: {OUTPUT_FILE.stat().st_size / 1024:.1f} KB")

    # Summary by category
    categories = {}
    for op_data in catalog["operators"].values():
        cat = f"{op_data['repo']}/{op_data['category']}"
        categories[cat] = categories.get(cat, 0) + 1
    print("\nOperators by category:")
    for cat in sorted(categories):
        print(f"  {cat}: {categories[cat]}")


if __name__ == "__main__":
    main()
