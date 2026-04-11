import sys
from pathlib import Path

for _parent in Path(__file__).resolve().parents:
    if (_parent / "easyasc" / "a2.py").exists() or (_parent / "easyasc" / "a5.py").exists():
        if str(_parent) not in sys.path:
            sys.path.insert(0, str(_parent))
        break

from easyasc.a5 import *


BLK = 128
LANES = 4


@kernel()
def cubefunc(x: GMTensor, y: GMTensor, z: GMTensor, m_size: Var, n_size: Var, k_size: Var):
    z.bind_cv_mutex(0)

    l1x = DBuff(DT.half, [BLK, k_size], Position.L1)
    l1y = DBuff(DT.half, [n_size, k_size], Position.L1)
    l0c = DBuff(DT.float, [BLK, n_size], Position.L0C)

    cnt = Var(0)

    m_per_core = CeilDiv(m_size, GetCubeNum())
    m1 = Var(m_per_core * GetCubeIdx())
    m2 = Min(m1 + m_per_core, m_size)

    with auto_sync():
        for m in range(m1, m2, BLK):
            l1x[cnt] <<= x[m : m + BLK, :]
            l1y[cnt] <<= y[:, :]

            matmul(l0c[cnt], l1x[cnt], l1y[cnt])
            z[m : m + BLK, :] <<= l0c[cnt]
            cnt += 1

    return z


import logging

_LOGGER = logging.getLogger(__name__)
if __name__ == "__main__":
    import torch

    out_dir = "test_cust_op"

    M = 64 * 64
    N = 64
    K = 128
    x = torch.randn(M, K).half()
    y = torch.randn(N, K).half()
    z = torch.randn(M, N).half()

    op = OpExec(cubefunc, out_dir, simulator=True)
    z_kernel = op(x, y, z, M, N, K)

    z_golden = x.float() @ y.float().t()
    z_golden = z_golden.half()
    _LOGGER.info(torch.abs(z_kernel - z_golden).max())
