import torch
import torch.nn as nn
import torch.nn.functional as F

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from design.tile_level.flash_attention import (
    flash_attention_fwd as tl_flash_attention_fwd,
)

BLOCK_M = 64
BLOCK_N = 64

class ModelNew(nn.Module):
    def __init__(self) -> None:
        super().__init__()

    def _build_kernel(self, batch, heads, q_seq_len_padded, kv_seq_len_orig, dim, dtype):
        return tl_flash_attention_fwd(
            batch,
            heads,
            q_seq_len_padded,
            kv_seq_len_orig,
            dim,
            dtype=dtype,
        )

    def forward(self, q: torch.Tensor, k: torch.Tensor, v: torch.Tensor):
        assert q.ndim == 4 and k.ndim == 4 and v.ndim == 4
        assert q.dtype == k.dtype == v.dtype

        dtype_str = str(q.dtype).split(".")[-1]
        assert dtype_str in ("float16", "bfloat16")

        batch, heads, q_seq_len, dim = q.shape
        kv_seq_len = k.shape[2]

        kernel = self._build_kernel(batch, heads, q_seq_len, kv_seq_len, dim, dtype_str)
        output = kernel(q, k, v)
        return output


def get_init_inputs():
    return []
