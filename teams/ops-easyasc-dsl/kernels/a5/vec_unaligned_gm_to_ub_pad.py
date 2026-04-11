from easyasc.a5 import *


BLK = 64
LANES = 4


@vf()
def simple_micro(x: Tensor, out: Tensor):
    xreg = Reg(DT.half)
    for i in range(BLK):
        xreg <<= x[i * 128]
        xreg <<= xreg.exp() + 2.0
        out[i * 128] <<= xreg


@kernel()
def cubefunc(x: GMTensor, y: GMTensor, m_mat: Var, k_mat: Var):
    xbuf = DBuff(DT.half, [BLK, 128], Position.UB)
    outbuf = DBuff(DT.half, [BLK, 128], Position.UB)

    tile_cnt = Var(0)

    m_per_core = CeilDiv(m_mat, GetVecNum())
    m1 = Var(m_per_core * GetVecIdx())
    m2 = Min(m1 + m_per_core, m_mat)

    with auto_sync():
        for m in range(m1, m2, BLK):
            xbuf[tile_cnt] <<= x[m : m + BLK, :]
            if GetVecIdx() == 0:
                sim_print(xbuf[tile_cnt], pipe=Pipe.MTE2)
            simple_micro(xbuf[tile_cnt], outbuf[tile_cnt])
            y[m : m + BLK, :] <<= outbuf[tile_cnt]
            tile_cnt += 1

    return y


import logging

_LOGGER = logging.getLogger(__name__)
if __name__ == "__main__":
    import torch

    out_dir = "test_cust_op"

    m_size = 64 * 64
    k_size = 100
    x = torch.ones(m_size, k_size).half()
    y = torch.ones(m_size, k_size).half()

    op = OpExec(cubefunc, out_dir, simulator=True)
    z_kernel = op(x, y, m_size, k_size)

    z_golden = torch.exp(x) + 2.0
    torch.testing.assert_close(z_kernel, z_golden, rtol=1e-3, atol=1e-3)
    _LOGGER.info(torch.abs(z_kernel - z_golden).max())
