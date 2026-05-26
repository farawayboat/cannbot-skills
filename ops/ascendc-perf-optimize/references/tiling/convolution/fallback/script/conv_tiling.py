#!/usr/bin/env python3
# coding=utf-8

# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ----------------------------------------------------------------------------------------------------------

"""
Conv2D Formula-Based Tiling Script.

Replicates the tiling algorithm from:
  Conv2dBaseTiling::DoOpTiling()
  -> GetTilingFromFastTiling()
    -> Conv2dOpTilingSetShape()    -- sets up shape/attr/type, decides M/HW-split
    -> NumBlocksDecision()          -- computes multi-core split
    -> GetConv2dOpsTiling()         -- fills runInfo, calls GetConv2dApiTiling()
      -> Conv2dApiTilingSetShape()  -- single-core shapes from numBlocks
      -> conv2dApiTiling_.GetTiling() -- formula-based API tiling
  -> DoLibApiTiling()
    -> SetTilingKey()               -- computes tiling key from result

Usage:
  python conv_tiling.py -n 1 -c 64 -hi 56 -wi 56 -co 64 -kh 3 -kw 3
  python conv_tiling.py -n 1 -c 64 -hi 56 -wi 56 -co 64 -kh 3 -kw 3 -g 64  # depthwise
"""

import argparse
import math
import sys
from dataclasses import dataclass, field
from enum import IntEnum
from typing import List, Dict, Optional, Tuple


DOUBLE_BUFFER_NUM = 2
C0_SIZE = 32
C0_BYTE_SIZE = 32
MIN_BURST_SIZE = 128

M0 = 16
N0 = 16
B16_K0 = 16
B32_K0 = 8
B8_K0 = 32

MAX_16_BIT_NUM = 65535
LOAD3D_M_START_POS_LIMIT = 32767
POSTK_LIMIT = 65535

C04_CIN_SIZE = 4
VGATHER_REGISTER_SIZE = 256
BAND_WIDTH_COEFF = 4

FP16_DTYPE_SIZE = 2
DATACOPYPARAMS_BURSTLEN_MAX = 65535

MKN_M_INDEX = 0
MKN_K_INDEX = 1
MKN_N_INDEX = 2

MAX_OUT_TYPE_SIZE = 4
TOTAL_SCALE_BIAS_16_TYPE_SIZE = 10
TOTAL_SCALE_BIAS_32_TYPE_SIZE = 8


class ConvDtype(IntEnum):
    UNDEFINED = 0
    FLOAT16 = 1
    FLOAT32 = 2
    BFLOAT16 = 3
    INT4 = 4
    INT8 = 5
    UINT8 = 6
    INT16 = 7
    UINT16 = 8
    INT32 = 9
    UINT32 = 10
    INT64 = 11
    UINT64 = 12
    HIFLOAT8 = 13
    FLOAT8_E4M3FN = 14
    DOUBLE = 15


class OutputOrder(IntEnum):
    HW = 0
    M = 1


class IterateMNOrder(IntEnum):
    ITER_M_FST = 0
    ITER_N_FST = 1


# dtype -> byte size
DTYPE_SIZE_TAB: Dict[ConvDtype, int] = {
    ConvDtype.FLOAT16: 2,
    ConvDtype.FLOAT32: 4,
    ConvDtype.BFLOAT16: 2,
    ConvDtype.INT4: 1,
    ConvDtype.INT8: 1,
    ConvDtype.INT32: 4,
    ConvDtype.INT64: 8,
    ConvDtype.UINT64: 8,
    ConvDtype.HIFLOAT8: 1,
    ConvDtype.FLOAT8_E4M3FN: 1,
}

# MKN table: [m0, k0, n0] per dtype group
# fp16/bf16: [16, 16, 16], fp32: [16, 8, 16], int8/hf8/fp8: [16, 32, 16]
MKN_TABLE: Dict[ConvDtype, Tuple[int, int, int]] = {}
for _dt in [ConvDtype.FLOAT16, ConvDtype.BFLOAT16]:
    MKN_TABLE[_dt] = (16, 16, 16)
MKN_TABLE[ConvDtype.FLOAT32] = (16, 8, 16)
for _dt in [ConvDtype.INT8, ConvDtype.HIFLOAT8, ConvDtype.FLOAT8_E4M3FN]:
    MKN_TABLE[_dt] = (16, 32, 16)


# ============================================================================
# Utility functions (matching conv_api_tiling_util.cpp)
# ============================================================================

