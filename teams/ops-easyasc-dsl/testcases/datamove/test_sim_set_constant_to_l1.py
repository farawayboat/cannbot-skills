import pytest
import torch

from easyasc import globvars
from easyasc.a5 import *
from easyasc.simulator.cube import Cube
from easyasc.simulator.pipe_base import SimInstruction
from easyasc.simulator.pipe_mte2 import MTE2Pipe
from easyasc.utils.instruction import Instruction


ROWS = 16
COLS = 16
C0_HALF = 16


class _KernelStub:
    def __init__(self) -> None:
        self.instructions = []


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


def _make_sim_kernel(filename: str, n_blocks):
    namespace = {}
    code = (
        "@kernel()\n"
        "def run_set_constant(src: GMTensor):\n"
        f"    l1 = Tensor(DT.half, [{ROWS}, {COLS}], Position.L1)\n"
        "    with If(GetCubeIdx() == 0):\n"
        f"        l1 <<= src[0:{ROWS}, 0:{COLS}]\n"
        f"        set_constant_to_l1(l1, 7.0, {repr(n_blocks)})\n"
        f"        sim_dump_tensor(l1, {filename!r}, pipe=Pipe.MTE2)\n"
        "    return src\n"
    )
    exec(code, globals(), namespace)
    return namespace["run_set_constant"]


@kernel()
def _codegen_kernel(src: GMTensor):
    l1 = Tensor(DT.half, [ROWS, COLS], Position.L1)
    l1 <<= src[0:ROWS, 0:COLS]
    set_constant_to_l1(l1, 1.0, None)
    return src


def test_set_constant_to_l1_rejects_invalid_tensor_type() -> None:
    with pytest.raises(TypeError, match="tensor must be Tensor"):
        set_constant_to_l1("bad", 1.0, 1)  # type: ignore[arg-type]


def test_set_constant_to_l1_rejects_non_l1_tensor() -> None:
    tensor = Tensor(DT.half, [ROWS, COLS], Position.UB)
    with pytest.raises(ValueError, match="L1 position"):
        set_constant_to_l1(tensor, 1.0, 1)


def test_set_constant_to_l1_rejects_val_dtype_mismatch() -> None:
    half_tensor = Tensor(DT.half, [ROWS, COLS], Position.L1)
    with pytest.raises(TypeError, match="float scalar"):
        set_constant_to_l1(half_tensor, 1, 1)
    int_tensor = Tensor(DT.int, [ROWS, COLS], Position.L1)
    with pytest.raises(TypeError, match="int scalar"):
        set_constant_to_l1(int_tensor, 1.0, 1)


def test_set_constant_to_l1_rejects_invalid_n_blocks_type() -> None:
    tensor = Tensor(DT.half, [ROWS, COLS], Position.L1)
    with pytest.raises(TypeError, match="n_blocks must be Var or int"):
        set_constant_to_l1(tensor, 1.0, 1.5)  # type: ignore[arg-type]


def test_set_constant_to_l1_rejects_non_zero_tensor_offset() -> None:
    tensor = Tensor(DT.half, [ROWS, COLS], Position.L1)
    tensor.offset = [1, 0]
    with pytest.raises(ValueError, match="offset must be 0"):
        set_constant_to_l1(tensor, 1.0, 1)


def test_set_constant_to_l1_infers_n_blocks_when_none() -> None:
    with _GlobalContextGuard():
        kernel_stub = _KernelStub()
        globvars.active_kernel = kernel_stub
        tensor = Tensor(DT.half, [ROWS, COLS], Position.L1)
        set_constant_to_l1(tensor, 1.0, None)
        assert len(kernel_stub.instructions) >= 2
        inst = kernel_stub.instructions[-1]
        assert inst.opname == "set_constant_to_l1"
        assert inst.kwargs["n_blocks"] == ROWS * COLS // C0_HALF


