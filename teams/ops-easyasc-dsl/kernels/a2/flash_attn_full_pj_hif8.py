import builtins
import math

import torch

from easyasc.a2 import *
from kernels.a2.to_hif8_torch import to_hif8_torch

P_HIF8_SCALE = 128.0
HIF8_MIN_CLAMP = 2.0**-22
EXP_MASK = 0x7F800000
EXPABS_BIAS = -0x00800000
EXPABS_LE15 = 32768.0
EXPABS_LE7 = 128.0
EXPABS_LE3 = 8.0

TILE_M = 128
TILE_N = 128
TILE_K = 128
HALF_M = TILE_M // 2
HALF_N = TILE_N // 2


@func()
def quantize_p_chunk_nonneg_scaled(
    p_chunk: Tensor,
    exp_chunk: Tensor,
    meta_chunk: Tensor,
    factor_chunk: Tensor,
    flag_chunk: Tensor,
    expmask_u32: Tensor,
):
    meta_chunk <<= p_chunk

    x_u16 = meta_chunk.reinterpret(DT.uint16)
    exp_u16 = exp_chunk.reinterpret(DT.uint16)
    expmask_u16 = expmask_u32.reinterpret(DT.uint16)
    vand(exp_u16, x_u16, expmask_u16)

    expabs_u16 = meta_chunk.reinterpret(DT.uint16)
    vnot(expabs_u16, exp_u16)
    vand(expabs_u16, expabs_u16, expmask_u16)
    expabs_i32 = meta_chunk.reinterpret(DT.int)
    adds(expabs_i32, expabs_i32, EXPABS_BIAS)
    vmax(meta_chunk, meta_chunk, exp_chunk)

    vmaxs(exp_chunk, exp_chunk, HIF8_MIN_CLAMP)

    dup(factor_chunk, 0.5)
    compare_scalar(flag_chunk, meta_chunk, EXPABS_LE15, CompareMode.LE)
    select(factor_chunk, flag_chunk, factor_chunk, 1.0)
    mul(exp_chunk, exp_chunk, factor_chunk)

    dup(factor_chunk, 0.5)
    compare_scalar(flag_chunk, meta_chunk, EXPABS_LE7, CompareMode.LE)
    select(factor_chunk, flag_chunk, factor_chunk, 1.0)
    mul(exp_chunk, exp_chunk, factor_chunk)

    dup(factor_chunk, 0.5)
    compare_scalar(flag_chunk, meta_chunk, EXPABS_LE3, CompareMode.LE)
    select(factor_chunk, flag_chunk, factor_chunk, 1.0)
    mul(exp_chunk, exp_chunk, factor_chunk)

    div(p_chunk, p_chunk, exp_chunk)
    adds(p_chunk, p_chunk, 0.5)
    roundint = meta_chunk.reinterpret(DT.int)
    cast(roundint, p_chunk, round_mode=RoundMode.TRUNC)
    cast(p_chunk, roundint)
    mul(p_chunk, p_chunk, exp_chunk)
    muls(p_chunk, p_chunk, 1.0 / P_HIF8_SCALE)


@func()
def build_suffix_invalid_mask(valid_cols: Var, out_mask: Var):
    signed_mask = Var(-1, DT.int64)
    two_i64 = Var(2, DT.int64)
    for _ in range(0, valid_cols):
        signed_mask <<= signed_mask * two_i64
    out_mask <<= signed_mask


@func()
def mask_score_half_suffix_invalid(score_half: Tensor, valid_cols: Var):
    if valid_cols == 0:
        dup(score_half, float("-inf"))
    elif valid_cols < HALF_N:
        suffix_mask = Var(0, DT.uint64)
        build_suffix_invalid_mask(valid_cols, suffix_mask)
        set_mask(0, suffix_mask)
        dup(score_half, float("-inf"))
        reset_mask()


@func()
def apply_score_tail_mask(ub_score: Tensor, valid_n: Var):
    left_valid = Min(valid_n, HALF_N)
    right_valid = Max(valid_n - HALF_N, 0)
    mask_score_half_suffix_invalid(ub_score[0:HALF_M, 0:HALF_N], left_valid)
    mask_score_half_suffix_invalid(ub_score[0:HALF_M, HALF_N:TILE_N], right_valid)


