import pytest
import torch

from easyasc import globvars
from easyasc.a2 import DT, Position
from easyasc.simulator.pipe_base import SimInstruction
from easyasc.simulator.pipe_v import VPipe
from easyasc.simulator.vec import Vec
from easyasc.utils.Tensor import Tensor
from easyasc.utils.instruction import Instruction


_IDX_DTYPE = torch.int32
if hasattr(torch, "uint32"):
    _IDX_DTYPE = torch.uint32  # type: ignore[attr-defined]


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


def _idx_to_int32_bits(values: torch.Tensor) -> torch.Tensor:
    if values.dtype == torch.int32:
        return values
    if hasattr(torch, "uint32") and values.dtype == torch.uint32:  # type: ignore[attr-defined]
        return values.view(torch.int32)
    raise TypeError(f"unsupported idx dtype for bitcast test helper: {values.dtype}")


def _expected_sort32(src: torch.Tensor, idx: torch.Tensor, repeat: int) -> torch.Tensor:
    out = torch.zeros((repeat * 64,), dtype=torch.float32)
    for rep in range(repeat):
        src_block = src[rep * 32 : (rep + 1) * 32]
        idx_block = idx[rep * 32 : (rep + 1) * 32]
        arg = torch.argsort(src_block, descending=True)
        src_sorted = src_block[arg]
        idx_sorted = idx_block[arg].contiguous()
        idx_as_float = _idx_to_int32_bits(idx_sorted).view(torch.float32)
        out_block = out[rep * 64 : (rep + 1) * 64]
        out_block[0::2] = src_sorted
        out_block[1::2] = idx_as_float
    return out


def _make_sort32_instruction(dst: torch.Tensor, src: torch.Tensor, idx: torch.Tensor, repeat: int) -> SimInstruction:
    return SimInstruction(
        opname="sort32",
        args={"repeat": repeat},
        tensors={"dst": dst, "src": src, "idx": idx},
        tensor_dtypes={"dst": "float", "src": "float", "idx": "uint32_t"},
    )


def test_sim_vpipe_sort32_matches_argsort_descending_single_repeat() -> None:
    repeat = 1
    src = torch.tensor(
        [
            5.0,
            1.0,
            7.0,
            7.0,
            2.0,
            -1.0,
            9.0,
            3.0,
            0.0,
            4.0,
            8.0,
            6.0,
            11.0,
            10.0,
            -2.0,
            -3.0,
            12.0,
            13.0,
            14.0,
            15.0,
            16.0,
            17.0,
            18.0,
            19.0,
            20.0,
            21.0,
            22.0,
            23.0,
            24.0,
            25.0,
            26.0,
            27.0,
        ],
        dtype=torch.float32,
    )
    idx = torch.arange(32, dtype=_IDX_DTYPE)
    dst = torch.zeros((64,), dtype=torch.float32)

    pipe = VPipe(core_idx=0, call_micro_executor=lambda _: None)
    pipe.execute_instruction(_make_sort32_instruction(dst, src, idx, repeat))

    expected = _expected_sort32(src, idx, repeat)
    assert torch.equal(dst, expected)


def test_sim_vpipe_sort32_matches_argsort_descending_multi_repeat() -> None:
    repeat = 2
    src = torch.arange(64, dtype=torch.float32)
    src[3] = 100.0
    src[35] = 100.0
    idx = torch.arange(64, dtype=_IDX_DTYPE)
    dst = torch.zeros((128,), dtype=torch.float32)

    pipe = VPipe(core_idx=0, call_micro_executor=lambda _: None)
    pipe.execute_instruction(_make_sort32_instruction(dst, src, idx, repeat))

    expected = _expected_sort32(src, idx, repeat)
    assert torch.equal(dst, expected)


def test_sim_vec_dispatches_sort32_to_vpipe_and_executes() -> None:
    with _GlobalContextGuard():
        vec = Vec(
            core_idx=0,
            sub_block_idx=0,
            l1=torch.empty((256 * 1024,), dtype=torch.uint8),
            ub=torch.empty((256 * 1024,), dtype=torch.uint8),
        )
        dst_tensor = Tensor(DT.float, [1, 64], Position.UB, name="dst_ub")
        src_tensor = Tensor(DT.float, [1, 32], Position.UB, name="src_ub")
        idx_tensor = Tensor(DT.uint32, [1, 32], Position.UB, name="idx_ub")

        src_view = torch.arange(32, dtype=torch.float32)
        idx_view = torch.arange(32, dtype=_IDX_DTYPE)
        dst_view = torch.zeros((64,), dtype=torch.float32)
        vec.buffer_views[src_tensor.name] = src_view
        vec.buffer_views[idx_tensor.name] = idx_view
        vec.buffer_views[dst_tensor.name] = dst_view

        inst = Instruction("sort32", dst=dst_tensor, src=src_tensor, idx=idx_tensor, repeat=1)
        vec._execute_inst(inst)
        assert len(vec.v_pipe.instructions) == 1
        vec._execute_pipes()

        expected = _expected_sort32(src_view, idx_view, 1)
        assert torch.equal(dst_view, expected)


def test_sim_vpipe_sort32_rejects_negative_repeat() -> None:
    pipe = VPipe(core_idx=0, call_micro_executor=lambda _: None)
    src = torch.zeros((32,), dtype=torch.float32)
    idx = torch.zeros((32,), dtype=_IDX_DTYPE)
    dst = torch.zeros((64,), dtype=torch.float32)
    with pytest.raises(ValueError, match="repeat must be non-negative"):
        pipe.execute_instruction(_make_sort32_instruction(dst, src, idx, -1))


def test_sim_vpipe_sort32_rejects_invalid_dims() -> None:
    pipe = VPipe(core_idx=0, call_micro_executor=lambda _: None)
    src = torch.zeros((32,), dtype=torch.float32)
    idx = torch.zeros((32,), dtype=_IDX_DTYPE)
    dst = torch.zeros((1, 64), dtype=torch.float32)
    with pytest.raises(ValueError, match="dst must be 1D pointer view"):
        pipe.execute_instruction(_make_sort32_instruction(dst, src, idx, 1))


def test_sim_vpipe_sort32_rejects_small_views() -> None:
    pipe = VPipe(core_idx=0, call_micro_executor=lambda _: None)
    src = torch.zeros((31,), dtype=torch.float32)
    idx = torch.zeros((32,), dtype=_IDX_DTYPE)
    dst = torch.zeros((64,), dtype=torch.float32)
    with pytest.raises(MemoryError, match="source view is too small"):
        pipe.execute_instruction(_make_sort32_instruction(dst, src, idx, 1))

    src = torch.zeros((32,), dtype=torch.float32)
    idx = torch.zeros((31,), dtype=_IDX_DTYPE)
    with pytest.raises(MemoryError, match="index view is too small"):
        pipe.execute_instruction(_make_sort32_instruction(dst, src, idx, 1))

    idx = torch.zeros((32,), dtype=_IDX_DTYPE)
    dst = torch.zeros((63,), dtype=torch.float32)
    with pytest.raises(MemoryError, match="destination view is too small"):
        pipe.execute_instruction(_make_sort32_instruction(dst, src, idx, 1))
