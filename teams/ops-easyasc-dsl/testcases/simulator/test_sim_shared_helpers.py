import torch

from easyasc.simulator.shared.layout_helpers import (
    align16,
    decode_nz_to_nd,
    encode_nd_to_nz,
    gather_strided_region,
    scatter_strided_region,
)
from easyasc.simulator.shared.runtime_helpers import (
    event_sync_key,
    flag_sync_key,
    linear_view_from_pointer,
)


def test_layout_encode_decode_roundtrip() -> None:
    rows = 7
    cols = 19
    c0 = 16
    logical = torch.arange(rows * cols, dtype=torch.float32).reshape(rows, cols)
    stride_m = align16(rows)
    blocks = (cols + c0 - 1) // c0
    nz = torch.zeros((blocks * stride_m * c0,), dtype=torch.float32)

    encode_nd_to_nz(logical, nz, rows, cols, stride_m, c0)
    decoded = decode_nz_to_nd(nz, rows, cols, stride_m, c0)

    torch.testing.assert_close(decoded, logical, rtol=0.0, atol=0.0)


def test_gather_scatter_strided_region() -> None:
    flat = torch.arange(96, dtype=torch.float32)
    gathered = gather_strided_region(flat, rows=4, cols=6, stride=12)
    expected = torch.stack([flat[row * 12 : row * 12 + 6] for row in range(4)], dim=0)
    torch.testing.assert_close(gathered, expected, rtol=0.0, atol=0.0)

    dst = torch.zeros_like(flat)
    scatter_strided_region(dst, gathered + 1.0, stride=12)
    expected_dst = torch.zeros_like(flat)
    for row in range(4):
        expected_dst[row * 12 : row * 12 + 6].copy_(expected[row] + 1.0)
    torch.testing.assert_close(dst, expected_dst, rtol=0.0, atol=0.0)


def test_linear_view_from_pointer_storage_offset() -> None:
    base = torch.arange(32, dtype=torch.float32)
    view = base[7:13]
    linear = linear_view_from_pointer(view)
    assert int(linear.numel()) == int(base.numel()) - 7
    torch.testing.assert_close(linear[:6], view, rtol=0.0, atol=0.0)


def test_sync_key_helpers() -> None:
    assert flag_sync_key("MTE2", "S", 3) == ("flag", "MTE2", "S", "3")
    event = {"src_pipe": "MTE2", "dst_pipe": "MTE3", "name": "e"}
    assert event_sync_key(event) == ("event", "MTE2", "MTE3", "e")

