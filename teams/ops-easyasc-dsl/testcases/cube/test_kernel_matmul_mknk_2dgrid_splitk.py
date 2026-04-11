import torch

from easyasc.a5 import OpExec
from kernels.a5.matmul_mknk_2dgrid_splitk import (
    SHAPE_BINDINGS,
    matmul_mknk_2dgrid_splitk_kernel,
    select_mknk_2dgrid_splitk,
)


def test_select_mknk_2dgrid_splitk_large_shape() -> None:
    m_split, n_split, datamove = select_mknk_2dgrid_splitk(10240, 5120, 10240)
    assert (m_split, n_split, datamove) == (8, 4, 6291456000)


def test_matmul_mknk_2dgrid_splitk_kernel_simulator() -> None:
    m = 1024
    n = 1024
    k = 386
    m_split, n_split, _ = select_mknk_2dgrid_splitk(m, n, k)

    torch.manual_seed(0)
    x = torch.randn((m, k), dtype=torch.float16)
    y = torch.randn((n, k), dtype=torch.float16)
    z = torch.zeros((m, n), dtype=torch.float32)

    out = OpExec(matmul_mknk_2dgrid_splitk_kernel, simulator=True)(
        x,
        y,
        z,
        m,
        n,
        k,
        m_split,
        n_split,
        shape_bindings=SHAPE_BINDINGS,
    )
    ref = x.float() @ y.float().t()
    torch.testing.assert_close(out, ref, rtol=3e-3, atol=3e-3)
