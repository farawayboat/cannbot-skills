from easyasc.a5 import *


TILE_M = 64
TILE_N = 128
TILE_K = 128


@vf()
def abs_sqrt_pack_nz_vf(x_nd: Tensor, out_nz: Tensor, n_rows: Var):
    f32reg_0 = Reg(DT.float)
    f32reg_1 = Reg(DT.float)
    f16reg_0 = Reg(DT.half)
    f16reg_1 = Reg(DT.half)
    out_reg = Reg(DT.half)
    dummy_reg = Reg(DT.half)

    for i in range(n_rows):
        # Force float compute in vf for abs/sqrt before packing back to half.
        f32reg_0 <<= x_nd[i:, 0:64]
        f32reg_1 <<= x_nd[i:, 64:128]
        f32reg_0 <<= f32reg_0.abs().sqrt()
        f32reg_1 <<= f32reg_1.abs().sqrt()
        f16reg_0 <<= f32reg_0.astype(DT.half)
        f16reg_1 <<= f32reg_1.astype(DT.half)
        deinterleave(out_reg, dummy_reg, f16reg_0, f16reg_1)
        # Write each logical row into packed-NZ source layout for UB2L1_NZ.
        reg_to_ub(out_nz[i * 16], out_reg, n_rows)


@kernel()
def vec_cube_abs_sqrt_matmul_nz_kernel(x: GMTensor, y: GMTensor, z_ref: GMTensor, m_mat: Var, n_mat: Var, k_mat: Var):
    # Vec producer ends on MTE3 (ub_to_l1_nz); cube consumer completes on FIX.
    vcmutex = VcMutex(0, src_end_pipe=Pipe.MTE3, dst_end_pipe=Pipe.FIX)

    l1x = DBuff(DT.half, [TILE_M, TILE_K], Position.L1)
    l1y = DBuff(DT.half, [TILE_N, TILE_K], Position.L1)
    l0c = DBuff(DT.float, [TILE_M, TILE_N], Position.L0C)
    x_nd_ub = DBuff(DT.half, [TILE_M, TILE_K], Position.UB)
    x_nz_ub = DBuff(DT.half, [TILE_M, TILE_K], Position.UB)

    xcnt = Var(0)
    ycnt = Var(0)
    vcnt = Var(0)

    tile_m = CeilDiv(m_mat, TILE_M)
    tile_m_per_core = CeilDiv(tile_m, GetCubeNum())
    tile_m_begin = Var(tile_m_per_core * GetCubeIdx())
    tile_m_end = Min(tile_m_begin + tile_m_per_core, tile_m)

    with auto_sync():
        for mt in range(tile_m_begin, tile_m_end):
            m0 = Var(mt * TILE_M)
            valid_m = Min(TILE_M, m_mat - m0)

            vcmutex.lock()
            x_nd_ub[vcnt][0:valid_m, 0:TILE_K] <<= x[m0 : m0 + valid_m, 0:TILE_K]
            abs_sqrt_pack_nz_vf(x_nd_ub[vcnt], x_nz_ub[vcnt], valid_m)
            l1x[xcnt][0:valid_m, 0:TILE_K] <<= x_nz_ub[vcnt][0:valid_m, 0:TILE_K].nz()
            vcnt += 1
            vcmutex.ready()

            vcmutex.wait()
            for n0 in range(0, n_mat, TILE_N):
                valid_n = Min(TILE_N, n_mat - n0)
                l1y[ycnt][0:valid_n, 0:TILE_K] <<= y[n0 : n0 + valid_n, 0:TILE_K]
                matmul(l0c[ycnt], l1x[xcnt], l1y[ycnt])
                z_ref[m0 : m0 + valid_m, n0 : n0 + valid_n] <<= l0c[ycnt][0:valid_m, 0:valid_n]
                ycnt += 1
            vcmutex.free()
            xcnt += 1

    return z_ref


import logging

_LOGGER = logging.getLogger(__name__)
if __name__ == "__main__":
    import torch

    m_size = 128 * 32
    n_size = 512
    k_size = 128

    torch.manual_seed(0)
    x = torch.randn(m_size, k_size).half()
    y = torch.randn(n_size, k_size).half()
    z_ref = torch.zeros(m_size, n_size).float()

    z_kernel = OpExec(vec_cube_abs_sqrt_matmul_nz_kernel, simulator=True)(x, y, z_ref, m_size, n_size, k_size)
    z_golden = x.float().abs().sqrt().half().float() @ y.float().t()
    torch.testing.assert_close(z_kernel, z_golden, rtol=1e-3, atol=1e-3)
    _LOGGER.info(f"max_abs_diff={torch.abs(z_kernel - z_golden).max().item():.6e}")
