from easyasc.a2 import *

TILE_M = 128
TILE_N = 128
TILE_K = 128


@kernel()
def qk_matmul_batched_kernel(
    q: GMTensor,
    k: GMTensor,
    qk: GMTensor,
    s1: Var,
    s2: Var,
    head_dim: Var,
    batch_heads: Var,
):
    l1q = DBuff(DT.half, [TILE_M, TILE_K], Position.L1)
    l1k = DBuff(DT.half, [TILE_N, TILE_K], Position.L1)
    l0c = DBuff(DT.float, [TILE_M, TILE_N], Position.L0C)

    l1_cnt = Var(0)
    l0c_cnt = Var(0)

    tiles_m_per_batch = CeilDiv(s1, TILE_M)
    tiles_n = CeilDiv(s2, TILE_N)
    total_m_tiles = Var(batch_heads * tiles_m_per_batch)

    m_tiles_per_core = CeilDiv(total_m_tiles, GetCubeNum())
    m_tile_begin = Var(m_tiles_per_core * GetCubeIdx())
    m_tile_end = Min(m_tile_begin + m_tiles_per_core, total_m_tiles)

    with auto_sync():
        for global_mt in range(m_tile_begin, m_tile_end):
            batch_idx = Var(global_mt // tiles_m_per_batch)
            local_mt = Var(global_mt % tiles_m_per_batch)
            q_row = Var(batch_idx * s1 + local_mt * TILE_M)
            k_row_base = Var(batch_idx * s2)

            for nt in range(0, tiles_n):
                n_offset = Var(nt * TILE_N)
                k_row = Var(k_row_base + n_offset)

                l1q[l1_cnt] <<= q[q_row : q_row + TILE_M, 0:head_dim]
                l1k[l1_cnt] <<= k[k_row : k_row + TILE_N, 0:head_dim]

                matmul(l0c[l0c_cnt], l1q[l1_cnt], l1k[l1_cnt], is_init=True)

                qk[q_row : q_row + TILE_M, n_offset : n_offset + TILE_N] <<= l0c[l0c_cnt]

                l1_cnt += 1
                l0c_cnt += 1

    return qk


import logging

_LOGGER = logging.getLogger(__name__)
if __name__ == "__main__":
    import torch

    torch.manual_seed(42)

    # --- small validation ---
    batch_size, num_heads, s1, s2, head_dim = 1, 1, 256, 512, 128
    bh = batch_size * num_heads

    q = torch.randn(batch_size, num_heads, s1, head_dim, dtype=torch.float16)
    k = torch.randn(batch_size, num_heads, s2, head_dim, dtype=torch.float16)
    qk_ref = torch.einsum("bhsd,bhtd->bhst", q.float(), k.float())

    q_flat = q.reshape(bh * s1, head_dim).contiguous()
    k_flat = k.reshape(bh * s2, head_dim).contiguous()
    qk_flat = torch.zeros(bh * s1, s2, dtype=torch.float32)

    qk_out = OpExec(qk_matmul_batched_kernel, simulator=True)(q_flat, k_flat, qk_flat, s1, s2, head_dim, bh)
    qk_out = qk_out.reshape(batch_size, num_heads, s1, s2)

    torch.testing.assert_close(qk_out, qk_ref, rtol=3e-3, atol=3e-3)
    _LOGGER.info(
        f"small_test shape=({batch_size},{num_heads},{s1},{s2},{head_dim}): "
        f"max_abs_diff={torch.abs(qk_out - qk_ref).max().item():.6e}"
    )

    # --- multi-batch validation ---
    batch_size, num_heads, s1, s2, head_dim = 1, 3, 256, 512, 128
    bh = batch_size * num_heads

    q = torch.randn(batch_size, num_heads, s1, head_dim, dtype=torch.float16)
    k = torch.randn(batch_size, num_heads, s2, head_dim, dtype=torch.float16)
    qk_ref = torch.einsum("bhsd,bhtd->bhst", q.float(), k.float())

    q_flat = q.reshape(bh * s1, head_dim).contiguous()
    k_flat = k.reshape(bh * s2, head_dim).contiguous()
    qk_flat = torch.zeros(bh * s1, s2, dtype=torch.float32)

    qk_out = OpExec(qk_matmul_batched_kernel, simulator=True)(q_flat, k_flat, qk_flat, s1, s2, head_dim, bh)
    qk_out = qk_out.reshape(batch_size, num_heads, s1, s2)

    torch.testing.assert_close(qk_out, qk_ref, rtol=3e-3, atol=3e-3)
    _LOGGER.info(
        f"batch_test shape=({batch_size},{num_heads},{s1},{s2},{head_dim}): "
        f"max_abs_diff={torch.abs(qk_out - qk_ref).max().item():.6e}"
    )

    # --- full-size validation (aligned with test_qkmatmul.py) ---
    batch_size, num_heads, s1, s2, head_dim = 1, 3, 2048, 4096, 128
    bh = batch_size * num_heads

    q = torch.randn(batch_size, num_heads, s1, head_dim, dtype=torch.float16)
    k = torch.randn(batch_size, num_heads, s2, head_dim, dtype=torch.float16)
    qk_ref = torch.einsum("bhsd,bhtd->bhst", q.float(), k.float())

    q_flat = q.reshape(bh * s1, head_dim).contiguous()
    k_flat = k.reshape(bh * s2, head_dim).contiguous()
    qk_flat = torch.zeros(bh * s1, s2, dtype=torch.float32)

    qk_out = OpExec(qk_matmul_batched_kernel, simulator=True)(q_flat, k_flat, qk_flat, s1, s2, head_dim, bh)
    qk_out = qk_out.reshape(batch_size, num_heads, s1, s2)

    torch.testing.assert_close(qk_out, qk_ref, rtol=3e-3, atol=3e-3)
    _LOGGER.info(
        f"full_test shape=({batch_size},{num_heads},{s1},{s2},{head_dim}): "
        f"max_abs_diff={torch.abs(qk_out - qk_ref).max().item():.6e}"
    )
