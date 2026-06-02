# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ----------------------------------------------------------------------------------------------------------

"""debug_mismatch.py

Purpose
-------
This script helps you answer: "Which *specific* output elements differ between
the reference (PyTorch formula) and the custom kernel (kernel_gen_ops.mhc_post)?"

It prints the TOP-K largest absolute-difference elements, including their:
- output index (b, s, h, d)
- ref value (from the PyTorch reference)
- test value (from the generated kernel)
- the relevant input scalars/slices that contribute to this output:
    - x[b, s, d]
    - post[b, s, h]
    - residual[b, s, :, d]  (vector of length H)
    - comb[b, s, :, h]      (vector of length H)

This is designed for the "almost all elements match, but max_abs_err fails"
failure mode (e.g. a few 1-ULP BF16 rounding differences).

Prerequisites
-------------
1) You must run this inside a *built* msopgen/sample workspace (or any project)
     where both of these imports work:
     - `from module import Model, ModelNew`
     - `import kernel_gen_ops`
     In the verifier output, that is typically under:
     `.../sample0/src/validation/`

2) NPU environment must be available if you use `--device npu:0`.
     If you only want to test CPU reference behavior, you can run with
     `--device cpu`, but then `kernel_gen_ops` likely won't run.

Where to run
------------
Recommended: run the copy that lives next to `module.py` and `prepare_inputs.py`.
For example (path may differ per run):
        cd /path/to/.../sample0/src/validation
        python debug_mismatch.py --case_id 0 --device npu:0 --topk 10 --cast_ref_to_bf16

中文：如何在 verifier 的 sample0 目录里使用本脚本
--------------------------------------------
通常 verifier 会把可编译可运行的工程落在类似下面的路径（每个 run 都不同）：
    agenticKernelGenerator/workspace/aikg_logs/<run_id>/.../output_case_all/sample0/src/validation/

1) 先在本机找到 sample0 的 validation 目录（两种方式任选其一）：

   A. 已知 run_id：
      - 直接进入：
        cd ~/agenticKernelGenerator/workspace/aikg_logs/<run_id>/**/sample0/src/validation

   B. 不知道 run_id：
      - 用 find 搜索（从仓库根目录执行）：
        cd ~
        find agenticKernelGenerator/workspace/aikg_logs -type d -path "*/sample0/src/validation" | head

2) 把本脚本拷贝到该目录（确保与 module.py / prepare_inputs.py 同目录）：
    cp ~/agenticKernelGenerator/examples/ascend_c_tasks/MhcPost/validation/debug_mismatch.py \
       ~/agenticKernelGenerator/workspace/aikg_logs/<run_id>/.../sample0/src/validation/

3) 在 sample0/src/validation 里运行：
    cd ~/agenticKernelGenerator/workspace/aikg_logs/<run_id>/.../sample0/src/validation
    python debug_mismatch.py --case_id 0 --device npu:0 --topk 10 --cast_ref_to_bf16

提示：如果 `import kernel_gen_ops` 失败，说明你不在“已 build/已安装自定义算子”的 sample 工程环境里；
应当切到 verifier 生成的 sample0 工程目录再运行（那里 build 脚本会把 kernel_gen_ops 准备好）。

Key options
-----------
--case_id:
        Picks a row from `test_cases.csv` (semicolon-delimited) to construct shapes
        and dtypes.

--seed:
        Controls `torch.manual_seed` (and `torch.npu.manual_seed_all` when available)
        so random input generation is reproducible.

--cast_ref_to_bf16:
        Important when output contract is BF16.
        It applies: ref_fp32 = ref_fp32.to(bfloat16).to(float32)
        before diff, so the ref is quantized the same way a BF16 output would be.
        Use this when you suspect the failure is caused by float->bf16 rounding mode.

How to interpret results
------------------------
For each mismatch entry printed:
    idx=(b=?, s=?, h=?, d=?)
is the exact output element y[b, s, h, d] that differs.

If you see max abs diff of exactly 0.0625 (often), that's a strong hint of a
1-ULP BF16 rounding mismatch near magnitude ~8 (since BF16 step ~= 2^(e-7)).

Next steps after locating a bad element
--------------------------------------
Once you have (b,s,h,d) and the contributing inputs, you can:
- recompute the scalar formula on CPU in float32 and compare with:
    - your kernel's float accumulation result (if you can dump it)
    - BF16-casted values under different rounding modes
- verify whether the kernel uses the same float->bf16 rounding mode as PyTorch
    reference (commonly ties-to-even/RNE).
"""

import argparse
import csv
import os
from dataclasses import dataclass
from typing import Any, Dict, Tuple

import torch


@dataclass
class CaseParam:
    case_id: int
    batch_size: int
    seq_len: int
    hc: int
    dim: int
    x_dtype: str
    residual_dtype: str
    post_dtype: str
    comb_dtype: str
    input_type: str


