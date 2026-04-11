import torch

from easyasc.a5 import *


@kernel()
def run_vec_align8(dst: GMTensor, n: Var):
    with vec_scope():
        aligned = Align8(n, name="aligned")
        aligned.set_value_to(dst)
    return dst


@kernel()
def run_cube_align8(dst: GMTensor, n: Var):
    with cube_scope():
        aligned = Align8(n, name="aligned")
        aligned.set_value_to(dst)
    return dst


def test_sim_align8_on_vec_side() -> None:
    dst = torch.zeros((1, 1), dtype=torch.int32)
    op = OpExec(run_vec_align8, "test_sim_align8_on_vec_side", simulator=True)
    out = op(dst, 13)
    assert int(out[0, 0].item()) == 16


def test_sim_align8_on_cube_side() -> None:
    dst = torch.zeros((1, 1), dtype=torch.int32)
    op = OpExec(run_cube_align8, "test_sim_align8_on_cube_side", simulator=True)
    out = op(dst, 17)
    assert int(out[0, 0].item()) == 24
