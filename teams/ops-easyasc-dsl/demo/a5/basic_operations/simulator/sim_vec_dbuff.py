import sys
from pathlib import Path

for _parent in Path(__file__).resolve().parents:
    if (_parent / "easyasc" / "a2.py").exists() or (_parent / "easyasc" / "a5.py").exists():
        if str(_parent) not in sys.path:
            sys.path.insert(0, str(_parent))
        break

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
def cubefunc(x: GMTensor, y: GMTensor, m_size: Var, k_size: Var):
    xbuf = DBuff(DT.half, [BLK, k_size], Position.UB)
    outbuf = DBuff(DT.half, [BLK, k_size], Position.UB)

    cnt = Var(0)

    m_per_core = CeilDiv(m_size, GetVecNum())
    m1 = Var(m_per_core * GetVecIdx())
    m2 = Min(m1 + m_per_core, m_size)

    with auto_sync():
        for m in range(m1, m2, BLK):
            xbuf[cnt] <<= x[m : m + BLK, :]
            simple_micro(xbuf[cnt], outbuf[cnt])
            y[m : m + BLK, :] <<= outbuf[cnt]
            cnt += 1

    return y


import logging

_LOGGER = logging.getLogger(__name__)
if __name__ == "__main__":
    import torch

    out_dir = "test_cust_op"

    M = 64 * 64
    K = 128
    x = torch.ones(M, K).half()
    y = torch.ones(M, K).half()

    op = OpExec(cubefunc, out_dir, simulator=True)
    z_kernel = op(x, y, M, K)

    z_golden = torch.exp(x) + 2.0
    _LOGGER.info(torch.abs(z_kernel - z_golden).max())
