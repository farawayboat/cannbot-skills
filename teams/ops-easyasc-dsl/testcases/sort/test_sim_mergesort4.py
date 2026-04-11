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


def _make_mergesort4_instruction(
    dst: torch.Tensor,
    src: torch.Tensor,
    length_per_seq: int,
    repeat: int,
) -> SimInstruction:
    return SimInstruction(
        opname="mergesort4",
        args={"length_per_seq": length_per_seq, "repeat": repeat},
        tensors={"dst": dst, "src": src},
        tensor_dtypes={"dst": "float", "src": "float"},
    )


def _is_descending(values: torch.Tensor) -> bool:
    if int(values.numel()) <= 1:
        return True
    return not bool(torch.any(values[:-1] < values[1:]).item())


def _build_valid_src(length_per_seq: int, repeat: int) -> torch.Tensor:
    out = torch.empty((repeat * 8 * length_per_seq,), dtype=torch.float32)
    elems_per_repeat = 8 * length_per_seq
    even_len = 4 * length_per_seq
    for rep in range(repeat):
        even_parts = []
        for split_idx in range(4):
            base = 10000.0 * rep + 100.0 * (split_idx + 1)
            seq = base - torch.arange(length_per_seq, dtype=torch.float32)
            even_parts.append(seq)
        even = torch.cat(even_parts)
        odd = torch.arange(even_len, dtype=torch.float32) + (rep + 1) * 0.01
        block = torch.empty((elems_per_repeat,), dtype=torch.float32)
        block[0::2] = even
        block[1::2] = odd
        start = rep * elems_per_repeat
        out[start : start + elems_per_repeat] = block
    return out


def _expected_mergesort4(src: torch.Tensor, length_per_seq: int, repeat: int) -> torch.Tensor:
    out = torch.empty((repeat * 8 * length_per_seq,), dtype=torch.float32)
    elems_per_repeat = 8 * length_per_seq
    for rep in range(repeat):
        start = rep * elems_per_repeat
        block = src[start : start + elems_per_repeat].clone()
        even_val = block[0::2]
        odd_val = block[1::2]
        for split_idx in range(4):
            seq_start = split_idx * length_per_seq
            seq_end = seq_start + length_per_seq
            if not _is_descending(even_val[seq_start:seq_end]):
                raise ValueError("invalid source for expected helper: even_val split is not descending")
        arg = torch.argsort(even_val, descending=True)
        even_new = even_val[arg]
        odd_new = odd_val[arg]
        block_out = torch.empty_like(block)
        block_out[0::2] = even_new
        block_out[1::2] = odd_new
        out[start : start + elems_per_repeat] = block_out
    return out


def test_sim_vpipe_mergesort4_matches_reference_single_repeat() -> None:
    length_per_seq = 4
    repeat = 1
    src = _build_valid_src(length_per_seq, repeat)
    dst = torch.zeros((8 * length_per_seq,), dtype=torch.float32)

    pipe = VPipe(core_idx=0, call_micro_executor=lambda _: None)
    pipe.execute_instruction(_make_mergesort4_instruction(dst, src, length_per_seq, repeat))

    expected = _expected_mergesort4(src, length_per_seq, repeat)
    assert torch.equal(dst, expected)


def test_sim_vpipe_mergesort4_matches_reference_multi_repeat() -> None:
    length_per_seq = 8
    repeat = 2
    src = _build_valid_src(length_per_seq, repeat)
    dst = torch.zeros((repeat * 8 * length_per_seq,), dtype=torch.float32)

    pipe = VPipe(core_idx=0, call_micro_executor=lambda _: None)
    pipe.execute_instruction(_make_mergesort4_instruction(dst, src, length_per_seq, repeat))

    expected = _expected_mergesort4(src, length_per_seq, repeat)
    assert torch.equal(dst, expected)


def test_sim_vec_dispatches_mergesort4_to_vpipe_and_executes() -> None:
    length_per_seq = 4
    repeat = 2
    with _GlobalContextGuard():
        vec = Vec(
            core_idx=0,
            sub_block_idx=0,
            l1=torch.empty((256 * 1024,), dtype=torch.uint8),
            ub=torch.empty((256 * 1024,), dtype=torch.uint8),
        )
        dst_tensor = Tensor(DT.float, [1, repeat * 8 * length_per_seq], Position.UB, name="dst_ub")
        src_tensor = Tensor(DT.float, [1, repeat * 8 * length_per_seq], Position.UB, name="src_ub")
        src_view = _build_valid_src(length_per_seq, repeat)
        dst_view = torch.zeros((repeat * 8 * length_per_seq,), dtype=torch.float32)
        vec.buffer_views[src_tensor.name] = src_view
        vec.buffer_views[dst_tensor.name] = dst_view

        inst = Instruction(
            "mergesort4",
            dst=dst_tensor,
            src=src_tensor,
            length_per_seq=length_per_seq,
            repeat=repeat,
        )
        vec._execute_inst(inst)
        assert len(vec.v_pipe.instructions) == 1
        vec._execute_pipes()

        expected = _expected_mergesort4(src_view, length_per_seq, repeat)
        assert torch.equal(dst_view, expected)


def test_sim_vpipe_mergesort4_rejects_negative_repeat() -> None:
    pipe = VPipe(core_idx=0, call_micro_executor=lambda _: None)
    src = _build_valid_src(4, 1)
    dst = torch.zeros((32,), dtype=torch.float32)
    with pytest.raises(ValueError, match="repeat must be non-negative"):
        pipe.execute_instruction(_make_mergesort4_instruction(dst, src, 4, -1))


def test_sim_vpipe_mergesort4_rejects_non_positive_length() -> None:
    pipe = VPipe(core_idx=0, call_micro_executor=lambda _: None)
    src = _build_valid_src(4, 1)
    dst = torch.zeros((32,), dtype=torch.float32)
    with pytest.raises(ValueError, match="length_per_seq must be positive"):
        pipe.execute_instruction(_make_mergesort4_instruction(dst, src, 0, 1))


def test_sim_vpipe_mergesort4_rejects_non_descending_split() -> None:
    length_per_seq = 4
    repeat = 1
    src = _build_valid_src(length_per_seq, repeat)
    src[0] = -1.0
    src[2] = 5.0
    dst = torch.zeros((8 * length_per_seq,), dtype=torch.float32)

    pipe = VPipe(core_idx=0, call_micro_executor=lambda _: None)
    with pytest.raises(ValueError, match="requires descending even_val split"):
        pipe.execute_instruction(_make_mergesort4_instruction(dst, src, length_per_seq, repeat))


def test_sim_vpipe_mergesort4_rejects_small_views() -> None:
    length_per_seq = 4
    repeat = 1
    src = torch.zeros((8 * length_per_seq - 1,), dtype=torch.float32)
    dst = torch.zeros((8 * length_per_seq,), dtype=torch.float32)
    pipe = VPipe(core_idx=0, call_micro_executor=lambda _: None)
    with pytest.raises(MemoryError, match="source view is too small"):
        pipe.execute_instruction(_make_mergesort4_instruction(dst, src, length_per_seq, repeat))

    src = _build_valid_src(length_per_seq, repeat)
    dst = torch.zeros((8 * length_per_seq - 1,), dtype=torch.float32)
    with pytest.raises(MemoryError, match="destination view is too small"):
        pipe.execute_instruction(_make_mergesort4_instruction(dst, src, length_per_seq, repeat))
