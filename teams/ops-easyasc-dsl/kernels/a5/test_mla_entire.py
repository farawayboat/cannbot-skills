# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ----------------------------------------------------------------------------------------------------------

import torch
import math
from easyasc.a5 import *


@vf()
def scale_add_qk_vf(ubin_rope: Tensor, ubin_nope: Tensor, ubout_qk: Tensor, scale_rope_var: Var, n_loops: Var):
    rope_reg = Reg(DT.float)
    nope_reg = Reg(DT.float)
    for i in range(n_loops):
        rope_reg <<= ubin_rope[i * 64]
        nope_reg <<= ubin_nope[i * 64]
        rope_reg <<= (rope_reg * scale_rope_var + nope_reg) * SCALE
        ubout_qk[i * 64] <<= rope_reg

@vf()
def get_p_and_max_sum(ub_qk: Tensor, ub_max: Tensor, ub_sum: Tensor, ub_expdiff: Tensor, ub_p: Tensor, n_rows: Var):
    regs = RegList(DT.float, BASES // 64)
    prev_max = Reg(DT.float)
    max_reg = Reg(DT.float)
    prev_sum = Reg(DT.float)
    sum_reg = Reg(DT.float)
    expdiffreg = Reg(DT.float)

    for i in range(n_rows):
        regs <<= ub_qk[i * BASES]
        prev_max <<= ub_max[i].single()
        prev_sum <<= ub_sum[i].single()
        # compute m = max(m, mprev)
        max_reg <<= regs.cmax()
        max_reg <<= max_reg.dup()
        max_reg <<= max_reg.vmax(prev_max)
        # compute exp(mprev - m)
        expdiffreg <<= prev_max - max_reg
        expdiffreg <<= expdiffreg.exp()
        # compute exp(x - m)
        regs <<= regs - max_reg
        regs <<= regs.exp()
        # compute sum(e)
        sum_reg <<= regs.cadd()
        sum_reg <<= sum_reg.dup()
        # s = s + expdiff * sprev
        sum_reg <<= sum_reg + expdiffreg * prev_sum
        # scale p matrix
        regs <<= regs * 16.0
        # output everything
        ub_p[i * BASES] <<= regs
        ub_max[i] <<= max_reg.single_value()
        ub_sum[i] <<= sum_reg.single_value()
        ub_expdiff[i] <<= expdiffreg.single_value()

@vf()
def init_buffers(qksum: Tensor, qkmax: Tensor, expdiff: Tensor, expdiff1: Tensor, ub_accum: Tensor):
    reg = Reg(DT.float)
    reg <<= 0.0
    qksum <<= reg
    for i in range(8 * 512 // 64):
        ub_accum[i * 64] <<= reg
    reg <<= -99999.0
    qkmax <<= reg
    reg <<= 1.0
    expdiff <<= reg
    expdiff1 <<= reg

@vf()
def nd_to_nz(src: Tensor, dst: Tensor, n_rows: Var):
    reg = Reg(DT.e4m3)
    for i in range(n_rows):
        reg <<= src[i * BASES]
        reg_to_ub(dst[i * 32], reg, n_rows)

@vf()
def accum_pv(accum: Tensor, curr_pv: Tensor, expdiff: Tensor, n_rows: Var):
    regs1 = RegList(DT.float, 512 // 64)
    regs2 = RegList(DT.float, 512 // 64)
    expdiff_reg = Reg(DT.float)
    for i in range(n_rows):
        expdiff_reg <<= expdiff[i].single()
        regs1 <<= accum[i * 512]
        regs2 <<= curr_pv[i * 512]
        regs1 <<= regs1 * expdiff_reg
        regs1 <<= regs1 + regs2
        accum[i * 512] <<= regs1

@vf()
def devide_sum(accum: Tensor, sum_ub: Tensor, n_rows: Var):
    regs = RegList(DT.float, 512 // 64)
    sum_reg = Reg(DT.float)
    for i in range(n_rows):
        sum_reg <<= sum_ub[i].single()
        regs <<= accum[i * 512]
        regs <<= regs / sum_reg
        accum[i * 512] <<= regs


@kernel()
def mla_hif8(
    q_nope: GMTensor, q_rope: GMTensor, k_nope: GMTensor, k_rope: GMTensor, scale_rope: GMTensor, output: GMTensor,
    B: Var, H: Var, S: Var, Dn: Var, Dr: Var,
):
    qk_mutex = CvMutex(0, dst_end_pipe=Pipe.V)
    p_mutex = VcMutex(1, dst_end_pipe=Pipe.MTE1)
    pv_mutex = CvMutex(2, dst_end_pipe=Pipe.V)

    l1qn = DBuff(DT.e4m3, [16, Dn], Position.L1)
    l1qr = DBuff(DT.e4m3, [16, Dr], Position.L1)
    l1kn = TBuff(DT.e4m3, [BASES, Dn], Position.L1)
    l1kr = DBuff(DT.e4m3, [BASES, Dr], Position.L1)
    l1p = DBuff(DT.e4m3, [16, BASES], Position.L1)
    l0cr = DBuff(DT.float, [16, BASES], Position.L0C)
    l0cn = DBuff(DT.float, [16, BASES], Position.L0C)
    l0cpv = DBuff(DT.float, [16, Dn], Position.L0C)

    ubin_rope = DBuff(DT.float, [8, BASES], Position.UB)
    ubin_nope = DBuff(DT.float, [8, BASES], Position.UB)
    ubin_pv = DBuff(DT.float, [8, Dn], Position.UB)
    ubout_pv = DBuff(DT.float, [8, Dn], Position.UB)
    ub_rope_nope_sum = Tensor(DT.float, [8, BASES], Position.UB)
    ubout_qk = DBuff(DT.e4m3, [8, BASES], Position.UB)
    ubout_qk_nz = DBuff(DT.e4m3, [8, BASES], Position.UB)
    ub_qksum = Tensor(DT.float, [1, 64], Position.UB)
    ub_qkmax = Tensor(DT.float, [1, 64], Position.UB)
    ub_expdiff = DBuff(DT.float, [1, 64], Position.UB)
    ub_accum = Tensor(DT.float, [8, Dn], Position.UB)

    h1 = 2 * GetCubeIdx()
    h2 = Min(h1 + 2, H)

    stage1_cnt = Var(0)
    stage2_cnt = Var(0)
    l1qn[0] <<= q_nope[0, h1:h1 + 2, :]
    l1qr[0] <<= q_rope[0, h1:h1 + 2, :]
    init_buffers(ub_qksum, ub_qkmax, ub_expdiff[0], ub_expdiff[1], ub_accum)

    for s in range(0, S + BASES, BASES):
        if s < S:
            with auto_sync():
                l1kn[stage1_cnt] <<= k_nope[0, s:s + BASES, :]
                l1kr[stage1_cnt] <<= k_rope[0, s:s + BASES, :]
                matmul(l0cn[stage1_cnt], l1qn[0], l1kn[stage1_cnt], splitk=128)
                matmul(l0cr[stage1_cnt], l1qr[0], l1kr[stage1_cnt])
                qk_mutex.lock()
                ubin_rope[stage1_cnt] <<= l0cr[stage1_cnt]
                ubin_nope[stage1_cnt] <<= l0cn[stage1_cnt]
                qk_mutex.ready()

                qk_mutex.wait()
                scale_rope_var = Var(0.0)
                scale_rope_var <<= scale_rope
                scale_add_qk_vf(ubin_rope[stage1_cnt], ubin_nope[stage1_cnt], ub_rope_nope_sum, scale_rope_var, 2 * BASES // 64)
                get_p_and_max_sum(ub_rope_nope_sum, ub_qkmax, ub_qksum, ub_expdiff[stage1_cnt], ubout_qk[stage1_cnt], 2)
                nd_to_nz(ubout_qk[stage1_cnt], ubout_qk_nz[stage1_cnt], 2)
                qk_mutex.free()

                p_mutex.lock()
                if GetSubBlockIdx() == 0:
                    l1p[stage1_cnt] <<= ubout_qk[stage1_cnt][:2, :]
                p_mutex.ready()
                stage1_cnt += 1
        if s > 0:
            with auto_sync():
                p_mutex.wait()
                matmul(l0cpv[stage2_cnt], l1p[stage2_cnt], l1kn[stage2_cnt].T, splitn=128)
                p_mutex.free()

                pv_mutex.lock()
                ubin_pv[stage2_cnt] <<= l0cpv[stage2_cnt]
                pv_mutex.ready()

                pv_mutex.wait()
                accum_pv(ub_accum, ubin_pv[stage2_cnt], ub_expdiff[stage2_cnt], 2)
                pv_mutex.free()
                stage2_cnt += 1

    devide_sum(ub_accum, ub_qksum, 2)
    bar_all()
    if GetSubBlockIdx() == 0:
        output[0, h1:h1 + 2, :] <<= ub_accum

    return output


if __name__ == "__main__":
    B = 1
    H = 64
    S = 1024
    BASES = 256
    Dn = 512
    Dr = 64
    SCALE = math.sqrt(1 / (Dn + Dr))

    torch.manual_seed(42)
    q_nope = torch.randn(B, H, Dn).to(torch.float8_e4m3fn)  # type: ignore
    q_rope = torch.randn(B, H, Dr).to(torch.float8_e4m3fn)  # type: ignore
    k_nope = torch.randn(B, S, Dn).to(torch.float8_e4m3fn)  # type: ignore
    k_rope = torch.randn(B, S, Dr).to(torch.float8_e4m3fn)  # type: ignore
    scale_rope = torch.randn(1)

    row_max = torch.full([B, H], -99999.0)
    row_sum = torch.zeros([B, H])
    output = torch.zeros(B, H, Dn)

    for s in unroll(0, S, BASES):
        qk_nope = torch.einsum("bhd,bsd->bhs", q_nope.float(), k_nope[:, s:s + BASES, :].float())
        qk_rope = torch.einsum("bhd,bsd->bhs", q_rope.float(), k_rope[:, s:s + BASES, :].float())
        qk = qk_nope + qk_rope * scale_rope
        qk = qk * SCALE
        curr_row_max = qk.amax(dim=-1)
        curr_row_max = torch.maximum(row_max, curr_row_max)
        row_exp_diff = torch.exp(row_max - curr_row_max)
        row_max = curr_row_max
        p = torch.exp(qk - curr_row_max[..., None])
        row_sum = row_sum * row_exp_diff + p.sum(dim=-1)
        p = p * 16
        p = p.to(torch.float8_e4m3fn)  # type: ignore

        curr_output = torch.einsum("bhs,bsd->bhd", p.float(), k_nope[:, s:s + BASES, :].float())
        output = output * row_exp_diff[..., None] + curr_output

    output = output / row_sum[..., None]

    op = OpExec(mla_hif8, simulator=True, out_dir="./tmp/mlahif8", gen_only=True)
    out_kernel = op(
        q_nope, q_rope, k_nope, k_rope, scale_rope, output,
        B, H, S, Dn, Dr,
        shape_bindings={0: [0, 1, 3], 1: [0, 1, 4], 2: [0, 2, 3], 3: [0, 2, 4], 5: [0, 1, 3]},
    )
    torch.testing.assert_close(out_kernel.float(), output.float(), rtol=0.0, atol=1e-3)
    print(torch.abs(out_kernel.float() - output.float()).max())
