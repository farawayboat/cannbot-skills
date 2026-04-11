import pytest
import torch

from easyasc import globvars
from easyasc.a5 import DT, Position
from easyasc.simulator.pipe_base import SimInstruction
from easyasc.simulator.pipe_fix import FIXPipe
from easyasc.simulator.pipe_mte3 import MTE3Pipe
from easyasc.simulator.vec import Vec
from easyasc.utils.Tensor import GMTensor, Tensor
from easyasc.utils.instruction import Instruction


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
    if m_src <= 0:
        raise ValueError(f"m_src must be positive, got: {m_src}")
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
    return panel.reshape(-1).contiguous()


def _apply_mode(dst: torch.Tensor, src: torch.Tensor, mode: str) -> torch.Tensor:
    if mode == "add":
        return dst + src
    if mode == "max":
        return torch.maximum(dst, src)
    if mode == "min":
        return torch.minimum(dst, src)
    raise ValueError(f"unsupported mode: {mode}")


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


@pytest.mark.parametrize("mode", ["add", "max", "min"])
def test_sim_fix_l0c_to_gm_nz2nd_atomic_modes(mode: str) -> None:
    m = 4
    n = 7
    n_dst = 9
    m_src = 8
    logical = torch.linspace(-8.0, 8.0, steps=m * n, dtype=torch.float32).reshape(m, n)
    src_nz = _encode_nd_to_l0c_nz(logical, m_src=m_src)
    dst = torch.linspace(-3.0, 3.0, steps=m * n_dst, dtype=torch.float32).reshape(m, n_dst).contiguous()
    dst_before = dst.clone()

    pipe = FIXPipe(core_idx=0)
    inst = SimInstruction(
        opname="l0c_to_gm_nz2nd",
        args={"M": m, "N": n, "N_dst": n_dst, "M_src": m_src},
        tensors={
            "dst": _linear_view_from_pointer(dst),
            "src": _linear_view_from_pointer(src_nz),
        },
        tensor_dtypes={"dst": "float", "src": "float"},
        atomic_enabled=True,
        atomic_dtype="float",
        atomic_mode=mode,
    )
    pipe.execute_instruction(inst)

    expected = dst_before.clone()
    expected[:, :n] = _apply_mode(dst_before[:, :n], logical, mode)
    torch.testing.assert_close(dst, expected, rtol=0.0, atol=0.0, equal_nan=True)


@pytest.mark.parametrize("mode", ["max", "min"])
def test_sim_fix_l0c_to_gm_nz2nd_atomic_nan_propagates(mode: str) -> None:
    m = 2
    n = 5
    n_dst = 6
    m_src = 4
    logical = torch.tensor(
        [
            [float("nan"), 1.0, 2.0, 3.0, 4.0],
            [5.0, 6.0, 7.0, float("nan"), 9.0],
        ],
        dtype=torch.float32,
    )
    src_nz = _encode_nd_to_l0c_nz(logical, m_src=m_src)
    dst = torch.tensor(
        [
            [1.0, float("nan"), -1.0, 8.0, 2.0, 10.0],
            [4.0, 3.0, float("nan"), 0.0, -2.0, 11.0],
        ],
        dtype=torch.float32,
    ).contiguous()
    dst_before = dst.clone()

    pipe = FIXPipe(core_idx=0)
    inst = SimInstruction(
        opname="l0c_to_gm_nz2nd",
        args={"M": m, "N": n, "N_dst": n_dst, "M_src": m_src},
        tensors={
            "dst": _linear_view_from_pointer(dst),
            "src": _linear_view_from_pointer(src_nz),
        },
        tensor_dtypes={"dst": "float", "src": "float"},
        atomic_enabled=True,
        atomic_dtype="float",
        atomic_mode=mode,
    )
    pipe.execute_instruction(inst)

    expected = dst_before.clone()
    expected[:, :n] = _apply_mode(dst_before[:, :n], logical, mode)
    torch.testing.assert_close(dst, expected, rtol=0.0, atol=0.0, equal_nan=True)


