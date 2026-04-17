#!/usr/bin/env python3
"""
Standalone tiling generator for MXFP4 quantized matmul.

Extracts the host-side tiling logic from the matmul_recipes sample and
runs it without CANN device dependencies. Hardware parameters default to
Ascend950-style and can be overridden via command-line flags.

Usage:
    python tiling_gen.py <M> <N> <K> [--aic-num <n>] [--l1-size <bytes>]
                                      [--l0a-size <bytes>] [--l0b-size <bytes>]
                                      [--l0c-size <bytes>] [--ub-size <bytes>]
"""

import argparse
import sys
from dataclasses import dataclass, field
from enum import Enum, auto

# ─── Constants ───────────────────────────────────────────────────────────────

DB_SIZE = 2
NUM_TWO = 2
WINDOW_LEN = 4
CUBE_BLOCK = 16
FP4_C0_SIZE = 64
FP8_C0_SIZE = 32
BASEK_LIMIT = 4095
DATA_SIZE_L0C = 4
MX_GROUP_SIZE = 32
TILING_MXFP_DIVISOR_SIZE = 64
TILING_MXFP_MULTI_BASE_SIZE = 2
L1_FOUR_BUFFER = 4
STEPK_THRESHOLD = 4
BASEM_BASEN_RATIO = 2
SCALER_FACTOR_MIN = 1
SCALER_FACTOR_MAX = 127
MTE2_MIN_LOAD_SIZE = 32768
MTE2_CACHELINE_SIZE = 128
BASIC_BLOCK_SIZE_16 = 16
BASIC_BLOCK_SIZE_128 = 128
BASIC_BLOCK_SIZE_256 = 256
BASIC_BLOCK_SIZE_512 = 512


# ─── Utility functions ───────────────────────────────────────────────────────

class DataType(Enum):
    FP4 = auto()
    FP8 = auto()


def ceil_div(a: int, b: int) -> int:
    if b == 0:
        return a
    return (a + b - 1) // b


def align(a: int, b: int) -> int:
    return ceil_div(a, b) * b


def floor_align(a: int, b: int) -> int:
    if b == 0:
        return a
    return a // b * b


def get_shape_with_datatype(dt: DataType, size: int) -> int:
    if dt == DataType.FP4:
        return size << 1
    return size


def get_size_with_datatype(dt: DataType, shape: int) -> int:
    if dt == DataType.FP4:
        return (shape + 1) >> 1
    return shape


# ─── Data structures ─────────────────────────────────────────────────────────

@dataclass
class PlatformInfo:
    aic_num: int = 0
    aiv_num: int = 0
    ub_size: int = 0
    l1_size: int = 0
    l2_size: int = 0
    l0c_size: int = 0
    l0a_size: int = 0
    l0b_size: int = 0
    bt_size: int = 0


@dataclass
class TilingData:
    m: int = 0
    n: int = 0
    k: int = 0
    baseM: int = 0
    baseN: int = 0
    baseK: int = 0
    scaleKL1: int = 0
    mTailTile: int = 1
    nTailTile: int = 1
    mBaseTailSplitCnt: int = 1
    nBaseTailSplitCnt: int = 1
    mTailMain: int = 0
    nTailMain: int = 0
    usedCoreNum: int = 0
    stepK: int = 0
    nBufferNum: int = 0
    dbL0c: int = 0


@dataclass
class RunInfo:
    baseM: int = 0
    baseN: int = 0
    baseK: int = 0
    stepKa: int = 0
    stepKb: int = 0
    depthA1: int = 0
    depthB1: int = 0
    mL1: int = 0
    nL1: int = 0
    kL1: int = 0
    mTailCnt: int = 0
    nTailCnt: int = 0
    l1BufferNum: int = 0
    dbL0c: int = 0
    mBlockCnt: int = 0
    nBlockCnt: int = 0
    totalBlockCnt: int = 0
    mTailTile: int = 1
    nTailTile: int = 1
    mTailSize: int = 0
    nTailSize: int = 0
    tailBlockCnt: int = 0
    mBaseTailSplitCnt: int = 1
    mTailMain: int = 0
    nBaseTailSplitCnt: int = 1
    nTailMain: int = 0
    scaleFactorA: int = 0
    scaleFactorB: int = 0
    isAFullLoad: bool = False