@func()
def apply_score_row_tail_mask_after_shift(ub_score: Tensor, valid_rows: Var):
    if valid_rows == 0:
        dup(ub_score, float("-inf"))
    elif valid_rows < HALF_M:
        dup(ub_score[valid_rows:HALF_M, 0:TILE_N], float("-inf"))


@kernel()
def flash_attn_full_pj_hif8_kernel(
    q: GMTensor,
    k: GMTensor,
    v: GMTensor,
    out: GMTensor,
    s1: Var,
    s2: Var,
    head_dim: Var,
    batch_heads: Var,
    scale: Var,
):
    score_ws = split_workspace(DT.float, [GetCubeNum(), 2, TILE_M, TILE_N], name="score_ws")
    p_ws = split_workspace(DT.half, [GetCubeNum(), 2, TILE_M, TILE_N], name="p_ws")
    pv_ws = split_workspace(DT.float, [GetCubeNum(), 2, TILE_M, TILE_K], name="pv_ws")

    l1q = DBuff(DT.half, [TILE_M, TILE_K], Position.L1)
    l1k = DBuff(DT.half, [TILE_N, TILE_K], Position.L1)
    l1p = DBuff(DT.half, [TILE_M, TILE_N], Position.L1)
    l1v = DBuff(DT.half, [TILE_N, TILE_K], Position.L1)
    l0c = DBuff(DT.float, [TILE_M, TILE_N], Position.L0C)

    ub_score = Tensor(DT.float, [HALF_M, TILE_N], Position.UB)
    ub_chunk = Tensor(DT.float, [HALF_M, HALF_N], Position.UB)
    ub_pv = Tensor(DT.float, [HALF_M, TILE_K], Position.UB)
    ub_tmp = Tensor(DT.float, [HALF_M, HALF_N], Position.UB)
    ub_meta = Tensor(DT.float, [HALF_M, HALF_N], Position.UB)
    ub_factor = Tensor(DT.float, [HALF_M, HALF_N], Position.UB)
    ub_max_s = Tensor(DT.float, [HALF_M, 1], Position.UB)
    ub_rmax_s = Tensor(DT.float, [HALF_M, 1], Position.UB)
    ub_sum_s = Tensor(DT.float, [HALF_M, 1], Position.UB)
    ub_rsum_s = Tensor(DT.float, [HALF_M, 1], Position.UB)
    ub_zero_s = Tensor(DT.float, [HALF_M, 1], Position.UB)
    ub_max = Tensor(DT.float, [HALF_M, 8], Position.UB)
    ub_rowsum = Tensor(DT.float, [HALF_M, 8], Position.UB)
    ub_p = Tensor(DT.half, [HALF_M, TILE_N], Position.UB)
    ub_flag = Tensor(DT.uint8, [HALF_M, HALF_N], Position.UB)
    ub_expdiff = Tensor(DT.float, [HALF_M, 8], Position.UB)
    accum_ub = Tensor(DT.float, [HALF_M, TILE_K], Position.UB)
    expdiff_buf = DBuff(DT.float, [HALF_M, 1], Position.UB)

    qk_mutex = CvMutex(0, src_end_pipe=Pipe.FIX, dst_end_pipe=Pipe.MTE2)
    p_mutex = VcMutex(1, src_end_pipe=Pipe.MTE3, dst_end_pipe=Pipe.FIX)
    pv_mutex = CvMutex(2, src_end_pipe=Pipe.FIX, dst_end_pipe=Pipe.MTE2)

    l1qk_cnt = Var(0)
    l1pv_cnt = Var(0)
    l0c_cnt = Var(0)
    stage1_cnt = Var(0)
    stage2_cnt = Var(0)

    cube_idx = GetCubeIdx()
    sb = GetSubBlockIdx()
    sb_row = Var(sb * HALF_M)
    expmask_u32 = ub_p.reinterpret(DT.uint32)

    tiles_m = CeilDiv(s1, TILE_M)
    tiles_n = CeilDiv(s2, TILE_N)
    total_m = Var(batch_heads * tiles_m)
    per_core = CeilDiv(total_m, GetCubeNum())
    mt_begin = Var(per_core * cube_idx)
    mt_end = Min(mt_begin + per_core, total_m)

    for gmt in range(mt_begin, mt_end):
        bh = Var(gmt // tiles_m)
        lmt = Var(gmt % tiles_m)
        q_row = Var(bh * s1 + lmt * TILE_M)
        kv_base = Var(bh * s2)
        valid_m = Min(TILE_M, s1 - lmt * TILE_M)
        local_valid_m = Min(HALF_M, Max(valid_m - sb_row, 0))

        dup(ub_rmax_s, float("-inf"))
        dup(ub_rsum_s, 0.0)
        dup(ub_zero_s, 0.0)
        dup(accum_ub, 0.0)

        for ni in range(0, tiles_n + 1):
            if ni < tiles_n:
                with auto_sync():
                    n_off = Var(ni * TILE_N)
                    kv_row = Var(kv_base + n_off)
                    valid_n = Min(TILE_N, s2 - n_off)
                    stage1_slot = var_mod(stage1_cnt, 2)

                    l1q[l1qk_cnt] <<= q[q_row : q_row + valid_m, 0:head_dim]
                    l1k[l1qk_cnt] <<= k[kv_row : kv_row + valid_n, 0:head_dim]
                    matmul(l0c[l0c_cnt], l1q[l1qk_cnt], l1k[l1qk_cnt], is_init=True)

                    qk_mutex.lock()
                    score_ws[cube_idx, stage1_slot, 0:TILE_M, 0:TILE_N] <<= l0c[l0c_cnt]
                    qk_mutex.ready()

                    qk_mutex.wait()
                    ub_score <<= score_ws[cube_idx, stage1_slot, sb_row : sb_row + HALF_M, 0:TILE_N]

                    muls(ub_score, ub_score, scale)
                    if valid_n < TILE_N:
                        apply_score_tail_mask(ub_score, valid_n)
                    vmax(
                        ub_tmp,
                        ub_score[0:HALF_M, 0:HALF_N],
                        ub_score[0:HALF_M, HALF_N:TILE_N],
                    )
                    cmax(ub_max_s, ub_tmp)

                    add(expdiff_buf[stage1_slot], ub_rmax_s, ub_zero_s)
                    vmax(ub_rmax_s, ub_rmax_s, ub_max_s)
                    sub(expdiff_buf[stage1_slot], expdiff_buf[stage1_slot], ub_rmax_s)
                    exp(expdiff_buf[stage1_slot], expdiff_buf[stage1_slot])

                    brcb(ub_max, ub_rmax_s, dst_blk_stride=1, dst_rep_stride=8)
                    sub(
                        ub_score[0:HALF_M, 0:HALF_N],
                        ub_score[0:HALF_M, 0:HALF_N],
                        ub_max,
                    )
                    sub(
                        ub_score[0:HALF_M, HALF_N:TILE_N],
                        ub_score[0:HALF_M, HALF_N:TILE_N],
                        ub_max,
                    )
                    if local_valid_m < HALF_M:
                        apply_score_row_tail_mask_after_shift(ub_score, local_valid_m)

                    exp(ub_score, ub_score)
                    add(
                        ub_tmp,
                        ub_score[0:HALF_M, 0:HALF_N],
                        ub_score[0:HALF_M, HALF_N:TILE_N],
                    )
                    cadd(ub_sum_s, ub_tmp)
                    mul(ub_rsum_s, ub_rsum_s, expdiff_buf[stage1_slot])
                    add(ub_rsum_s, ub_rsum_s, ub_sum_s)

                    muls(ub_score, ub_score, P_HIF8_SCALE)
                    dup(expmask_u32, EXP_MASK)
                    ub_chunk <<= ub_score[0:HALF_M, 0:HALF_N]
                    quantize_p_chunk_nonneg_scaled(
                        ub_chunk,
                        ub_tmp,
                        ub_meta,
                        ub_factor,
                        ub_flag,
                        expmask_u32,
                    )
                    ub_score[0:HALF_M, 0:HALF_N] <<= ub_chunk
                    ub_chunk <<= ub_score[0:HALF_M, HALF_N:TILE_N]
                    quantize_p_chunk_nonneg_scaled(
                        ub_chunk,
                        ub_tmp,
                        ub_meta,
                        ub_factor,
                        ub_flag,
                        expmask_u32,
                    )
                    ub_score[0:HALF_M, HALF_N:TILE_N] <<= ub_chunk
                    cast(ub_p, ub_score)

                    p_mutex.lock()
                    p_ws[cube_idx, stage1_slot, sb_row : sb_row + HALF_M, 0:TILE_N] <<= ub_p
                    p_mutex.ready()
                    qk_mutex.free()

                    l1qk_cnt += 1
                    l0c_cnt += 1
                    stage1_cnt += 1

            if ni > 0:
                with auto_sync():
                    prev_nt = Var(ni - 1)
                    prev_n_off = Var(prev_nt * TILE_N)
                    prev_valid_n = Min(TILE_N, s2 - prev_n_off)
                    stage2_slot = var_mod(stage2_cnt, 2)
                    v_row = Var(kv_base + prev_n_off)

                    p_mutex.wait()
                    l1p[l1pv_cnt] <<= p_ws[cube_idx, stage2_slot, 0:TILE_M, 0:TILE_N]
                    l1v[l1pv_cnt] <<= v[v_row : v_row + prev_valid_n, 0:head_dim]
                    matmul(l0c[l0c_cnt], l1p[l1pv_cnt], l1v[l1pv_cnt].T, is_init=True)

                    pv_mutex.lock()
                    pv_ws[cube_idx, stage2_slot, 0:TILE_M, 0:head_dim] <<= l0c[l0c_cnt]
                    pv_mutex.ready()
                    p_mutex.free()

                    pv_mutex.wait()
                    ub_pv <<= pv_ws[cube_idx, stage2_slot, sb_row : sb_row + HALF_M, 0:head_dim]

                    brcb(
                        ub_expdiff,
                        expdiff_buf[stage2_slot],
                        dst_blk_stride=1,
                        dst_rep_stride=8,
                    )
                    mul(
                        accum_ub[0:HALF_M, 0:HALF_N],
                        accum_ub[0:HALF_M, 0:HALF_N],
                        ub_expdiff,
                    )
                    mul(
                        accum_ub[0:HALF_M, HALF_N:TILE_K],
                        accum_ub[0:HALF_M, HALF_N:TILE_K],
                        ub_expdiff,
                    )
                    add(accum_ub, accum_ub, ub_pv)
                    pv_mutex.free()

                    l1pv_cnt += 1
                    l0c_cnt += 1
                    stage2_cnt += 1

        brcb(ub_rowsum, ub_rsum_s, dst_blk_stride=1, dst_rep_stride=8)
        div(accum_ub[0:HALF_M, 0:HALF_N], accum_ub[0:HALF_M, 0:HALF_N], ub_rowsum)
        div(
            accum_ub[0:HALF_M, HALF_N:TILE_K],
            accum_ub[0:HALF_M, HALF_N:TILE_K],
            ub_rowsum,
        )

        if local_valid_m > 0:
            out_row = Var(q_row + sb_row)
            out[out_row : out_row + local_valid_m, 0:head_dim] <<= accum_ub[0:local_valid_m, 0:head_dim]

    return out


def _ref_flash_attn_full_pj_hif8(q: torch.Tensor, k: torch.Tensor, v: torch.Tensor) -> torch.Tensor:
    batch_size, num_heads, s1, head_dim = q.shape
    s2 = k.shape[2]
    scale = 1.0 / math.sqrt(head_dim)

    q_f = q.float()
    k_f = k.float()
    v_f = v.float()

    row_max = torch.zeros(batch_size, num_heads, s1, 1, dtype=torch.float32, device=q.device)
    row_sum = torch.zeros(batch_size, num_heads, s1, 1, dtype=torch.float32, device=q.device)
    out = torch.zeros(batch_size, num_heads, s1, head_dim, dtype=torch.float32, device=q.device)

    for j in builtins.range(0, s2, TILE_N):
        k_blk = k_f[:, :, j : j + TILE_N, :]
        score_j = torch.einsum("bhsd,bhtd->bhst", q_f, k_blk) * scale
        max_j = score_j.max(dim=-1, keepdim=True).values

        if j == 0:
            row_max = max_j
            expdiff = torch.ones_like(row_max)
        else:
            curr_max = torch.maximum(row_max, max_j)
            expdiff = torch.exp(row_max - curr_max)
            row_max = curr_max

        p_j = torch.exp(score_j - row_max)
        sum_j = p_j.sum(dim=-1, keepdim=True)
        p_j = to_hif8_torch(p_j * P_HIF8_SCALE) / P_HIF8_SCALE

        if j == 0:
            row_sum = sum_j
        else:
            row_sum = row_sum * expdiff + sum_j

        v_blk = v_f[:, :, j : j + TILE_N, :]
        pv_j = torch.einsum("bhst,bhtd->bhsd", p_j, v_blk)
        if j == 0:
            out = pv_j
        else:
            out = out * expdiff + pv_j

    return out / row_sum


def _standard_flash_attn_ref(q: torch.Tensor, k: torch.Tensor, v: torch.Tensor) -> torch.Tensor:
    score = torch.einsum("bhsd,bhtd->bhst", q.float(), k.float()) * (1.0 / math.sqrt(q.shape[-1]))
    prob = torch.softmax(score, dim=-1)
    return torch.einsum("bhst,bhtd->bhsd", prob, v.float())


import logging

_LOGGER = logging.getLogger(__name__)
if __name__ == "__main__":
    torch.manual_seed(42)

    def run_case(batch_size: int, num_heads: int, s1: int, s2: int, head_dim: int) -> None:
        assert head_dim == TILE_K

        batch_heads = batch_size * num_heads
        q = torch.randn(batch_size, num_heads, s1, head_dim, dtype=torch.float16)
        k = torch.randn(batch_size, num_heads, s2, head_dim, dtype=torch.float16)
        v = torch.randn(batch_size, num_heads, s2, head_dim, dtype=torch.float16)
        out_ref = _ref_flash_attn_full_pj_hif8(q, k, v)
        softmax_ref = _standard_flash_attn_ref(q, k, v)

        q_flat = q.reshape(batch_heads * s1, head_dim).contiguous()
        k_flat = k.reshape(batch_heads * s2, head_dim).contiguous()
        v_flat = v.reshape(batch_heads * s2, head_dim).contiguous()
        out_flat = torch.zeros(batch_heads * s1, head_dim, dtype=torch.float32)

        out_kernel = OpExec(
            flash_attn_full_pj_hif8_kernel,
            simulator=True,
            out_dir="./tmp/flash_attn_full_pj_hif8",
        )(
            q_flat,
            k_flat,
            v_flat,
            out_flat,
            s1,
            s2,
            head_dim,
            batch_heads,
            1.0 / math.sqrt(head_dim),
        )
        out_kernel = out_kernel.reshape(batch_size, num_heads, s1, head_dim)

        tolerances = [(2e-2, 2e-2), (3e-2, 3e-2)]
        used_rtol, used_atol = tolerances[-1]
        for rtol, atol in tolerances:
            try:
                torch.testing.assert_close(out_kernel, out_ref, rtol=rtol, atol=atol)
                used_rtol, used_atol = rtol, atol
                break
            except AssertionError:
                used_rtol, used_atol = tolerances[-1]

        torch.testing.assert_close(out_kernel, out_ref, rtol=used_rtol, atol=used_atol)
        _LOGGER.info(
            f"shape=({batch_size},{num_heads},{s1},{s2},{head_dim}): "
            f"tol=({used_rtol:.0e},{used_atol:.0e}) "
            f"kernel_max_abs_diff={torch.abs(out_kernel - out_ref).max().item():.6e} "
            f"inline_vs_softmax_max_abs_diff={torch.abs(out_ref - softmax_ref).max().item():.6e}",
            flush=True,
        )

    for shape in (
        (1, 1, 256, 384, 128),
        (1, 1, 256, 266, 128),
        (1, 1, 256, 321, 128),
        (1, 1, 256, 352, 128),
        (1, 1, 256, 383, 128),
        (1, 1, 1024, 2175, 128),
        (1, 1, 129, 256, 128),
        (1, 1, 191, 256, 128),
        (1, 1, 192, 256, 128),
        (1, 1, 193, 256, 128),
        (1, 1, 255, 256, 128),
        (1, 1, 257, 256, 128),
        (1, 3, 193, 256, 128),
        (1, 1, 1025, 2175, 128),
    ):
        run_case(*shape)
