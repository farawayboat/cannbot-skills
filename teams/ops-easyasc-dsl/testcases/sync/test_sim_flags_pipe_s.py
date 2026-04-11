import pytest
import torch

from easyasc.a5 import *
from easyasc.parser.asc import translate_split


@kernel()
def run_waitflag_mainloop_vec(src: GMTensor):
    setflag(Pipe.V, Pipe.S, 1)
    waitflag(Pipe.V, Pipe.S, 1)
    return src


@kernel()
def run_waitflag_mainloop_vec_deadlock(src: GMTensor):
    waitflag(Pipe.V, Pipe.S, 2)
    return src


@kernel()
def run_waitflag_mainloop_cube(src: GMTensor):
    setflag(Pipe.M, Pipe.S, 3)
    waitflag(Pipe.M, Pipe.S, 3)
    return src


def test_sim_waitflag_pipe_s_on_vec_main_loop() -> None:
    src = torch.randn((1, 16), dtype=torch.float16)
    op = OpExec(
        run_waitflag_mainloop_vec,
        "test_sim_waitflag_pipe_s_on_vec_main_loop",
        simulator=True,
    )
    out = op(src)
    if not torch.equal(out, src):
        diff = torch.max(torch.abs(out - src)).item()
        raise AssertionError(f"vec waitflag(dst=Pipe.S) changed tensor unexpectedly, max_abs_diff={diff}")


def test_sim_waitflag_pipe_s_deadlock_without_set() -> None:
    src = torch.zeros((1, 16), dtype=torch.float16)
    op = OpExec(
        run_waitflag_mainloop_vec_deadlock,
        "test_sim_waitflag_pipe_s_deadlock_without_set",
        simulator=True,
    )
    with pytest.raises(RuntimeError, match="deadlock while waiting waitflag on main loop"):
        op(src)


def test_sim_waitflag_pipe_s_on_cube_main_loop() -> None:
    src = torch.randn((1, 16), dtype=torch.float16)
    op = OpExec(
        run_waitflag_mainloop_cube,
        "test_sim_waitflag_pipe_s_on_cube_main_loop",
        simulator=True,
    )
    out = op(src)
    if not torch.equal(out, src):
        diff = torch.max(torch.abs(out - src)).item()
        raise AssertionError(f"cube waitflag(dst=Pipe.S) changed tensor unexpectedly, max_abs_diff={diff}")


def test_setflag_rejects_pipe_s_source() -> None:
    with pytest.raises(ValueError, match="source pipe cannot be Pipe.S"):
        setflag(Pipe.S, Pipe.V, 0)


def test_waitflag_rejects_pipe_s_source() -> None:
    with pytest.raises(ValueError, match="source pipe cannot be Pipe.S"):
        waitflag(Pipe.S, Pipe.V, 0)


def test_setflag_rejects_pipe_all_source() -> None:
    with pytest.raises(ValueError, match="source pipe cannot be Pipe.ALL"):
        setflag(Pipe.ALL, Pipe.V, 0)


def test_setflag_rejects_pipe_all_destination() -> None:
    with pytest.raises(ValueError, match="destination pipe cannot be Pipe.ALL"):
        setflag(Pipe.V, Pipe.ALL, 0)


def test_waitflag_rejects_pipe_all_source() -> None:
    with pytest.raises(ValueError, match="source pipe cannot be Pipe.ALL"):
        waitflag(Pipe.ALL, Pipe.V, 0)


def test_waitflag_rejects_pipe_all_destination() -> None:
    with pytest.raises(ValueError, match="destination pipe cannot be Pipe.ALL"):
        waitflag(Pipe.V, Pipe.ALL, 0)


def test_setflag_rejects_event_id_out_of_range_int() -> None:
    with pytest.raises(ValueError, match="event_id must be in range \\[0, 7\\]"):
        setflag(Pipe.V, Pipe.S, 8)


def test_setflag_rejects_event_id_out_of_range_var() -> None:
    with pytest.raises(ValueError, match="event_id must be in range \\[0, 7\\]"):
        setflag(Pipe.V, Pipe.S, Var(8))


def test_waitflag_rejects_event_id_out_of_range_int() -> None:
    with pytest.raises(ValueError, match="event_id must be in range \\[0, 7\\]"):
        waitflag(Pipe.V, Pipe.S, 8)


def test_waitflag_rejects_event_id_out_of_range_var() -> None:
    with pytest.raises(ValueError, match="event_id must be in range \\[0, 7\\]"):
        waitflag(Pipe.V, Pipe.S, Var(8))


def test_setflag_waitflag_codegen_uses_snake_case_function_form() -> None:
    src = GMTensor(DT.half, [1, 16], name="src")
    run_waitflag_mainloop_vec(src)

    cube_code, vec_code = translate_split(
        run_waitflag_mainloop_vec.instructions,
        "run_waitflag_mainloop_vec_codegen",
    )
    generated = cube_code + vec_code
    assert "set_flag(PIPE_V, PIPE_S, 1);" in generated
    assert "wait_flag(PIPE_V, PIPE_S, 1);" in generated
    assert "SetFlag<" not in generated
    assert "WaitFlag<" not in generated