# ─── Shared tiling logic ─────────────────────────────────────────────────────

class TilingBase:
    """Common tiling computations shared by SWAT and A-Full-Load paths."""

    def __init__(self, a_dtype: DataType = DataType.FP4, b_dtype: DataType = DataType.FP4):
        self.a_dtype = a_dtype
        self.b_dtype = b_dtype
        self.m = 0
        self.n = 0
        self.k = 0
        self.plat = PlatformInfo()
        self.run = RunInfo()

    def set_platform_info(self, plat: PlatformInfo):
        self.plat = plat

    def get_tiling_data(self, m: int, n: int, k: int) -> TilingData:
        self.m, self.n, self.k = m, n, k
        self.run = RunInfo()
        td = self._do_op_tiling()
        self._print_tiling_data(td)
        return td

    # ── subclass interface ──
    def _tiling_name(self) -> str:
        raise NotImplementedError

    def _do_op_tiling(self) -> TilingData:
        raise NotImplementedError

    # ── printing ──
    def _print_tiling_data(self, td: TilingData):
        print("[QuantMatmul Strategy]")
        print(f"  strategy           : {self._tiling_name()}")
        print("[QuantMatmul Tiling Data]")
        for name in [
            "usedCoreNum", "m", "n", "k",
            "baseM", "baseN", "baseK", "scaleKL1",
            "mTailTile", "nTailTile",
            "mBaseTailSplitCnt", "nBaseTailSplitCnt",
            "mTailMain", "nTailMain",
            "stepK", "nBufferNum", "dbL0c",
        ]:
            print(f"  {name:<20s}: {getattr(td, name)}")

    # ── shared helpers ──

    def _calc_basic_block(self):
        r = self.run
        bb_k_max = BASIC_BLOCK_SIZE_256 if self.a_dtype == DataType.FP4 else BASIC_BLOCK_SIZE_128
        r.baseM = align(min(self.m, BASIC_BLOCK_SIZE_256), CUBE_BLOCK)
        r.baseN = align(min(self.n, BASIC_BLOCK_SIZE_256), CUBE_BLOCK)
        r.baseK = align(min(self.k, bb_k_max), TILING_MXFP_DIVISOR_SIZE)

        block_num = ceil_div(self.m, r.baseM) * ceil_div(self.n, r.baseN)
        if block_num < self.plat.aic_num:
            self._adjust_basic_block()

        if r.baseM == 0 or r.baseN == 0 or r.baseK == 0:
            raise RuntimeError("Failed to derive a valid tiling base shape: baseM, baseN, and baseK must all be non-zero.")

        r.mBlockCnt = ceil_div(self.m, r.baseM)
        r.nBlockCnt = ceil_div(self.n, r.baseN)
        r.totalBlockCnt = r.mBlockCnt * r.nBlockCnt
        r.tailBlockCnt = r.totalBlockCnt % self.plat.aic_num
        r.mTailSize = self.m - (r.mBlockCnt - 1) * r.baseM
        r.nTailSize = self.n - (r.nBlockCnt - 1) * r.baseN

    def _adjust_basic_block(self):
        r = self.run
        m_maxtile = ceil_div(self.m, CUBE_BLOCK)
        n_maxtile = ceil_div(self.n, CUBE_BLOCK)
        temp_baseM = r.baseM
        temp_baseN = r.baseN

        m_cnt = ceil_div(self.m, r.baseM)
        n_cnt = ceil_div(self.n, r.baseN)

        if m_maxtile > n_maxtile:
            temp_baseN = align(ceil_div(self.n, n_cnt), CUBE_BLOCK)
            n_cnt = ceil_div(self.n, temp_baseN)
            m_cnt = self.plat.aic_num // n_cnt
            temp_baseM = align(ceil_div(self.m, m_cnt), CUBE_BLOCK)
        else:
            temp_baseM = align(ceil_div(self.m, m_cnt), CUBE_BLOCK)
            m_cnt = ceil_div(self.m, temp_baseM)
            n_cnt = self.plat.aic_num // m_cnt
            temp_baseN = align(ceil_div(self.n, n_cnt), CUBE_BLOCK)

        while (temp_baseN > temp_baseM * BASEM_BASEN_RATIO
               and n_cnt < self.plat.aic_num // NUM_TWO
               and temp_baseN != CUBE_BLOCK):
            n_cnt = n_cnt * NUM_TWO
            m_cnt = self.plat.aic_num // n_cnt
            temp_baseM = align(ceil_div(self.m, m_cnt), CUBE_BLOCK)
            temp_baseN = align(ceil_div(self.n, n_cnt), CUBE_BLOCK)
            m_cnt = ceil_div(self.m, temp_baseM)
            n_cnt = ceil_div(self.n, temp_baseN)

        while (temp_baseM >= temp_baseN * BASEM_BASEN_RATIO
               and m_cnt < self.plat.aic_num // NUM_TWO
               and temp_baseM != CUBE_BLOCK):
            m_cnt = m_cnt * NUM_TWO
            n_cnt = self.plat.aic_num // m_cnt
            temp_baseM = align(ceil_div(self.m, m_cnt), CUBE_BLOCK)
            temp_baseN = align(ceil_div(self.n, n_cnt), CUBE_BLOCK)
            m_cnt = ceil_div(self.m, temp_baseM)
            n_cnt = ceil_div(self.n, temp_baseN)

        k_align_value = align(self.k, BASIC_BLOCK_SIZE_256)
        k_max_value = get_shape_with_datatype(self.a_dtype, self.plat.l0a_size // DB_SIZE) // max(temp_baseM, temp_baseN)
        k_max_value = floor_align(k_max_value, BASIC_BLOCK_SIZE_256)
        if k_max_value >= BASIC_BLOCK_SIZE_256:
            r.baseM = temp_baseM
            r.baseN = temp_baseN
            r.baseK = min(k_align_value, k_max_value)
            if r.baseK > BASEK_LIMIT:
                r.baseK = align(r.baseK // NUM_TWO, BASIC_BLOCK_SIZE_256)

    def _optimize_edge_basic_block(self):
        r = self.run
        if r.mBlockCnt == 1:
            return
        m_tail_size = self.m % r.baseM
        is_inner_axis_align = get_size_with_datatype(self.a_dtype, self.k) % MTE2_CACHELINE_SIZE == 0
        if m_tail_size > 0 and is_inner_axis_align:
            base_tail_cnt_max = min((r.baseM - m_tail_size) // BASIC_BLOCK_SIZE_16, r.mBlockCnt)
            window_size = min(WINDOW_LEN, r.mBlockCnt)
            main_window_num = r.mBlockCnt // window_size - 1
            tail_window_size = r.mBlockCnt - main_window_num * window_size
            perf_res = (main_window_num + 1) * r.baseM
            merge_window_num = 1

            merge_len = tail_window_size - 1
            while merge_len < base_tail_cnt_max:
                new_tail_main = align(
                    ceil_div(merge_len * r.baseM + m_tail_size, merge_len + 1),
                    BASIC_BLOCK_SIZE_16,
                )
                cur_perf = (main_window_num + 1 - merge_window_num) * r.baseM + merge_window_num * new_tail_main
                if cur_perf <= perf_res:
                    perf_res = cur_perf
                    r.mTailMain = new_tail_main
                    r.mBaseTailSplitCnt = merge_len + 1
                merge_len += window_size
                merge_window_num += 1

    def _can_use_a_full_load(self) -> bool:
        r = self.run
        max_baseM_size = r.baseM if r.mBaseTailSplitCnt == 1 else r.mTailMain
        c0 = FP4_C0_SIZE if self.a_dtype == DataType.FP4 else FP8_C0_SIZE
        return (
            r.mBlockCnt <= WINDOW_LEN
            and self.plat.aic_num % r.mBlockCnt == 0
            and get_size_with_datatype(self.a_dtype, max_baseM_size * align(self.k, c0)) <= self.plat.l1_size // NUM_TWO
            and r.totalBlockCnt > self.plat.aic_num
        )

    def _init_l0c_buffer_mode(self):
        r = self.run
        r.dbL0c = DB_SIZE if r.baseM * r.baseN * DATA_SIZE_L0C * DB_SIZE <= self.plat.l0c_size else 1

    def _calc_scale_kl1(self) -> int:
        r = self.run
        return min(
            r.scaleFactorA * r.stepKa * r.baseK,
            r.scaleFactorB * r.stepKb * r.baseK,
        )

    @staticmethod
    def _cal_used_core_num(run: RunInfo, m_tile: int, n_tile: int) -> int:
        return m_tile * n_tile * run.tailBlockCnt

    def _build_tiling_data(self, scale_kl1: int, n_buffer_num: int) -> TilingData:
        r = self.run
        td = TilingData()
        td.m = self.m
        td.n = self.n
        td.k = self.k
        td.baseM = r.baseM
        td.baseN = r.baseN
        td.baseK = r.baseK
        td.mTailTile = r.mTailTile
        td.nTailTile = r.nTailTile
        td.mBaseTailSplitCnt = r.mBaseTailSplitCnt
        td.nBaseTailSplitCnt = r.nBaseTailSplitCnt
        td.mTailMain = r.mTailMain
        td.nTailMain = r.nTailMain
        td.usedCoreNum = (
            self.plat.aic_num
            if r.totalBlockCnt > 1 or r.tailBlockCnt == 0
            else r.tailBlockCnt * r.mTailTile * r.nTailTile
        )
        td.dbL0c = r.dbL0c
        td.scaleKL1 = scale_kl1
        td.stepK = min(r.stepKa, r.stepKb)
        td.nBufferNum = n_buffer_num
        return td

    # ── depth / step helpers (used by SWAT) ──

    def _get_depth_a1b1(self, left_size: int, per_depth_size: int, depth_init: int) -> int:
        r = self.run
        if depth_init > 1 and per_depth_size > DB_SIZE * MTE2_MIN_LOAD_SIZE:
            return depth_init
        depth_scale = left_size // per_depth_size if per_depth_size else 0
        if depth_init > 1:
            base_k_size = get_size_with_datatype(self.a_dtype, r.baseK)
            while (depth_scale * base_k_size) % BASIC_BLOCK_SIZE_512 != 0 and (depth_scale * base_k_size) > BASIC_BLOCK_SIZE_512:
                depth_scale -= 1
            if (depth_scale * base_k_size) % BASIC_BLOCK_SIZE_512 != 0 and (depth_scale * base_k_size) >= BASIC_BLOCK_SIZE_256:
                depth_scale = BASIC_BLOCK_SIZE_256 // base_k_size
            depth_scale = max(depth_scale, 1)
        else:
            depth_scale = 1
            while depth_scale * per_depth_size < left_size:
                depth_scale *= 2
            depth_scale = depth_scale if depth_scale == 1 else depth_scale // 2
        return depth_init * depth_scale

    @staticmethod
    def _cal_step_ks(args_m: int, args_n: int, args_k: int, run: RunInfo):
        run.stepKa = run.depthA1 // DB_SIZE
        run.stepKb = run.depthB1 // DB_SIZE

        if run.stepKa * run.baseK > args_k:
            run.stepKa = ceil_div(args_k, run.baseK)
        if run.stepKb * run.baseK > args_k:
            run.stepKb = ceil_div(args_k, run.baseK)

        if run.stepKa > run.stepKb:
            run.stepKa = run.stepKa // run.stepKb * run.stepKb
        if run.stepKb > run.stepKa:
            run.stepKb = run.stepKb // run.stepKa * run.stepKa

        run.stepKa = min(run.stepKa, 4)
        run.stepKb = min(run.stepKb, 4)

        run.depthA1 = run.stepKa * DB_SIZE
        run.depthB1 = run.stepKb * DB_SIZE

    @staticmethod
    def _cal_scale_factors(args_k: int, plat: PlatformInfo, run: RunInfo,
                           base_a_size: int, base_b_size: int,
                           base_scale_a_size: int, base_scale_b_size: int):
        sf_a_max = min(MTE2_MIN_LOAD_SIZE // base_scale_a_size, SCALER_FACTOR_MAX) if base_scale_a_size else SCALER_FACTOR_MAX
        sf_b_max = min(MTE2_MIN_LOAD_SIZE // base_scale_b_size, SCALER_FACTOR_MAX) if base_scale_b_size else SCALER_FACTOR_MAX
        sf_a = args_k // (run.stepKa * run.baseK) if run.stepKa * run.baseK else 0
        sf_b = args_k // (run.stepKb * run.baseK) if run.stepKb * run.baseK else 0
        run.scaleFactorA = max(SCALER_FACTOR_MIN, sf_a)
        run.scaleFactorB = max(SCALER_FACTOR_MIN, sf_b)
        run.scaleFactorA = min(sf_a_max, run.scaleFactorA)
        run.scaleFactorB = min(sf_b_max, run.scaleFactorB)

        left_l1 = plat.l1_size - (run.depthA1 * base_a_size + run.depthB1 * base_b_size)
        denom = run.depthA1 * base_scale_a_size + run.depthB1 * base_scale_b_size
        scale_init = left_l1 // denom if denom else 0

        if run.scaleFactorA <= scale_init and run.scaleFactorB > scale_init:
            left_l1 -= run.scaleFactorA * run.depthA1 * base_scale_a_size
            d = run.depthB1 * base_scale_b_size
            run.scaleFactorB = min(left_l1 // d if d else 0, run.scaleFactorB)
        elif run.scaleFactorB <= scale_init and run.scaleFactorA > scale_init:
            left_l1 -= run.scaleFactorB * run.depthB1 * base_scale_b_size
            d = run.depthA1 * base_scale_a_size
            run.scaleFactorA = min(left_l1 // d if d else 0, run.scaleFactorA)
        elif run.scaleFactorA > scale_init and run.scaleFactorB > scale_init:
            left_l1 -= scale_init * run.depthB1 * base_scale_b_size + scale_init * run.depthA1 * base_scale_a_size
            da = run.depthA1 * base_scale_a_size
            db = run.depthB1 * base_scale_b_size
            scale_a_sec = min(left_l1 // da if da else 0, run.scaleFactorA - scale_init)
            scale_b_sec = min(left_l1 // db if db else 0, run.scaleFactorB - scale_init)
            run.scaleFactorA = scale_a_sec + scale_init if scale_a_sec >= scale_b_sec else scale_init
            run.scaleFactorB = scale_b_sec + scale_init if scale_a_sec < scale_b_sec else scale_init


# ─── SWAT strategy ───────────────────────────────────────────────────────────

class TilingSwat(TilingBase):

    def _tiling_name(self) -> str:
        return "swat"

    def _do_op_tiling(self) -> TilingData:
        self._init_common_tiling_state()
        self._prepare_run_info()
        self._calc_tail_basic_block()
        self._init_l0c_buffer_mode()
        self._calc_path_specific_l1()

        scale_kl1 = self._calc_scale_kl1()
        n_buf = self._calculate_default_n_buffer_num(scale_kl1)
        return self._build_tiling_data(scale_kl1, n_buf)

    def _init_common_tiling_state(self):
        self._calc_basic_block()
        self._optimize_edge_basic_block()
        self.run.isAFullLoad = self._can_use_a_full_load()

    def _prepare_run_info(self):
        self.run.isAFullLoad = False

    def _calc_tail_basic_block(self):
        r = self.run
        if r.tailBlockCnt == 0:
            return

        m_tile = 1
        n_tile = 1
        pre_split = 1
        sec_split = 1
        use_m_first = r.mTailSize >= r.nTailSize
        tile_max = self.plat.aic_num // r.tailBlockCnt
        m_tile_max = min(tile_max, ceil_div(r.baseM, CUBE_BLOCK))
        n_tile_max = min(tile_max, ceil_div(r.baseN, CUBE_BLOCK))
        pre_split_max = m_tile_max if use_m_first else n_tile_max
        sec_split_max = n_tile_max if use_m_first else m_tile_max

        while True:
            can_grow_pre = (
                self._cal_used_core_num(r, pre_split + 1 if use_m_first else m_tile,
                                        n_tile if use_m_first else pre_split + 1)
                <= self.plat.aic_num
                if True else False  # placeholder
            )
            # Re-implement the dual-growth loop faithfully
            grow_pre = (pre_split < pre_split_max)
            grow_sec = (sec_split < sec_split_max)

            # Check pre growth
            if use_m_first:
                can_pre = self._cal_used_core_num(r, pre_split + 1, sec_split) <= self.plat.aic_num and grow_pre
                can_sec = self._cal_used_core_num(r, pre_split, sec_split + 1) <= self.plat.aic_num and grow_sec
            else:
                can_pre = self._cal_used_core_num(r, sec_split, pre_split + 1) <= self.plat.aic_num and grow_pre
                can_sec = self._cal_used_core_num(r, sec_split + 1, pre_split) <= self.plat.aic_num and grow_sec

            if not can_pre and not can_sec:
                break

            if can_pre:
                pre_split += 1
                if use_m_first:
                    m_tile = pre_split
                else:
                    n_tile = pre_split
            if can_sec:
                sec_split += 1
                if use_m_first:
                    n_tile = sec_split
                else:
                    m_tile = sec_split

        r.mTailTile = m_tile
        r.nTailTile = n_tile

    def _calc_path_specific_l1(self):
        r = self.run
        base_a_size = get_size_with_datatype(self.a_dtype, r.baseM * r.baseK)
        base_b_size = get_size_with_datatype(self.b_dtype, r.baseN * r.baseK)

        base_scale_a_size = align(ceil_div(r.baseK, MX_GROUP_SIZE), TILING_MXFP_MULTI_BASE_SIZE) * r.baseM
        base_scale_b_size = align(ceil_div(r.baseK, MX_GROUP_SIZE), TILING_MXFP_MULTI_BASE_SIZE) * r.baseN
        base_l1_size = base_a_size + base_b_size + base_scale_a_size + base_scale_b_size
        depth_init = self._get_depth_a1b1(self.plat.l1_size, base_l1_size, 1)
        left_l1_by_depth_init = self.plat.l1_size - depth_init * base_l1_size
        depth_a_sec = self._get_depth_a1b1(left_l1_by_depth_init, (base_a_size + base_scale_a_size) * depth_init, depth_init)
        depth_b_sec = self._get_depth_a1b1(left_l1_by_depth_init, (base_b_size + base_scale_b_size) * depth_init, depth_init)

        r.depthA1 = max(depth_a_sec, depth_b_sec)
        r.depthB1 = r.depthA1
        if r.depthA1 * base_l1_size > self.plat.l1_size:
            r.depthA1 = depth_a_sec if depth_a_sec >= depth_b_sec else depth_init
            r.depthB1 = depth_b_sec if depth_a_sec < depth_b_sec else depth_init

        self._cal_step_ks(self.m, self.n, self.k, r)
        self._cal_scale_factors(self.k, self.plat, r, base_a_size, base_b_size, base_scale_a_size, base_scale_b_size)

    def _calculate_default_n_buffer_num(self, scale_kl1: int) -> int:
        r = self.run
        step_k = min(r.stepKa, r.stepKb)
        kl1 = step_k * r.baseK
        used = get_size_with_datatype(self.b_dtype, r.baseN * kl1) * L1_FOUR_BUFFER
        used += r.baseN * ceil_div(scale_kl1, MX_GROUP_SIZE) * DB_SIZE
        used += get_size_with_datatype(self.a_dtype, r.baseM * kl1) * L1_FOUR_BUFFER
        used += r.baseM * ceil_div(scale_kl1, MX_GROUP_SIZE) * DB_SIZE
        return L1_FOUR_BUFFER if used < self.plat.l1_size else DB_SIZE


# ─── A-Full-Load strategy ────────────────────────────────────────────────────

class TilingAFullLoad(TilingBase):

    def _tiling_name(self) -> str:
        return "a_full_load"

    def _do_op_tiling(self) -> TilingData:
        self._init_common_tiling_state()
        self._validate_tiling()
        self._prepare_run_info()
        self._calc_tail_basic_block()
        self._init_l0c_buffer_mode()
        self._calc_path_specific_l1()

        scale_kl1 = self._calc_scale_kl1()
        n_buf = self._calculate_n_buffer_num(scale_kl1)
        return self._build_tiling_data(scale_kl1, n_buf)

    def _init_common_tiling_state(self):
        self._calc_basic_block()
        self._optimize_edge_basic_block()
        self.run.isAFullLoad = self._can_use_a_full_load()

    def _validate_tiling(self):
        if not self.run.isAFullLoad:
            raise RuntimeError("The requested A-full-load tiling does not support the current shape")

    def _prepare_run_info(self):
        r = self.run
        r.isAFullLoad = True
        if r.mBaseTailSplitCnt != 1:
            r.baseM = r.mTailMain

    def _calc_tail_basic_block(self):
        r = self.run
        r.mTailTile = 1
        n_tail_tile = 1
        if r.tailBlockCnt != 0:
            while (r.mTailTile * (n_tail_tile + 1) * r.tailBlockCnt <= self.plat.aic_num
                   and r.baseN // (n_tail_tile + 1) >= BASIC_BLOCK_SIZE_16):
                n_tail_tile += 1
        r.nTailTile = n_tail_tile

    def _calc_path_specific_l1(self):
        r = self.run
        r.stepKa = ceil_div(self.k, r.baseK)

        c0 = FP4_C0_SIZE if self.a_dtype == DataType.FP4 else FP8_C0_SIZE
        a_l1_size = get_size_with_datatype(self.a_dtype, r.baseM * align(self.k, c0))
        r.scaleFactorA = 1
        left_l1 = self.plat.l1_size - a_l1_size
        b_l0_size = get_size_with_datatype(self.b_dtype, r.baseN * r.baseK)
        scale_a_l1_size = r.baseM * align(ceil_div(self.k, MX_GROUP_SIZE), TILING_MXFP_MULTI_BASE_SIZE)

        left_l1 -= scale_a_l1_size
        r.stepKb = self._get_depth_b1_a_full_load(left_l1)
        r.scaleFactorB = self._get_scale_factor_b_a_full_load(left_l1 - r.stepKb * DB_SIZE * b_l0_size)

    def _get_depth_b1_a_full_load(self, left_size: int) -> int:
        r = self.run
        base_step_k = 1
        base_k_size = get_size_with_datatype(self.b_dtype, r.baseK)
        if base_k_size < BASIC_BLOCK_SIZE_128:
            base_step_k = ceil_div(BASIC_BLOCK_SIZE_128, base_k_size)

        scale_base_k = align(ceil_div(r.baseK, MX_GROUP_SIZE), TILING_MXFP_MULTI_BASE_SIZE)
        base_size = get_size_with_datatype(self.b_dtype, r.baseN * (r.baseK + scale_base_k) * base_step_k)

        if left_size >= MTE2_MIN_LOAD_SIZE * DB_SIZE:
            step_k_base_scale = ceil_div(MTE2_MIN_LOAD_SIZE, base_size)
        else:
            step_k_base_scale = ceil_div(left_size // DB_SIZE, base_size)

        base_step_k = base_step_k * step_k_base_scale

        REFINED_STEP_K = 2
        if base_step_k == 1 and self.k > r.baseK and left_size > base_size * REFINED_STEP_K:
            base_step_k = REFINED_STEP_K

        return base_step_k

    def _get_scale_factor_b_a_full_load(self, left_size: int) -> int:
        r = self.run
        base_scale_b_size = r.baseN * align(ceil_div(r.baseK, MX_GROUP_SIZE), TILING_MXFP_MULTI_BASE_SIZE)

        scale_factor_b_base = 1
        scale_b_base_k_size = align(ceil_div(r.baseK, MX_GROUP_SIZE), TILING_MXFP_MULTI_BASE_SIZE)
        if scale_b_base_k_size < BASIC_BLOCK_SIZE_128:
            scale_factor_b_base = ceil_div(BASIC_BLOCK_SIZE_128, scale_b_base_k_size)

        sf_b_max_from_k = self.k // (r.stepKb * r.baseK) if r.stepKb * r.baseK else 0
        sf_b_max_from_k = min(SCALER_FACTOR_MAX, sf_b_max_from_k)
        sf_b_max_from_k = max(SCALER_FACTOR_MIN, sf_b_max_from_k)

        scale_factor_b = 1
        denom = base_scale_b_size * r.stepKb * DB_SIZE
        sf_b_max = min(MTE2_MIN_LOAD_SIZE * DB_SIZE, left_size) // denom if denom else 0
        if sf_b_max != 0 and scale_factor_b_base != 0:
            if scale_factor_b_base <= sf_b_max_from_k and sf_b_max >= scale_factor_b_base:
                scale_factor_b = min(sf_b_max // scale_factor_b_base * scale_factor_b_base, sf_b_max_from_k)
            else:
                scale_factor_b = min(sf_b_max, sf_b_max_from_k)

        return scale_factor_b

    def _calculate_n_buffer_num(self, scale_kl1: int) -> int:
        r = self.run
        step_k = min(r.stepKa, r.stepKb)
        kl1 = step_k * r.baseK
        used = get_size_with_datatype(self.b_dtype, r.baseN * kl1) * L1_FOUR_BUFFER
        used += r.baseN * ceil_div(scale_kl1, MX_GROUP_SIZE) * DB_SIZE
        scale_k = ceil_div(self.k, TILING_MXFP_DIVISOR_SIZE) * TILING_MXFP_MULTI_BASE_SIZE
        k_aligned = align(self.k, TILING_MXFP_DIVISOR_SIZE)
        used += get_size_with_datatype(self.a_dtype, r.baseM * k_aligned) + r.baseM * scale_k
        return L1_FOUR_BUFFER if used < self.plat.l1_size else DB_SIZE


# ─── CLI entry point ─────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="MXFP4 Tiling Generator (Standalone)")
    parser.add_argument("M", type=int, help="M dimension")
    parser.add_argument("N", type=int, help="N dimension")
    parser.add_argument("K", type=int, help="K dimension")
    parser.add_argument("--aic-num", type=int, default=None)
    parser.add_argument("--l1-size", type=int, default=None)
    parser.add_argument("--l0a-size", type=int, default=None)
    parser.add_argument("--l0b-size", type=int, default=None)
    parser.add_argument("--l0c-size", type=int, default=None)
    parser.add_argument("--ub-size", type=int, default=None)
    args = parser.parse_args()

    if args.M <= 0 or args.N <= 0 or args.K <= 0:
        print("ERROR: M, N, K must be positive integers", file=sys.stderr)
        sys.exit(1)
    if args.K % 2 != 0:
        print("ERROR: K must be an even number", file=sys.stderr)
        sys.exit(1)

    plat = PlatformInfo(
        aic_num=32,
        aiv_num=64,
        ub_size=253952,
        l1_size=524288,
        l0a_size=65536,
        l0b_size=65536,
        l0c_size=262144,
        l2_size=134217728,
        bt_size=4096,
    )

    if args.aic_num is not None:
        plat.aic_num = args.aic_num
    if args.l1_size is not None:
        plat.l1_size = args.l1_size
    if args.l0a_size is not None:
        plat.l0a_size = args.l0a_size
    if args.l0b_size is not None:
        plat.l0b_size = args.l0b_size
    if args.l0c_size is not None:
        plat.l0c_size = args.l0c_size
    if args.ub_size is not None:
        plat.ub_size = args.ub_size

    print("=" * 40)
    print("  MXFP4 Tiling Generator (Standalone)")
    print("=" * 40)
    print(f"Input shape: M={args.M}, N={args.N}, K={args.K}")
    print(f"Platform:    aicNum={plat.aic_num}, L1={plat.l1_size}, "
          f"L0A={plat.l0a_size}, L0B={plat.l0b_size}, "
          f"L0C={plat.l0c_size}, UB={plat.ub_size}")
    print()

    print("--- [1] SWAT (streaming, no full load) ---")
    swat = TilingSwat(DataType.FP4, DataType.FP4)
    swat.set_platform_info(plat)
    swat.get_tiling_data(args.M, args.N, args.K)

    print()
    print("--- [2] A-Full-Load ---")
    afl = TilingAFullLoad(DataType.FP4, DataType.FP4)
    afl.set_platform_info(plat)
    try:
        afl.get_tiling_data(args.M, args.N, args.K)
    except RuntimeError as e:
        print(f"  A-Full-Load not applicable for this shape: {e}")


if __name__ == "__main__":
    main()
