#!/usr/bin/env python3
"""cases.json 分析工具 — 通用静态脚本，所有算子复用。

自动从 cases.json 第一个用例提取字段结构，支持以下子命令：
  summary          一行一 case，显示关键变化字段（排除常量字段）
  show             查看指定 case 的完整内容
  filter           按条件筛选 case（支持 --param.field=value 和 --index）
  diff             对比两个 case 的差异字段
  stats            统计各字段分布、常量字段、派生字段
  enum_coverage    A 类参数组合覆盖率：按枚举因子去重统计，输出 M_A/N_A
"""

import argparse
import json
import sys
from collections import defaultdict


def load_cases(path):
    cases = json.load(open(path, encoding="utf-8"))
    if not cases:
        print("Error: cases.json is empty", file=sys.stderr)
        sys.exit(1)
    return cases


def get_structure(sample):
    params = [k for k in sample if isinstance(sample[k], dict)]
    param_fields = {p: list(sample[p].keys()) for p in params}
    return params, param_fields


def detect_constant_fields(cases, params, param_fields):
    all_values = defaultdict(lambda: defaultdict(set))
    for c in cases:
        for p in params:
            for f in param_fields[p]:
                v = c.get(p, {}).get(f)
                all_values[p][f].add(_normalize(v))
    constants = set()
    for p in params:
        for f in param_fields[p]:
            if len(all_values[p][f]) == 1:
                constants.add(f"{p}.{f}")
    return constants


def _normalize(v):
    if v is None:
        return "<None>"
    if isinstance(v, bool):
        return str(v)
    if isinstance(v, list):
        return repr(v)
    return v


ENUM_EXCLUDED_FACTOR_TYPES = {"shape", "value", "value_range"}


def _is_enum_field(field_name):
    if any(field_name.endswith(f".{t}") for t in ENUM_EXCLUDED_FACTOR_TYPES):
        return False
    return True


def fmt_val(v):
    if v is None:
        return "None"
    if isinstance(v, bool):
        return str(v)
    if isinstance(v, list):
        return repr(v)
    return v


def parse_filter_args(filter_args):
    index_spec = None
    conditions = {}
    for arg in filter_args:
        if arg.startswith("--index="):
            index_spec = parse_index_spec(arg[len("--index="):])
        elif arg.startswith("--"):
            kv = arg[2:]
            if "=" in kv:
                k, v = kv.split("=", 1)
                if "." in k:
                    conditions[k] = _parse_filter_value(v)
                else:
                    conditions[k] = _parse_filter_value(v)
    return index_spec, conditions


def _parse_filter_value(v):
    if v.lower() == "true":
        return True
    if v.lower() == "false":
        return False
    try:
        return int(v)
    except ValueError:
        pass
    try:
        return float(v)
    except ValueError:
        pass
    return v


def parse_index_spec(spec):
    indices = set()
    for part in spec.split(","):
        part = part.strip()
        if "-" in part:
            lo, hi = part.split("-", 1)
            lo = int(lo.strip())
            hi = int(hi.strip())
            indices.update(range(lo, hi + 1))
        else:
            indices.add(int(part))
    return sorted(indices)


def match_case(case, conditions):
    for key, val in conditions.items():
        if "." in key:
            parts = key.split(".", 1)
            param, field = parts[0], parts[1]
            actual = case.get(param, {}).get(field)
        else:
            actual = case.get(key)
        if _normalize(actual) != _normalize(val):
            return False
    return True


def cmd_summary(cases, args):
    params, param_fields = get_structure(cases[0])
    constants = detect_constant_fields(cases, params, param_fields)
    limit = args.limit if args.limit else len(cases)

    dynamic_fields = []
    for p in params:
        for f in param_fields[p]:
            if f"{p}.{f}" not in constants:
                dynamic_fields.append(f"{p}.{f}")

    print(f"Total: {len(cases)} cases, showing up to {limit}")
    print(f"Dynamic fields: {', '.join(dynamic_fields)}")
    print("-" * 120)

    for i in range(min(limit, len(cases))):
        c = cases[i]
        parts = []
        for df in dynamic_fields:
            parts.append(f"{df}={fmt_val(c.get(df.split('.')[0], {}).get(df.split('.', 1)[1]))}")
        print(f"[{i:>4}]  {'  |  '.join(parts)}")


