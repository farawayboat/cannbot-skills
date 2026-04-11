import torch
import pytest

from easyasc.a5 import *
from easyasc.simulator.vec import Vec
from easyasc.utils.instruction import Instruction


def test_same_vf_rejects_duplicate_reg_name() -> None:
    @vf()
    def bad_dup_reg(src: Tensor, dst: Tensor):
        _ = Reg(DT.float, name="dup")
        _ = Reg(DT.float, name="dup")

    src = Tensor(DT.float, [1, 64], Position.UB)
    dst = Tensor(DT.float, [1, 64], Position.UB)
    with pytest.raises(ValueError, match="Duplicate Reg name in vf bad_dup_reg: dup"):
        bad_dup_reg(src, dst)


def test_same_vf_rejects_reg_and_reglist_name_collision() -> None:
    @vf()
    def bad_reg_reglist_dup(src: Tensor, dst: Tensor):
        _ = Reg(DT.float, name="dup")
        _ = RegList(DT.float, 2, name="dup")

    src = Tensor(DT.float, [1, 64], Position.UB)
    dst = Tensor(DT.float, [1, 64], Position.UB)
    with pytest.raises(ValueError, match="Duplicate RegList name in vf bad_reg_reglist_dup: dup"):
        bad_reg_reglist_dup(src, dst)


def test_different_vfs_allow_same_reg_name() -> None:
    @vf()
    def first_vf(src: Tensor, dst: Tensor):
        _ = Reg(DT.float, name="dup")

    @vf()
    def second_vf(src: Tensor, dst: Tensor):
        _ = Reg(DT.float, name="dup")

    src = Tensor(DT.float, [1, 64], Position.UB)
    dst = Tensor(DT.float, [1, 64], Position.UB)
    first_vf(src, dst)
    second_vf(src, dst)


def test_runtime_overwrite_clears_old_reg_namespace() -> None:
    vec = Vec(
        core_idx=0,
        core_num=1,
        sub_block_idx=0,
        l1=torch.zeros((1024,), dtype=torch.uint8),
        ub=torch.zeros((1024,), dtype=torch.uint8),
    )
    runtime = vec._micro_runtime

    regs = RegList(DT.float, 2, name="dup")
    runtime.handle_create_reglist(Instruction("create_reglist", reglist=regs))
    assert set(runtime.reg_values.keys()) == {"dup[0]", "dup[1]"}

    reg = Reg(DT.float, name="dup")
    runtime.handle_create_reg(Instruction("create_reg", reg=reg))
    assert set(runtime.reg_values.keys()) == {"dup"}

    regs_long = RegList(DT.float, 3, name="dup")
    runtime.handle_create_reglist(Instruction("create_reglist", reglist=regs_long))
    assert set(runtime.reg_values.keys()) == {"dup[0]", "dup[1]", "dup[2]"}


def test_reglist_rejects_single_register_length() -> None:
    with pytest.raises(
        ValueError,
        match="RegList length must be greater than 1; use Reg instead for a single register",
    ):
        RegList(DT.float, 1)
