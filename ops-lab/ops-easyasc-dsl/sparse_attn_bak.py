# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ----------------------------------------------------------------------------------------------------------
from easyasc.a2 import *
import torch


CIRCULAR = 3
BLK = 128
SUBS1 = 32
EPS = 1e-10
NEG_LARGE = -1.0e30


############# common function #############
@func()
def bhq_balance(nvalid: GMTensor, B: Var, H: Var, NQ: Var):
    bhqsum = Var(0)
    valid = Var(0)
    hnq = Var(H * NQ)
    for i in range(B * H * NQ):
        ib = Var(i // hnq)
        ih = Var((i % hnq) // NQ)
        iq = Var(i % NQ)
        valid.GetValueFrom(nvalid[ib, ih, iq])
        bhqsum <<= bhqsum + valid
        if valid > 0:
            bhqsum += 1

    target = Var(CeilDiv(bhqsum, GetCubeNum()))
    target_start = Var(target * GetCubeIdx())
    target_end = Var(target_start + target)

    bhq_start = Var(999999999)
    bhq_end = Var(0)
    prefix = Var(0)
    for i in range(B * H * NQ):
        ib = Var(i // hnq)
        ih = Var((i % hnq) // NQ)
        iq = Var(i % NQ)
        valid.GetValueFrom(nvalid[ib, ih, iq])
        if valid > 0:
            valid += 1
        if (prefix <= target_start) & (prefix + valid > target_start):
            if target_start - prefix < prefix + valid - target_start:
                bhq_start <<= i
            else:
                bhq_start <<= i + 1
        if (prefix <= target_end) & (prefix + valid > target_end):
            if target_end - prefix < prefix + valid - target_end:
                bhq_end <<= i
            else:
                bhq_end <<= i + 1
        prefix <<= prefix + valid

    if GetCubeIdx() == GetCubeNum() - 1:
        bhq_end <<= B * H * NQ
    return bhq_start, bhq_end


############# cube function #############
@func()
def process_qk_dp(
    q: GMTensor, k: GMTensor, v: GMTensor, qkout: GMTensor, dpout: GMTensor,
    l1q: TBuff, l1k: QBuff, l1v: DBuff, l1g: TBuff, l0c: DBuff,
    cvmutex: CvMutex, cube_idx: Var, SK: Var, b: Var, h: Var, idxq: Var, idxk: Var,
    qcnt: Var, kvcnt: Var, l0c_cnt: Var,
):
    valid_k = Var(Min(SK - idxk * BLK, BLK))
    k1 = Var(idxk * BLK)
    k2 = Var(k1 + valid_k)

    l1k[kvcnt] <<= k[b, h, k1:k2, :]
    l1v[kvcnt] <<= v[b, h, k1:k2, :]

    matmul(l0c[l0c_cnt], l1q[qcnt], l1k[kvcnt])
    cvmutex.lock()
    qkout[cube_idx, kvcnt % CIRCULAR, :, :] <<= l0c[l0c_cnt]
    l0c_cnt += 1

    matmul(l0c[l0c_cnt], l1g[qcnt], l1v[kvcnt])
    dpout[cube_idx, kvcnt % CIRCULAR, :, :] <<= l0c[l0c_cnt]
    cvmutex.ready()
    l0c_cnt += 1

    kvcnt += 1


@func()
def process_grad(
    p: GMTensor, dqk: GMTensor, gq: GMTensor, gk: GMTensor, gv: GMTensor,
    l1q: TBuff, l1k: QBuff, l1g: TBuff, l1p: DBuff, l1dqk: DBuff, l0c: DBuff,
    cube_idx: Var, SK: Var, b: Var, h: Var, idxq: Var, idxk: Var, qcnt: Var,
    pcnt: Var, l0c_cnt: Var, valid_q: Var,
):
    valid_k = Var(Min(SK - idxk * BLK, BLK))

    l1p[pcnt] <<= p[cube_idx, pcnt % CIRCULAR, :, :]
    l1dqk[pcnt] <<= dqk[cube_idx, pcnt % CIRCULAR, :valid_q, :]

    matmul(l0c[l0c_cnt], l1p[pcnt].T, l1g[qcnt].T)
    with atomic_add():
        gv[b, h, idxk * BLK:idxk * BLK + valid_k, :] <<= l0c[l0c_cnt]
    l0c_cnt += 1

    matmul(l0c[l0c_cnt], l1dqk[pcnt].T, l1q[qcnt].T)
    with atomic_add():
        gk[b, h, idxk * BLK:idxk * BLK + valid_k, :] <<= l0c[l0c_cnt]
    l0c_cnt += 1

    matmul(l0c[l0c_cnt], l1dqk[pcnt], l1k[pcnt].T)
    with atomic_add():
        gq[b, h, idxq * BLK:idxq * BLK + valid_q, :] <<= l0c[l0c_cnt]
    l0c_cnt += 1

    pcnt += 1


@kernel()
def sparse_attn_back(
    idxsel: GMTensor, nvalid: GMTensor, q: GMTensor, k: GMTensor, v: GMTensor,
    attn_out: GMTensor, grad: GMTensor, qkmax: GMTensor, qksum: GMTensor,
    gradq: GMTensor, gradk: GMTensor, gradv: GMTensor, qkout: GMTensor,
    dpout: GMTensor, B: Var, H: Var, SQ: Var, SK: Var, D: Var, NQ: Var, NK: Var,
):
    cvmutex = CvMutex(0, src_end_pipe=Pipe.FIX, dst_end_pipe=Pipe.MTE2)
    vcmutex = VcMutex(1, src_end_pipe=Pipe.MTE3, dst_end_pipe=Pipe.FIX)

    cube_idx = GetCubeIdx()
    sb = GetSubBlockIdx()
    sb_row = Var(sb * (BLK // 2))

    pout = split_workspace(DT.half, [GetCubeNum(), CIRCULAR, BLK, BLK], name="pout_ws")
    dqkout = split_workspace(DT.half, [GetCubeNum(), CIRCULAR, BLK, BLK], name="dqkout_ws")

    l1q = TBuff(DT.half, [BLK, D])
    l1k = QBuff(DT.half, [BLK, D])
    l1v = DBuff(DT.half, [BLK, D])
    l1g = TBuff(DT.half, [BLK, D])
    l1p = DBuff(DT.half, [BLK, BLK])
    l1dqk = DBuff(DT.half, [BLK, BLK])
    l0c = DBuff(DT.float, [BLK, BLK], Position.L0C)

    qkbuf = DBuff(DT.float, [SUBS1, BLK], Position.UB)
    dpbuf = DBuff(DT.float, [SUBS1, BLK], Position.UB)
    qkoutbuf = DBuff(DT.half, [SUBS1, BLK], Position.UB)
    dqkoutbuf = DBuff(DT.half, [SUBS1, BLK], Position.UB)
    qkmaxbrcb = Tensor(DT.float, [BLK // 2, 8], Position.UB)
    qksumbrcb = Tensor(DT.float, [BLK // 2, 8], Position.UB)
    odobrcb = Tensor(DT.float, [BLK // 2, 8], Position.UB)
    obuf = Tensor(DT.half, [BLK // 2, D], Position.UB)
    gradbuf = Tensor(DT.half, [BLK // 2, D], Position.UB)
    ofp32buf = Tensor(DT.float, [SUBS1, D], Position.UB)
    gradfp32buf = Tensor(DT.float, [SUBS1, D], Position.UB)
    qkmaxbuf = Tensor(DT.float, [1, BLK // 2], Position.UB)
    qksumbuf = Tensor(DT.float, [1, BLK // 2], Position.UB)
    odobuf = Tensor(DT.float, [1, SUBS1], Position.UB)

    bhq_start, bhq_end = bhq_balance(nvalid, B, H, NQ)
    scale_d = Var(D * 1.0)
    scale = Var(1.0 / scalar_sqrt(scale_d))

    qcnt = Var(0)
    kvcnt = Var(0)
    pcnt = Var(0)
    l0c_cnt = Var(0)
    vec_cnt = Var(0)
    qkcnt = Var(0)
    valid_num = Var(0)

    with auto_sync():
        for bhq in range(bhq_start, bhq_end):
            idxq = Var(bhq % NQ)
            bh = Var(bhq // NQ)
            b = Var(bh // H)
            h = Var(bh % H)

            valid_num.GetValueFrom(nvalid[b, h, idxq])
            if valid_num > 0:
                valid_q = Var(Min(SQ - idxq * BLK, BLK))
                l1q[qcnt] <<= q[b, h, idxq * BLK:idxq * BLK + valid_q, :]
                l1g[qcnt] <<= grad[b, h, idxq * BLK:idxq * BLK + valid_q, :]

                obuf <<= attn_out[b, h, idxq * BLK + sb_row:idxq * BLK + sb_row + BLK // 2, :]
                gradbuf <<= grad[b, h, idxq * BLK + sb_row:idxq * BLK + sb_row + BLK // 2, :]
                qkmaxbuf <<= qkmax[b, h:h + 1, idxq * BLK + sb_row:idxq * BLK + sb_row + BLK // 2]
                qksumbuf <<= qksum[b, h:h + 1, idxq * BLK + sb_row:idxq * BLK + sb_row + BLK // 2]

                brcb(qksumbrcb, qksumbuf)
                brcb(qkmaxbrcb, qkmaxbuf)
                dup(odobuf, 0.0)

                for subs in range(0, BLK // 2, SUBS1):
                    cast(ofp32buf, obuf[subs:subs + SUBS1, :])
                    cast(gradfp32buf, gradbuf[subs:subs + SUBS1, :])
                    bar_v()

                    mul(
                        ofp32buf[:, :64], ofp32buf[:, :64], gradfp32buf[:, :64],
                        dst_rep_stride=16, src1_rep_stride=16, src2_rep_stride=16,
                    )
                    mul(
                        ofp32buf[:, 64:128], ofp32buf[:, 64:128], gradfp32buf[:, 64:128],
                        dst_rep_stride=16, src1_rep_stride=16, src2_rep_stride=16,
                    )
                    bar_v()

                    add(
                        ofp32buf[:, :64], ofp32buf[:, :64], ofp32buf[:, 64:128],
                        dst_rep_stride=16, src1_rep_stride=16, src2_rep_stride=16,
                    )
                    bar_v()
                    cadd(odobuf, ofp32buf[:, :64], src_rep_stride=16)
                    bar_v()
                    brcb(odobrcb[subs:subs + SUBS1, :], odobuf)

                adds(qksumbrcb, qksumbrcb, EPS)

                for idx_inner in range(valid_num + 2):
                    idxk = Var(0)
                    idxk2 = Var(0)

                    if idx_inner < valid_num:
                        idxk.GetValueFrom(idxsel[b, h, idxq, idx_inner])
                        process_qk_dp(
                            q, k, v, qkout, dpout, l1q, l1k, l1v, l1g, l0c,
                            cvmutex, cube_idx, SK, b, h, idxq, idxk, qcnt, kvcnt, l0c_cnt,
                        )
                        cvmutex.wait()
                        vcmutex.lock()

                        valid_k = Var(Min(SK - idxk * BLK, BLK))
                        for subs in range(0, BLK // 2, SUBS1):
                            qkbuf[vec_cnt] <<= qkout[cube_idx, qkcnt % CIRCULAR, sb_row + subs:sb_row + subs + SUBS1, :]
                            dpbuf[vec_cnt] <<= dpout[cube_idx, qkcnt % CIRCULAR, sb_row + subs:sb_row + subs + SUBS1, :]

                            muls(qkbuf[vec_cnt], qkbuf[vec_cnt], scale)
                            bar_v()

                            sub(
                                qkbuf[vec_cnt][:, :64], qkbuf[vec_cnt][:, :64], qkmaxbrcb[subs:subs + SUBS1, :],
                                dst_rep_stride=16, src1_rep_stride=16, src2_blk_stride=0, src2_rep_stride=1,
                            )
                            sub(
                                qkbuf[vec_cnt][:, 64:128], qkbuf[vec_cnt][:, 64:128], qkmaxbrcb[subs:subs + SUBS1, :],
                                dst_rep_stride=16, src1_rep_stride=16, src2_blk_stride=0, src2_rep_stride=1,
                            )
                            exp(qkbuf[vec_cnt], qkbuf[vec_cnt])
                            bar_v()

                            div(
                                qkbuf[vec_cnt][:, :64], qkbuf[vec_cnt][:, :64], qksumbrcb[subs:subs + SUBS1, :],
                                dst_rep_stride=16, src1_rep_stride=16, src2_blk_stride=0, src2_rep_stride=1,
                            )
                            div(
                                qkbuf[vec_cnt][:, 64:128], qkbuf[vec_cnt][:, 64:128], qksumbrcb[subs:subs + SUBS1, :],
                                dst_rep_stride=16, src1_rep_stride=16, src2_blk_stride=0, src2_rep_stride=1,
                            )

                            if valid_k < BLK:
                                bar_v()
                                dup(qkbuf[vec_cnt][:, valid_k:BLK], 0.0)

                            sub(
                                dpbuf[vec_cnt][:, :64], dpbuf[vec_cnt][:, :64], odobrcb[subs:subs + SUBS1, :],
                                dst_rep_stride=16, src1_rep_stride=16, src2_blk_stride=0, src2_rep_stride=1,
                            )
                            sub(
                                dpbuf[vec_cnt][:, 64:128], dpbuf[vec_cnt][:, 64:128], odobrcb[subs:subs + SUBS1, :],
                                dst_rep_stride=16, src1_rep_stride=16, src2_blk_stride=0, src2_rep_stride=1,
                            )
                            bar_v()

                            mul(dpbuf[vec_cnt], qkbuf[vec_cnt], dpbuf[vec_cnt])
                            bar_v()
                            muls(dpbuf[vec_cnt], dpbuf[vec_cnt], scale)
                            bar_v()

                            if valid_k < BLK:
                                dup(dpbuf[vec_cnt][:, valid_k:BLK], 0.0)

                            cast(qkoutbuf[vec_cnt], qkbuf[vec_cnt])
                            cast(dqkoutbuf[vec_cnt], dpbuf[vec_cnt])

                            pout[cube_idx, qkcnt % CIRCULAR, sb_row + subs:sb_row + subs + SUBS1, :] <<= qkoutbuf[vec_cnt]
                            dqkout[cube_idx, qkcnt % CIRCULAR, sb_row + subs:sb_row + subs + SUBS1, :] <<= dqkoutbuf[vec_cnt]
                            vec_cnt += 1

                        qkcnt += 1
                        cvmutex.free()
                        vcmutex.ready()

                    if idx_inner > 1:
                        idxk2.GetValueFrom(idxsel[b, h, idxq, idx_inner - 2])
                        vcmutex.wait()
                        process_grad(
                            pout, dqkout, gradq, gradk, gradv, l1q, l1k, l1g,
                            l1p, l1dqk, l0c, cube_idx, SK, b, h, idxq, idxk2,
                            qcnt, pcnt, l0c_cnt, valid_q,
                        )
                        vcmutex.free()

                qcnt += 1

    return gradq, gradk, gradv, qkout, dpout


def build_sparse_layout(B: int, H: int, NQ: int, NK: int):
    import builtins
    import random

    blk_mask = torch.zeros(B, H, NQ, BLK, NK, BLK, dtype=torch.bool)
    idxsel = torch.zeros(B, H, NQ, NK, dtype=torch.int32) - 1
    validnum = torch.zeros(B, H, NQ, dtype=torch.int32)

    for b in builtins.range(B):
        for h in builtins.range(H):
            for iq in builtins.range(NQ):
                n_valid = 0
                for ik in builtins.range(builtins.min(iq + 1, NK)):
                    if random.random() < 0.5:
                        blk_mask[b, h, iq, :, ik, :] = True
                        idxsel[b, h, iq, n_valid] = ik
                        n_valid += 1
                validnum[b, h, iq] = n_valid

    return idxsel, validnum, blk_mask


def build_backward_reference(
    idxsel: torch.Tensor, validnum: torch.Tensor, q: torch.Tensor, k: torch.Tensor,
    v: torch.Tensor, grad: torch.Tensor, SQ: int, SK: int,
):
    import builtins

    B, H, _, D = q.shape
    NQ = idxsel.shape[2]
    NK = idxsel.shape[3]
    scale = 1.0 / (float(D) ** 0.5)

    blk_mask = torch.zeros(B, H, NQ, BLK, NK, BLK, dtype=torch.bool, device=q.device)
    for b in builtins.range(B):
        for h in builtins.range(H):
            for iq in builtins.range(NQ):
                for inner in builtins.range(int(validnum[b, h, iq].item())):
                    ik = int(idxsel[b, h, iq, inner].item())
                    blk_mask[b, h, iq, :, ik, :] = True

    blk_mask = blk_mask.reshape(B, H, NQ * BLK, NK * BLK)[:, :, :SQ, :SK]
    blk_mask_f = blk_mask.to(torch.float32)

    score = torch.einsum("bhsd,bhtd->bhst", q.float(), k.float()) * scale
    masked_score = score.masked_fill(~blk_mask, NEG_LARGE)
    valid_rows = blk_mask.any(dim=-1)
    qkmax = torch.where(valid_rows, masked_score.amax(dim=-1), torch.zeros_like(masked_score[..., 0]))
    prob_num = torch.exp(masked_score - qkmax.unsqueeze(-1)) * blk_mask_f
    qksum = prob_num.sum(dim=-1)
    prob = torch.where(
        qksum.unsqueeze(-1) > 0.0,
        prob_num / (qksum.unsqueeze(-1) + EPS),
        torch.zeros_like(prob_num),
    )

    p_half = prob.half()
    attn_out = torch.einsum("bhst,bhtd->bhsd", p_half.float(), v.float()).half()
    dp = torch.einsum("bhsd,bhtd->bhst", grad.float(), v.float()) * blk_mask_f
    odo = torch.einsum("bhsd,bhsd->bhs", attn_out.float(), grad.float())
    dqk = prob * (dp - odo.unsqueeze(-1))
    dqk = dqk * scale
    dqk_half = dqk.half()

    gradq = torch.einsum("bhst,bhtd->bhsd", dqk_half.float(), k.float())
    gradk = torch.einsum("bhst,bhsd->bhtd", dqk_half.float(), q.float())
    gradv = torch.einsum("bhst,bhsd->bhtd", p_half.float(), grad.float())

    return {
        "blk_mask": blk_mask,
        "attn_out": attn_out,
        "qkmax": qkmax,
        "qksum": qksum,
        "prob": p_half,
        "dqk": dqk_half,
        "gradq": gradq,
        "gradk": gradk,
        "gradv": gradv,
    }


def check_max_diff(name: str, x: torch.Tensor, y: torch.Tensor):
    diff = torch.abs(x.float() - y.float()).flatten()
    arg = torch.argmax(diff)
    denom = torch.abs(y.float()).flatten()[arg] + EPS
    rdiff = diff[arg] / denom
    print(
        f"{name}: KERNEL={x.flatten()[arg]:.6f} GOLDEN={y.flatten()[arg]:.6f} "
        f"ABS_DIFF={diff[arg]:.6f} REL_DIFF={rdiff:.6f}"
    )
    print(f"  mean_abs_diff={diff.mean():.6f} max_abs_diff={diff.max():.6f}")


if __name__ == "__main__":
    import random

    random.seed(42)
    torch.manual_seed(42)

    B = 1
    H = 4
    SQ = 1024
    SK = 2048
    NQ = (SQ + BLK - 1) // BLK
    NK = (SK + BLK - 1) // BLK
    D = 128
    print("Testing SQ SK", SQ, SK)

    q = torch.randn(B, H, SQ, D).half()
    k = torch.randn(B, H, SK, D).half()
    v = torch.randn(B, H, SK, D).half()
    grad = torch.randn(B, H, SQ, D).half()

    idxsel, validnum, _ = build_sparse_layout(B, H, NQ, NK)
    golden = build_backward_reference(idxsel, validnum, q, k, v, grad, SQ, SK)

    gq_zero = torch.zeros_like(golden["gradq"])
    gk_zero = torch.zeros_like(golden["gradk"])
    gv_zero = torch.zeros_like(golden["gradv"])

    import easyasc.globvars as globvars
    from easyasc.simulator_v2.config import SimulatorV2Config

    globvars.core_num = 1
    sparse_attn_back._simulator_v2_config = SimulatorV2Config(core_count=1)
    qkout_buf = torch.zeros(globvars.core_num, CIRCULAR, BLK, BLK, dtype=torch.float32)
    dpout_buf = torch.zeros(globvars.core_num, CIRCULAR, BLK, BLK, dtype=torch.float32)

    op = OpExec(sparse_attn_back, out_dir="./test_out", simulator=True)
    gq_out, gk_out, gv_out, qkout_out, dpout_out = op(
        idxsel, validnum, q, k, v, golden["attn_out"], grad, golden["qkmax"],
        golden["qksum"], gq_zero, gk_zero, gv_zero, qkout_buf, dpout_buf,
        B, H, SQ, SK, D, NQ, NK,
    )  # type: ignore

    print(
        f"qkout has nan: {torch.isnan(qkout_out).any()}, inf: {torch.isinf(qkout_out).any()}, "
        f"nonzero: {(qkout_out != 0).sum()}/{qkout_out.numel()}"
    )
    print(
        f"dpout has nan: {torch.isnan(dpout_out).any()}, inf: {torch.isinf(dpout_out).any()}, "
        f"nonzero: {(dpout_out != 0).sum()}/{dpout_out.numel()}"
    )
    print(
        f"gradq has nan: {torch.isnan(gq_out).any()}, inf: {torch.isinf(gq_out).any()}, "
        f"nonzero: {(gq_out != 0).sum()}/{gq_out.numel()}"
    )
    print(
        f"gradk has nan: {torch.isnan(gk_out).any()}, inf: {torch.isinf(gk_out).any()}, "
        f"nonzero: {(gk_out != 0).sum()}/{gk_out.numel()}"
    )
    print(
        f"gradv has nan: {torch.isnan(gv_out).any()}, inf: {torch.isinf(gv_out).any()}, "
        f"nonzero: {(gv_out != 0).sum()}/{gv_out.numel()}"
    )

    check_max_diff("gradq", gq_out, golden["gradq"])
    check_max_diff("gradk", gk_out, golden["gradk"])
    check_max_diff("gradv", gv_out, golden["gradv"])