def cmd_show(cases, args):
    idx = args.index
    if idx < 0 or idx >= len(cases):
        print(f"Error: index {idx} out of range [0, {len(cases)-1}]", file=sys.stderr)
        sys.exit(1)
    print(f"Case [{idx}]:")
    print(json.dumps(cases[idx], indent=2, ensure_ascii=False))


def cmd_filter(cases, args):
    index_spec, conditions = parse_filter_args(args.filter)

    if index_spec is not None:
        filtered = [cases[i] for i in index_spec if i < len(cases)]
    else:
        filtered = cases

    if conditions:
        filtered = [c for c in filtered if match_case(c, conditions)]

    if not filtered:
        print("No matching cases found.")
        return

    params, param_fields = get_structure(cases[0])
    constants = detect_constant_fields(cases, params, param_fields)

    dynamic_fields = []
    for p in params:
        for f in param_fields[p]:
            if f"{p}.{f}" not in constants:
                dynamic_fields.append(f"{p}.{f}")

    for c in filtered:
        idx = cases.index(c)
        parts = []
        for df in dynamic_fields:
            parts.append(f"{df}={fmt_val(c.get(df.split('.')[0], {}).get(df.split('.', 1)[1]))}")
        print(f"[{idx:>4}]  {'  |  '.join(parts)}")


