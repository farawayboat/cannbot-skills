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
Reduction Tiling Algorithm — Fallback Reference Implementation.

Covers: ReduceSum, ReduceMax, Softmax, LayerNorm, ArgMax.
Supports: Axis collapse → AR/ARA mode routing → FullLoad/ColSplit/RowSplit.
"""

import math
import logging
from dataclasses import dataclass
from typing import List, Optional, Tuple

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
VECTOR_REG_WIDTH = 256           # vector register width (bits)
A0_TILE_BASE_FP32 = 64           # minimal A0 alignment (FP32 = 256/32)
A0_TILE_BASE_FP16 = 128          # minimal A0 alignment (FP16 = 256/16)
REPEAT_MAX = 255                 # Reduce API repeatTimes上限


@dataclass
class _ReductionConfig:
    """Packed reduction config to reduce argument count."""
    dtype_bytes: int
    ub_size: int
    core_num: int


@dataclass
class ReductionTilingData:
    """Reduction tiling output."""

    # Problem shape after collapse
    mode: str = "AR"                     # "AR" or "ARA"
    sub_mode: str = "FullLoad"            # "FullLoad" / "ColSplit" / "RowSplit"
    outer_dim: int = 1                    # outer A axis (was A1)
    reduce_dim: int = 0                   # reduce axis (was R)
    inner_dim: int = 1                    # inner A axis, ARA only (was A0)

    # Multi-core
    core_num: int = 0
    used_core_num: int = 0
    tiles_per_core: int = 0

    # UB split
    tile_a0_len: int = 0                 # A0 inner split size (ARA)
    r_chunk_size: int = 0                # R chunk size (ColSplit/RowSplit)
    ub_former: int = 0                   # UB elements per tile
    row_per_loop: int = 0                # rows per UB loop (ARA)

    # tmpBuffer
    tmp_buf_size: int = 0

    # Branch flags
    is_full_load: bool = True
    use_pattern_ra: bool = False         # Pattern::Reduce::RA
    enable_group_reduce: bool = False
    enable_welford: bool = False
    enable_dichotomy: bool = False
    with_index: bool = False

    # Workspace (Group Reduce)
    workspace_size: int = 0

    dtype: str = "fp32"
    dtype_bytes: int = 4

    def to_dict(self) -> dict:
        return {
            "mode": self.mode,
            "sub_mode": self.sub_mode,
            "outer_dim": self.outer_dim,
            "reduce_dim": self.reduce_dim,
            "inner_dim": self.inner_dim,
            "core_num": self.core_num,
            "tile_a0_len": self.tile_a0_len,
            "r_chunk_size": self.r_chunk_size,
            "ub_former": self.ub_former,
            "row_per_loop": self.row_per_loop,
            "tmp_buf_size": self.tmp_buf_size,
            "is_full_load": self.is_full_load,
            "use_pattern_ra": self.use_pattern_ra,
            "enable_group_reduce": self.enable_group_reduce,
            "workspace_size": self.workspace_size,
        }


# ---------------------------------------------------------------------------
# Step 0: Axis collapse — flatten shape into A/R alternating sequence
# ---------------------------------------------------------------------------

def collapse_axes(
    shape: List[int],
    axes: List[int],
) -> Tuple[List[int], List[str]]:
    """
    Collapse N-d shape + axes into A/R alternating sequence.

    Returns: (collapsed_dims, type_tags) where type_tags[i] ∈ {"A", "R"}
    """
    rank = len(shape)
    is_reduce = [False] * rank
    for ax in axes:
        is_reduce[ax] = True

    merged_dims = [shape[0]]
    merged_tags = ["R" if is_reduce[0] else "A"]

    for i in range(1, rank):
        tag = "R" if is_reduce[i] else "A"
        if tag == merged_tags[-1]:
            merged_dims[-1] *= shape[i]
        else:
            merged_dims.append(shape[i])
            merged_tags.append(tag)

    return merged_dims, merged_tags


# ---------------------------------------------------------------------------
# Step 1: Mode routing — AR vs ARA
# ---------------------------------------------------------------------------

def route_mode(
    collapsed_dims: List[int],
    collapsed_tags: List[str],
) -> Tuple[str, int, int, int]:
    """
    Determine AR vs ARA mode from collapsed axes.

    Returns: (mode, outer_dim, reduce_dim, inner_dim)
      - AR mode: (outer_dim, reduce_dim) with inner_dim=1
      - ARA mode: (outer_dim, reduce_dim, inner_dim)
    """
    n = len(collapsed_dims)
    if n == 1:
        if collapsed_tags[0] == "R":
            return "AR", 1, collapsed_dims[0], 1
        raise ValueError("Single axis must be reduce axis")

    r_idx = None
    for i, tag in enumerate(collapsed_tags):
        if tag == "R":
            r_idx = i
            break

    if r_idx is None:
        raise ValueError("No reduce axis found")

    if r_idx == n - 1:
        outer_dim = 1
        for i in range(r_idx):
            outer_dim *= collapsed_dims[i]
        return "AR", outer_dim, collapsed_dims[r_idx], 1
    elif r_idx == 0:
        inner_dim = 1
        for i in range(r_idx + 1, n):
            inner_dim *= collapsed_dims[i]
        return "ARA", 1, collapsed_dims[r_idx], inner_dim
    else:
        outer_dim = 1
        for i in range(r_idx):
            outer_dim *= collapsed_dims[i]
        inner_dim = 1
        for i in range(r_idx + 1, n):
            inner_dim *= collapsed_dims[i]
        return "ARA", outer_dim, collapsed_dims[r_idx], inner_dim


# ---------------------------------------------------------------------------
# Step 2: tmpBufSize calculation
# ---------------------------------------------------------------------------

def calc_tmp_buf_size(r_length_align: int, type_size: int) -> int:
    """Calculate sharedTmpBuffer size for Reduce API."""
    per_repeat = VECTOR_REG_WIDTH // (type_size * 8)
    per_block = 32 // type_size
    repeats = (r_length_align + per_repeat - 1) // per_repeat
    tmp_buf = ((repeats + per_block - 1) // per_block) * per_block * type_size
    return max(tmp_buf, 4096)


# ---------------------------------------------------------------------------
# Step 3: AR mode tiling
# ---------------------------------------------------------------------------

def _build_ar_fullload_result(
    outer_dim: int, reduce_dim: int, rows_per_core: int, used_cores: int,
    cfg: _ReductionConfig, tmp_buf: int,
) -> ReductionTilingData:
    """Build AR FullLoad result."""
    return ReductionTilingData(
        mode="AR", sub_mode="FullLoad",
        outer_dim=outer_dim, reduce_dim=reduce_dim, inner_dim=1,
        core_num=cfg.core_num, used_core_num=used_cores,
        tiles_per_core=rows_per_core,
        ub_former=reduce_dim,
        tmp_buf_size=tmp_buf,
        is_full_load=True,
        dtype_bytes=cfg.dtype_bytes,
    )


def _build_ar_colsplit_result(
    outer_dim: int, reduce_dim: int, rows_per_core: int, used_cores: int,
    cfg: _ReductionConfig, tmp_buf: int,
) -> ReductionTilingData:
    """Build AR ColSplit result."""
    chunk_overhead = 64 + tmp_buf
    chunk_cols = (cfg.ub_size - chunk_overhead) // cfg.dtype_bytes
    chunk_cols = min(chunk_cols, reduce_dim)
    return ReductionTilingData(
        mode="AR", sub_mode="ColSplit",
        outer_dim=outer_dim, reduce_dim=reduce_dim, inner_dim=1,
        core_num=cfg.core_num, used_core_num=used_cores,
        tiles_per_core=rows_per_core,
        r_chunk_size=chunk_cols,
        ub_former=chunk_cols,
        tmp_buf_size=tmp_buf,
        is_full_load=False,
        dtype_bytes=cfg.dtype_bytes,
    )


def tiling_ar(
    outer_dim: int, reduce_dim: int,
    cfg: _ReductionConfig,
) -> ReductionTilingData:
    """
    AR mode: inner_dim=1, reduce_dim is the innermost axis, use Level 2 Reduce API.

    Two sub-modes: FullLoad (R fits in UB) vs ColSplit (R needs chunking).
    """
    tmp_buf = calc_tmp_buf_size(reduce_dim, cfg.dtype_bytes)
    overhead = 64 + tmp_buf
    r_max = (cfg.ub_size - overhead) // (2 * cfg.dtype_bytes)
    r_max = min(r_max, REPEAT_MAX)
    r_max = max(r_max, 1)

    is_full_load = reduce_dim <= r_max
    rows_per_core = math.ceil(outer_dim / cfg.core_num)
    used_cores = math.ceil(outer_dim / rows_per_core) if rows_per_core > 0 else 1

    if is_full_load:
        return _build_ar_fullload_result(
            outer_dim, reduce_dim, rows_per_core, used_cores, cfg, tmp_buf,
        )
    return _build_ar_colsplit_result(
        outer_dim, reduce_dim, rows_per_core, used_cores, cfg, tmp_buf,
    )


# ---------------------------------------------------------------------------
# Step 4: ARA mode tiling
# ---------------------------------------------------------------------------

def _compute_ara_fullload_dim(
    reduce_dim: int, inner_dim: int, base: int, cfg: _ReductionConfig, tmp_buf: int,
) -> Tuple[int, int, int, int]:
    """Compute ARA FullLoad dimensions."""
    ub_per_tile = 2 * reduce_dim * base * cfg.dtype_bytes + tmp_buf
    fixed_cost = 2 * base * cfg.dtype_bytes + tmp_buf
    factor_max = (cfg.ub_size - fixed_cost) // ub_per_tile if ub_per_tile > 0 else 0
    factor_max = max(factor_max, 1)

    a0_factor_max = (inner_dim + base - 1) // base
    total_tiles_max = outer_dim * a0_factor_max if 'outer_dim' in dir() else 0

    a0_inner = min(a0_factor_max, factor_max)
    a0_inner = max(a0_inner, 1)
    tile_a0_len = a0_inner * base

    a0_outer = (inner_dim + tile_a0_len - 1) // tile_a0_len
    return tile_a0_len, a0_outer, a0_inner, factor_max


def _build_ara_fullload(
    outer_dim: int, reduce_dim: int, inner_dim: int,
    base: int, cfg: _ReductionConfig, tmp_buf: int,
) -> ReductionTilingData:
    """Build ARA FullLoad tiling result."""
    ub_per_tile = 2 * reduce_dim * base * cfg.dtype_bytes + tmp_buf
    fixed_cost = 2 * base * cfg.dtype_bytes + tmp_buf
    factor_max = (cfg.ub_size - fixed_cost) // ub_per_tile if ub_per_tile > 0 else 0
    factor_max = max(factor_max, 1)

    a0_factor_max = (inner_dim + base - 1) // base
    total_tiles_max = outer_dim * a0_factor_max
    a0_inner_max = (total_tiles_max + cfg.core_num - 1) // cfg.core_num if cfg.core_num > 0 else 1

    a0_inner = min(a0_inner_max, factor_max, a0_factor_max)
    a0_inner = max(a0_inner, 1)
    tile_a0_len = a0_inner * base

    a0_outer = (inner_dim + tile_a0_len - 1) // tile_a0_len
    total_tiles = outer_dim * a0_outer
    tiles_per_core = (total_tiles + cfg.core_num - 1) // cfg.core_num
    used_cores = (total_tiles + tiles_per_core - 1) // tiles_per_core if tiles_per_core > 0 else 1

    return ReductionTilingData(
        mode="ARA", sub_mode="FullLoad",
        outer_dim=outer_dim, reduce_dim=reduce_dim, inner_dim=inner_dim,
        core_num=cfg.core_num, used_core_num=used_cores,
        tiles_per_core=tiles_per_core,
        tile_a0_len=tile_a0_len,
        ub_former=tile_a0_len,
        row_per_loop=reduce_dim,
        tmp_buf_size=tmp_buf,
        is_full_load=True,
        use_pattern_ra=True,
        dtype_bytes=cfg.dtype_bytes,
    )


def _build_ara_rowsplit(
    outer_dim: int, reduce_dim: int, inner_dim: int, r_max: int,
    base: int, cfg: _ReductionConfig, tmp_buf: int,
) -> ReductionTilingData:
    """Build ARA RowSplit tiling result."""
    r_per_loop = max(r_max, 1)

    tile_a0_len = min(
        inner_dim,
        base * ((cfg.ub_size - tmp_buf) // (2 * r_per_loop * base * cfg.dtype_bytes))
    )
    tile_a0_len = max(tile_a0_len, base)

    a0_outer = (inner_dim + tile_a0_len - 1) // tile_a0_len
    total_tiles = outer_dim * a0_outer
    tiles_per_core = (total_tiles + cfg.core_num - 1) // cfg.core_num
    used_cores = (total_tiles + tiles_per_core - 1) // tiles_per_core if tiles_per_core > 0 else 1

    return ReductionTilingData(
        mode="ARA", sub_mode="RowSplit",
        outer_dim=outer_dim, reduce_dim=reduce_dim, inner_dim=inner_dim,
        core_num=cfg.core_num, used_core_num=used_cores,
        tiles_per_core=tiles_per_core,
        tile_a0_len=tile_a0_len,
        r_chunk_size=r_per_loop,
        row_per_loop=r_per_loop,
        tmp_buf_size=tmp_buf,
        is_full_load=False,
        use_pattern_ra=True,
        dtype_bytes=cfg.dtype_bytes,
    )


def tiling_ara(
    outer_dim: int, reduce_dim: int, inner_dim: int,
    cfg: _ReductionConfig,
) -> ReductionTilingData:
    """
    ARA mode: inner_dim > 1, reduce_dim is not the innermost axis.
    Uses Pattern::Reduce::RA.
    """
    base = A0_TILE_BASE_FP32 if cfg.dtype_bytes == 4 else A0_TILE_BASE_FP16
    tmp_buf = calc_tmp_buf_size(reduce_dim * base, cfg.dtype_bytes)

    overhead = 2 * base * cfg.dtype_bytes + tmp_buf
    r_max = (cfg.ub_size - overhead) // (2 * base * cfg.dtype_bytes)
    r_max = min(r_max, REPEAT_MAX)
    r_max = max(r_max, 1)

    if reduce_dim <= r_max:
        return _build_ara_fullload(outer_dim, reduce_dim, inner_dim, base, cfg, tmp_buf)
    return _build_ara_rowsplit(outer_dim, reduce_dim, inner_dim, r_max, base, cfg, tmp_buf)


# ---------------------------------------------------------------------------
# Step 5: Group Reduce (R跨核)
# ---------------------------------------------------------------------------

def check_group_reduce(
    reduce_dim: int, a_dims_product: int,
    ub_size: int, dtype_bytes: int, core_num: int,
) -> Tuple[bool, int, int]:
    """
    Check if Group Reduce is needed: R too large for single core,
    and A dims are too small for multi-core parallelism.

    Returns: (enable, workspace_size, group_r)
    """
    max_r_single_core = (ub_size - 4096) // (2 * dtype_bytes)
    if reduce_dim <= max_r_single_core:
        return False, 0, 1
    if a_dims_product >= core_num:
        return False, 0, 1
    group_r = min(core_num, reduce_dim // max_r_single_core + 1)
    workspace_size = core_num * 256 * 4
    return True, workspace_size, group_r


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

def compute_reduction_tiling(
    shape: List[int],
    axes: List[int],
    dtype: str = "fp32",
    op_type: str = "sum",
    ub_size: int = 248 * 1024,
    core_num: int = 64,
    extra_flags: Optional[dict] = None,
) -> ReductionTilingData:
    """
    Compute reduction tiling.

    Args:
        shape: Input tensor shape
        axes: Reduction axes (0-indexed)
        dtype: Data type
        op_type: Reduction operation type
        ub_size: Unified Buffer size in bytes
        core_num: Available AI Core count
        extra_flags: Optional dict with variant flags

    Returns:
        ReductionTilingData
    """
    dtype_map = {"fp16": 2, "float16": 2, "bf16": 2, "bfloat16": 2,
                 "fp32": 4, "float32": 4, "float": 4}
    dtype_bytes = dtype_map.get(dtype, 4)
    extra = extra_flags or {}

    cfg = _ReductionConfig(dtype_bytes=dtype_bytes, ub_size=ub_size, core_num=core_num)

    collapsed_dims, collapsed_tags = collapse_axes(shape, axes)
    mode, outer_dim, reduce_dim, inner_dim = route_mode(collapsed_dims, collapsed_tags)

    if mode == "AR":
        result = tiling_ar(outer_dim, reduce_dim, cfg)
    else:
        result = tiling_ara(outer_dim, reduce_dim, inner_dim, cfg)

    a_product = 1
    for i, tag in enumerate(collapsed_tags):
        if tag == "A":
            a_product *= collapsed_dims[i]

    enable_gr, ws_size, _ = check_group_reduce(
        reduce_dim, a_product, ub_size, dtype_bytes, core_num,
    )
    if extra.get("force_group_reduce", False) or enable_gr:
        result.enable_group_reduce = True
        result.workspace_size = ws_size

    if op_type in ("var", "std") and not result.is_full_load:
        result.enable_welford = extra.get("force_welford", True)

    if op_type == "sum" and extra.get("force_dichotomy", False):
        result.enable_dichotomy = True

    if op_type in ("argmax", "argmin") or extra.get("with_index", False):
        result.with_index = True

    result.dtype = dtype
    result.dtype_bytes = dtype_bytes
    return result


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import json

    tiling = compute_reduction_tiling(
        shape=[1000, 256], axes=[0], dtype="fp32",
    )
    logger.info("=== ReduceSum([1000,256], axis=0) ===")
    logger.info(json.dumps(tiling.to_dict(), indent=2))

    tiling2 = compute_reduction_tiling(
        shape=[2, 100, 4], axes=[1], dtype="fp32",
    )
    logger.info("\n=== ReduceMax([2,100,4], axis=1) ===")
    logger.info(json.dumps(tiling2.to_dict(), indent=2))
