import pytest
import torch

from easyasc import globvars
from easyasc.a5 import DT, Position
from easyasc.simulator.pipe_base import SimInstruction
from easyasc.simulator.pipe_mte3 import MTE3Pipe
from easyasc.simulator.vec import Vec
from easyasc.utils.Tensor import Tensor
from easyasc.utils.instruction import Instruction


def _align16(value: int) -> int:
    return ((value + 15) // 16) * 16


def _encode_nd_to_compact_nz(src_nd: torch.Tensor) -> torch.Tensor:
    if not isinstance(src_nd, torch.Tensor):
        raise TypeError(f"src_nd must be torch.Tensor, got: {type(src_nd)}")
    if src_nd.dim() != 2:
        raise ValueError(f"src_nd must be 2D, got dim={src_nd.dim()}")
    m_rows = int(src_nd.shape[0])
    n_cols = int(src_nd.shape[1])
    elem_size = int(src_nd.element_size())
    if elem_size <= 0 or (32 % elem_size) != 0:
        raise ValueError(f"Unsupported dtype element size for compact NZ encode: {elem_size}")
    c0 = 32 // elem_size
    block_count = (n_cols + c0 - 1) // c0
    panel = src_nd.new_zeros((block_count, m_rows, c0))

    full_blocks = n_cols // c0
    if full_blocks > 0:
        panel[:full_blocks, :, :].copy_(src_nd[:, : full_blocks * c0].reshape(m_rows, full_blocks, c0).permute(1, 0, 2))
    tail = n_cols - full_blocks * c0
    if tail > 0:
        panel[full_blocks, :, :tail].copy_(src_nd[:, full_blocks * c0 :])
    return panel.contiguous()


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


class _GlobalContextGuard:
    def __enter__(self) -> None:
        self._saved_active_micro = globvars.active_micro
        self._saved_active_kernel = globvars.active_kernel
        self._saved_device_type = globvars.device_type
        globvars.active_micro = None
        globvars.active_kernel = None
        globvars.device_type = "950"

    def __exit__(self, exc_type, exc, tb) -> None:
        globvars.active_micro = self._saved_active_micro
        globvars.active_kernel = self._saved_active_kernel
        globvars.device_type = self._saved_device_type


def test_sim_mte3_ub_to_l1_nd2nz_overwrites_only_target_region() -> None:
    m_dst = 32
    n_dst = 32
    m_src = 16
    n_src = 20
    fill_value = -123.0

    src = torch.arange(m_src * n_src, dtype=torch.float16).reshape(m_src, n_src).contiguous()
    dst = torch.full((m_dst, n_dst), fill_value, dtype=torch.float16).contiguous()

    pipe = MTE3Pipe(core_idx=0)
    inst = SimInstruction(
        opname="ub_to_l1_nd2nz",
        args={"m_dst": m_dst, "n_dst": n_dst, "m_src": m_src, "n_src": n_src},
        tensors={
            "dst": _linear_view_from_pointer(dst),
            "src": _linear_view_from_pointer(src),
        },
    )
    pipe.execute_instruction(inst)

    c0 = 32 // int(dst.element_size())
    stride_m = _align16(m_dst)
    block_count = (n_src + c0 - 1) // c0
    panel = dst.reshape(-1)[: block_count * stride_m * c0].reshape(block_count, stride_m, c0)
    full_cols = (n_src // c0) * c0
    tail = n_src - full_cols

    assert torch.equal(panel[0, :m_src, :], src[:, :c0])
    assert torch.equal(panel[1, :m_src, :tail], src[:, full_cols:])
    assert torch.equal(
        panel[1, :m_src, tail:],
        torch.full((m_src, c0 - tail), fill_value, dtype=dst.dtype),
    )
    assert torch.equal(
        panel[0, m_src:, :],
        torch.full((stride_m - m_src, c0), fill_value, dtype=dst.dtype),
    )
    assert torch.equal(
        panel[1, m_src:, :],
        torch.full((stride_m - m_src, c0), fill_value, dtype=dst.dtype),
    )


def test_sim_mte3_ub_to_l1_nd2nz_rejects_small_dst_view() -> None:
    m_dst = 31
    n_dst = 32
    m_src = 31
    n_src = 32
    src = torch.zeros((m_src, n_src), dtype=torch.float16).contiguous()
    dst = torch.zeros((m_dst, n_dst), dtype=torch.float16).contiguous()
    pipe = MTE3Pipe(core_idx=0)
    inst = SimInstruction(
        opname="ub_to_l1_nd2nz",
        args={"m_dst": m_dst, "n_dst": n_dst, "m_src": m_src, "n_src": n_src},
        tensors={
            "dst": _linear_view_from_pointer(dst),
            "src": _linear_view_from_pointer(src),
        },
    )
    with pytest.raises(MemoryError, match="destination pointer region is too small"):
        pipe.execute_instruction(inst)


def test_sim_mte3_ub_to_l1_nd2nz_rejects_2d_dst_view() -> None:
    m_dst = 16
    n_dst = 16
    m_src = 8
    n_src = 8
    src = torch.zeros((m_src, n_src), dtype=torch.float16).contiguous()
    dst = torch.zeros((m_dst, n_dst), dtype=torch.float16).contiguous()
    pipe = MTE3Pipe(core_idx=0)
    inst = SimInstruction(
        opname="ub_to_l1_nd2nz",
        args={"m_dst": m_dst, "n_dst": n_dst, "m_src": m_src, "n_src": n_src},
        tensors={"dst": dst, "src": _linear_view_from_pointer(src)},
    )
    with pytest.raises(ValueError, match="dst must be 1D pointer view"):
        pipe.execute_instruction(inst)


def test_sim_vec_dispatches_ub_to_l1_nd2nz_to_mte3() -> None:
    with _GlobalContextGuard():
        vec = Vec(
            core_idx=0,
            sub_block_idx=0,
            l1=torch.empty((256 * 1024,), dtype=torch.uint8),
            ub=torch.empty((256 * 1024,), dtype=torch.uint8),
        )
        dst = Tensor(DT.half, [32, 32], Position.L1, name="dst_l1")
        src = Tensor(DT.half, [32, 32], Position.UB, name="src_ub")

        fill_value = 9.0
        dst_view = torch.full((32, 32), fill_value, dtype=torch.float16).contiguous()
        src_view = torch.arange(32 * 32, dtype=torch.float16).reshape(32, 32).contiguous()
        vec.buffer_views[dst.name] = _linear_view_from_pointer(dst_view)
        vec.buffer_views[src.name] = _linear_view_from_pointer(src_view)

        inst = Instruction(
            "ub_to_l1_nd2nz",
            dst=dst,
            src=src,
            m_dst=32,
            n_dst=32,
            m_src=16,
            n_src=16,
        )
        vec._execute_inst(inst)
        assert len(vec.mte3_pipe.instructions) == 1
        assert vec.mte3_pipe.instructions[0].tensors["dst"].dim() == 1

        vec._execute_pipes()
        c0 = 32 // int(dst_view.element_size())
        stride_m = _align16(32)
        panel = dst_view.reshape(-1)[: stride_m * c0].reshape(1, stride_m, c0)
        expected = src_view.reshape(-1)[: 16 * 16].reshape(16, 16)
        assert torch.equal(panel[0, :16, :], expected)
        assert torch.equal(
            panel[0, 16:, :],
            torch.full((stride_m - 16, c0), fill_value, dtype=dst_view.dtype),
        )


def test_sim_mte3_ub_to_l1_nz_overwrites_from_packed_source_without_clearing_dst() -> None:
    m_dst = 32
    n_dst = 64
    m_src = 10
    n_src = 20
    fill_value = -33.0

    logical_src = torch.arange(m_src * n_src, dtype=torch.float16).reshape(m_src, n_src).contiguous()
    src_panel = _encode_nd_to_compact_nz(logical_src)
    src = torch.full((32, 32), -9.0, dtype=torch.float16).contiguous()
    src_needed = int(src_panel.numel())
    src.reshape(-1)[:src_needed].copy_(src_panel.reshape(-1))

    dst = torch.full((m_dst, n_dst), fill_value, dtype=torch.float16).contiguous()

    pipe = MTE3Pipe(core_idx=0)
    inst = SimInstruction(
        opname="ub_to_l1_nz",
        args={"m_dst": m_dst, "n_dst": n_dst, "m_src": m_src, "n_src": n_src},
        tensors={
            "dst": _linear_view_from_pointer(dst),
            "src": _linear_view_from_pointer(src),
        },
    )
    pipe.execute_instruction(inst)

    c0 = 32 // int(dst.element_size())
    stride_m = _align16(m_dst)
    block_count = (n_src + c0 - 1) // c0
    dst_needed = block_count * stride_m * c0
    dst_panel = dst.reshape(-1)[:dst_needed].reshape(block_count, stride_m, c0)

    assert torch.equal(dst_panel[:, :m_src, :], src_panel)
    assert torch.equal(
        dst_panel[:, m_src:, :],
        torch.full((block_count, stride_m - m_src, c0), fill_value, dtype=dst.dtype),
    )
    assert torch.equal(
        dst.reshape(-1)[dst_needed:],
        torch.full((int(dst.numel()) - dst_needed,), fill_value, dtype=dst.dtype),
    )


def test_sim_mte3_ub_to_l1_nz_rejects_small_src_view() -> None:
    m_dst = 32
    n_dst = 32
    m_src = 17
    n_src = 17
    src = torch.zeros((m_src, n_src), dtype=torch.float16).contiguous()
    dst = torch.zeros((m_dst, n_dst), dtype=torch.float16).contiguous()
    pipe = MTE3Pipe(core_idx=0)
    inst = SimInstruction(
        opname="ub_to_l1_nz",
        args={"m_dst": m_dst, "n_dst": n_dst, "m_src": m_src, "n_src": n_src},
        tensors={
            "dst": _linear_view_from_pointer(dst),
            "src": _linear_view_from_pointer(src),
        },
    )
    with pytest.raises(MemoryError, match="source pointer region is too small"):
        pipe.execute_instruction(inst)


def test_sim_mte3_ub_to_l1_nz_rejects_small_dst_view() -> None:
    m_dst = 31
    n_dst = 32
    m_src = 31
    n_src = 32
    src = torch.zeros((m_src, n_src), dtype=torch.float16).contiguous()
    dst = torch.zeros((m_dst, n_dst), dtype=torch.float16).contiguous()
    pipe = MTE3Pipe(core_idx=0)
    inst = SimInstruction(
        opname="ub_to_l1_nz",
        args={"m_dst": m_dst, "n_dst": n_dst, "m_src": m_src, "n_src": n_src},
        tensors={
            "dst": _linear_view_from_pointer(dst),
            "src": _linear_view_from_pointer(src),
        },
    )
    with pytest.raises(MemoryError, match="destination pointer region is too small"):
        pipe.execute_instruction(inst)


def test_sim_mte3_ub_to_l1_nz_rejects_2d_dst_view() -> None:
    m_dst = 16
    n_dst = 32
    m_src = 8
    n_src = 8
    src = torch.zeros((m_src, n_src), dtype=torch.float16).contiguous()
    dst = torch.zeros((m_dst, n_dst), dtype=torch.float16).contiguous()
    pipe = MTE3Pipe(core_idx=0)
    inst = SimInstruction(
        opname="ub_to_l1_nz",
        args={"m_dst": m_dst, "n_dst": n_dst, "m_src": m_src, "n_src": n_src},
        tensors={"dst": dst, "src": _linear_view_from_pointer(src)},
    )
    with pytest.raises(ValueError, match="dst must be 1D pointer view"):
        pipe.execute_instruction(inst)


def test_sim_vec_dispatches_ub_to_l1_nz_to_mte3() -> None:
    with _GlobalContextGuard():
        vec = Vec(
            core_idx=0,
            sub_block_idx=0,
            l1=torch.empty((256 * 1024,), dtype=torch.uint8),
            ub=torch.empty((256 * 1024,), dtype=torch.uint8),
        )
        dst = Tensor(DT.half, [32, 64], Position.L1, name="dst_l1_nz")
        src = Tensor(DT.half, [32, 32], Position.UB, name="src_ub_nz")

        m_src = 16
        n_src = 20
        fill_value = 7.0
        logical_src = torch.arange(m_src * n_src, dtype=torch.float16).reshape(m_src, n_src).contiguous()
        src_panel = _encode_nd_to_compact_nz(logical_src)
        src_needed = int(src_panel.numel())

        dst_view = torch.full((32, 64), fill_value, dtype=torch.float16).contiguous()
        src_view = torch.full((32, 32), -1.0, dtype=torch.float16).contiguous()
        src_view.reshape(-1)[:src_needed].copy_(src_panel.reshape(-1))
        vec.buffer_views[dst.name] = _linear_view_from_pointer(dst_view)
        vec.buffer_views[src.name] = _linear_view_from_pointer(src_view)

        inst = Instruction(
            "ub_to_l1_nz",
            dst=dst,
            src=src,
            m_dst=32,
            n_dst=64,
            m_src=m_src,
            n_src=n_src,
        )
        vec._execute_inst(inst)
        assert len(vec.mte3_pipe.instructions) == 1
        assert vec.mte3_pipe.instructions[0].tensors["dst"].dim() == 1

        vec._execute_pipes()
        c0 = 32 // int(dst_view.element_size())
        stride_m = _align16(32)
        block_count = (n_src + c0 - 1) // c0
        dst_needed = block_count * stride_m * c0
        dst_panel = dst_view.reshape(-1)[:dst_needed].reshape(block_count, stride_m, c0)

        assert torch.equal(dst_panel[:, :m_src, :], src_panel)
        assert torch.equal(
            dst_panel[:, m_src:, :],
            torch.full((block_count, stride_m - m_src, c0), fill_value, dtype=dst_view.dtype),
        )
        assert torch.equal(
            dst_view.reshape(-1)[dst_needed:],
            torch.full((int(dst_view.numel()) - dst_needed,), fill_value, dtype=dst_view.dtype),
        )


def test_sim_mte3_ub_to_l1_nd2nz_supports_slice_backed_dst_pointer() -> None:
    m_dst = 32
    n_dst = 12
    m_src = 16
    n_src = 12
    fill_value = -8.0

    src = torch.arange(m_src * n_src, dtype=torch.float16).reshape(m_src, n_src).contiguous()
    dst_base = torch.full((64, 64), fill_value, dtype=torch.float16).contiguous()
    dst = dst_base[4:20, 3:15]

    pipe = MTE3Pipe(core_idx=0)
    inst = SimInstruction(
        opname="ub_to_l1_nd2nz",
        args={"m_dst": m_dst, "n_dst": n_dst, "m_src": m_src, "n_src": n_src},
        tensors={
            "dst": _linear_view_from_pointer(dst),
            "src": _linear_view_from_pointer(src),
        },
    )
    pipe.execute_instruction(inst)

    c0 = 32 // int(dst.element_size())
    dst_linear = _linear_view_from_pointer(dst)
    for row_idx in range(m_src):
        begin = row_idx * c0
        assert torch.equal(dst_linear[begin : begin + n_src], src[row_idx, :n_src])
        assert torch.equal(
            dst_linear[begin + n_src : begin + c0],
            torch.full((c0 - n_src,), fill_value, dtype=dst.dtype),
        )


def test_sim_mte3_ub_to_l1_nz_supports_slice_backed_pointer_regions() -> None:
    m_dst = 32
    n_dst = 64
    m_src = 16
    n_src = 20
    fill_value = -6.0

    logical_src = torch.arange(m_src * n_src, dtype=torch.float16).reshape(m_src, n_src).contiguous()
    src_panel = _encode_nd_to_compact_nz(logical_src)
    src_needed = int(src_panel.numel())

    src_base = torch.full((64, 64), -1.0, dtype=torch.float16).contiguous()
    src = src_base[3:19, 5:17]
    src_linear = _linear_view_from_pointer(src)
    src_linear[:src_needed].copy_(src_panel.reshape(-1))

    dst_base = torch.full((64, 64), fill_value, dtype=torch.float16).contiguous()
    dst = dst_base[7:23, 9:21]

    pipe = MTE3Pipe(core_idx=0)
    inst = SimInstruction(
        opname="ub_to_l1_nz",
        args={"m_dst": m_dst, "n_dst": n_dst, "m_src": m_src, "n_src": n_src},
        tensors={
            "dst": _linear_view_from_pointer(dst),
            "src": _linear_view_from_pointer(src),
        },
    )
    pipe.execute_instruction(inst)

    c0 = 32 // int(dst.element_size())
    stride_m = _align16(m_dst)
    block_count = (n_src + c0 - 1) // c0
    dst_needed = block_count * stride_m * c0
    dst_linear = _linear_view_from_pointer(dst)
    dst_panel = dst_linear[:dst_needed].reshape(block_count, stride_m, c0)

    assert torch.equal(dst_panel[:, :m_src, :], src_panel)
    assert torch.equal(
        dst_panel[:, m_src:, :],
        torch.full((block_count, stride_m - m_src, c0), fill_value, dtype=dst.dtype),
    )