def test_sim_mte2_set_constant_to_l1_executes_fill() -> None:
    tensor = torch.arange(ROWS * COLS, dtype=torch.float16).reshape(-1)
    inst = SimInstruction(
        opname="set_constant_to_l1",
        args={"val": 5.0, "n_blocks": 2},
        tensors={"tensor": tensor},
    )
    pipe = MTE2Pipe(core_idx=0)
    pipe.execute_instruction(inst)

    expected = torch.arange(ROWS * COLS, dtype=torch.float16).reshape(-1)
    expected[: 2 * C0_HALF] = 5.0
    assert torch.equal(tensor, expected)


def test_sim_cube_dispatches_set_constant_to_l1_to_mte2() -> None:
    with _GlobalContextGuard():
        cube = Cube(
            core_idx=0,
            core_num=1,
            l1=torch.empty((256 * 1024,), dtype=torch.uint8),
            l0a=torch.empty((64 * 1024,), dtype=torch.uint8),
            l0b=torch.empty((64 * 1024,), dtype=torch.uint8),
            l0c=torch.empty((64 * 1024,), dtype=torch.uint8),
            ub1=torch.empty((64 * 1024,), dtype=torch.uint8),
            ub2=torch.empty((64 * 1024,), dtype=torch.uint8),
        )
        tensor = Tensor(DT.half, [ROWS, COLS], Position.L1, name="dst_l1")
        view = torch.arange(ROWS * COLS, dtype=torch.float16).reshape(-1).clone()
        cube.buffer_views[tensor.name] = view

        inst = Instruction("set_constant_to_l1", tensor=tensor, val=3.0, n_blocks=2)
        cube._execute_inst(inst)
        assert len(cube.mte2_pipe.instructions) == 1

        cube._execute_pipes()
        expected = torch.arange(ROWS * COLS, dtype=torch.float16).reshape(-1)
        expected[: 2 * C0_HALF] = 3.0
        assert torch.equal(view, expected)


def test_sim_set_constant_to_l1_pipe_mte2_end_to_end(tmp_path) -> None:
    dump_file = tmp_path / "set_constant_partial.pt"
    src = torch.arange(ROWS * COLS, dtype=torch.float16).reshape(ROWS, COLS)
    fn = _make_sim_kernel(str(dump_file), 4)
    op = OpExec(fn, "test_sim_set_constant_to_l1_pipe_mte2_end_to_end", simulator=True)
    out = op(src)
    assert torch.equal(out, src)
    assert dump_file.exists()

    dumped = torch.load(dump_file)
    expected = src.contiguous().view(-1).detach().clone()
    expected[: 4 * C0_HALF] = 7.0
    assert isinstance(dumped, torch.Tensor)
    assert torch.equal(dumped, expected)


def test_sim_set_constant_to_l1_infers_n_blocks_end_to_end(tmp_path) -> None:
    dump_file = tmp_path / "set_constant_full.pt"
    src = torch.arange(ROWS * COLS, dtype=torch.float16).reshape(ROWS, COLS)
    fn = _make_sim_kernel(str(dump_file), None)
    op = OpExec(fn, "test_sim_set_constant_to_l1_infers_n_blocks_end_to_end", simulator=True)
    out = op(src)
    assert torch.equal(out, src)
    assert dump_file.exists()

    dumped = torch.load(dump_file)
    expected = torch.full((ROWS * COLS,), 7.0, dtype=torch.float16)
    assert isinstance(dumped, torch.Tensor)
    assert torch.equal(dumped, expected)


def test_set_constant_to_l1_codegen_emits_init_const_value(tmp_path) -> None:
    prefix = tmp_path / "set_constant_to_l1_codegen"
    src = GMTensor(DT.half, [ROWS, COLS])
    _codegen_kernel(src)
    _codegen_kernel.dump_asc(str(prefix))

    cube_code = (tmp_path / "set_constant_to_l1_codegen_cube.h").read_text(encoding="utf-8")
    vec_code = (tmp_path / "set_constant_to_l1_codegen_vec.h").read_text(encoding="utf-8")
    assert "InitConstValue(" in cube_code
    assert ", 0, 1.0}" in cube_code and "16" in cube_code
    assert "set_constant_to_l1" not in cube_code
    assert "Untranslated instructions" not in cube_code
    assert "set_constant_to_l1" not in vec_code
