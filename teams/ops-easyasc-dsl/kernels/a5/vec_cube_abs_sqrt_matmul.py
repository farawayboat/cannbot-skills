from easyasc.a5 import *


TILE_M = 64
SPLIT_N = 128


@vf()
def abs_sqrt_cast_half_vf(src_f16: Tensor, dst_f16: Tensor, n_loops: Var):
    reg_f32 = Reg(DT.float)
    for i in range(n_loops):
        reg_f32 <<= src_f16[i * 64]
        reg_f32 <<= reg_f32.abs().sqrt()
        # Store as fp16 through the implicit cast/downsample path.
        dst_f16[i * 64] <<= reg_f32


@kernel()
def vec_cube_abs_sqrt_matmul_kernel(x: GMTensor, y: GMTensor, z_ref: GMTensor, m_mat: Var, n_mat: Var, k_mat: Var):
    # Vec producer ends on MTE3 (L1 <<= UB routes to ub_to_l1_nd2nz); cube consumer completes on FIX.
    vcmutex = VcMutex(0, src_end_pipe=Pipe.MTE3, dst_end_pipe=Pipe.FIX)

    l1x = DBuff(DT.half, [TILE_M, k_mat], Position.L1)
    l1y = DBuff(DT.half, [n_mat, k_mat], Position.L1)
    l0c = DBuff(DT.float, [TILE_M, n_mat], Position.L0C)
    x_ub = DBuff(DT.half, [TILE_M // 2, k_mat], Position.UB)
    x_proc_ub = DBuff(DT.half, [TILE_M // 2, k_mat], Position.UB)

    ccnt = Var(0)
    vcnt = Var(0)
    half_rows = Var(TILE_M // 2)

    tile_m = CeilDiv(m_mat, TILE_M)
    tile_m_per_core = CeilDiv(tile_m, GetCubeNum())
    tile_m_begin = Var(tile_m_per_core * GetCubeIdx())
    tile_m_end = Min(tile_m_begin + tile_m_per_core, tile_m)

    with auto_sync():
        for mt in range(tile_m_begin, tile_m_end):
            m0 = Var(mt * TILE_M)
            valid_m = Min(TILE_M, m_mat - m0)

            vcmutex.lock()
            row_start = Var(GetSubBlockIdx() * half_rows)
            if row_start < valid_m:
                row_end = Min(row_start + half_rows, valid_m)
                rows_this = Var(row_end - row_start)
                vf_loops = Var(rows_this * k_mat // 64)
                x_ub[vcnt] <<= x[m0 + row_start : m0 + row_end, 0:k_mat]
                abs_sqrt_cast_half_vf(x_ub[vcnt], x_proc_ub[vcnt], vf_loops)
                l1x[ccnt][row_start:row_end, 0:k_mat] <<= x_proc_ub[vcnt][0:rows_this, 0:k_mat]
            vcnt += 1
            vcmutex.ready()

            vcmutex.wait()
            l1y[ccnt] <<= y[:, 0:k_mat]
            matmul(l0c[ccnt], l1x[ccnt], l1y[ccnt], splitn=SPLIT_N)
            z_ref[m0 : m0 + valid_m, 0:n_mat] <<= l0c[ccnt][0:valid_m, 0:n_mat]
            vcmutex.free()
            ccnt += 1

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

    z_kernel = OpExec(vec_cube_abs_sqrt_matmul_kernel, simulator=True)(x, y, z_ref, m_size, n_size, k_size)
    z_golden = x.float().abs().sqrt().half().float() @ y.float().t()
    torch.testing.assert_close(z_kernel, z_golden, rtol=1e-3, atol=1e-3)
    _LOGGER.info(f"max_abs_diff={torch.abs(z_kernel - z_golden).max().item():.6e}")