def cmd_enum_coverage(cases, args):
    """A class: count unique enum-factor combinations per context, with upper-bound guard."""
    s3_path = args.s3
    if not s3_path:
        print("Error: --s3 <path> is required for enum_coverage", file=sys.stderr)
        sys.exit(1)

    import yaml
    with open(s3_path, "r", encoding="utf-8") as f:
        s3 = yaml.safe_load(f)

    # 1. Identify enum factors from s3 (deterministic rule)
    enum_factors = []
    for fname, finfo in s3.get("factors", {}).items():
        if finfo.get("sampling") != "enumerate":
            continue
        cands = finfo.get("candidates", [])
        if not isinstance(cands, list) or len(cands) == 0:
            continue
        if all(isinstance(c, (str, bool, int)) for c in cands):
            enum_factors.append(fname)
    enum_factors.sort()

    # 2. Identify context anchors (L0 input tensor whose dtype AND dimensions are both L0 enumerate)
    context_anchors = []
    seen_params = set()
    for fname in list(s3.get("factors", {}).keys()):
        finfo = s3["factors"][fname]
        if finfo.get("io_type") != "input":
            continue
        param = fname.rsplit(".", 1)[0] if "." in fname else fname
        if param in seen_params:
            continue
        dtype_key = f"{param}.dtype"
        dims_key = f"{param}.dimensions"
        dtype_info = s3["factors"].get(dtype_key, {})
        dims_info = s3["factors"].get(dims_key, {})
        if (dtype_info.get("level", -1) == 0
                and dtype_info.get("sampling") == "enumerate"
                and dims_info.get("level", -1) == 0
                and dims_info.get("sampling") == "enumerate"):
            context_anchors.append((param, dtype_key, dims_key))
            seen_params.add(param)

    if not context_anchors:
        print("Error: no context anchors found in s3", file=sys.stderr)
        sys.exit(1)

    # 3. Free factors = enum factors minus context anchor factors (deduplicated by key)
    anchor_set = set()
    for _, dk, dimk in context_anchors:
        anchor_set.add(dk)
        anchor_set.add(dimk)
    free_factors = [f for f in enum_factors if f not in anchor_set]

    print(f"Enum factors ({len(enum_factors)}): {enum_factors}")
    print(f"Context anchors: {[(p, d, r) for p, d, r in context_anchors]}")
    print(f"Free factors:   {free_factors}")
    print("-" * 80)

    # 4. Compute N_A per context (s3 constraint propagation — simplified)
    total_na = 0
    total_ma = 0

    # Enumerate all possible context values from cases.json
    ctx_values = set()
    for c in cases:
        parts = []
        for p, dk, dimk in context_anchors:
            parts.append(_normalize(c.get(p, {}).get(dk.split(".")[-1])))
            parts.append(_normalize(c.get(p, {}).get(dimk.split(".")[-1])))
        ctx_values.add(tuple(parts))

    # Build context label with parameter names for display
    anchor_display_keys = []
    for _, dk, dimk in context_anchors:
        anchor_display_keys.append(dk)
        anchor_display_keys.append(dimk)

    # For each context, filter cases and count unique free-factor tuples
    for ctx_val in sorted(ctx_values):
        filtered = list(cases)
        for i, (p, dk, dimk) in enumerate(context_anchors):
            filtered = [c for c in filtered
                        if _normalize(c.get(p, {}).get(dk.split(".")[-1])) == ctx_val[i * 2]
                        and _normalize(c.get(p, {}).get(dimk.split(".")[-1])) == ctx_val[i * 2 + 1]]

        na = 1
        free_vals = {}
        if free_factors:
            dedup_tuples = set()
            for c in filtered:
                t = tuple(_normalize(c.get(fk.split(".")[0], {}).get(fk.split(".")[1]))
                         for fk in free_factors)
                dedup_tuples.add(t)
                for fi, fk in enumerate(free_factors):
                    v = _normalize(c.get(fk.split(".")[0], {}).get(fk.split(".")[1]))
                    free_vals.setdefault(fk, set()).add(v)
            na = len(dedup_tuples)

        ma = na  # M_A cannot exceed N_A after dedup

        # Build context label: Context (x1.dtype=float16, x1.dimensions=2, ...)
        ctx_label_parts = []
        for idx, ak in enumerate(anchor_display_keys):
            ctx_label_parts.append(f"{ak}={ctx_val[idx]}")
        ctx_label = f"Context ({', '.join(ctx_label_parts)})"

        # Build free factor display: only show factors that actually vary (>1 distinct value)
        free_parts = []
        for fk in free_factors:
            vals = free_vals.get(fk, set())
            if len(vals) <= 1:
                continue
            free_parts.append(f"{fk}∈{{{', '.join(str(v) for v in sorted(vals, key=str))}}}")
        free_str = "free: " + ", ".join(free_parts) if free_parts else "free: (none)"

        pct_ctx = (ma / na * 100) if na > 0 else 0.0
        status_ctx = "PASS" if ma <= na else "FAIL"
        right = f"M={ma:<5} N={na:<5} {pct_ctx:.1f}%  {status_ctx}"
        if free_str:
            right += f"  {free_str}"
        print(f"  {ctx_label:<65} {right}")

        # Upper bound guard
        if ma > na:
            print(f"  GUARD VIOLATION: M_context={ma} > N_context={na} for {ctx_label}",
                  file=sys.stderr)

        total_na += na
        total_ma += ma

    pct = (total_ma / total_na * 100) if total_na > 0 else 0.0
    guard = "PASS" if total_ma <= total_na else "FAIL (M_A > N_A, dedup incomplete)"
    print("-" * 80)
    print(f"M_A={total_ma}, N_A={total_na}, Coverage={pct:.1f}%")
    print(f"Guard: M_A <= N_A -> {guard}")
    if pct > 100.0:
        print(f"WARNING: Coverage {pct:.1f}% exceeds 100%, check dedup logic", file=sys.stderr)

    return total_ma, total_na