def _read_cases(csv_path: str) -> Dict[int, Dict[str, Any]]:
    # test_cases.csv in this repo uses ';' delimiter and may have a trailing ';'
    with open(csv_path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f, delimiter=";")
        out: Dict[int, Dict[str, Any]] = {}
        for row in reader:
            if not row:
                continue
            cid_raw = row.get("case_id")
            if cid_raw is None or str(cid_raw).strip() == "":
                continue
            cid = int(cid_raw)
            out[cid] = row
        return out


def _as_device(s: str) -> torch.device:
    if s.startswith("npu"):
        return torch.device(s)
    if s == "cpu":
        return torch.device("cpu")
    return torch.device(s)


def _flatten_index_to_bshd(flat_idx: int, *, b: int, s: int, h: int, d: int) -> Tuple[int, int, int, int]:
    # Layout matches y shape [b, s, h, d] contiguous
    dd = flat_idx % d
    t = flat_idx // d
    hh = t % h
    t = t // h
    ss = t % s
    bb = t // s
    return int(bb), int(ss), int(hh), int(dd)


def main():
    ap = argparse.ArgumentParser(description="Find top-k mismatched elements between ref (torch) and kernel_gen_ops outputs.")
    ap.add_argument("--case_id", type=int, default=0)
    ap.add_argument("--csv", type=str, default=os.path.join(os.path.dirname(__file__), "test_cases.csv"))
    ap.add_argument("--seed", type=int, default=123)
    ap.add_argument("--device", type=str, default="npu:0")
    ap.add_argument("--topk", type=int, default=10)
    ap.add_argument("--cast_ref_to_bf16", action="store_true", help="Cast ref output to bf16 then back to fp32 before diff (matches bf16 output contracts).")
    args = ap.parse_args()

    cases = _read_cases(args.csv)
    if args.case_id not in cases:
        raise SystemExit(f"case_id {args.case_id} not found in {args.csv}; available: {sorted(cases.keys())}")

    # Import from local directory
    from prepare_inputs import get_inputs  # type: ignore
    from module import Model, ModelNew  # type: ignore

    device = _as_device(args.device)

    # Determinize input generation
    torch.manual_seed(args.seed)
    if hasattr(torch, "npu") and device.type == "npu":
        try:
            torch.npu.manual_seed_all(args.seed)
        except Exception:
            pass

    # Generate inputs
    param = cases[args.case_id]
    inputs = get_inputs(param, device=device)

    x, residual, post, comb = inputs

    # Run ref + kernel
    ref_model = Model().to(device)
    new_model = ModelNew().to(device)

    with torch.no_grad():
        ref = ref_model(x, residual, post, comb)[0]
        test = new_model(x, residual, post, comb)[0]

    # Normalize for comparison
    ref_fp32 = ref.to(torch.float32)
    test_fp32 = test.to(torch.float32)

    if args.cast_ref_to_bf16:
        # NOTE: torch's float->bf16 conversion is typically RNE (ties-to-even).
        ref_fp32 = ref_fp32.to(torch.bfloat16).to(torch.float32)

    diff = (ref_fp32 - test_fp32).abs()

    max_abs = float(diff.max().item())
    mean_abs = float(diff.mean().item())
    print(f"case_id={args.case_id} seed={args.seed} device={device} topk={args.topk}")
    print(f"ref dtype={ref.dtype} test dtype={test.dtype} ref_fp32 dtype={ref_fp32.dtype} test_fp32 dtype={test_fp32.dtype}")
    print(f"abs diff: max={max_abs} mean={mean_abs}")

    # Top-k indices
    flat = diff.reshape(-1)
    k = min(args.topk, flat.numel())
    vals, idxs = torch.topk(flat, k)
    vals = vals.to("cpu")
    idxs = idxs.to("cpu")

    b, s, h, d = ref.shape
    print("\nTop-k mismatches:")
    for rank in range(k):
        flat_idx = int(idxs[rank].item())
        v = float(vals[rank].item())
        bb, ss, hh, dd = _flatten_index_to_bshd(flat_idx, b=b, s=s, h=h, d=d)

        ref_v = float(ref_fp32[bb, ss, hh, dd].to("cpu").item())
        test_v = float(test_fp32[bb, ss, hh, dd].to("cpu").item())

        x_v = float(x[bb, ss, dd].to(torch.float32).to("cpu").item())
        post_v = float(post[bb, ss, hh].to(torch.float32).to("cpu").item())

        # Print residual[:,d] and comb[:,h] for this (b,s) position (hc is small)
        res_v = residual[bb, ss, :, dd].to(torch.float32).to("cpu")
        comb_v = comb[bb, ss, :, hh].to(torch.float32).to("cpu")

        print(
            f"#{rank}: idx=(b={bb}, s={ss}, h={hh}, d={dd}) "
            f"abs_diff={v} ref={ref_v} test={test_v} "
            f"x={x_v} post={post_v}"
        )
        print(f"    residual[:,d]={res_v.tolist()}")
        print(f"    comb[:,h]={comb_v.tolist()}")


if __name__ == "__main__":
    main()
