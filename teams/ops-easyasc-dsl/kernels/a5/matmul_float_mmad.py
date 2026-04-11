from easyasc.a5 import *


@kernel()
def matmul_float_mmad_kernel(x: GMTensor, y: GMTensor, z: GMTensor, m_mat: Var, n_mat: Var, k_mat: Var):
    l1x = Tensor(DT.float, [m_mat, k_mat], Position.L1)
    l1y = Tensor(DT.float, [n_mat, k_mat], Position.L1)
    l0c = Tensor(DT.float, [m_mat, n_mat], Position.L0C)
    with auto_sync():
        l1x <<= x[:, :]
        l1y <<= y[:, :]
        matmul(l0c, l1x, l1y, m=m_mat, n=n_mat, k=k_mat, is_init=True)
        z[:, :] <<= l0c
    return z


import logging

_LOGGER = logging.getLogger(__name__)
if __name__ == "__main__":
    import torch

    # Keep dimensions aligned for direct NZ views in this minimal sample.
    m_size = 32
    n_size = 48
    k_size = 16

    torch.manual_seed(0)
    x = torch.randn((m_size, k_size), dtype=torch.float32)
    y = torch.randn((n_size, k_size), dtype=torch.float32)
    z = torch.zeros((m_size, n_size), dtype=torch.float32)

    z_kernel = OpExec(matmul_float_mmad_kernel)(x, y, z, m_size, n_size, k_size)
    z_ref = x @ y.t()
    torch.testing.assert_close(z_kernel, z_ref, rtol=1e-5, atol=1e-5)
    _LOGGER.info(f"max_abs_diff={torch.abs(z_kernel - z_ref).max().item():.6e}")
