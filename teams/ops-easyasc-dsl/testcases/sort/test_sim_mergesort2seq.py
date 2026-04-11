import pytest
import torch

from easyasc import globvars
from easyasc.a2 import DT, Position
from easyasc.simulator.pipe_base import SimInstruction
from easyasc.simulator.pipe_v import VPipe
from easyasc.simulator.vec import Vec
from easyasc.utils.Tensor import Tensor
from easyasc.utils.instruction import Instruction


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


def _make_mergesort2seq_instruction(
    dst: torch.Tensor,
    src1: torch.Tensor,
    src2: torch.Tensor,
    size1: int,
    size2: int,
    *,
    dst_dtype: str = "float",
    src1_dtype: str = "float",
    src2_dtype: str = "float",
) -> SimInstruction:
    return SimInstruction(
        opname="mergesort_2seq",
        args={"size1": size1, "size2": size2},
        tensors={"dst": dst, "src1": src1, "src2": src2},
        tensor_dtypes={"dst": dst_dtype, "src1": src1_dtype, "src2": src2_dtype},
    )


def _is_descending(values: torch.Tensor) -> bool:
    if int(values.numel()) <= 1:
        return True
    return not bool(torch.any(values[:-1] < values[1:]).item())


def _build_valid_src(size: int, base: float) -> torch.Tensor:
    even = base - torch.arange(size, dtype=torch.float32)
    odd = base * 0.001 + torch.arange(size, dtype=torch.float32)
    out = torch.empty((2 * size,), dtype=torch.float32)
    out[0::2] = even
    out[1::2] = odd
    return out


def _expected_mergesort2seq(src1: torch.Tensor, src2: torch.Tensor, size1: int, size2: int) -> torch.Tensor:
    src1_block = src1[: 2 * size1].clone()
    src2_block = src2[: 2 * size2].clone()
    even_1 = src1_block[0::2]
    odd_1 = src1_block[1::2]
    even_2 = src2_block[0::2]
    odd_2 = src2_block[1::2]
    if not _is_descending(even_1):
        raise ValueError("invalid source for expected helper: even_1 is not descending")
    if not _is_descending(even_2):
        raise ValueError("invalid source for expected helper: even_2 is not descending")
    even_cat = torch.cat((even_1, even_2))
    odd_cat = torch.cat((odd_1, odd_2))
    arg = torch.argsort(even_cat, descending=True)
    even_new = even_cat[arg]
    odd_new = odd_cat[arg]
    result = torch.empty((2 * (size1 + size2),), dtype=torch.float32)
    result[0::2] = even_new
    result[1::2] = odd_new
    return result


def test_sim_vpipe_mergesort2seq_matches_reference() -> None:
    size1 = 4
    size2 = 5
    src1 = _build_valid_src(size1, base=100.0)
    src2 = _build_valid_src(size2, base=200.0)
    dst = torch.zeros((2 * (size1 + size2),), dtype=torch.float32)

    pipe = VPipe(core_idx=0, call_micro_executor=lambda _: None)
    pipe.execute_instruction(_make_mergesort2seq_instruction(dst, src1, src2, size1, size2))

    expected = _expected_mergesort2seq(src1, src2, size1, size2)
    assert torch.equal(dst, expected)


def test_sim_vec_dispatches_mergesort2seq_to_vpipe_and_executes() -> None:
    size1 = 6
    size2 = 3
    with _GlobalContextGuard():
        vec = Vec(
            core_idx=0,
            sub_block_idx=0,
            l1=torch.empty((256 * 1024,), dtype=torch.uint8),
            ub=torch.empty((256 * 1024,), dtype=torch.uint8),
        )
        dst_tensor = Tensor(DT.float, [1, 2 * (size1 + size2)], Position.UB, name="dst_ub")
        src1_tensor = Tensor(DT.float, [1, 2 * size1], Position.UB, name="src1_ub")
        src2_tensor = Tensor(DT.float, [1, 2 * size2], Position.UB, name="src2_ub")

        src1_view = _build_valid_src(size1, base=300.0)
        src2_view = _build_valid_src(size2, base=120.0)
        dst_view = torch.zeros((2 * (size1 + size2),), dtype=torch.float32)

        vec.buffer_views[src1_tensor.name] = src1_view
        vec.buffer_views[src2_tensor.name] = src2_view
        vec.buffer_views[dst_tensor.name] = dst_view

        inst = Instruction(
            "mergesort_2seq",
            dst=dst_tensor,
            src1=src1_tensor,
            src2=src2_tensor,
            size1=size1,
            size2=size2,
        )
        vec._execute_inst(inst)
        assert len(vec.v_pipe.instructions) == 1
        vec._execute_pipes()

        expected = _expected_mergesort2seq(src1_view, src2_view, size1, size2)
        assert torch.equal(dst_view, expected)


