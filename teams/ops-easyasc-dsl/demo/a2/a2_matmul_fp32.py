import sys
from pathlib import Path

import torch

for _parent in Path(__file__).resolve().parents:
    if (_parent / "easyasc" / "a2.py").exists() or (_parent / "easyasc" / "a5.py").exists():
        if str(_parent) not in sys.path:
            sys.path.insert(0, str(_parent))
        break

from easyasc.a2 import *


@kernel()
def test_f32mm(x, y, z, m, n, k):
    l1x = Tensor(DT.float, [k, m], Position.L1)
    l1y = Tensor(DT.float, [k, n], Position.L1)
    l0c = Tensor(DT.float, [m, n], Position.L0C)

    with auto_sync():
        l1x <<= x[:, :]
        l1y <<= y[:, :]

        matmul(l0c, l1x.T, l1y.T, splitn=64)

        z[:, :] <<= l0c

    return z


import logging

_LOGGER = logging.getLogger(__name__)
if __name__ == "__main__":
    m = 128
    n = 256
    k = 64
    torch.manual_seed(42)

    x = torch.randn(k, m)
    y = torch.randn(k, n)

    z = x.t() @ y

    op = OpExec(test_f32mm, "./test_f32mm", debug=True)
    z_kernel = op(x, y, z, m, n, k, shape_bindings={0: [2, 0], 1: [2, 1], 2: [0, 1]})
    _LOGGER.info(z_kernel)
    _LOGGER.info(z)

    _LOGGER.info(torch.abs(z - z_kernel).max())
