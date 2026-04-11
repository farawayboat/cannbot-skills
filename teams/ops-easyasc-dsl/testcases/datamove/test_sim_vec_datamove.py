import torch

from easyasc import globvars
from easyasc.a5 import DT, Position
from easyasc.simulator.pipe_base import SimInstruction
from easyasc.simulator.pipe_v import VPipe
from easyasc.simulator.vec import Vec
from easyasc.utils.Tensor import Tensor
from easyasc.utils.instruction import Instruction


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


def test_sim_vpipe_ub_to_ub_copies_bursts_with_stride() -> None:
    src = torch.arange(48, dtype=torch.float32).contiguous()
    dst = torch.full((48,), -1.0, dtype=torch.float32).contiguous()

    pipe = VPipe(core_idx=0, call_micro_executor=lambda instruction: None)
    inst = SimInstruction(
        opname="ub_to_ub",
        args={
            "n_burst": 2,
            "burst_len": 2,
            "src_stride": 1,
            "dst_stride": 0,
        },
        tensors={
            "dst": _linear_view_from_pointer(dst),
            "src": _linear_view_from_pointer(src),
        },
        tensor_dtypes={"dst": "float", "src": "float"},
    )
    pipe.execute_instruction(inst)

    expected = torch.full((48,), -1.0, dtype=torch.float32)
    expected[0:16] = src[0:16]
    expected[16:32] = src[24:40]
    torch.testing.assert_close(dst, expected, rtol=0.0, atol=0.0)


def test_sim_vec_dispatches_ub_to_ub_to_v_pipe() -> None:
    with _GlobalContextGuard():
        vec = Vec(
            core_idx=0,
            core_num=1,
            sub_block_idx=0,
            l1=torch.empty((256 * 1024,), dtype=torch.uint8),
            ub=torch.empty((256 * 1024,), dtype=torch.uint8),
        )
        src = Tensor(DT.float, [2, 16], Position.UB, name="src_ub")
        dst = Tensor(DT.float, [2, 16], Position.UB, name="dst_ub")
        src_view = torch.arange(32, dtype=torch.float32).contiguous()
        dst_view = torch.zeros((32,), dtype=torch.float32).contiguous()
        vec.buffer_views[src.name] = _linear_view_from_pointer(src_view)
        vec.buffer_views[dst.name] = _linear_view_from_pointer(dst_view)

        vec._execute_inst(
            Instruction(
                "ub_to_ub",
                dst=dst,
                src=src,
                n_burst=2,
                burst_len=2,
                src_stride=0,
                dst_stride=0,
            )
        )

        assert len(vec.v_pipe.instructions) == 1
        queued = vec.v_pipe.instructions[0]
        assert queued.opname == "ub_to_ub"

        vec._execute_pipes()
        torch.testing.assert_close(dst_view, src_view, rtol=0.0, atol=0.0)