def test_sim_vpipe_mergesort2seq_rejects_non_positive_sizes() -> None:
    src1 = _build_valid_src(4, base=100.0)
    src2 = _build_valid_src(5, base=200.0)
    dst = torch.zeros((18,), dtype=torch.float32)
    pipe = VPipe(core_idx=0, call_micro_executor=lambda _: None)

    with pytest.raises(ValueError, match="size1 must be positive"):
        pipe.execute_instruction(_make_mergesort2seq_instruction(dst, src1, src2, 0, 5))

    with pytest.raises(ValueError, match="size2 must be positive"):
        pipe.execute_instruction(_make_mergesort2seq_instruction(dst, src1, src2, 4, 0))


def test_sim_vpipe_mergesort2seq_rejects_non_descending_even1() -> None:
    size1 = 4
    size2 = 3
    src1 = _build_valid_src(size1, base=100.0)
    src2 = _build_valid_src(size2, base=200.0)
    src1[0] = -1.0
    src1[2] = 5.0
    dst = torch.zeros((2 * (size1 + size2),), dtype=torch.float32)
    pipe = VPipe(core_idx=0, call_micro_executor=lambda _: None)
    with pytest.raises(ValueError, match="even_1 in descending order"):
        pipe.execute_instruction(_make_mergesort2seq_instruction(dst, src1, src2, size1, size2))


def test_sim_vpipe_mergesort2seq_rejects_non_descending_even2() -> None:
    size1 = 4
    size2 = 3
    src1 = _build_valid_src(size1, base=100.0)
    src2 = _build_valid_src(size2, base=200.0)
    src2[0] = -1.0
    src2[2] = 6.0
    dst = torch.zeros((2 * (size1 + size2),), dtype=torch.float32)
    pipe = VPipe(core_idx=0, call_micro_executor=lambda _: None)
    with pytest.raises(ValueError, match="even_2 in descending order"):
        pipe.execute_instruction(_make_mergesort2seq_instruction(dst, src1, src2, size1, size2))


def test_sim_vpipe_mergesort2seq_rejects_small_views() -> None:
    size1 = 4
    size2 = 5
    pipe = VPipe(core_idx=0, call_micro_executor=lambda _: None)

    src1 = torch.zeros((2 * size1 - 1,), dtype=torch.float32)
    src2 = _build_valid_src(size2, base=200.0)
    dst = torch.zeros((2 * (size1 + size2),), dtype=torch.float32)
    with pytest.raises(MemoryError, match="src1 view is too small"):
        pipe.execute_instruction(_make_mergesort2seq_instruction(dst, src1, src2, size1, size2))

    src1 = _build_valid_src(size1, base=100.0)
    src2 = torch.zeros((2 * size2 - 1,), dtype=torch.float32)
    with pytest.raises(MemoryError, match="src2 view is too small"):
        pipe.execute_instruction(_make_mergesort2seq_instruction(dst, src1, src2, size1, size2))

    src2 = _build_valid_src(size2, base=200.0)
    dst = torch.zeros((2 * (size1 + size2) - 1,), dtype=torch.float32)
    with pytest.raises(MemoryError, match="destination view is too small"):
        pipe.execute_instruction(_make_mergesort2seq_instruction(dst, src1, src2, size1, size2))


def test_sim_vpipe_mergesort2seq_rejects_invalid_dims_and_dtype_metadata() -> None:
    size1 = 4
    size2 = 5
    src1 = _build_valid_src(size1, base=100.0)
    src2 = _build_valid_src(size2, base=200.0)
    dst = torch.zeros((1, 2 * (size1 + size2)), dtype=torch.float32)
    pipe = VPipe(core_idx=0, call_micro_executor=lambda _: None)
    with pytest.raises(ValueError, match="dst must be 1D pointer view"):
        pipe.execute_instruction(_make_mergesort2seq_instruction(dst, src1, src2, size1, size2))

    dst = torch.zeros((2 * (size1 + size2),), dtype=torch.float32)
    with pytest.raises(TypeError, match="src2 dtype float"):
        pipe.execute_instruction(
            _make_mergesort2seq_instruction(
                dst,
                src1,
                src2,
                size1,
                size2,
                src2_dtype="half",
            )
        )