def cmd_diff(cases, args):
    a, b = args.a, args.b
    if a < 0 or a >= len(cases):
        print(f"Error: index {a} out of range", file=sys.stderr)
        sys.exit(1)
    if b < 0 or b >= len(cases):
        print(f"Error: index {b} out of range", file=sys.stderr)
        sys.exit(1)

    ca, cb = cases[a], cases[b]
    all_params = [k for k in ca if isinstance(ca[k], dict)]
    diffs = []
    for p in all_params:
        for k in set(list(ca[p].keys()) + list(cb.get(p, {}).keys())):
            va = ca[p].get(k)
            vb = cb.get(p, {}).get(k)
            if _normalize(va) != _normalize(vb):
                diffs.append((f"{p}.{k}", va, vb))

    if not diffs:
        print(f"Case [{a}] and Case [{b}] are identical.")
        return

    print(f"Diff: Case [{a}] vs Case [{b}] — {len(diffs)} differences")
    for key, va, vb in diffs:
        print(f"  {key}: {fmt_val(va)}  ->  {fmt_val(vb)}")


def cmd_stats(cases, args):
    params, param_fields = get_structure(cases[0])
    constants = detect_constant_fields(cases, params, param_fields)

    print(f"Total: {len(cases)} cases, {len(params)} params")
    print()

    print("Constant fields (same value across all cases):")
    for p in params:
        for f in param_fields[p]:
            if f"{p}.{f}" in constants:
                v = cases[0][p][f]
                print(f"  {p}.{f} = {fmt_val(v)}")

    print()
    print("Dynamic fields (vary across cases):")
    for p in params:
        for f in param_fields[p]:
            if f"{p}.{f}" not in constants:
                vals = defaultdict(int)
                for c in cases:
                    v = c.get(p, {}).get(f)
                    vals[_normalize(v)] += 1
                total_distinct = len(vals)
                top = sorted(vals.items(), key=lambda x: -x[1])[:5]
                top_str = ", ".join(f"{k}: {cnt}" for k, cnt in top)
                if total_distinct > 5:
                    top_str += f", ... ({total_distinct - 5} more)"
                print(f"  {p}.{f}: {total_distinct} distinct values  ({top_str})")

    print()
    derived_fields = []
    for p in params:
        for f in param_fields[p]:
            fk = f"{p}.{f}"
            if fk in constants:
                continue
            vals = {_normalize(c.get(p, {}).get(f)) for c in cases}
            if "<None>" in vals:
                derived_fields.append(fk)
    if derived_fields:
        print(f"Derived/conditional fields (contain None values):")
        for df in derived_fields:
            none_count = sum(1 for c in cases if c.get(df.split('.')[0], {}).get(df.split('.', 1)[1]) is None)
            print(f"  {df}: {none_count}/{len(cases)} are None")


def main():
    parser = argparse.ArgumentParser(
        description="cases.json analysis tool (universal, auto-detects field structure)"
    )
    parser.add_argument("cases_path", help="Path to cases.json")
    subparsers = parser.add_subparsers(dest="command", required=True)

    p_summary = subparsers.add_parser("summary", help="Show one-line per case with dynamic fields")
    p_summary.add_argument("--limit", type=int, default=20, help="Max cases to show (default: 20)")

    p_show = subparsers.add_parser("show", help="Show full content of a single case")
    p_show.add_argument("index", type=int, help="Case index")

    p_filter = subparsers.add_parser("filter", help="Filter cases by conditions")

    p_diff = subparsers.add_parser("diff", help="Compare two cases")
    p_diff.add_argument("a", type=int, help="First case index")
    p_diff.add_argument("b", type=int, help="Second case index")

    p_stats = subparsers.add_parser("stats", help="Show field distribution statistics")

    p_enum = subparsers.add_parser("enum_coverage",
                                 help="A class enum-factor coverage with dedup and upper-bound guard")
    p_enum.add_argument("--s3", required=True,
                         help="Path to s3_参数关系拓扑图.yaml")

    args, remaining = parser.parse_known_args()

    if args.command == "filter":
        args.filter = remaining
    elif remaining:
        parser.error(f"unrecognized arguments: {' '.join(remaining)}")

    cases = load_cases(args.cases_path)

    cmd_map = {
        "summary": cmd_summary,
        "show": cmd_show,
        "filter": cmd_filter,
        "diff": cmd_diff,
        "stats": cmd_stats,
        "enum_coverage": cmd_enum_coverage,
    }
    cmd_map[args.command](cases, args)


if __name__ == "__main__":
    main()
