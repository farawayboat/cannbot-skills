import pytest
import torch

from easyasc.a5 import *


CUBE_TO_VEC_WAIT_PIPES = (Pipe.S, Pipe.MTE2, Pipe.V, Pipe.MTE3)
VEC_TO_CUBE_WAIT_PIPES = (Pipe.S, Pipe.MTE2, Pipe.MTE1, Pipe.M, Pipe.FIX)

CUBE_READY_PIPES = (Pipe.MTE2, Pipe.MTE1, Pipe.M, Pipe.FIX)
VEC_READY_PIPES = (Pipe.MTE2, Pipe.V, Pipe.MTE3)


def _make_cube_to_vec_kernel(wait_pipe: PipeType, ready_pipe: PipeType, emit_ready: bool):
    wait_name = str(wait_pipe)
    ready_name = str(ready_pipe)
    emit_literal = "True" if emit_ready else "False"
    namespace = {}
    code = (
        "@kernel()\n"
        "def run_cube_to_vec(src: GMTensor):\n"
        f"    if {emit_literal}:\n"
        f"        cube_ready(flag_id=3, pipe=Pipe.{ready_name})\n"
        f"    wait_cube(flag_id=3, pipe=Pipe.{wait_name})\n"
        "    return src\n"
    )
    exec(code, globals(), namespace)
    return namespace["run_cube_to_vec"]


def _make_vec_to_cube_kernel(wait_pipe: PipeType, ready_pipe: PipeType, emit_ready: bool):
    wait_name = str(wait_pipe)
    ready_name = str(ready_pipe)
    emit_literal = "True" if emit_ready else "False"
    namespace = {}
    code = (
        "@kernel()\n"
        "def run_vec_to_cube(src: GMTensor):\n"
        f"    if {emit_literal}:\n"
        f"        vec_ready(flag_id=5, pipe=Pipe.{ready_name})\n"
        f"    wait_vec(flag_id=5, pipe=Pipe.{wait_name})\n"
        "    return src\n"
    )
    exec(code, globals(), namespace)
    return namespace["run_vec_to_cube"]


@pytest.mark.parametrize("wait_pipe", CUBE_TO_VEC_WAIT_PIPES)
def test_sim_wait_cube_wait_pipes_with_ready(wait_pipe: PipeType) -> None:
    src = torch.zeros((1, 16), dtype=torch.float16)
    fn = _make_cube_to_vec_kernel(wait_pipe=wait_pipe, ready_pipe=Pipe.FIX, emit_ready=True)
    op = OpExec(fn, "test_sim_wait_cube_wait_pipes_with_ready", simulator=True)
    out = op(src)
    if not torch.equal(out, src):
        raise AssertionError(f"wait_cube with ready changed tensor unexpectedly for wait_pipe={wait_pipe}")


@pytest.mark.parametrize("wait_pipe", CUBE_TO_VEC_WAIT_PIPES)
def test_sim_wait_cube_wait_pipes_deadlock_without_ready(wait_pipe: PipeType) -> None:
    src = torch.zeros((1, 16), dtype=torch.float16)
    fn = _make_cube_to_vec_kernel(wait_pipe=wait_pipe, ready_pipe=Pipe.FIX, emit_ready=False)
    op = OpExec(fn, "test_sim_wait_cube_wait_pipes_deadlock_without_ready", simulator=True)
    with pytest.raises(RuntimeError, match="deadlock.*wait_cube|wait_cube.*deadlock|deadlock"):
        op(src)


@pytest.mark.parametrize("wait_pipe", VEC_TO_CUBE_WAIT_PIPES)
def test_sim_wait_vec_wait_pipes_with_ready(wait_pipe: PipeType) -> None:
    src = torch.zeros((1, 16), dtype=torch.float16)
    fn = _make_vec_to_cube_kernel(wait_pipe=wait_pipe, ready_pipe=Pipe.MTE3, emit_ready=True)
    op = OpExec(fn, "test_sim_wait_vec_wait_pipes_with_ready", simulator=True)
    out = op(src)
    if not torch.equal(out, src):
        raise AssertionError(f"wait_vec with ready changed tensor unexpectedly for wait_pipe={wait_pipe}")


@pytest.mark.parametrize("wait_pipe", VEC_TO_CUBE_WAIT_PIPES)
def test_sim_wait_vec_wait_pipes_deadlock_without_ready(wait_pipe: PipeType) -> None:
    src = torch.zeros((1, 16), dtype=torch.float16)
    fn = _make_vec_to_cube_kernel(wait_pipe=wait_pipe, ready_pipe=Pipe.MTE3, emit_ready=False)
    op = OpExec(fn, "test_sim_wait_vec_wait_pipes_deadlock_without_ready", simulator=True)
    with pytest.raises(RuntimeError, match="deadlock.*wait_vec|wait_vec.*deadlock|deadlock"):
        op(src)


@pytest.mark.parametrize("ready_pipe", CUBE_READY_PIPES)
def test_sim_cube_ready_pipe_variants(ready_pipe: PipeType) -> None:
    src = torch.zeros((1, 16), dtype=torch.float16)
    fn = _make_cube_to_vec_kernel(wait_pipe=Pipe.S, ready_pipe=ready_pipe, emit_ready=True)
    op = OpExec(fn, "test_sim_cube_ready_pipe_variants", simulator=True)
    out = op(src)
    if not torch.equal(out, src):
        raise AssertionError(f"cube_ready pipe variant changed tensor unexpectedly for ready_pipe={ready_pipe}")


@pytest.mark.parametrize("ready_pipe", VEC_READY_PIPES)
def test_sim_vec_ready_pipe_variants(ready_pipe: PipeType) -> None:
    src = torch.zeros((1, 16), dtype=torch.float16)
    fn = _make_vec_to_cube_kernel(wait_pipe=Pipe.S, ready_pipe=ready_pipe, emit_ready=True)
    op = OpExec(fn, "test_sim_vec_ready_pipe_variants", simulator=True)
    out = op(src)
    if not torch.equal(out, src):
        raise AssertionError(f"vec_ready pipe variant changed tensor unexpectedly for ready_pipe={ready_pipe}")


def test_wait_cube_rejects_invalid_wait_pipe_on_vec_side() -> None:
    src = torch.zeros((1, 16), dtype=torch.float16)
    fn = _make_cube_to_vec_kernel(wait_pipe=Pipe.M, ready_pipe=Pipe.FIX, emit_ready=True)
    op = OpExec(fn, "test_wait_cube_rejects_invalid_wait_pipe_on_vec_side", simulator=True)
    with pytest.raises(ValueError, match="unsupported pipe"):
        op(src)


def test_wait_vec_rejects_invalid_wait_pipe_on_cube_side() -> None:
    src = torch.zeros((1, 16), dtype=torch.float16)
    fn = _make_vec_to_cube_kernel(wait_pipe=Pipe.V, ready_pipe=Pipe.MTE3, emit_ready=True)
    op = OpExec(fn, "test_wait_vec_rejects_invalid_wait_pipe_on_cube_side", simulator=True)
    with pytest.raises(ValueError, match="unsupported pipe"):
        op(src)


@pytest.mark.parametrize(
    "op",
    [
        cube_ready,
        vec_ready,
        wait_cube,
        wait_vec,
        allcube_ready,
        allvec_ready,
        allcube_wait,
        allvec_wait,
    ],
)
def test_crosscore_ops_reject_flag_id_out_of_range(op) -> None:
    with pytest.raises(ValueError, match="flag_id must be in range \\[0, 7\\]"):
        op(flag_id=8)