def test_sim_fix_l0c_to_gm_nz2nd_atomic_defaults_to_add_when_mode_missing() -> None:
    m = 2
    n = 4
    n_dst = 4
    m_src = 4
    logical = torch.arange(m * n, dtype=torch.float32).reshape(m, n)
    src_nz = _encode_nd_to_l0c_nz(logical, m_src=m_src)
    dst = torch.full((m, n_dst), 2.0, dtype=torch.float32).contiguous()

    pipe = FIXPipe(core_idx=0)
    inst = SimInstruction(
        opname="l0c_to_gm_nz2nd",
        args={"M": m, "N": n, "N_dst": n_dst, "M_src": m_src},
        tensors={
            "dst": _linear_view_from_pointer(dst),
            "src": _linear_view_from_pointer(src_nz),
        },
        tensor_dtypes={"dst": "float", "src": "float"},
        atomic_enabled=True,
        atomic_dtype="float",
    )
    pipe.execute_instruction(inst)

    expected = torch.full((m, n_dst), 2.0, dtype=torch.float32)
    expected[:, :n] += logical
    torch.testing.assert_close(dst, expected, rtol=0.0, atol=0.0)


def test_sim_fix_l0c_to_gm_nz2nd_relu() -> None:
    m = 4
    n = 7
    n_dst = 9
    m_src = 8
    logical = torch.linspace(-8.0, 8.0, steps=m * n, dtype=torch.float32).reshape(m, n)
    src_nz = _encode_nd_to_l0c_nz(logical, m_src=m_src)
    dst = torch.full((m, n_dst), -99.0, dtype=torch.float16).contiguous()

    pipe = FIXPipe(core_idx=0)
    inst = SimInstruction(
        opname="l0c_to_gm_nz2nd",
        args={"M": m, "N": n, "N_dst": n_dst, "M_src": m_src, "relu": True},
        tensors={
            "dst": _linear_view_from_pointer(dst),
            "src": _linear_view_from_pointer(src_nz),
        },
    )
    pipe.execute_instruction(inst)

    expected = torch.full((m, n_dst), -99.0, dtype=torch.float16)
    expected[:, :n] = torch.clamp(logical, min=0).to(torch.float16)
    torch.testing.assert_close(dst, expected, rtol=0.0, atol=0.0)


@pytest.mark.parametrize("mode", ["add", "max", "min"])
def test_sim_mte3_ub_to_gm_pad_atomic_modes(mode: str) -> None:
    n_burst = 1
    burst_len_byte = 16
    dst_stride_byte = 0
    src_stride = 0

    src = torch.tensor([1.0, -2.0, 3.0, 7.0, 100.0, 200.0], dtype=torch.float32).contiguous()
    dst = torch.tensor([5.0, -1.0, 4.0, -3.0, 9.0, 11.0], dtype=torch.float32).contiguous()
    dst_before = dst.clone()

    pipe = MTE3Pipe(core_idx=0)
    inst = SimInstruction(
        opname="ub_to_gm_pad",
        args={
            "n_burst": n_burst,
            "burst_len_byte": burst_len_byte,
            "dst_stride_byte": dst_stride_byte,
            "src_stride": src_stride,
        },
        tensors={
            "dst": _linear_view_from_pointer(dst),
            "src": _linear_view_from_pointer(src),
        },
        tensor_dtypes={"dst": "float", "src": "float"},
        atomic_enabled=True,
        atomic_dtype="float",
        atomic_mode=mode,
    )
    pipe.execute_instruction(inst)

    elems = burst_len_byte // int(dst.element_size())
    expected = dst_before.clone()
    expected[:elems] = _apply_mode(dst_before[:elems], src[:elems], mode)
    torch.testing.assert_close(dst, expected, rtol=0.0, atol=0.0, equal_nan=True)


@pytest.mark.parametrize("mode", ["max", "min"])
def test_sim_mte3_ub_to_gm_pad_atomic_nan_propagates(mode: str) -> None:
    src = torch.tensor([float("nan"), 3.0, 1.0, 4.0], dtype=torch.float32).contiguous()
    dst = torch.tensor([2.0, float("nan"), 5.0, -1.0], dtype=torch.float32).contiguous()
    dst_before = dst.clone()

    pipe = MTE3Pipe(core_idx=0)
    inst = SimInstruction(
        opname="ub_to_gm_pad",
        args={
            "n_burst": 1,
            "burst_len_byte": 16,
            "dst_stride_byte": 0,
            "src_stride": 0,
        },
        tensors={
            "dst": _linear_view_from_pointer(dst),
            "src": _linear_view_from_pointer(src),
        },
        tensor_dtypes={"dst": "float", "src": "float"},
        atomic_enabled=True,
        atomic_dtype="float",
        atomic_mode=mode,
    )
    pipe.execute_instruction(inst)

    expected = _apply_mode(dst_before, src, mode)
    torch.testing.assert_close(dst, expected, rtol=0.0, atol=0.0, equal_nan=True)


