import pytest
import torch

from easyasc.a5 import *
from easyasc.simulator.shared.layout_helpers import align16, encode_nd_to_nz


COLS = 128
ROWS = 16


def _make_vec_dump_kernel(filename: str, pipe: PipeType):
    pipe_name = str(pipe)
    sync_lines = ""
    if pipe_name == "S":
        sync_lines = (
            "        setflag(Pipe.MTE2, Pipe.S, 0)\n"
            "        waitflag(Pipe.MTE2, Pipe.S, 0)\n"
        )
    namespace = {}
    code = (
        "@kernel()\n"
        "def run_vec_dump(src: GMTensor, cols: Var):\n"
        "    ub = Tensor(DT.half, [1, cols], Position.UB)\n"
        "    with If(GetVecIdx() == 0):\n"
        "        ub <<= src[0:1, :]\n"
        f"{sync_lines}"
        f"        sim_dump_tensor(ub, {filename!r}, pipe=Pipe.{pipe_name})\n"
        "    return src\n"
    )
    exec(code, globals(), namespace)
    return namespace["run_vec_dump"]


def _make_cube_dump_kernel(filename: str, pipe: PipeType):
    pipe_name = str(pipe)
    namespace = {}
    code = (
        "@kernel()\n"
        "def run_cube_dump(src: GMTensor):\n"
        f"    l1 = Tensor(DT.half, [{ROWS}, {ROWS}], Position.L1)\n"
        "    with If(GetCubeIdx() == 0):\n"
        f"        l1 <<= src[0:{ROWS}, 0:{ROWS}]\n"
        f"        sim_dump_tensor(l1, {filename!r}, pipe=Pipe.{pipe_name})\n"
        "    return src\n"
    )
    exec(code, globals(), namespace)
    return namespace["run_cube_dump"]


def test_dump_tensor_rejects_invalid_tensor_type() -> None:
    with pytest.raises(TypeError, match="tensor must be Tensor"):
        sim_dump_tensor("bad", "dump.pt", Pipe.V)  # type: ignore[arg-type]


def test_dump_tensor_rejects_invalid_filename_type() -> None:
    tensor = Tensor(DT.half, [1, COLS], Position.UB)
    with pytest.raises(TypeError, match="filename must be str"):
        sim_dump_tensor(tensor, 123, Pipe.V)  # type: ignore[arg-type]


def test_dump_tensor_rejects_invalid_pipe_type() -> None:
    tensor = Tensor(DT.half, [1, COLS], Position.UB)
    with pytest.raises(TypeError, match="pipe must be PipeType"):
        sim_dump_tensor(tensor, "dump.pt", "V")  # type: ignore[arg-type]


def test_dump_tensor_rejects_pipe_all() -> None:
    tensor = Tensor(DT.half, [1, COLS], Position.UB)
    with pytest.raises(ValueError, match="Pipe.ALL"):
        sim_dump_tensor(tensor, "dump.pt", Pipe.ALL)


def test_sim_dump_tensor_vec_pipe_dispatch(tmp_path) -> None:
    dump_file = tmp_path / "vec_pipe_dump.pt"
    src = torch.arange(COLS, dtype=torch.float16).reshape(1, COLS)
    fn = _make_vec_dump_kernel(str(dump_file), Pipe.MTE3)
    op = OpExec(fn, "test_sim_dump_tensor_vec_pipe_dispatch", simulator=True)
    out = op(src, COLS)
    if not torch.equal(out, src):
        diff = torch.max(torch.abs(out - src)).item()
        raise AssertionError(f"vec sim_dump_tensor changed output unexpectedly, max_abs_diff={diff}")
    if not dump_file.exists():
        raise AssertionError(f"vec dump file not created: {dump_file}")

    dumped = torch.load(dump_file)
    expected = src.contiguous().view(-1).detach().clone()
    if not isinstance(dumped, torch.Tensor):
        raise AssertionError(f"vec dump payload must be torch.Tensor, got: {type(dumped)}")
    if not torch.equal(dumped, expected):
        diff = torch.max(torch.abs(dumped.to(torch.float32) - expected.to(torch.float32))).item()
        raise AssertionError(f"vec dump payload mismatch, max_abs_diff={diff}")


def test_sim_dump_tensor_cube_pipe_dispatch(tmp_path) -> None:
    dump_file = tmp_path / "cube_pipe_dump.pt"
    src = torch.arange(ROWS * ROWS, dtype=torch.float16).reshape(ROWS, ROWS)
    fn = _make_cube_dump_kernel(str(dump_file), Pipe.MTE1)
    op = OpExec(fn, "test_sim_dump_tensor_cube_pipe_dispatch", simulator=True)
    out = op(src)
    if not torch.equal(out, src):
        diff = torch.max(torch.abs(out - src)).item()
        raise AssertionError(f"cube sim_dump_tensor changed output unexpectedly, max_abs_diff={diff}")
    if not dump_file.exists():
        raise AssertionError(f"cube dump file not created: {dump_file}")

    dumped = torch.load(dump_file)
    expected = torch.zeros((ROWS * ROWS,), dtype=torch.float16)
    encode_nd_to_nz(
        src.contiguous(),
        expected,
        m_rows=ROWS,
        n_cols=ROWS,
        dst_stride_m=align16(ROWS),
        c0=16,
    )
    if not isinstance(dumped, torch.Tensor):
        raise AssertionError(f"cube dump payload must be torch.Tensor, got: {type(dumped)}")
    if not torch.equal(dumped, expected):
        diff = torch.max(torch.abs(dumped.to(torch.float32) - expected.to(torch.float32))).item()
        raise AssertionError(f"cube dump payload mismatch, max_abs_diff={diff}")


def test_sim_dump_tensor_pipe_s_main_loop(tmp_path) -> None:
    dump_file = tmp_path / "vec_pipe_s_dump.pt"
    src = torch.arange(COLS, dtype=torch.float16).reshape(1, COLS)
    fn = _make_vec_dump_kernel(str(dump_file), Pipe.S)
    op = OpExec(fn, "test_sim_dump_tensor_pipe_s_main_loop", simulator=True)
    op(src, COLS)
    if not dump_file.exists():
        raise AssertionError(f"pipe=S dump file not created: {dump_file}")

    dumped = torch.load(dump_file)
    expected = src.contiguous().view(-1).detach().clone()
    if not isinstance(dumped, torch.Tensor):
        raise AssertionError(f"pipe=S dump payload must be torch.Tensor, got: {type(dumped)}")
    if not torch.equal(dumped, expected):
        diff = torch.max(torch.abs(dumped.to(torch.float32) - expected.to(torch.float32))).item()
        raise AssertionError(f"pipe=S dump payload mismatch, max_abs_diff={diff}")


def test_dump_tensor_codegen_is_noop(tmp_path) -> None:
    prefix = tmp_path / "dump_tensor_codegen"
    fn = _make_vec_dump_kernel(str(tmp_path / "unused.pt"), Pipe.S)
    src = GMTensor(DT.half, [1, COLS])
    fn(src, Var(COLS))
    fn.dump_asc(str(prefix))

    cube_code = (tmp_path / "dump_tensor_codegen_cube.h").read_text(encoding="utf-8")
    vec_code = (tmp_path / "dump_tensor_codegen_vec.h").read_text(encoding="utf-8")
    for code in (cube_code, vec_code):
        if "Untranslated instructions" in code:
            raise AssertionError("sim_dump_tensor should not appear as untranslated instruction in codegen output")
        if "sim_dump_tensor" in code:
            raise AssertionError("sim_dump_tensor should not emit codegen output")
