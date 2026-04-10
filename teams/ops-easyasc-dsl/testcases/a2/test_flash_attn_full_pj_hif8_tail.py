import math

import torch

from easyasc.a2 import OpExec
from kernels.a2.flash_attn_full_pj_hif8 import (
    TILE_K,
    _ref_flash_attn_full_pj_hif8,
    flash_attn_full_pj_hif8_kernel,
)


def _run_flash_attn_case(B: int, H: int, S1: int, S2: int, D: int, seed: int) -> None:
    tolerances = ((2e-2, 2e-2), (3e-2, 3e-2))

    assert D == TILE_K

    torch.manual_seed(seed)
    BH = B * H
    q = torch.randn(B, H, S1, D, dtype=torch.float16)
    k = torch.randn(B, H, S2, D, dtype=torch.float16)
    v = torch.randn(B, H, S2, D, dtype=torch.float16)

    out_ref = _ref_flash_attn_full_pj_hif8(q, k, v)
    q_flat = q.reshape(BH * S1, D).contiguous()
    k_flat = k.reshape(BH * S2, D).contiguous()
    v_flat = v.reshape(BH * S2, D).contiguous()
    out_flat = torch.zeros(BH * S1, D, dtype=torch.float32)

    out_kernel = OpExec(flash_attn_full_pj_hif8_kernel, simulator=True)(
        q_flat, k_flat, v_flat, out_flat, S1, S2, D, BH, 1.0 / math.sqrt(D)
    ).reshape(B, H, S1, D)

    used_rtol, used_atol = tolerances[-1]
    for rtol, atol in tolerances:
        try:
            torch.testing.assert_close(out_kernel, out_ref, rtol=rtol, atol=atol)
            used_rtol, used_atol = rtol, atol
            break
        except AssertionError:
            used_rtol, used_atol = tolerances[-1]

    torch.testing.assert_close(out_kernel, out_ref, rtol=used_rtol, atol=used_atol)


def test_flash_attn_full_pj_hif8_s2_tail_regression() -> None:
    cases = (
        (1, 1, 256, 384, 128),
        (1, 1, 256, 266, 128),
        (1, 1, 256, 321, 128),
        (1, 1, 256, 352, 128),
        (1, 1, 256, 383, 128),
        (1, 1, 1024, 2175, 128),
    )

    for seed, shape in enumerate(cases, start=42):
        _run_flash_attn_case(*shape, seed=seed)


def test_flash_attn_full_pj_hif8_s1_tail_regression() -> None:
    cases = (
        (1, 1, 129, 256, 128),
        (1, 1, 191, 256, 128),
        (1, 1, 192, 256, 128),
        (1, 1, 193, 256, 128),
        (1, 1, 255, 256, 128),
        (1, 1, 257, 256, 128),
        (1, 3, 193, 256, 128),
        (1, 1, 1025, 2175, 128),
    )

    for seed, shape in enumerate(cases, start=142):
        _run_flash_attn_case(*shape, seed=seed)