def align_b(a: int, b: int) -> int:
    if b == 0:
        return 0
    return ((a + b - 1) // b) * b


def ceil_div(a: int, b: int) -> int:
    if b == 0:
        return 0
    return (a + b - 1) // b


def gcd(a: int, b: int) -> int:
    if b == 0:
        return 0
    while a % b != 0:
        a, b = b, a % b
    return b


def lcm(a: int, b: int) -> int:
    if a == 0 or b == 0:
        return 0
    return (a * b) // math.gcd(a, b)


def calc_comm_factor(num: int, num_max: int) -> List[int]:
    """Generate all divisors of `num` that are <= num_max, sorted."""
    if num_max == 0 or num == 0:
        return [1]
    res = set()
    sqrt_max = int(math.isqrt(num))
    for i in range(1, sqrt_max + 1):
        if num % i == 0:
            if i <= num_max:
                res.add(i)
            right = num // i
            if right != i and right <= num_max:
                res.add(right)
    result = sorted(res)
    return result if result else [1]


def calc_comm_factor_with_power_of_two(num: int, num_max: int) -> List[int]:
    """Like calc_comm_factor but also includes power-of-2 values."""
    res = set(calc_comm_factor(num, num_max))
    i = 2
    while i <= min(num, num_max):
        res.add(i)
        i *= 2
    return sorted(res)


def calc_comm_factor_of_two_num(num1: int, num2: int) -> List[int]:
    """Common factors of two numbers."""
    res = []
    mn = min(num1, num2)
    for i in range(1, mn + 1):
        if num1 % i == 0 and num2 % i == 0:
            res.append(i)
    return sorted(res)


def vector_multiply(vec: List[int], value: int) -> List[int]:
    return [v * value for v in vec]


def infer_hi_l1(ho_l1: int, org_hi: int, stride_h: int, kernel_h: int, dilation_h: int) -> int:
    """Infer the H input size needed for a given H output tile in L1."""
    kh_dilated = (kernel_h - 1) * dilation_h + 1
    tmp = (ho_l1 - 1) * stride_h + kh_dilated
    return min(tmp, org_hi)


def infer_wi_l1(wo_l1: int, org_wi: int, stride_w: int, kernel_w: int, dilation_w: int) -> int:
    """Infer the W input size needed for a given W output tile in L1."""
    kw_dilated = (kernel_w - 1) * dilation_w + 1
    tmp = (wo_l1 - 1) * stride_w + kw_dilated
    return min(tmp, org_wi)


def dtype_from_str(s: str) -> ConvDtype:
    m = {
        "fp16": ConvDtype.FLOAT16, "float16": ConvDtype.FLOAT16,
        "fp32": ConvDtype.FLOAT32, "float32": ConvDtype.FLOAT32,
        "bf16": ConvDtype.BFLOAT16, "bfloat16": ConvDtype.BFLOAT16,
        "int8": ConvDtype.INT8,
        "int32": ConvDtype.INT32,
        "hf8": ConvDtype.HIFLOAT8, "hifloat8": ConvDtype.HIFLOAT8,
    }
    if s.lower() in m:
        return m[s.lower()]
    print(f"Warning: unknown dtype '{s}', defaulting to fp16")
    return ConvDtype.FLOAT16


# ============================================================================
# Data structures
# ============================================================================

@dataclass
class PlatformInfo:
    l1_size: int = 524288         # 512KB
    l0_a_size: int = 65536         # 64KB
    l0_b_size: int = 65536         # 64KB
    l0_c_size: int = 262144        # 256KB
    ub_size: int = 262144          # 256KB
    bt_size: int = 4096
    fb_size: int = 4096
    aiv_per_aic: int = 2
    ab_l1_mte2_bw_cof: int = 4


@dataclass
class TilingData:
    """TConv2DTiling fields."""
    org_hi: int = 0
    org_wi: int = 0
    org_ho: int = 0
    org_wo: int = 0
    org_hix_wi: int = 0
    org_ci: int = 0
    org_co: int = 0

    single_core_batch: int = 0
    single_core_ho: int = 0
    single_core_wo: int = 0
    single_core_ci: int = 0
    single_core_co: int = 0

    # L1 tiling
    ho_l1: int = 0
    wo_l1: int = 0
    k_al1: int = 0
    k_bl1: int = 0
    kh_l1: int = 0
    kw_l1: int = 0
    n_bl1: int = 0

    # L0 tiling
    ho_l0: int = 0
    wo_l0: int = 0
    k_l0: int = 0
    n_l0: int = 0

    # Buffer
    p_buffer_flag: int = 0
    a_l1_space_size: int = 0
    multi_n_bl1: int = 0

    # Groups
    groups: int = 1
    enlarge: int = 0
    single_core_groups: int = 0
    single_core_group_opt: int = 0

    # UB tiling
    b_ub_n_step: int = 0
    b_ub_k_step: int = 0
    kh_ub: int = 0
    kw_ub: int = 0

    # kernel
    kernel_h: int = 0
    kernel_w: int = 0
    kernel_hx_kernel_w: int = 0
    kernel_hx_kernel_wx_kernel_d: int = 0

    # stride/pad/dilation
    stride_h: int = 1
    stride_w: int = 1
    dilation_h: int = 1
    dilation_w: int = 1
    pad_top: int = 0
    pad_bottom: int = 0
    pad_left: int = 0
    pad_right: int = 0

    # Scalar params
    m_step: int = 0
    k_step: int = 0
    n_step: int = 0
    fmap_k_stride: int = 0
    weight_k_stride: int = 0
    cin_a_in_core: int = 0
    cin_a_tail_in_core: int = 0
    cin_b_in_core: int = 0
    cin_b_tail_in_core: int = 0
    cin_offset_block_in_gm: int = 0
    cout_offset_block: int = 0
    n_l1_div_block_size: int = 0

    # Flags
    iterate_mn_order: int = 0
    bias_full_load_flag: int = 0
    fixp_params_full_load_flag: int = 0
    hf32_enable: int = 0
    hf32_trans_mode: int = 0
    has_bias: int = 0
    has_scale: int = 0
    dual_output: int = 0
    quant_mode0: int = 0
    relu_mode0: int = 0
    clip_mode0: int = 0
    quant_mode1: int = 0
    relu_mode1: int = 0
    clip_mode1: int = 0
    offsetx: int = 0
    round_mode: int = 0
    union_data_xt: int = 0
    inner_batch: int = 1


@dataclass
class NumBlocksResult:
    batch_dim: int = 1
    m_dim: int = 1
    n_dim: int = 1
    ho_dim: int = 1
    wo_dim: int = 1
    group_dim: int = 1


@dataclass
class TilingKeyParams:
    fmp_tiling: int = 2
    weight_tiling: int = 2
    l1_ping_pong: int = 0
    l0_ping_pong: int = 0
    output_order: int = 0
    iter_order: int = 0
    group_type: int = 0
    enable_small_channel: int = 0
    weight_ub_trans: int = 0
    fmap_copy_mode: int = 0
    inner_batch: int = 0


# ============================================================================
# L0 Tiling (M-mode) -- formula-based approach
# ============================================================================

def l0_tiling_mmode(
    single_m: int, single_ci1: int, single_co1: int,
    m0: int, k0: int, n0: int,
    fmap_dtype_size: int, weight_dtype_size: int,
    platform: PlatformInfo,
    org_hi: int, org_wi: int, org_ho: int, org_wo: int,
    kernel_h: int, kernel_w: int,
    is_c04: bool = False, is_dma: bool = False,
) -> Tuple[int, int, int, int]:
    """Compute L0 tiling (mL0, kL0, nL0) for M-mode.

    Returns (mL0, kL0, nL0, inner_batch).
    """
    pb_al0 = DOUBLE_BUFFER_NUM
    pb_bl0 = DOUBLE_BUFFER_NUM
    pb_cl0 = 1

    mad_type_size = 4  # fp32 mad output

    # nL0 range
    n_l0_max = min(
        platform.l0_b_size // (k0 * pb_bl0 * weight_dtype_size),
        platform.l0_c_size // (m0 * pb_cl0 * mad_type_size),
    )
    n_l0_range = calc_comm_factor_with_power_of_two(
        single_co1, n_l0_max // n0
    )
    n_l0_range = [v * n0 for v in n_l0_range]

    # mL0 range
    m_l0_max = min(
        platform.l0_a_size // (k0 * pb_al0 * fmap_dtype_size),
        platform.l0_c_size // (n0 * pb_cl0 * mad_type_size),
    )
    m_l0_range = calc_comm_factor_with_power_of_two(
        ceil_div(single_m, m0), m_l0_max // m0
    )
    m_l0_range = [v * m0 for v in m_l0_range]

    # Start from smallest, try to maximize
    m_idx = 0
    n_idx = 0
    m_l0 = m_l0_range[m_idx]
    n_l0 = n_l0_range[n_idx]
    k_l0 = k0

    def check_l0_buffer(ml0, kl0, nl0) -> bool:
        a_size = align_b(ml0, m0) * align_b(kl0, k0) * pb_al0 * fmap_dtype_size
        b_size = align_b(kl0, k0) * align_b(nl0, n0) * pb_bl0 * weight_dtype_size
        c_size = align_b(ml0, m0) * align_b(nl0, n0) * pb_cl0 * mad_type_size
        return (a_size <= platform.l0_a_size and
                b_size <= platform.l0_b_size and
                c_size <= platform.l0_c_size)

    def calc_l1_size_for_l0(ml0, nl0) -> int:
        ho_l1_min = ml0 // org_wo + 2
        hi_l1_min = infer_hi_l1(ho_l1_min, org_hi, 1, kernel_h, 1)  # L0 estimate uses stride=1
        k_al1_min = C04_CIN_SIZE if is_c04 else k0
        a_size = hi_l1_min * org_wi * k_al1_min * fmap_dtype_size * DOUBLE_BUFFER_NUM
        k_bl1_min = (C04_CIN_SIZE * kernel_h * kernel_w) if is_c04 else (kernel_h * kernel_w * k0)
        w_size = nl0 * k_bl1_min * weight_dtype_size * DOUBLE_BUFFER_NUM
        return a_size + w_size

    # Expand mL0/nL0 while within buffer limits
    while (check_l0_buffer(m_l0, k_l0, n_l0) and
           calc_l1_size_for_l0(m_l0, n_l0) <= platform.l1_size):
        if m_l0 <= n_l0:
            if m_idx < len(m_l0_range) - 1:
                m_idx += 1
            elif n_idx < len(n_l0_range) - 1:
                n_idx += 1
            else:
                break
        else:
            if n_idx < len(n_l0_range) - 1:
                n_idx += 1
            elif m_idx < len(m_l0_range) - 1:
                m_idx += 1
            else:
                break
        m_l0 = m_l0_range[m_idx]
        n_l0 = n_l0_range[n_idx]

    # Back off if buffer overflow
    if not (check_l0_buffer(m_l0, k_l0, n_l0) and
            calc_l1_size_for_l0(m_l0, n_l0) <= platform.l1_size):
        if m_l0 <= n_l0:
            m_idx = max(0, m_idx - 1)
        else:
            n_idx = max(0, n_idx - 1)
        m_l0 = m_l0_range[m_idx]
        n_l0 = n_l0_range[n_idx]

    # Inner batch
    inner_batch = 1
    if single_m <= m_l0:
        # Check if inner batch can be enabled
        ib_limit1 = platform.l0_a_size // (2 * fmap_dtype_size * m_l0 * k_l0)
        ib_limit2 = platform.l0_c_size // (m_l0 * n_l0 * mad_type_size * 2)
        if ib_limit1 > 1 and ib_limit2 > 1:
            inner_batch = min(ib_limit1, ib_limit2)

    return m_l0, k_l0, n_l0, inner_batch


# ============================================================================
# L1 Tiling (M-mode) -- formula-based approach
# ============================================================================

def l1_tiling_mmode(
    single_m: int, single_ci: int, single_ci1: int, single_co1: int,
    single_batch: int,
    m0: int, k0: int, n0: int,
    fmap_dtype_size: int, weight_dtype_size: int,
    platform: PlatformInfo,
    org_hi: int, org_wi: int, org_ho: int, org_wo: int,
    kernel_h: int, kernel_w: int,
    stride_h: int, stride_w: int,
    dilation_h: int, dilation_w: int,
    m_l0: int, n_l0: int, k_l0: int, inner_batch: int,
    is_c04: bool = False, is_dma: bool = False,
    has_bias: bool = False, bias_dtype_size: int = 0,
) -> Dict:
    """Compute L1 tiling for M-mode.

    Returns dict with: k_al1, k_bl1, m_al1, n_bl1, iterate_mn_order,
                       bias_full_load, fixp_full_load, pb_al1, pb_bl1.
    """
    ci0_h_kw = kernel_h * kernel_w * k0

    # Full load sizes
    ho_l1_full = min((single_m // org_wo) + 2, org_ho)
    hi_l1_full = infer_hi_l1(ho_l1_full, org_hi, stride_h, kernel_h, dilation_h)  # stride=1

    if is_c04:
        k_al1_full_size = C04_CIN_SIZE
        k_bl1_full_size = align_b(C04_CIN_SIZE * kernel_h * kernel_w, k0)
        fmap_full_l1 = align_b(k_al1_full_size * hi_l1_full * org_wi * fmap_dtype_size, C0_SIZE) * inner_batch
    else:
        # kAL1 values include kh*kw (stored as ci_factor * ci0HkWk)
        k_al1_full_size = single_ci1 * ci0_h_kw
        k_bl1_full_size = single_ci1 * ci0_h_kw
        fmap_full_l1 = (k_al1_full_size // (kernel_h * kernel_w)) * hi_l1_full * org_wi * fmap_dtype_size * inner_batch

    weight_full_l1 = k_bl1_full_size * single_co1 * n0 * weight_dtype_size

    # Min load sizes
    ho_l1_min = min((m_l0 // org_wo) + 2, org_ho)
    hi_l1_min = infer_hi_l1(ho_l1_min, org_hi, stride_h, kernel_h, dilation_h)
    k_al1_min = C04_CIN_SIZE if is_c04 else k0
    k_bl1_min = (C04_CIN_SIZE * kernel_h * kernel_w) if is_c04 else ci0_h_kw
    if is_c04:
        k_bl1_min = align_b(k_bl1_min, k0)

    fmap_min_l1 = k_al1_min * hi_l1_min * org_wi * fmap_dtype_size * inner_batch
    weight_min_l1 = k_bl1_min * n_l0 * weight_dtype_size
    bias_min_l1 = n_l0 * bias_dtype_size if has_bias else 0

    # Decide L1 load mode
    bias_fixp_min = bias_min_l1  # simplified (no scale)

    all_full = (fmap_full_l1 + weight_full_l1 + bias_fixp_min <= platform.l1_size and
                single_m <= LOAD3D_M_START_POS_LIMIT)

    bl1_full_possible = (weight_full_l1 + fmap_min_l1 + bias_fixp_min <= platform.l1_size)
    al1_full_possible = (fmap_full_l1 + weight_min_l1 + bias_fixp_min <= platform.l1_size and
                         single_m <= LOAD3D_M_START_POS_LIMIT)

    # Weight-full dominant check
    weight_dominant = fmap_full_l1 <= weight_full_l1 * platform.ab_l1_mte2_bw_cof

    result = {
        "k_al1": 0, "k_bl1": 0, "m_al1": 0, "n_bl1": 0,
        "iterate_mn_order": IterateMNOrder.ITER_M_FST,
        "bias_full_load": False, "fixp_full_load": False,
        "pb_al1": DOUBLE_BUFFER_NUM, "pb_bl1": DOUBLE_BUFFER_NUM,
    }

    if all_full:
        result["k_al1"] = k_al1_full_size * 1  # kd=1 for 2D
        result["k_bl1"] = k_bl1_full_size
        result["m_al1"] = align_b(single_m, m0)
        result["n_bl1"] = n0 * single_co1
        result["pb_al1"] = 1
        result["pb_bl1"] = 1
        return result

    if weight_dominant and bl1_full_possible:
        # BL1 full load
        result["k_bl1"] = k_bl1_full_size
        result["n_bl1"] = n0 * single_co1
        result["iterate_mn_order"] = IterateMNOrder.ITER_M_FST
        result["pb_bl1"] = 1
        # Iterate kAL1 to find max possible
        k_al1_range = calc_comm_factor(single_ci1, single_ci1)
        k_al1_range = [v * ci0_h_kw for v in k_al1_range]
        k_al1 = k_al1_range[0]
        for v in k_al1_range:
            fmap_size = ((v // (kernel_h * kernel_w)) * hi_l1_min * org_wi *
                         fmap_dtype_size * DOUBLE_BUFFER_NUM * inner_batch)
            wt_size = result["k_bl1"] * result["n_bl1"] * weight_dtype_size
            if fmap_size + wt_size + bias_fixp_min <= platform.l1_size:
                k_al1 = v
            else:
                break
        result["k_al1"] = k_al1
        # Iterate mAL1
        multi_m_max = ceil_div(align_b(single_m, m0), m_l0)
        m_al1_range = calc_comm_factor(multi_m_max, multi_m_max)
        m_al1_range = [v * m_l0 for v in m_al1_range]
        m_al1 = m_al1_range[0]
        for v in m_al1_range:
            ho_l1_cur = min((v // org_wo) + 2, org_ho)
            hi_l1_cur = infer_hi_l1(ho_l1_cur, org_hi, stride_h, kernel_h, dilation_h)
            k_al1_ci = result["k_al1"] // (kernel_h * kernel_w)
            fmap_size = k_al1_ci * hi_l1_cur * org_wi * fmap_dtype_size * DOUBLE_BUFFER_NUM * inner_batch
            wt_size = result["k_bl1"] * result["n_bl1"] * weight_dtype_size
            if fmap_size + wt_size + bias_fixp_min <= platform.l1_size:
                m_al1 = v
            else:
                break
        result["m_al1"] = m_al1
        return result

    if (not weight_dominant and al1_full_possible) or al1_full_possible:
        # AL1 full load
        result["k_al1"] = k_al1_full_size
        result["m_al1"] = align_b(single_m, m0)
        result["iterate_mn_order"] = IterateMNOrder.ITER_N_FST
        result["pb_al1"] = 1
        # Iterate kBL1
        k_bl1_range = calc_comm_factor(single_ci1, single_ci1)
        k_bl1_range = [v * ci0_h_kw for v in k_bl1_range]
        k_bl1 = k_bl1_range[0]
        for v in k_bl1_range:
            fmap_size = fmap_full_l1
            wt_size = v * n_l0 * weight_dtype_size * DOUBLE_BUFFER_NUM
            if fmap_size + wt_size + bias_fixp_min <= platform.l1_size:
                k_bl1 = v
            else:
                break
        result["k_bl1"] = k_bl1
        # Iterate nBL1
        multi_n_max = ceil_div(single_co1 * n0, n_l0)
        n_bl1_range = calc_comm_factor(multi_n_max, multi_n_max)
        n_bl1_range = [v * n_l0 for v in n_bl1_range]
        n_bl1 = n_bl1_range[0]
        for v in n_bl1_range:
            fmap_size = fmap_full_l1
            wt_size = result["k_bl1"] * v * weight_dtype_size * DOUBLE_BUFFER_NUM
            if fmap_size + wt_size + bias_fixp_min <= platform.l1_size:
                n_bl1 = v
            else:
                break
        result["n_bl1"] = n_bl1
        return result

    # Neither full load possible -- try K-full-load strategies
    # KAL1 full load check
    k_al1_full_l1 = k_al1_full_size * hi_l1_min * org_wi * fmap_dtype_size * inner_batch
    k_bl1_full_l1_val = k_bl1_full_size * n_l0 * weight_dtype_size

    kal1_can_full = (k_al1_full_l1 + weight_min_l1 + bias_fixp_min <= platform.l1_size)
    kbl1_can_full = (fmap_min_l1 + k_bl1_full_l1_val + bias_fixp_min <= platform.l1_size)

    if kal1_can_full and not kbl1_can_full:
        result["k_al1"] = k_al1_full_size
        result["iterate_mn_order"] = IterateMNOrder.ITER_N_FST
        # Iterate kBL1
        for v in [v * ci0_h_kw for v in calc_comm_factor(single_ci1, single_ci1)]:
            fmap_size = k_al1_full_size * hi_l1_min * org_wi * fmap_dtype_size * DOUBLE_BUFFER_NUM * inner_batch
            wt_size = v * n_l0 * weight_dtype_size * DOUBLE_BUFFER_NUM
            if fmap_size + wt_size + bias_fixp_min <= platform.l1_size:
                result["k_bl1"] = v
            else:
                break
        if result["k_bl1"] == 0:
            result["k_bl1"] = k_bl1_min
        # Iterate mAL1
        multi_m_max = ceil_div(align_b(single_m, m0), m_l0)
        for v in [v * m_l0 for v in calc_comm_factor(multi_m_max, multi_m_max)]:
            ho_l1_cur = min((v // org_wo) + 2, org_ho)
            hi_l1_cur = infer_hi_l1(ho_l1_cur, org_hi, stride_h, kernel_h, dilation_h)
            fmap_size = k_al1_full_size * hi_l1_cur * org_wi * fmap_dtype_size * DOUBLE_BUFFER_NUM * inner_batch
            wt_size = result["k_bl1"] * n_l0 * weight_dtype_size * DOUBLE_BUFFER_NUM
            if fmap_size + wt_size + bias_fixp_min <= platform.l1_size:
                result["m_al1"] = v
            else:
                break
        if result["m_al1"] == 0:
            result["m_al1"] = m_l0
        result["n_bl1"] = n_l0
        return result

    if kbl1_can_full and not kal1_can_full:
        result["k_bl1"] = k_bl1_full_size
        result["iterate_mn_order"] = IterateMNOrder.ITER_M_FST
        # Iterate kAL1
        for v in [v * ci0_h_kw for v in calc_comm_factor(single_ci1, single_ci1)]:
            k_ci = v // (kernel_h * kernel_w)
            fmap_size = k_ci * hi_l1_min * org_wi * fmap_dtype_size * DOUBLE_BUFFER_NUM * inner_batch
            wt_size = result["k_bl1"] * n_l0 * weight_dtype_size
            if fmap_size + wt_size + bias_fixp_min <= platform.l1_size:
                result["k_al1"] = v
            else:
                break
        if result["k_al1"] == 0:
            result["k_al1"] = ci0_h_kw
        # Iterate nBL1
        multi_n_max = ceil_div(single_co1 * n0, n_l0)
        for v in [v * n_l0 for v in calc_comm_factor(multi_n_max, multi_n_max)]:
            fmap_size = fmap_min_l1
            wt_size = result["k_bl1"] * v * weight_dtype_size
            if fmap_size + wt_size + bias_fixp_min <= platform.l1_size:
                result["n_bl1"] = v
            else:
                break
        if result["n_bl1"] == 0:
            result["n_bl1"] = n_l0
        result["m_al1"] = m_l0
        return result

    # Both K can full load
    if kal1_can_full and kbl1_can_full:
        result["k_al1"] = k_al1_full_size
        result["k_bl1"] = k_bl1_full_size
        # Iterate N first
        n_bl1_max = ceil_div(single_co1 * n0, n_l0)
        n_bl1_candidates = [v * n_l0 for v in calc_comm_factor(n_bl1_max, n_bl1_max)]
        for v in n_bl1_candidates:
            fmap_size = k_al1_full_size * hi_l1_min * org_wi * fmap_dtype_size * DOUBLE_BUFFER_NUM * inner_batch
            wt_size = result["k_bl1"] * v * weight_dtype_size
            if fmap_size + wt_size + bias_fixp_min <= platform.l1_size:
                result["n_bl1"] = v
            else:
                break
        if result["n_bl1"] == 0:
            result["n_bl1"] = n_l0
        result["iterate_mn_order"] = IterateMNOrder.ITER_N_FST
        result["m_al1"] = m_l0
        return result

    # None can full load -- iterate kAL1/kBL1 together
    result["iterate_mn_order"] = IterateMNOrder.ITER_M_FST
    k_al1_range = [v * ci0_h_kw for v in calc_comm_factor(single_ci1, single_ci1)]
    k_bl1_range = [v * ci0_h_kw for v in calc_comm_factor(single_ci1, single_ci1)]
    k_idx = 0
    for i in range(min(len(k_al1_range), len(k_bl1_range))):
        ka = k_al1_range[i]
        kb = k_bl1_range[i]
        k_ci = ka // (kernel_h * kernel_w)
        fmap_size = k_ci * hi_l1_min * org_wi * fmap_dtype_size * DOUBLE_BUFFER_NUM * inner_batch
        wt_size = kb * n_l0 * weight_dtype_size * DOUBLE_BUFFER_NUM
        if fmap_size + wt_size + bias_fixp_min <= platform.l1_size:
            result["k_al1"] = ka
            result["k_bl1"] = kb
            k_idx = i
        else:
            break

    result["m_al1"] = m_l0
    result["n_bl1"] = n_l0

    # Try double buffering
    if result["k_al1"] != k_al1_full_size and result["k_bl1"] != k_bl1_full_size:
        result["pb_bl1"] = DOUBLE_BUFFER_NUM
        # Re-check buffer
        for v in [v * ci0_h_kw for v in calc_comm_factor(single_ci1, single_ci1)]:
            k_ci = v // (kernel_h * kernel_w)
            fmap_size = k_ci * hi_l1_min * org_wi * fmap_dtype_size * DOUBLE_BUFFER_NUM * inner_batch
            wt_size = result["k_bl1"] * n_l0 * weight_dtype_size * DOUBLE_BUFFER_NUM
            if fmap_size + wt_size + bias_fixp_min > platform.l1_size:
                result["pb_bl1"] = 1
                break

    return result


# ============================================================================
# L0/L1 Tiling (HW-mode) -- simplified formula-based approach
# ============================================================================

def l0_hw_tiling(
    single_ho: int, single_wo: int, single_co1: int,
    m0: int, k0: int, n0: int,
    fmap_dtype_size: int, weight_dtype_size: int,
    platform: PlatformInfo,
    org_hi: int, org_wi: int,
    kernel_h: int, kernel_w: int,
    stride_h: int, stride_w: int,
    dilation_h: int, dilation_w: int,
    is_c04: bool = False, is_dma: bool = False,
) -> Tuple[int, int, int, int]:
    """Compute L0 tiling (hoL0, woL0, kL0, nL0) for HW-mode."""
    pb_al0 = DOUBLE_BUFFER_NUM
    pb_bl0 = DOUBLE_BUFFER_NUM
    pb_cl0 = 1
    mad_type_size = 4

    # nL0 range
    n_l0_max = min(
        platform.l0_b_size // (k0 * pb_bl0 * weight_dtype_size),
        platform.l0_c_size // (m0 * pb_cl0 * mad_type_size),
    )
    n_l0_range = calc_comm_factor_with_power_of_two(single_co1, n_l0_max // n0)
    n_l0_range = [v * n0 for v in n_l0_range]

    # woL0 range
    m_l0_max = min(
        platform.l0_a_size // (k0 * pb_al0 * fmap_dtype_size),
        platform.l0_c_size // (n0 * pb_cl0 * mad_type_size),
    )
    wo_l0_max = min(m_l0_max, single_wo)
    wo_l0_range = calc_comm_factor_with_power_of_two(
        ceil_div(single_wo, m0), ceil_div(wo_l0_max, m0)
    )
    wo_l0_range = [v * m0 for v in wo_l0_range]

    # hoL0 range
    ho_l0_max = min(m_l0_max // single_wo, single_ho)
    ho_l0_max = max(ho_l0_max, 1)
    ho_l0_range = calc_comm_factor_with_power_of_two(single_ho, ho_l0_max)

    ho_l0 = ho_l0_range[0]
    wo_l0 = wo_l0_range[0]
    n_l0 = n_l0_range[0]
    k_l0 = k0

    def check_l0(hl0, wl0, kl0, nl0) -> bool:
        a_size = align_b(hl0 * wl0, m0) * align_b(kl0, k0) * pb_al0 * fmap_dtype_size
        b_size = align_b(kl0, k0) * align_b(nl0, n0) * pb_bl0 * weight_dtype_size
        c_size = align_b(hl0 * wl0, m0) * align_b(nl0, n0) * pb_cl0 * mad_type_size
        return (a_size <= platform.l0_a_size and
                b_size <= platform.l0_b_size and
                c_size <= platform.l0_c_size)

    def calc_l1_size(hl0, wl0, nl0) -> int:
        hi_l1 = infer_hi_l1(hl0, org_hi, stride_h, kernel_h, dilation_h)
        wi_l1 = infer_wi_l1(wl0, org_wi, stride_w, kernel_w, dilation_w)
        a_size = hi_l1 * wi_l1 * k0 * fmap_dtype_size * DOUBLE_BUFFER_NUM
        w_size = kernel_h * kernel_w * k0 * nl0 * weight_dtype_size * DOUBLE_BUFFER_NUM
        return a_size + w_size

    # Expand
    while check_l0(ho_l0, wo_l0, k_l0, n_l0) and calc_l1_size(ho_l0, wo_l0, n_l0) <= platform.l1_size:
        if n_l0 < ho_l0 * wo_l0:
            n_idx_cur = n_l0_range.index(n_l0)
            if n_idx_cur < len(n_l0_range) - 1:
                n_l0 = n_l0_range[n_idx_cur + 1]
                continue
        wo_idx = wo_l0_range.index(wo_l0)
        if wo_idx < len(wo_l0_range) - 1:
            wo_l0 = wo_l0_range[wo_idx + 1]
            continue
        ho_idx = ho_l0_range.index(ho_l0)
        if ho_idx < len(ho_l0_range) - 1:
            ho_l0 = ho_l0_range[ho_idx + 1]
            continue
        break

    # Back off if needed
    if not (check_l0(ho_l0, wo_l0, k_l0, n_l0) and
            calc_l1_size(ho_l0, wo_l0, n_l0) <= platform.l1_size):
        if n_l0 < ho_l0 * wo_l0:
            n_idx_cur = n_l0_range.index(n_l0)
            n_l0 = n_l0_range[max(0, n_idx_cur - 1)]
        else:
            wo_idx = wo_l0_range.index(wo_l0)
            wo_l0 = wo_l0_range[max(0, wo_idx - 1)]

    return ho_l0, wo_l0, k_l0, n_l0


def l1_hw_tiling(
    single_ho: int, single_wo: int, single_ci: int, single_ci1: int, single_co1: int,
    m0: int, k0: int, n0: int,
    fmap_dtype_size: int, weight_dtype_size: int,
    platform: PlatformInfo,
    org_hi: int, org_wi: int,
    kernel_h: int, kernel_w: int,
    stride_h: int, stride_w: int,
    dilation_h: int, dilation_w: int,
    ho_l0: int, wo_l0: int, n_l0: int,
    is_c04: bool = False, is_dma: bool = False,
    has_bias: bool = False, bias_dtype_size: int = 0,
) -> Dict:
    """Compute L1 tiling for HW-mode."""
    ci0_h_kw = kernel_h * kernel_w * k0

    if is_c04:
        k_al1_max = 1  # C04: kAL1 = 1 (cin=4 is fixed)
        k_bl1_max = align_b(C04_CIN_SIZE * kernel_h * kernel_w, k0)
    else:
        k_al1_max = single_ci1 * k0
        k_bl1_max = single_ci1 * ci0_h_kw

    n_bl1_max = single_co1 * n0
    ho_al1_max = single_ho
    wo_al1_max = align_b(single_wo, m0)

    # Max sizes
    hi_l1_max = infer_hi_l1(ho_al1_max, org_hi, stride_h, kernel_h, dilation_h)
    wi_l1_max = infer_wi_l1(wo_al1_max, org_wi, stride_w, kernel_w, dilation_w)
    a_l1_max = hi_l1_max * wi_l1_max * k_al1_max * fmap_dtype_size * DOUBLE_BUFFER_NUM
    b_l1_max = k_bl1_max * n_bl1_max * weight_dtype_size * DOUBLE_BUFFER_NUM
    bias_max = single_co1 * n0 * bias_dtype_size if has_bias else 0

    # Min sizes
    ho_l1_min = min(single_ho, ho_l0)
    wo_l1_min = min(align_b(single_wo, m0), wo_l0)
    hi_l1_min = infer_hi_l1(ho_l1_min, org_hi, stride_h, kernel_h, dilation_h)
    wi_l1_min = infer_wi_l1(wo_l1_min, org_wi, stride_w, kernel_w, dilation_w)
    a_l1_min = hi_l1_min * wi_l1_min * k0 * fmap_dtype_size * DOUBLE_BUFFER_NUM
    b_l1_min = ci0_h_kw * n_l0 * weight_dtype_size * DOUBLE_BUFFER_NUM
    bias_min = n_l0 * bias_dtype_size if has_bias else 0

    result = {
        "k_al1": 0, "k_bl1": 0, "ho_al1": 0, "wo_al1": 0, "n_bl1": 0,
        "iterate_mn_order": IterateMNOrder.ITER_M_FST,
        "bias_full_load": False, "fixp_full_load": False,
        "pb_al1": DOUBLE_BUFFER_NUM, "pb_bl1": DOUBLE_BUFFER_NUM,
    }

    # Check all full load
    if a_l1_max + b_l1_max + bias_min <= platform.l1_size:
        result["k_al1"] = k_al1_max
        result["k_bl1"] = k_bl1_max
        result["ho_al1"] = ho_al1_max
        result["wo_al1"] = wo_al1_max
        result["n_bl1"] = n_bl1_max
        result["bias_full_load"] = True
        result["pb_al1"] = 1
        result["pb_bl1"] = 1
        return result

    # Check BL1 full load
    if a_l1_min + b_l1_max + bias_max <= platform.l1_size:
        result["k_bl1"] = k_bl1_max
        result["n_bl1"] = n_bl1_max
        result["bias_full_load"] = True
        result["ho_al1"] = ho_l0
        result["wo_al1"] = wo_l0
        # Expand kAL1
        for v in calc_comm_factor(single_ci1, single_ci1):
            ka = v * k0
            hi = infer_hi_l1(ho_l0, org_hi, stride_h, kernel_h, dilation_h)
            wi = infer_wi_l1(wo_l0, org_wi, stride_w, kernel_w, dilation_w)
            a_size = hi * wi * ka * fmap_dtype_size * DOUBLE_BUFFER_NUM
            if a_size + b_l1_max + bias_max <= platform.l1_size:
                result["k_al1"] = ka
            else:
                break
        if result["k_al1"] == 0:
            result["k_al1"] = k0
        result["pb_bl1"] = 1
        result["iterate_mn_order"] = IterateMNOrder.ITER_M_FST
        return result

    # Check AL1 full load
    if a_l1_max + b_l1_min + bias_min <= platform.l1_size:
        result["k_al1"] = k_al1_max
        result["ho_al1"] = ho_al1_max
        result["wo_al1"] = wo_al1_max
        # Expand kBL1, nBL1
        for v in calc_comm_factor(single_ci1, single_ci1):
            kb = v * ci0_h_kw
            if is_c04:
                kb = align_b(C04_CIN_SIZE * kernel_h * kernel_w, k0)
            w_size = kb * n_l0 * weight_dtype_size * DOUBLE_BUFFER_NUM
            if a_l1_max + w_size + bias_min <= platform.l1_size:
                result["k_bl1"] = kb
            else:
                break
        if result["k_bl1"] == 0:
            result["k_bl1"] = ci0_h_kw
        for v in calc_comm_factor(
            ceil_div(single_co1 * n0, n_l0), ceil_div(single_co1 * n0, n_l0)
        ):
            w_size = result["k_bl1"] * (v * n_l0) * weight_dtype_size * DOUBLE_BUFFER_NUM
            if a_l1_max + w_size + bias_min <= platform.l1_size:
                result["n_bl1"] = v * n_l0
            else:
                break
        if result["n_bl1"] == 0:
            result["n_bl1"] = n_l0
        result["pb_al1"] = 1
        result["iterate_mn_order"] = IterateMNOrder.ITER_N_FST
        return result

    # Neither full load: best effort
    result["k_al1"] = k0
    result["k_bl1"] = ci0_h_kw
    result["ho_al1"] = ho_l0
    result["wo_al1"] = wo_l0
    result["n_bl1"] = n_l0
    result["pb_al1"] = DOUBLE_BUFFER_NUM
    result["pb_bl1"] = DOUBLE_BUFFER_NUM

    for v in calc_comm_factor(single_ci1, single_ci1):
        ka = v * k0
        kb = v * ci0_h_kw
        hi = infer_hi_l1(ho_l0, org_hi, stride_h, kernel_h, dilation_h)
        wi = infer_wi_l1(wo_l0, org_wi, stride_w, kernel_w, dilation_w)
        a_size = hi * wi * ka * fmap_dtype_size * DOUBLE_BUFFER_NUM
        w_size = kb * n_l0 * weight_dtype_size * DOUBLE_BUFFER_NUM
        if a_size + w_size + bias_min <= platform.l1_size:
            result["k_al1"] = ka
            result["k_bl1"] = kb
        else:
            break

    return result


# ============================================================================
# NumBlocks Decision (M-split / HW-split)
# ============================================================================

def conv_num_blocks_factor_mix(org_dim: int, input_range: List[int],
                                mix_range: List[int]) -> List[int]:
    """Merge factor lists."""
    tmp = [v for v in mix_range if v <= org_dim]
    merged = sorted(set(input_range) | set(tmp))
    return merged


def calc_total_cost_m_split(
    batch_dim: int, m_dim: int, n_dim: int, group_dim: int,
    batch: int, ho: int, wo: int, cur_ci: int, cur_co: int, cur_groups: int,
    kh: int, kw: int, m0: int, k0: int, n0: int, opt_group: bool,
) -> int:
    """Cost function for M-split numBlocks search."""
    ci1 = ceil_div(cur_ci, k0)
    co1 = ceil_div(cur_co, n0)
    m1 = ceil_div(align_b(ho * wo, m0), m_dim)

    load_fm = ceil_div(batch, batch_dim) * ceil_div(cur_groups, group_dim) * m1 * ci1 * k0
    load_wt = ceil_div(cur_groups, group_dim) * ci1 * kh * kw * k0 * ceil_div(batch, batch_dim)
    if not opt_group:
        load_wt *= ceil_div(co1 * n0, n_dim)

    load_out = (ceil_div(batch, batch_dim) * ceil_div(cur_groups, group_dim) *
                ceil_div(co1 * n0, n_dim) * m1)
    cube_cost = (ceil_div(batch, batch_dim) * ceil_div(cur_groups, group_dim) *
                 ceil_div(co1, n_dim) * ci1 * kh * kw * m1)

    bw_coeff = 1 if (opt_group or cur_groups > 1) else 4
    return (load_fm + load_wt * bw_coeff + load_out) // 128 + cube_cost


def _num_blocks_ranges(aicore_num: int, batch: int, cur_co: int, cur_groups: int,
                       n0: int) -> Tuple[List[int], List[int], List[int]]:
    """Common batch/n/group range initialization for numBlocks search."""
    # batchRange
    batch_range = calc_comm_factor(batch, aicore_num)
    if batch >= 2 * aicore_num:
        batch_range = calc_comm_factor(aicore_num, aicore_num)
    else:
        batch_range = conv_num_blocks_factor_mix(
            batch, batch_range, calc_comm_factor(aicore_num, aicore_num))

    # nRange
    n_range = calc_comm_factor(ceil_div(cur_co, n0), aicore_num)
    n_range.append(1)

    # groupRange
    group_range = calc_comm_factor(cur_groups, aicore_num)
    if cur_groups >= 2 * aicore_num:
        group_range = calc_comm_factor(aicore_num, aicore_num)
    else:
        group_range = conv_num_blocks_factor_mix(
            cur_groups, group_range, calc_comm_factor(aicore_num, aicore_num))
    group_range.append(1)

    return batch_range, n_range, group_range


def num_blocks_m_split(
    aicore_num: int,
    batch: int, ho: int, wo: int,
    cur_ci: int, cur_co: int, cur_groups: int,
    kh: int, kw: int,
    m0: int, k0: int, n0: int, opt_group: bool,
) -> NumBlocksResult:
    """Exact backtracking numBlocks for M-split."""
    if aicore_num == 0:
        aicore_num = 32

    # batchRange, nRange, groupRange
    batch_range, n_range, group_range = _num_blocks_ranges(
        aicore_num, batch, cur_co, cur_groups, n0)

    # mRange
    m1 = ceil_div(align_b(ho * wo, m0), m0)
    m_range = calc_comm_factor(m1, aicore_num)
    m_range = conv_num_blocks_factor_mix(m1, m_range, calc_comm_factor(aicore_num, aicore_num))

    # Init
    nb = NumBlocksResult()
    min_cost = calc_total_cost_m_split(1, 1, 1, 1, batch, ho, wo, cur_ci, cur_co,
                                        cur_groups, kh, kw, m0, k0, n0, opt_group)

    # Backtracking search
    for b in batch_range:
        if b > aicore_num:
            continue
        for m in m_range:
            if b * m > aicore_num:
                continue
            for n in n_range:
                if b * m * n > aicore_num:
                    continue
                for g in group_range:
                    if b * m * n * g > aicore_num:
                        continue
                    cost = calc_total_cost_m_split(b, m, n, g, batch, ho, wo, cur_ci, cur_co,
                                                    cur_groups, kh, kw, m0, k0, n0, opt_group)
                    if cost < min_cost:
                        min_cost = cost
                        nb.batch_dim = b
                        nb.m_dim = m
                        nb.n_dim = n
                        nb.group_dim = g

    return nb


def num_blocks_hw_split(
    aicore_num: int,
    batch: int, ho: int, wo: int,
    cur_ci: int, cur_co: int, cur_groups: int,
    kh: int, kw: int,
    n0: int, opt_group: bool,
) -> NumBlocksResult:
    """NumBlocks for HW-split."""
    if aicore_num == 0:
        aicore_num = 32

    batch_range, n_range, group_range = _num_blocks_ranges(
        aicore_num, batch, cur_co, cur_groups, n0)

    ho_range = calc_comm_factor(ho, aicore_num)
    ho_range = conv_num_blocks_factor_mix(ho, ho_range, calc_comm_factor(aicore_num, aicore_num))

    wo_range = calc_comm_factor(wo, aicore_num)
    wo_range = conv_num_blocks_factor_mix(wo, wo_range, calc_comm_factor(aicore_num, aicore_num))

    best_total = 1
    best_waste = float('inf')
    nb = NumBlocksResult()

    for b in batch_range:
        if b > aicore_num:
            continue
        for h in ho_range:
            if b * h > aicore_num:
                continue
            for w in wo_range:
                if b * h * w > aicore_num:
                    continue
                for n in n_range:
                    if b * h * w * n > aicore_num:
                        continue
                    for g in group_range:
                        total = b * h * w * n * g
                        if total > aicore_num:
                            continue
                        waste = aicore_num - total
                        if total > best_total or (total == best_total and waste < best_waste):
                            best_total = total
                            best_waste = waste
                            nb.batch_dim = b
                            nb.ho_dim = h
                            nb.wo_dim = w
                            nb.n_dim = n
                            nb.group_dim = g

    return nb


# ============================================================================
# TilingKey Computation
# ============================================================================

FMP_TILING_NAMES = {0: "FULLLOAD_AL1", 1: "ONLY_M_FULLLOAD", 2: "OTHER"}
WT_TILING_NAMES = {0: "FULLLOAD_BL1", 1: "ONLY_N_FULLLOAD", 2: "OTHER"}
L1_PP_NAMES = {0: "ALL_CLOSE", 1: "AL1/BL0_OPEN", 2: "BL1/AL0_OPEN", 3: "ALL_OPEN"}
L0_PP_NAMES = {0: "ALL_CLOSE", 1: "AL0_OPEN", 2: "BL0_OPEN", 3: "ALL_OPEN"}


def compute_tiling_key(
    t: TilingData, nb: NumBlocksResult,
    ci: int, cur_co: int, kh: int, kw: int,
    weight_dtype: ConvDtype, groups_active: bool, opt_group: bool, m_split: bool,
) -> TilingKeyParams:
    """Compute tiling key from single-core tiling result."""
    kp = TilingKeyParams()
    n0 = 16
    fmap_dtype = weight_dtype
    k0 = MKN_TABLE.get(weight_dtype, (16, 16, 16))[1]
    m0 = MKN_TABLE.get(fmap_dtype, (16, 16, 16))[0]

    # --- fmpTiling ---
    if not groups_active:
        ci1 = ceil_div(ci, k0)
        fmp_k_size = ci1 * kh * kw * k0
        k_al1_full = (t.k_al1 == fmp_k_size)

        if m_split:
            m1_full = ((t.inner_batch == 1 and t.single_core_ho <= t.ho_l1) or
                        (t.inner_batch == t.single_core_batch))
            m0_full = (t.ho_l1 == t.ho_l0)
            if k_al1_full and m1_full:
                kp.fmp_tiling = 0
            elif not k_al1_full and m1_full and m0_full:
                kp.fmp_tiling = 1
            else:
                kp.fmp_tiling = 2
        else:
            ho_full = (t.single_core_ho <= t.ho_l1)
            wo_full = (t.single_core_wo <= t.wo_l1 and
                        not (ceil_div(t.single_core_wo, t.wo_l0) > 1 and
                             t.single_core_wo % m0 > 0 and t.ho_l0 > 1))
            ho0_full = (t.ho_l1 == t.ho_l0)
            wo0_full = (t.wo_l1 == t.wo_l0)
            l1_full = ho_full and wo_full
            l0_full = ho0_full and wo0_full
            if k_al1_full and l1_full:
                kp.fmp_tiling = 0
            elif not k_al1_full and l1_full and l0_full:
                kp.fmp_tiling = 1
            else:
                kp.fmp_tiling = 2

    # --- weightTiling ---
    if not groups_active:
        ci1 = ceil_div(ci, k0)
        weight_k_size = ci1 * kh * kw * k0
        sc_n_size = align_b(ceil_div(align_b(cur_co, n0), nb.n_dim), n0)
        k_bl1_full = (t.k_bl1 == weight_k_size)
        n_bl1_full = (t.n_bl1 == sc_n_size)
        if k_bl1_full and n_bl1_full:
            kp.weight_tiling = 0
        elif not k_bl1_full and t.n_l0 == sc_n_size:
            kp.weight_tiling = 1
        else:
            kp.weight_tiling = 2

    # --- ping-pong ---
    l1_pb = (t.p_buffer_flag & 0x18) >> 3
    kp.l1_ping_pong = 3 if (groups_active and l1_pb in [2, 3]) else (0 if groups_active else l1_pb)
    kp.l0_ping_pong = t.p_buffer_flag & 0x03
    kp.output_order = 1 if m_split else 0
    kp.iter_order = t.iterate_mn_order
    kp.group_type = 2 if opt_group else (1 if groups_active else 0)
    kp.weight_ub_trans = 1 if (t.b_ub_n_step > 0 and t.b_ub_k_step > 0) else 0
    kp.fmap_copy_mode = 1 if (t.kh_ub > 0 and t.kw_ub > 0) else 0
    if t.inner_batch > 1:
        kp.inner_batch = 1 if (kh == 1 and kw == 1) else 2
    else:
        kp.inner_batch = 0

    return kp


# ============================================================================
# Core tiling engine
# ============================================================================

def compute_tiling(
    batch: int, ci: int, hi: int, wi: int, co: int,
    kh: int, kw: int,
    stride_h: int = 1, stride_w: int = 1,
    pad_top: int = 0, pad_bottom: int = 0,
    pad_left: int = 0, pad_right: int = 0,
    dilation_h: int = 1, dilation_w: int = 1,
    groups: int = 1,
    dtype_str: str = "fp16",
    output_order: int = 1,  # 0=HW, 1=M
    aicore_num: int = 32,
    platform: PlatformInfo = None,
) -> Tuple[TilingData, NumBlocksResult, TilingKeyParams, bool, str]:
    """Main tiling computation entry point.

    Returns (tiling_data, num_blocks, tiling_key, m_split, error_msg).
    """
    if platform is None:
        platform = PlatformInfo()

    # Output size
    ho = (hi + pad_top + pad_bottom - dilation_h * (kh - 1) - 1) // stride_h + 1
    wo = (wi + pad_left + pad_right - dilation_w * (kw - 1) - 1) // stride_w + 1
    if ho <= 0 or wo <= 0:
        return None, None, None, False, f"Invalid output size: ho={ho}, wo={wo}"

    dtype = dtype_from_str(dtype_str)
    out_dtype = ConvDtype.FLOAT16 if dtype == ConvDtype.INT8 else dtype
    m0, k0, n0 = MKN_TABLE.get(dtype, (16, 16, 16))
    m_size = ho * wo
    groups_active = groups > 1

    # Per-group dimensions
    cur_ci = ci // groups if groups_active else ci
    cur_co = co // groups if groups_active else co

    # Opt-group computation
    opt_group = False
    enlarge_val = 0
    cin_opt = 0
    cout_opt = 0
    group_opt_val = 0

    if groups_active:
        ci_per_group = ci // groups
        co_per_group = co // groups
        enlarge_val = min(
            lcm(lcm(ci_per_group, k0) // ci_per_group,
                lcm(co_per_group, n0) // co_per_group),
            groups,
        )
        group_opt_val = ceil_div(groups, enlarge_val)
        cout_opt = co_per_group * enlarge_val
        cin_opt = ci_per_group * enlarge_val

        # Check if opt-group weight fits in UB
        wdt_size = DTYPE_SIZE_TAB.get(dtype, 2)
        ub_required = (align_b(cin_opt, k0) * kh * kw *
                       align_b(cout_opt, n0) * 2 * wdt_size)
        if enlarge_val > 1 and ub_required <= platform.ub_size - 256:
            opt_group = True
            cur_ci = cin_opt
            cur_co = cout_opt

    # Step 1: Split mode
    m_split = output_order == OutputOrder.M

    # Step 2: NumBlocks
    nb_groups = group_opt_val if opt_group else (groups if groups_active else 1)
    if m_split:
        nb = num_blocks_m_split(aicore_num, batch, ho, wo, cur_ci, cur_co, nb_groups,
                                 kh, kw, m0, k0, n0, opt_group)
    else:
        nb = num_blocks_hw_split(aicore_num, batch, ho, wo, cur_ci, cur_co, nb_groups,
                                  kh, kw, n0, opt_group)

    # Step 3: Single-core shapes
    single_core_co = align_b(ceil_div(align_b(cur_co, n0), nb.n_dim), n0)
    single_core_batch = ceil_div(batch, nb.batch_dim)

    if m_split:
        single_core_m = ceil_div(align_b(m_size, m0), nb.m_dim)
        single_core_ho = 0
        single_core_wo = 0
    else:
        single_core_ho = ceil_div(ho, nb.ho_dim)
        single_core_wo = ceil_div(wo, nb.wo_dim)
        single_core_m = 0

    # Group params
    enlarge = 0
    s_groups = 0
    s_group_opt = 0
    if opt_group:
        s_groups = enlarge_val
        s_group_opt = ceil_div(group_opt_val, nb.group_dim)
        enlarge = int(enlarge_val)
    elif groups_active:
        s_group_opt = ceil_div(cur_co, nb.group_dim)
        s_groups = 1
        enlarge = 1

    # Single-core Ci = original Ci (weight shape unchanged, kernel replicated per group)
    single_core_ci = cur_ci

    t = TilingData()
    t.org_hi = hi
    t.org_wi = wi
    t.org_ho = ho
    t.org_wo = wo
    t.org_hix_wi = hi * wi
    t.org_ci = ci
    t.org_co = co
    t.kernel_h = kh
    t.kernel_w = kw
    t.stride_h = stride_h
    t.stride_w = stride_w
    t.dilation_h = dilation_h
    t.dilation_w = dilation_w
    t.pad_top = pad_top
    t.pad_bottom = pad_bottom
    t.pad_left = pad_left
    t.pad_right = pad_right
    t.groups = groups
    t.has_bias = 1

    fmap_dtype_size = DTYPE_SIZE_TAB.get(dtype, 2)
    weight_dtype_size = fmap_dtype_size
    bias_dtype_size = 4 if dtype in [ConvDtype.INT8, ConvDtype.HIFLOAT8] else fmap_dtype_size

    is_c04 = False  # Simplified: not supporting C04 mode
    is_dma = False  # Simplified

    single_ci1 = 1 if is_c04 else ceil_div(single_core_ci, k0)
    single_co1 = ceil_div(single_core_co, n0)

    # Step 4: L0 + L1 tiling
    if m_split:
        # M-mode L0
        m_l0, k_l0, n_l0, inner_batch = l0_tiling_mmode(
            single_core_m, single_ci1, single_co1,
            m0, k0, n0, fmap_dtype_size, weight_dtype_size, platform,
            hi, wi, ho, wo, kh, kw,
            is_c04, is_dma,
        )

        # M-mode L1
        l1_res = l1_tiling_mmode(
            single_core_m, single_core_ci, single_ci1, single_co1,
            single_core_batch,
            m0, k0, n0, fmap_dtype_size, weight_dtype_size, platform,
            hi, wi, ho, wo, kh, kw,
            stride_h, stride_w, dilation_h, dilation_w,
            m_l0, n_l0, k_l0, inner_batch,
            is_c04, is_dma,
            has_bias=True, bias_dtype_size=bias_dtype_size,
        )

        k_al1 = l1_res["k_al1"]
        k_bl1 = l1_res["k_bl1"]
        m_al1 = l1_res["m_al1"]
        n_bl1 = l1_res["n_bl1"]
        iterate_mn_order = l1_res["iterate_mn_order"]
        bias_full = l1_res["bias_full_load"]
        fixp_full = l1_res["fixp_full_load"]
        pb_al1 = l1_res["pb_al1"]
        pb_bl1 = l1_res["pb_bl1"]

        # Fill TilingData for M-mode
        t.single_core_batch = single_core_batch
        t.single_core_ho = single_core_m  # M-mode uses ho field for M
        t.single_core_wo = 0
        t.single_core_ci = single_core_ci
        t.single_core_co = single_core_co

        t.ho_l1 = m_al1
        t.wo_l1 = 0
        t.k_al1 = k_al1
        t.k_bl1 = k_bl1
        t.n_bl1 = n_bl1

        t.ho_l0 = m_l0
        t.wo_l0 = 0
        t.k_l0 = k_l0
        t.n_l0 = n_l0

        t.inner_batch = inner_batch
        t.iterate_mn_order = int(iterate_mn_order)
        t.bias_full_load_flag = 1 if bias_full else 0
        t.fixp_params_full_load_flag = 1 if fixp_full else 0

    else:
        # HW-mode L0
        ho_l0, wo_l0, k_l0, n_l0 = l0_hw_tiling(
            single_core_ho, single_core_wo, single_co1,
            m0, k0, n0, fmap_dtype_size, weight_dtype_size, platform,
            hi, wi, kh, kw, stride_h, stride_w, dilation_h, dilation_w,
            is_c04, is_dma,
        )

        # HW-mode L1
        l1_res = l1_hw_tiling(
            single_core_ho, single_core_wo, single_core_ci,
            single_ci1, single_co1,
            m0, k0, n0, fmap_dtype_size, weight_dtype_size, platform,
            hi, wi, kh, kw, stride_h, stride_w, dilation_h, dilation_w,
            ho_l0, wo_l0, n_l0,
            is_c04, is_dma,
            has_bias=True, bias_dtype_size=bias_dtype_size,
        )

        k_al1 = l1_res["k_al1"]
        k_bl1 = l1_res["k_bl1"]
        ho_al1 = l1_res["ho_al1"]
        wo_al1 = l1_res["wo_al1"]
        n_bl1 = l1_res["n_bl1"]
        iterate_mn_order = l1_res["iterate_mn_order"]
        bias_full = l1_res["bias_full_load"]
        fixp_full = l1_res["fixp_full_load"]
        pb_al1 = l1_res["pb_al1"]
        pb_bl1 = l1_res["pb_bl1"]

        # Fill TilingData for HW-mode
        t.single_core_batch = single_core_batch
        t.single_core_ho = single_core_ho
        t.single_core_wo = single_core_wo
        t.single_core_ci = single_core_ci
        t.single_core_co = single_core_co

        t.ho_l1 = ho_al1
        t.wo_l1 = wo_al1
        t.k_al1 = k_al1
        t.k_bl1 = k_bl1
        t.n_bl1 = n_bl1

        t.ho_l0 = ho_l0
        t.wo_l0 = wo_l0
        t.k_l0 = k_l0
        t.n_l0 = n_l0

        t.inner_batch = 1
        t.iterate_mn_order = int(iterate_mn_order)
        t.bias_full_load_flag = 1 if bias_full else 0
        t.fixp_params_full_load_flag = 1 if fixp_full else 0

    # Group fields
    if groups_active:
        t.enlarge = enlarge
        t.single_core_groups = s_groups
        t.single_core_group_opt = s_group_opt

    # Scalar params (matching SetScalarParams)
    kernel_hx_w = kh * kw
    t.kernel_hx_kernel_w = kernel_hx_w
    t.kernel_hx_kernel_wx_kernel_d = kernel_hx_w

    # valueInKSize: for non-DMA/C04, khL1xhwL1 = kernel_hx_w
    kernel_value_in_k = kernel_hx_w
    t.cin_a_in_core = t.k_al1 // kernel_value_in_k if kernel_value_in_k > 0 else 0
    k_al1_tail = (single_core_ci * kernel_value_in_k) % t.k_al1
    k_al1_tail = k_al1_tail if k_al1_tail != 0 else t.k_al1
    k_bl1_tail = (single_core_ci * kernel_value_in_k) % t.k_bl1
    k_bl1_tail = k_bl1_tail if k_bl1_tail != 0 else t.k_bl1
    t.cin_a_tail_in_core = k_al1_tail // kernel_value_in_k if kernel_value_in_k > 0 else 0
    t.cin_b_in_core = t.k_bl1 // kernel_value_in_k if kernel_value_in_k > 0 else 0
    t.cin_b_tail_in_core = k_bl1_tail // kernel_value_in_k if kernel_value_in_k > 0 else 0

    if m_split:
        t.m_step = align_b(t.ho_l0, m0)
        t.fmap_k_stride = t.m_step // m0 if m0 > 0 else 0
    else:
        t.m_step = align_b(t.ho_l0 * t.wo_l0, m0)
        t.fmap_k_stride = t.m_step // m0 if m0 > 0 else 0

    t.n_step = ceil_div(t.n_l0, n0)
    t.k_step = t.k_l0 // k0 if k0 > 0 else 0
    t.weight_k_stride = ceil_div(t.n_bl1, n0)
    t.cin_offset_block_in_gm = t.cin_a_in_core * t.org_hix_wi
    t.cout_offset_block = (ci // groups) * kernel_hx_w if groups > 0 else ci * kernel_hx_w
    t.n_l1_div_block_size = t.n_bl1 // n0 if n0 > 0 else 0
    t.multi_n_bl1 = ceil_div(t.n_bl1, t.n_l0) if t.n_l0 > 0 else 0

    # pBufferFlag
    pb_al0 = DOUBLE_BUFFER_NUM
    pb_bl0 = DOUBLE_BUFFER_NUM
    pb_cl0 = 1
    p_buffer_flag = 0
    p_buffer_flag |= (pb_bl0 == DOUBLE_BUFFER_NUM and 1 or 0)  # bit 0
    p_buffer_flag = (p_buffer_flag << 1) | (pb_al0 == DOUBLE_BUFFER_NUM and 1 or 0)  # bit 1
    p_buffer_flag = (p_buffer_flag << 1) | (pb_bl1 == DOUBLE_BUFFER_NUM and 1 or 0)  # bit 2
    p_buffer_flag = (p_buffer_flag << 1) | (pb_al1 == DOUBLE_BUFFER_NUM and 1 or 0)  # bit 3
    p_buffer_flag = (p_buffer_flag << 1) | (pb_cl0 == DOUBLE_BUFFER_NUM and 1 or 0)  # bit 4
    t.p_buffer_flag = p_buffer_flag

    # AL1 space size
    if m_split:
        a_l1_space = t.cin_a_in_core * hi * wi * fmap_dtype_size
    else:
        hi_l1_max = (t.ho_l1 - 1) * stride_h + (kh - 1) * dilation_h + 1
        hi_l1_max = min(hi_l1_max, hi)
        wi_l1_max = (t.wo_l1 - 1) * stride_w + (kw - 1) * dilation_w + 1
        wi_l1_max = min(wi_l1_max, wi)
        a_l1_space = t.cin_a_in_core * hi_l1_max * wi_l1_max * fmap_dtype_size
    t.a_l1_space_size = align_b(a_l1_space, C0_SIZE) * t.inner_batch

    # TilingKey
    kp = compute_tiling_key(t, nb, ci, cur_co, kh, kw, dtype, groups_active, opt_group, m_split)

    return t, nb, kp, m_split, ""


# ============================================================================
# Output formatting
# ============================================================================

def print_tiling_result(t: TilingData, nb: NumBlocksResult, kp: TilingKeyParams,
                         m_split: bool, batch: int, ci: int, co: int,
                         hi: int, wi: int, ho: int, wo: int,
                         kh: int, kw: int, groups: int,
                         stride_h: int, stride_w: int,
                         dtype_str: str, aicore_num: int,
                         opt_group: bool):
    """Pretty-print tiling results."""
    dtype = dtype_from_str(dtype_str)
    m0, k0, n0 = MKN_TABLE.get(dtype, (16, 16, 16))

    groups_active = groups > 1

    print("=" * 70)
    print("  Conv2D Formula-Based Tiling Result")
    print("=" * 70)
    print(f"  Shape:  N={batch} C={ci} H={hi} W={wi}  Co={co} Kh={kh} Kw={kw}  Ho={ho} Wo={wo}")
    print(f"  Attrs:  stride={stride_h}x{stride_w} dil=1x1 groups={groups}  dtype={dtype_str}  cores={aicore_num}")
    print(f"  Group:  {'OPT_GROUP' if opt_group else ('ORI_GROUP' if groups_active else 'NORMAL')}")
    print(f"  Split:  {'M-split' if m_split else 'HW-split'}  m0={m0} n0={n0} k0={k0}")

    # NumBlocks
    print(f"\n  --- Multi-Core NumBlocks ---")
    total = 1
    if m_split:
        print(f"  batchDim={nb.batch_dim}  mDim={nb.m_dim}  nDim={nb.n_dim}  groupDim={nb.group_dim}")
        total = nb.batch_dim * nb.m_dim * nb.n_dim * nb.group_dim
    else:
        print(f"  batchDim={nb.batch_dim}  hoDim={nb.ho_dim}  woDim={nb.wo_dim}  "
              f"nDim={nb.n_dim}  groupDim={nb.group_dim}")
        total = nb.batch_dim * nb.ho_dim * nb.wo_dim * nb.n_dim * nb.group_dim
    print(f"  Total blocks: {total}")

    # Single-core shapes
    print(f"\n  --- Single-Core Shapes ---")
    if m_split:
        print(f"  singleCoreM={t.single_core_ho}  singleCoreCo={t.single_core_co}  "
              f"singleCoreBatch={t.single_core_batch}  singleCoreCi={t.single_core_ci}")
    else:
        print(f"  singleCoreHo={t.single_core_ho}  singleCoreWo={t.single_core_wo}  "
              f"singleCoreCo={t.single_core_co}  singleCoreBatch={t.single_core_batch}  "
              f"singleCoreCi={t.single_core_ci}")

    # Tiling result
    print(f"\n  --- Single-Core Tiling ---")
    print(f"  L1:  hoL1={t.ho_l1}  woL1={t.wo_l1}  kAL1={t.k_al1}  kBL1={t.k_bl1}  "
          f"nBL1={t.n_bl1}")
    print(f"  L0:  hoL0={t.ho_l0}  woL0={t.wo_l0}  kL0={t.k_l0}  nL0={t.n_l0}")
    print(f"  M/K/N step:  mStep={t.m_step}  kStep={t.k_step}  nStep={t.n_step}  "
          f"innerBatch={t.inner_batch}")
    print(f"  Buffer:  pBufferFlag={t.p_buffer_flag:#x}  aL1Space={t.a_l1_space_size}")
    print(f"  Scalar:  cinA={t.cin_a_in_core}  cinATail={t.cin_a_tail_in_core}  "
          f"cinB={t.cin_b_in_core}  fmapKStr={t.fmap_k_stride}  wtKStr={t.weight_k_stride}")
    if groups_active:
        print(f"  Groups:  groups={t.groups}  enlarge={t.enlarge}  "
              f"singleGroups={t.single_core_groups}  singleGroupOpt={t.single_core_group_opt}")

    # TilingKey
    pp1 = list(L1_PP_NAMES.keys())
    pp0 = list(L0_PP_NAMES.keys())
    print(f"\n  --- TilingKey ---")
    print(f"  fmpTiling      ={kp.fmp_tiling} ({FMP_TILING_NAMES.get(kp.fmp_tiling, '?')})")
    print(f"  weightTiling   ={kp.weight_tiling} ({WT_TILING_NAMES.get(kp.weight_tiling, '?')})")
    print(f"  l1PingPong     ={kp.l1_ping_pong} ({L1_PP_NAMES.get(kp.l1_ping_pong, '?')})")
    print(f"  l0PingPong     ={kp.l0_ping_pong} ({L0_PP_NAMES.get(kp.l0_ping_pong, '?')})")
    print(f"  outputOrder    ={kp.output_order} ({'M-mode' if kp.output_order else 'HW-mode'})")
    print(f"  iterOrder      ={kp.iter_order} ({'N_FIRST' if kp.iter_order else 'M_FIRST'})")
    group_names = {0: "NORMAL", 1: "ORI_GROUP", 2: "OPT_GROUP"}
    print(f"  groupType      ={kp.group_type} ({group_names.get(kp.group_type, '?')})")
    print(f"  weightUbTrans  ={kp.weight_ub_trans}  fmapCopyMode={kp.fmap_copy_mode}")
    ib_names = {0: "SINGLE", 1: "1x1_MULTI", 2: "MULTI"}
    print(f"  innerBatch     ={kp.inner_batch} ({ib_names.get(kp.inner_batch, '?')})")

    # BlockDim
    block_dim = total
    print(f"\n  BlockDim (for kernel dispatch): {block_dim}")
    print("=" * 70)


# ============================================================================
# CLI
# ============================================================================

def main():
    parser = argparse.ArgumentParser(
        description="Conv2D Formula-Based Tiling",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Normal convolution (ResNet50 first layer)
  python conv_tiling.py -n 1 -c 64 -hi 56 -wi 56 -co 64 -kh 3 -kw 3

  # Depthwise convolution
  python conv_tiling.py -n 1 -c 64 -hi 56 -wi 56 -co 64 -kh 3 -kw 3 -g 64

  # Different data types
  python conv_tiling.py -n 1 -c 64 -h 56 -w 56 -co 128 -kh 3 -kw 3 -t fp16
  python conv_tiling.py -n 1 -c 64 -h 56 -w 56 -co 128 -kh 3 -kw 3 -t fp32

  # HW-mode
  python conv_tiling.py -n 1 -c 64 -hi 56 -wi 56 -co 64 -kh 3 -kw 3 -m 0
        """,
    )
    parser.add_argument("-n", type=int, default=1, help="Batch size (default: 1)")
    parser.add_argument("-c", type=int, default=64, help="Input channels (default: 64)")
    parser.add_argument("-hi", type=int, default=56, help="Input height (default: 56)")
    parser.add_argument("-wi", type=int, default=56, help="Input width (default: 56)")
    parser.add_argument("-co", type=int, default=64, help="Output channels (default: 64)")
    parser.add_argument("-kh", type=int, default=3, help="Kernel height (default: 3)")
    parser.add_argument("-kw", type=int, default=3, help="Kernel width (default: 3)")
    parser.add_argument("-sh", type=int, default=1, help="Stride H (default: 1)")
    parser.add_argument("-sw", type=int, default=1, help="Stride W (default: 1)")
    parser.add_argument("-pt", type=int, default=1, help="Pad top (default: 1)")
    parser.add_argument("-pb", type=int, default=1, help="Pad bottom (default: 1)")
    parser.add_argument("-pl", type=int, default=1, help="Pad left (default: 1)")
    parser.add_argument("-pr", type=int, default=1, help="Pad right (default: 1)")
    parser.add_argument("-dh", type=int, default=1, help="Dilation H (default: 1)")
    parser.add_argument("-dw", type=int, default=1, help="Dilation W (default: 1)")
    parser.add_argument("-g", type=int, default=1, help="Groups (default: 1)")
    parser.add_argument("-t", type=str, default="fp16",
                        help="Data type: fp16/fp32/bf16/int8 (default: fp16)")
    parser.add_argument("-m", type=int, default=1,
                        help="Output order: 0=HW-mode, 1=M-mode (default: 1)")
    parser.add_argument("--cores", type=int, default=32,
                        help="Number of AI cores (default: 32)")

    args = parser.parse_args()

    # Output size
    ho = (args.hi + args.pt + args.pb - args.dh * (args.kh - 1) - 1) // args.sh + 1
    wo = (args.wi + args.pl + args.pr - args.dw * (args.kw - 1) - 1) // args.sw + 1

    if ho <= 0 or wo <= 0:
        print(f"Error: Invalid output size ho={ho}, wo={wo}")
        sys.exit(1)

    t, nb, kp, m_split, err = compute_tiling(
        batch=args.n, ci=args.c, hi=args.hi, wi=args.wi, co=args.co,
        kh=args.kh, kw=args.kw,
        stride_h=args.sh, stride_w=args.sw,
        pad_top=args.pt, pad_bottom=args.pb,
        pad_left=args.pl, pad_right=args.pr,
        dilation_h=args.dh, dilation_w=args.dw,
        groups=args.g,
        dtype_str=args.t,
        output_order=args.m,
        aicore_num=args.cores,
    )

    if err:
        print(f"Error: {err}")
        sys.exit(1)

    groups_active = args.g > 1
    opt_group = (kp.group_type == 2)

    print_tiling_result(t, nb, kp, m_split, args.n, args.c, args.co,
                         args.hi, args.wi, ho, wo,
                         args.kh, args.kw, args.g,
                         args.sh, args.sw,
                         args.t, args.cores, opt_group)

    # Verify: check that critical tiling fields are non-zero
    errors = []
    if t.n_l0 == 0:
        errors.append("nL0 is 0")
    if t.k_l0 == 0:
        errors.append("kL0 is 0")
    if t.n_bl1 == 0:
        errors.append("nBL1 is 0")
    if t.k_al1 == 0:
        errors.append("kAL1 is 0")
    if t.k_bl1 == 0:
        errors.append("kBL1 is 0")

    if errors:
        print(f"\n  *** WARNING: Tiling issues detected: {', '.join(errors)}")
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
