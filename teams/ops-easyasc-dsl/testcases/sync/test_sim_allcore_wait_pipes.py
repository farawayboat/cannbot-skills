import pytest
import torch

from easyasc.a5 import *


def _make_allcube_kernel(wait_pipe: PipeType, ready_pipe: PipeType, emit_ready: bool):
    wait_name = str(wait_pipe)
    ready_name = str(ready_pipe)
    emit_literal = "True" if emit_ready else "False"
    namespace = {}
    code = (
        "@kernel()\n"
        "def run_allcube(src: GMTensor):\n"
        f"    if {emit_literal}:\n"
        f"        allcube_ready(flag_id=1, pipe=Pipe.{ready_name})\n"
        f"    allcube_wait(flag_id=1, pipe=Pipe.{wait_name})\n"
        "    return src\n"
    )
    exec(code, globals(), namespace)
    return namespace["run_allcube"]


def _make_allvec_kernel(wait_pipe: PipeType, ready_pipe: PipeType, emit_ready: bool):
    wait_name = str(wait_pipe)
    ready_name = str(ready_pipe)
    emit_literal = "True" if emit_ready else "False"
    namespace = {}
    code = (
        "@kernel()\n"
        "def run_allvec(src: GMTensor):\n"
        f"    if {emit_literal}:\n"
        f"        allvec_ready(flag_id=2, pipe=Pipe.{ready_name})\n"
        f"    allvec_wait(flag_id=2, pipe=Pipe.{wait_name})\n"
        "    return src\n"
    )
    exec(code, globals(), namespace)
    return namespace["run_allvec"]


def test_sim_allcube_wait_main_loop_with_ready() -> None:
    src = torch.zeros((1, 16), dtype=torch.float16)
    fn = _make_allcube_kernel(wait_pipe=Pipe.S, ready_pipe=Pipe.FIX, emit_ready=True)
    op = OpExec(fn, "test_sim_allcube_wait_main_loop_with_ready", simulator=True)
    out = op(src)
    if not torch.equal(out, src):
        raise AssertionError("allcube_wait main-loop path changed tensor unexpectedly")


def test_sim_allcube_wait_pipe_queue_with_ready() -> None:
    src = torch.zeros((1, 16), dtype=torch.float16)
    fn = _make_allcube_kernel(wait_pipe=Pipe.MTE2, ready_pipe=Pipe.FIX, emit_ready=True)
    op = OpExec(fn, "test_sim_allcube_wait_pipe_queue_with_ready", simulator=True)
    out = op(src)
    if not torch.equal(out, src):
        raise AssertionError("allcube_wait pipe-queue path changed tensor unexpectedly")


def test_sim_allcube_wait_deadlock_without_ready() -> None:
    src = torch.zeros((1, 16), dtype=torch.float16)
    fn = _make_allcube_kernel(wait_pipe=Pipe.S, ready_pipe=Pipe.FIX, emit_ready=False)
    op = OpExec(fn, "test_sim_allcube_wait_deadlock_without_ready", simulator=True)
    with pytest.raises(RuntimeError, match="deadlock.*allcube_wait|allcube_wait.*deadlock|deadlock"):
        op(src)


def test_allcube_wait_rejects_invalid_wait_pipe_on_cube_side() -> None:
    src = torch.zeros((1, 16), dtype=torch.float16)
    fn = _make_allcube_kernel(wait_pipe=Pipe.V, ready_pipe=Pipe.FIX, emit_ready=True)
    op = OpExec(fn, "test_allcube_wait_rejects_invalid_wait_pipe_on_cube_side", simulator=True)
    with pytest.raises(ValueError, match="unsupported pipe"):
        op(src)


def test_sim_allvec_wait_main_loop_with_ready() -> None:
    src = torch.zeros((1, 16), dtype=torch.float16)
    fn = _make_allvec_kernel(wait_pipe=Pipe.S, ready_pipe=Pipe.MTE3, emit_ready=True)
    op = OpExec(fn, "test_sim_allvec_wait_main_loop_with_ready", simulator=True)
    out = op(src)
    if not torch.equal(out, src):
        raise AssertionError("allvec_wait main-loop path changed tensor unexpectedly")


def test_sim_allvec_wait_pipe_queue_with_ready() -> None:
    src = torch.zeros((1, 16), dtype=torch.float16)
    fn = _make_allvec_kernel(wait_pipe=Pipe.MTE2, ready_pipe=Pipe.MTE3, emit_ready=True)
    op = OpExec(fn, "test_sim_allvec_wait_pipe_queue_with_ready", simulator=True)
    out = op(src)
    if not torch.equal(out, src):
        raise AssertionError("allvec_wait pipe-queue path changed tensor unexpectedly")


def test_sim_allvec_wait_deadlock_without_ready() -> None:
    src = torch.zeros((1, 16), dtype=torch.float16)
    fn = _make_allvec_kernel(wait_pipe=Pipe.S, ready_pipe=Pipe.MTE3, emit_ready=False)
    op = OpExec(fn, "test_sim_allvec_wait_deadlock_without_ready", simulator=True)
    with pytest.raises(RuntimeError, match="deadlock.*allvec_wait|allvec_wait.*deadlock|deadlock"):
        op(src)


def test_allvec_wait_rejects_invalid_wait_pipe_on_vec_side() -> None:
    src = torch.zeros((1, 16), dtype=torch.float16)
    fn = _make_allvec_kernel(wait_pipe=Pipe.M, ready_pipe=Pipe.MTE3, emit_ready=True)
    op = OpExec(fn, "test_allvec_wait_rejects_invalid_wait_pipe_on_vec_side", simulator=True)
    with pytest.raises(ValueError, match="unsupported pipe"):
        op(src)


@kernel()
def _barrier_all_mainloop_vec(src: GMTensor, dst: GMTensor):
    ub = Tensor(DT.half, [1, 16], Position.UB)
    seed = Var(0.0, DT.half)
    val = Var(0.0, DT.half)
    one = Var(1.0, DT.half)
    seed.set_value_to(ub)
    ub <<= src
    bar_all()
    val.get_value_from(ub)
    val += one
    val.set_value_to(ub)
    dst <<= ub
    return dst


def test_sim_barrier_all_waits_in_main_loop() -> None:
    src = torch.arange(16, dtype=torch.float16).reshape(1, 16)
    dst = torch.zeros((1, 16), dtype=torch.float16)

    op = OpExec(
        _barrier_all_mainloop_vec,
        "test_sim_barrier_all_waits_in_main_loop",
        simulator=True,
    )
    out = op(src, dst)

    expected = src.clone()
    expected[0, 0] = expected[0, 0] + 1
    if not torch.equal(out, expected):
        diff = torch.max(torch.abs(out - expected)).item()
        raise AssertionError(f"barrier(Pipe.ALL) did not wait queued pipe work in main loop, max_abs_diff={diff}")