def test_sim_mte3_ub_to_gm_pad_atomic_defaults_to_add_when_mode_missing() -> None:
    src = torch.tensor([1.0, 2.0, 3.0, 4.0], dtype=torch.float32).contiguous()
    dst = torch.tensor([10.0, 20.0, 30.0, 40.0], dtype=torch.float32).contiguous()

    pipe = MTE3Pipe(core_idx=0)
    inst = SimInstruction(
        opname="ub_to_gm_pad",
        args={
            "n_burst": 1,
            "burst_len_byte": 16,
            "dst_stride_byte": 0,
            "src_stride": 0,
        },
        tensors={
            "dst": _linear_view_from_pointer(dst),
            "src": _linear_view_from_pointer(src),
        },
        tensor_dtypes={"dst": "float", "src": "float"},
        atomic_enabled=True,
        atomic_dtype="float",
    )
    pipe.execute_instruction(inst)

    expected = torch.tensor([11.0, 22.0, 33.0, 44.0], dtype=torch.float32)
    torch.testing.assert_close(dst, expected, rtol=0.0, atol=0.0)


def test_sim_mte3_ub_to_gm_pad_atomic_rejects_unaligned_burst_len() -> None:
    src = torch.zeros((64,), dtype=torch.float32).contiguous()
    dst = torch.zeros((64,), dtype=torch.float32).contiguous()
    pipe = MTE3Pipe(core_idx=0)
    inst = SimInstruction(
        opname="ub_to_gm_pad",
        args={
            "n_burst": 1,
            "burst_len_byte": 6,
            "dst_stride_byte": 0,
            "src_stride": 0,
        },
        tensors={
            "dst": _linear_view_from_pointer(dst),
            "src": _linear_view_from_pointer(src),
        },
        atomic_enabled=True,
        atomic_mode="add",
    )
    with pytest.raises(ValueError, match="burst_len_byte aligned to element size"):
        pipe.execute_instruction(inst)


def test_sim_mte3_ub_to_gm_pad_atomic_rejects_unaligned_dst_stride() -> None:
    src = torch.zeros((64,), dtype=torch.float32).contiguous()
    dst = torch.zeros((64,), dtype=torch.float32).contiguous()
    pipe = MTE3Pipe(core_idx=0)
    inst = SimInstruction(
        opname="ub_to_gm_pad",
        args={
            "n_burst": 1,
            "burst_len_byte": 16,
            "dst_stride_byte": 2,
            "src_stride": 0,
        },
        tensors={
            "dst": _linear_view_from_pointer(dst),
            "src": _linear_view_from_pointer(src),
        },
        atomic_enabled=True,
        atomic_mode="add",
    )
    with pytest.raises(ValueError, match="dst_stride_byte aligned to element size"):
        pipe.execute_instruction(inst)


def test_sim_vec_dispatches_atomic_to_ub_to_gm_pad() -> None:
    with _GlobalContextGuard():
        vec = Vec(
            core_idx=0,
            core_num=1,
            sub_block_idx=0,
            l1=torch.empty((256 * 1024,), dtype=torch.uint8),
            ub=torch.empty((256 * 1024,), dtype=torch.uint8),
        )
        src = Tensor(DT.float, [1, 4], Position.UB, name="src_ub")
        dst = GMTensor(DT.float, [1, 4], name="dst_gm")
        src_view = torch.tensor([3.0, 8.0, -5.0, 1.0], dtype=torch.float32).contiguous()
        dst_view = torch.tensor([2.0, 2.0, 2.0, 2.0], dtype=torch.float32).contiguous()
        vec.buffer_views[src.name] = _linear_view_from_pointer(src_view)
        vec.gm_views[dst.name] = _linear_view_from_pointer(dst_view)

        vec._execute_inst(Instruction("atomic_max"))
        vec._execute_inst(Instruction("set_atomic_type", dtype=DT.float))
        vec._execute_inst(
            Instruction(
                "ub_to_gm_pad",
                dst=dst,
                src=src,
                n_burst=1,
                burst_len_byte=16,
                src_stride=0,
                dst_stride_byte=0,
            )
        )

        assert len(vec.mte3_pipe.instructions) == 1
        queued = vec.mte3_pipe.instructions[0]
        assert bool(queued.atomic_enabled) is True
        assert queued.atomic_mode == "max"
        assert queued.atomic_dtype == str(DT.float)

        vec._execute_pipes()
        expected = torch.tensor([3.0, 8.0, 2.0, 2.0], dtype=torch.float32)
        torch.testing.assert_close(dst_view, expected, rtol=0.0, atol=0.0)
