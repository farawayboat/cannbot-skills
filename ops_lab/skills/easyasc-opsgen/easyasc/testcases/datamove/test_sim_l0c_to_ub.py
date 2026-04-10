import pytest
import torch

from easyasc.a5 import *
from easyasc.simulator.l0c_to_ub_state import L0CToUBState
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


def _encode_nd_to_nz(src_nd: torch.Tensor, m_src: int) -> torch.Tensor:
    if not isinstance(src_nd, torch.Tensor):
        raise TypeError(f"src_nd must be torch.Tensor, got: {type(src_nd)}")
    if src_nd.dim() != 2:
        raise ValueError(f"src_nd must be 2D, got dim={src_nd.dim()}")
    m_rows = int(src_nd.shape[0])
    n_cols = int(src_nd.shape[1])
    elem_size = int(src_nd.element_size())
    if elem_size <= 0:
        raise ValueError(f"Unsupported dtype element size for NZ encode: {elem_size}")
    c0 = 16
    stride_m = _align16(m_src)
    block_count = (n_cols + c0 - 1) // c0
    panel = src_nd.new_zeros((block_count, stride_m, c0))

    full_blocks = n_cols // c0
    if full_blocks > 0:
        panel[:full_blocks, :m_rows, :].copy_(
            src_nd[:, : full_blocks * c0].reshape(m_rows, full_blocks, c0).permute(1, 0, 2)
        )
    tail = n_cols - full_blocks * c0
    if tail > 0:
        panel[full_blocks, :m_rows, :tail].copy_(src_nd[:, full_blocks * c0 :])

    flat = panel.reshape(-1)
    if m_src <= 0:
        raise ValueError(f"m_src must be positive, got: {m_src}")
    if int(flat.numel()) % m_src != 0:
        raise ValueError(
            f"Cannot reshape NZ flat buffer into 2D with m_src={m_src}, numel={int(flat.numel())}"
        )
    return flat.reshape(m_src, int(flat.numel()) // m_src).contiguous()


def _run_fix_l0c_to_ub(
    logical_nd: torch.Tensor,
    m: int,
    n: int,
    n_dst: int,
    m_src: int,
    dual_mode: int,
    sub_block_id: int = 0,
    relu: bool = False,
):
    src = _encode_nd_to_nz(logical_nd, m_src=m_src)

    if dual_mode == 0:
        dst_shape = (m, n)
    elif dual_mode == 1:
        dst_shape = (m // 2, n)
    elif dual_mode == 2:
        dst_shape = (m, n // 2)
    else:
        raise ValueError(f"Unsupported dual_mode for test helper: {dual_mode}")

    lane0_view = torch.zeros(dst_shape, dtype=torch.float16)
    lane1_view = torch.zeros(dst_shape, dtype=torch.float16)
    state = L0CToUBState(lane_count=2)
    state.register_view("dst", 0, lane0_view)
    state.register_view("dst", 1, lane1_view)

    pipe = FIXPipe(core_idx=0, l0c_to_ub_publisher=state.publish)
    dst_placeholder = torch.empty(dst_shape, dtype=torch.float16).contiguous()
    inst = SimInstruction(
        opname="l0c_to_ub",
        args={
            "dst_name": "dst",
            "M": m,
            "N": n,
            "N_dst": n_dst,
            "M_src": m_src,
            "dual_mode": dual_mode,
            "sub_block_id": sub_block_id,
            "relu": relu,
        },
        tensors={
            "dst": _linear_view_from_pointer(dst_placeholder),
            "src": _linear_view_from_pointer(src),
        },
    )
    pipe.execute_instruction(inst)
    return lane0_view, lane1_view


def test_sim_fix_l0c_to_ub_splitm() -> None:
    m = 32
    n = 16
    nd = torch.arange(m * n, dtype=torch.float32).reshape(m, n)
    lane0, lane1 = _run_fix_l0c_to_ub(
        logical_nd=nd,
        m=m,
        n=n,
        n_dst=n,
        m_src=m,
        dual_mode=DualMode.SPLITM.value,
    )
    expected0 = nd[: m // 2, :].to(torch.float16)
    expected1 = nd[m // 2 :, :].to(torch.float16)
    assert torch.equal(lane0, expected0)
    assert torch.equal(lane1, expected1)


def test_sim_fix_l0c_to_ub_splitn() -> None:
    m = 16
    n = 32
    nd = torch.arange(m * n, dtype=torch.float32).reshape(m, n)
    lane0, lane1 = _run_fix_l0c_to_ub(
        logical_nd=nd,
        m=m,
        n=n,
        n_dst=n,
        m_src=m,
        dual_mode=DualMode.SPLITN.value,
    )
    expected0 = nd[:, : n // 2].to(torch.float16)
    expected1 = nd[:, n // 2 :].to(torch.float16)
    assert torch.equal(lane0, expected0)
    assert torch.equal(lane1, expected1)


def test_sim_fix_l0c_to_ub_single_subblock_routing() -> None:
    m = 16
    n = 16
    nd = torch.arange(m * n, dtype=torch.float32).reshape(m, n)
    lane0, lane1 = _run_fix_l0c_to_ub(
        logical_nd=nd,
        m=m,
        n=n,
        n_dst=n,
        m_src=m,
        dual_mode=DualMode.SINGLE.value,
        sub_block_id=1,
    )
    expected = nd.to(torch.float16)
    assert torch.equal(lane1, expected)
    assert torch.equal(lane0, torch.zeros_like(lane0))


def test_sim_l0c_to_ub_state_routes_same_tensor_name_by_slot_idx() -> None:
    state = L0CToUBState(lane_count=2)
    slot0 = torch.zeros((8, 16), dtype=torch.float16)
    slot1 = torch.zeros((8, 16), dtype=torch.float16)
    payload0 = torch.arange(8 * 16, dtype=torch.float32).reshape(8, 16)
    payload1 = (torch.arange(8 * 16, dtype=torch.float32).reshape(8, 16) + 1000.0)

    state.register_view("dst", 0, slot0, slot_idx=0)
    state.register_view("dst", 0, slot1, slot_idx=1)
    state.publish("dst", 0, payload0, slot_idx=0)
    state.publish("dst", 0, payload1, slot_idx=1)

    assert torch.equal(slot0, payload0.to(torch.float16))
    assert torch.equal(slot1, payload1.to(torch.float16))


def test_sim_fix_l0c_to_ub_relu() -> None:
    m = 32
    n = 16
    nd = torch.linspace(-8.0, 8.0, steps=m * n, dtype=torch.float32).reshape(m, n)
    lane0, lane1 = _run_fix_l0c_to_ub(
        logical_nd=nd,
        m=m,
        n=n,
        n_dst=n,
        m_src=m,
        dual_mode=DualMode.SPLITM.value,
        relu=True,
    )
    expected0 = torch.clamp(nd[: m // 2, :], min=0).to(torch.float16)
    expected1 = torch.clamp(nd[m // 2 :, :], min=0).to(torch.float16)
    assert torch.equal(lane0, expected0)
    assert torch.equal(lane1, expected1)


def test_sim_fix_l0c_to_ub_rejects_invalid_n_dst() -> None:
    m = 16
    n = 32
    nd = torch.ones((m, n), dtype=torch.float32)
    with pytest.raises(ValueError, match="cannot exceed N_dst"):
        _run_fix_l0c_to_ub(
            logical_nd=nd,
            m=m,
            n=n,
            n_dst=16,
            m_src=m,
            dual_mode=DualMode.SPLITN.value,
        )


def test_stub_l0c_to_ub_default_splitm_inference() -> None:
    @kernel()
    def stub_only(inp: GMTensor):
        src = Tensor(DT.float, [32, 16], Position.L0C)
        dst = Tensor(DT.half, [16, 16], Position.UB)
        l0c_to_ub(dst, src)
        return inp

    inp = GMTensor(DT.half, [1, 1])
    stub_only(inp)
    found = [inst for inst in stub_only.instructions if inst.opname == "l0c_to_ub"]
    assert len(found) == 1
    inst = found[0]
    assert int(inst.kwargs["dual_mode"]) == DualMode.SPLITM.value
    assert int(inst.kwargs["M"]) == 32
    assert int(inst.kwargs["N"]) == 16
    assert int(inst.kwargs["N_dst"]) == 16
    assert int(inst.kwargs["M_src"]) == 32


def test_tensor_ilshift_l0c_to_ub_default_splitm_inference() -> None:
    @kernel()
    def stub_only(inp: GMTensor):
        src = Tensor(DT.float, [32, 16], Position.L0C)
        dst = Tensor(DT.half, [16, 16], Position.UB)
        dst <<= src
        return inp

    inp = GMTensor(DT.half, [1, 1])
    stub_only(inp)
    found = [inst for inst in stub_only.instructions if inst.opname == "l0c_to_ub"]
    assert len(found) == 1
    inst = found[0]
    assert int(inst.kwargs["dual_mode"]) == DualMode.SPLITM.value
    assert int(inst.kwargs["M"]) == 32
    assert int(inst.kwargs["N"]) == 16
    assert int(inst.kwargs["N_dst"]) == 16
    assert int(inst.kwargs["M_src"]) == 32


def test_stub_l0c_to_ub_rejects_invalid_sub_block_id() -> None:
    dst = Tensor(DT.half, [2, 2], Position.UB)
    src = Tensor(DT.float, [4, 4], Position.L0C)
    with pytest.raises(ValueError, match="sub_block_id must be 0 or 1"):
        l0c_to_ub(dst, src, dual_mode=DualMode.SINGLE, sub_block_id=2)
