import os
os.environ.setdefault("TORCH_DEVICE_BACKEND_AUTOLOAD", "0")

import ctypes
from pathlib import Path
import torch
import torch.nn as nn
import torch_npu

# Load shared library AFTER torch_npu import to avoid double-backend-init
_KERNEL_BUILD = Path(__file__).resolve().parent / "kernel" / "build"
_so_path = _KERNEL_BUILD / "flash_attention_ext.cpython-311-x86_64-linux-gnu.so"
if _so_path.is_file():
    ctypes.CDLL(str(_so_path), mode=ctypes.RTLD_GLOBAL)


class ModelNew(nn.Module):
    def __init__(self) -> None:
        super().__init__()

    def forward(self, q: torch.Tensor, k: torch.Tensor, v: torch.Tensor):
        if q.dtype == torch.float16:
            return torch.ops.npu.flash_attention_fp16(q, k, v)
        elif q.dtype == torch.bfloat16:
            return torch.ops.npu.flash_attention_bf16(q, k, v)
        else:
            raise ValueError(f"Unsupported dtype: {q.dtype}")


def get_init_inputs():
    return []
