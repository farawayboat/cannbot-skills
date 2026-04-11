import pytest
import torch

from easyasc import globvars
from easyasc.a5 import *
from easyasc.simulator.pipe_base import SimInstruction
from easyasc.simulator.pipe_fix import FIXPipe


def _align16(value: int) -> int:
    return ((value + 15) // 16) * 16


def _linear_view_from_pointer(tensor: torch.Tensor) -> torch.Tensor:
    elem_size = int(tensor.element_size())
    if elem_size <= 0:
        raise ValueError(f"tensor element size must be positive, got: {elem_size}")
    storage_elems = int(tensor.untyped_storage().nbytes()) // elem_size
    available = storage_elems - int(tensor.storage_offset())
    if available < 0:
        raise MemoryError(
            "tensor storage offset exceeds storage capacity: "
            f"offset={int(tensor.storage_offset())}, storage_elems={storage_elems}"
        )
    return tensor.as_strided((available,), (1,), storage_offset=int(tensor.storage_offset()))


def _encode_nd_to_l0c_nz(src_nd: torch.Tensor, m_src: int) -> torch.Tensor:
    if not isinstance(src_nd, torch.Tensor):
        raise TypeError(f"src_nd must be torch.Tensor, got: {type(src_nd)}")
    if src_nd.dim() != 2:
        raise ValueError(f"src_nd must be 2D, got dim={src_nd.dim()}")
    m_rows = int(src_nd.shape[0])
    n_cols = int(src_nd.shape[1])
    if m_rows < 0 or n_cols < 0:
        raise ValueError(f"src_nd shape must be non-negative, got: {tuple(src_nd.shape)}")
    if m_src <= 0:
        raise ValueError(f"m_src must be positive, got: {m_src}")
    stride_m = _align16(m_src)
    c0_src = 16
    block_count = (n_cols + c0_src - 1) // c0_src
    panel = src_nd.new_zeros((block_count, stride_m, c0_src))
    full_blocks = n_cols // c0_src
    if full_blocks > 0:
        panel[:full_blocks, :m_rows, :].copy_(
            src_nd[:, : full_blocks * c0_src].reshape(m_rows, full_blocks, c0_src).permute(1, 0, 2)
        )
    tail = n_cols - full_blocks * c0_src
    if tail > 0:
        panel[full_blocks, :m_rows, :tail].copy_(src_nd[:, full_blocks * c0_src :])
    flat = panel.reshape(-1)
    if int(flat.numel()) % m_src != 0:
        raise ValueError(f"Cannot reshape encoded L0C NZ flat buffer with m_src={m_src}, numel={int(flat.numel())}")
    return flat.reshape(m_src, int(flat.numel()) // m_src).contiguous()


def _decode_nz_to_nd(src_nz: torch.Tensor, m_rows: int, n_cols: int, m_stride: int, c0: int) -> torch.Tensor:
    if not isinstance(src_nz, torch.Tensor):
        raise TypeError(f"src_nz must be torch.Tensor, got: {type(src_nz)}")
    if src_nz.dim() != 2:
        raise ValueError(f"src_nz must be 2D, got dim={src_nz.dim()}")
    flat = src_nz.reshape(-1)
    out = flat.new_zeros((m_rows, n_cols))
    if m_rows == 0 or n_cols == 0:
        return out
    blocks = (n_cols + c0 - 1) // c0
    panel = flat[: blocks * m_stride * c0].reshape(blocks, m_stride, c0)
    full_blocks = n_cols // c0
    if full_blocks > 0:
        src_full = panel[:full_blocks, :m_rows, :]
        out[:, : full_blocks * c0].copy_(src_full.permute(1, 0, 2).reshape(m_rows, full_blocks * c0))
    tail = n_cols - full_blocks * c0
    if tail > 0:
        start_col = full_blocks * c0
        out[:, start_col : start_col + tail].copy_(panel[full_blocks, :m_rows, :tail])
    return out


def _run_fix_l0c_to_l1(
    logical_nd: torch.Tensor,
    m: int,
    n: int,
    m_dst: int,
    m_src: int,
    dst_dtype: torch.dtype,
    relu: bool = False,
) -> torch.Tensor:
    src = _encode_nd_to_l0c_nz(logical_nd, m_src=m_src)
    dst = torch.empty((m_dst, n), dtype=dst_dtype).contiguous()
    pipe = FIXPipe(core_idx=0)
    inst = SimInstruction(
        opname="l0c_to_l1",
        args={"M": m, "N": n, "M_dst": m_dst, "M_src": m_src, "relu": relu},
        tensors={
            "dst": _linear_view_from_pointer(dst),
            "src": _linear_view_from_pointer(src),
        },
    )
    pipe.execute_instruction(inst)
    return dst


def _assert_equal(actual: torch.Tensor, expected: torch.Tensor, label: str) -> None:
    if torch.equal(actual, expected):
        return
    mismatch = actual != expected
    if bool(mismatch.any()):
        idx = mismatch.nonzero(as_tuple=False)[0].tolist()
        raise AssertionError(
            f"{label} mismatch at index {idx}: "
            f"actual={actual[tuple(idx)].item()} expected={expected[tuple(idx)].item()}"
        )
    raise AssertionError(f"{label} mismatch with no explicit mismatch index")


def test_sim_fix_l0c_to_l1_l0c_c0_fixed_16_and_l1_c0_dtype_based() -> None:
    m = 16
    n = 24
    m_dst = 16
    m_src = 16
    logical_nd = torch.arange(m * n, dtype=torch.float32).reshape(m, n)
    dst = _run_fix_l0c_to_l1(
        logical_nd=logical_nd,
        m=m,
        n=n,
        m_dst=m_dst,
        m_src=m_src,
        dst_dtype=torch.float32,
    )
    c0_dst = 32 // int(dst.element_size())
    actual = _decode_nz_to_nd(dst, m, n, _align16(m_dst), c0_dst)
    _assert_equal(actual, logical_nd, "l0c_to_l1 float->float")


def test_sim_fix_l0c_to_l1_relu_and_cast() -> None:
    m = 32
    n = 16
    m_dst = 32
    m_src = 32
    logical_nd = torch.linspace(-8.0, 8.0, steps=m * n, dtype=torch.float32).reshape(m, n)
    dst = _run_fix_l0c_to_l1(
        logical_nd=logical_nd,
        m=m,
        n=n,
        m_dst=m_dst,
        m_src=m_src,
        dst_dtype=torch.float16,
        relu=True,
    )
    c0_dst = 32 // int(dst.element_size())
    actual = _decode_nz_to_nd(dst, m, n, _align16(m_dst), c0_dst)
    expected = torch.clamp(logical_nd, min=0).to(torch.float16)
    _assert_equal(actual, expected, "l0c_to_l1 relu cast")


def test_sim_fix_l0c_to_l1_rejects_m_exceed_m_src() -> None:
    pipe = FIXPipe(core_idx=0)
    src = torch.zeros((16, 16), dtype=torch.float32)
    dst = torch.zeros((32, 16), dtype=torch.float16)
    inst = SimInstruction(
        opname="l0c_to_l1",
        args={"M": 17, "N": 16, "M_dst": 32, "M_src": 16, "relu": False},
        tensors={
            "dst": _linear_view_from_pointer(dst),
            "src": _linear_view_from_pointer(src),
        },
    )
    with pytest.raises(ValueError, match="cannot exceed M_src"):
        pipe.execute_instruction(inst)


def test_sim_fix_l0c_to_l1_rejects_small_dst_view() -> None:
    m = 16
    n = 17
    m_dst = 16
    m_src = 16
    logical_nd = torch.arange(m * n, dtype=torch.float32).reshape(m, n)
    with pytest.raises(MemoryError, match="destination view is too small"):
        _run_fix_l0c_to_l1(
            logical_nd=logical_nd,
            m=m,
            n=n,
            m_dst=m_dst,
            m_src=m_src,
            dst_dtype=torch.float16,
        )


def test_stub_l0c_to_l1_default_inference() -> None:
    @kernel()
    def stub_only(inp: GMTensor):
        src = Tensor(DT.float, [32, 16], Position.L0C)
        dst = Tensor(DT.half, [32, 16], Position.L1)
        l0c_to_l1(dst, src)
        return inp

    inp = GMTensor(DT.half, [1, 1])
    stub_only(inp)
    found = [inst for inst in stub_only.instructions if inst.opname == "l0c_to_l1"]
    assert len(found) == 1
    inst = found[0]
    assert int(inst.kwargs["M"]) == 32
    assert int(inst.kwargs["N"]) == 16
    assert int(inst.kwargs["M_dst"]) == 32
    assert int(inst.kwargs["M_src"]) == 32
    assert bool(inst.kwargs["relu"]) is False


def test_tensor_ilshift_l0c_to_l1_propagates_relu_flag() -> None:
    @kernel()
    def stub_only(inp: GMTensor):
        src = Tensor(DT.float, [32, 16], Position.L0C)
        dst = Tensor(DT.half, [32, 16], Position.L1)
        src.is_relu = True
        dst <<= src
        return inp

    inp = GMTensor(DT.half, [1, 1])
    stub_only(inp)
    found = [inst for inst in stub_only.instructions if inst.opname == "l0c_to_l1"]
    assert len(found) == 1
    assert bool(found[0].kwargs["relu"]) is True


def test_stub_l0c_to_l1_rejects_float_destination_on_b_device() -> None:
    saved_device_type = globvars.device_type
    globvars.device_type = "b3"
    try:
        src = Tensor(DT.float, [32, 16], Position.L0C)
        dst = Tensor(DT.float, [32, 16], Position.L1)
        with pytest.raises(ValueError, match=r"does not support float destination on b\* devices"):
            l0c_to_l1(dst, src)
    finally:
        globvars.device_type = saved_device_type
