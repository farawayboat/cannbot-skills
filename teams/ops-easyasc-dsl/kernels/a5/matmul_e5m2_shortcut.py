from easyasc.a5 import *


@kernel()
def matmul_e5m2_shortcut_kernel(x: GMTensor, y: GMTensor, z: GMTensor, m_mat: Var, n_mat: Var, k_mat: Var):
    l1x = Tensor(DT.e5m2, [m_mat, k_mat], Position.L1)
    l1y = Tensor(DT.e5m2, [n_mat, k_mat], Position.L1)
    l0c = Tensor(DT.float, [m_mat, n_mat], Position.L0C)

    l1x <<= x[:, :]
    l1y <<= y[:, :]
    matmul(l0c, l1x, l1y, m=m_mat, n=n_mat, k=k_mat, is_init=True)
    z[:, :] <<= l0c
    return z


import logging

_LOGGER = logging.getLogger(__name__)
if __name__ == "__main__":
    import torch

    if not hasattr(torch, "float8_e5m2"):
        raise RuntimeError("Current torch build does not support torch.float8_e5m2")

    # k_size follows float8 C0=32 alignment for cleaner simulator behavior.
    m_size = 64
    n_size = 48
    k_size = 32

    torch.manual_seed(0)
    x = torch.randn((m_size, k_size), dtype=torch.float32).to(torch.float8_e5m2)
    y = torch.randn((n_size, k_size), dtype=torch.float32).to(torch.float8_e5m2)
    z = torch.zeros((m_size, n_size), dtype=torch.float32)

    z_kernel = OpExec(matmul_e5m2_shortcut_kernel, simulator=True)(x, y, z, m_size, n_size, k_size)
    z_ref = x.float() @ y.float().t()
    torch.testing.assert_close(z_kernel, z_ref, rtol=5e-2, atol=1e-1)
    _LOGGER.info(f"max_abs_diff={torch.abs(z_kernel - z_ref).max().item():.6e}")
