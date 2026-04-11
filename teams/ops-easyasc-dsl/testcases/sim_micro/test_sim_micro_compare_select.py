import builtins
import torch

from easyasc import globvars
from easyasc.a5 import *


BLK = 1
LANES = 128


@vf()
def compare_modes_micro(
    src: Tensor,
    out_lt: Tensor,
    out_le: Tensor,
    out_gt: Tensor,
    out_ge: Tensor,
    out_eq: Tensor,
    out_ne: Tensor,
):
    reg = Reg(src.dtype)
    tmp = Reg(src.dtype)

    mask_lt = MaskReg(src.dtype, init_mode=MaskType.NONE)
    mask_le = MaskReg(src.dtype, init_mode=MaskType.NONE)
    mask_gt = MaskReg(src.dtype, init_mode=MaskType.NONE)
    mask_ge = MaskReg(src.dtype, init_mode=MaskType.NONE)
    mask_eq = MaskReg(src.dtype, init_mode=MaskType.NONE)
    mask_ne = MaskReg(src.dtype, init_mode=MaskType.NONE)

    reg <<= src[0]

    compare(mask_lt, reg, 2.0, CompareMode.LT)
    compare(mask_le, reg, 2.0, CompareMode.LE)
    compare(mask_gt, reg, 2.0, CompareMode.GT)
    compare(mask_ge, reg, 2.0, CompareMode.GE)
    compare(mask_eq, reg, 2.0, CompareMode.EQ)
    compare(mask_ne, reg, 2.0, CompareMode.NE)

    dup(tmp, 0.0)
    dup(tmp, 1.0, mask=mask_lt)
    out_lt[0] <<= tmp

    dup(tmp, 0.0)
    dup(tmp, 1.0, mask=mask_le)
    out_le[0] <<= tmp

    dup(tmp, 0.0)
    dup(tmp, 1.0, mask=mask_gt)
    out_gt[0] <<= tmp

    dup(tmp, 0.0)
    dup(tmp, 1.0, mask=mask_ge)
    out_ge[0] <<= tmp

    dup(tmp, 0.0)
    dup(tmp, 1.0, mask=mask_eq)
    out_eq[0] <<= tmp

    dup(tmp, 0.0)
    dup(tmp, 1.0, mask=mask_ne)
    out_ne[0] <<= tmp


@vf()
def compare_select_micro(
    src1: Tensor,
    src2: Tensor,
    out_mask_gt: Tensor,
    out_scalar_eq: Tensor,
    out_sel: Tensor,
    out_sel_alias: Tensor,
):
    reg1 = Reg(src1.dtype)
    reg2 = Reg(src2.dtype)
    reg_out = Reg(src1.dtype)
    tmp = Reg(src1.dtype)

    gate = MaskReg(src1.dtype, init_mode=MaskType.LOWEST8)
    mask_gt = MaskReg(src1.dtype, init_mode=MaskType.NONE)
    mask_eq_scalar = MaskReg(src1.dtype, init_mode=MaskType.NONE)

    reg1 <<= src1[0]
    reg2 <<= src2[0]

    compare(mask_gt, reg1, reg2, CompareMode.GT, mask=gate)
    compare(mask_eq_scalar, reg1, 3.0, CompareMode.EQ)

    select(reg_out, reg1, reg2, mask=mask_gt)
    out_sel[0] <<= reg_out

    select(reg1, reg1, reg2, mask=mask_gt)
    out_sel_alias[0] <<= reg1

    dup(tmp, 0.0)
    dup(tmp, 1.0, mask=mask_gt)
    out_mask_gt[0] <<= tmp

    dup(tmp, 0.0)
    dup(tmp, 1.0, mask=mask_eq_scalar)
    out_scalar_eq[0] <<= tmp


@kernel()
def run_compare_modes(
    src: GMTensor,
    out_lt: GMTensor,
    out_le: GMTensor,
    out_gt: GMTensor,
    out_ge: GMTensor,
    out_eq: GMTensor,
    out_ne: GMTensor,
    rows: Var,
    cols: Var,
):
    ub_src = DBuff(src.dtype, [BLK, cols], Position.UB)
    ub_lt = DBuff(out_lt.dtype, [BLK, cols], Position.UB)
    ub_le = DBuff(out_le.dtype, [BLK, cols], Position.UB)
    ub_gt = DBuff(out_gt.dtype, [BLK, cols], Position.UB)
    ub_ge = DBuff(out_ge.dtype, [BLK, cols], Position.UB)
    ub_eq = DBuff(out_eq.dtype, [BLK, cols], Position.UB)
    ub_ne = DBuff(out_ne.dtype, [BLK, cols], Position.UB)
    idx = Var(0)

    rows_per_vec = CeilDiv(rows, GetVecNum())
    begin = Var(rows_per_vec * GetVecIdx())
    end = Min(begin + rows_per_vec, rows)
    with auto_sync():
        for row in range(begin, end, BLK):
            ub_src[idx] <<= src[row : row + BLK, :]
            compare_modes_micro(
                ub_src[idx],
                ub_lt[idx],
                ub_le[idx],
                ub_gt[idx],
                ub_ge[idx],
                ub_eq[idx],
                ub_ne[idx],
            )
            out_lt[row : row + BLK, :] <<= ub_lt[idx]
            out_le[row : row + BLK, :] <<= ub_le[idx]
            out_gt[row : row + BLK, :] <<= ub_gt[idx]
            out_ge[row : row + BLK, :] <<= ub_ge[idx]
            out_eq[row : row + BLK, :] <<= ub_eq[idx]
            out_ne[row : row + BLK, :] <<= ub_ne[idx]
            idx += 1
    return out_lt, out_le, out_gt, out_ge, out_eq, out_ne


@kernel()
def run_compare_select(
    src1: GMTensor,
    src2: GMTensor,
    out_mask_gt: GMTensor,
    out_scalar_eq: GMTensor,
    out_sel: GMTensor,
    out_sel_alias: GMTensor,
    rows: Var,
    cols: Var,
):
    ub_src1 = DBuff(src1.dtype, [BLK, cols], Position.UB)
    ub_src2 = DBuff(src2.dtype, [BLK, cols], Position.UB)
    ub_mask_gt = DBuff(out_mask_gt.dtype, [BLK, cols], Position.UB)
    ub_scalar_eq = DBuff(out_scalar_eq.dtype, [BLK, cols], Position.UB)
    ub_sel = DBuff(out_sel.dtype, [BLK, cols], Position.UB)
    ub_sel_alias = DBuff(out_sel_alias.dtype, [BLK, cols], Position.UB)
    idx = Var(0)

    rows_per_vec = CeilDiv(rows, GetVecNum())
    begin = Var(rows_per_vec * GetVecIdx())
    end = Min(begin + rows_per_vec, rows)
    with auto_sync():
        for row in range(begin, end, BLK):
            ub_src1[idx] <<= src1[row : row + BLK, :]
            ub_src2[idx] <<= src2[row : row + BLK, :]
            compare_select_micro(
                ub_src1[idx],
                ub_src2[idx],
                ub_mask_gt[idx],
                ub_scalar_eq[idx],
                ub_sel[idx],
                ub_sel_alias[idx],
            )
            out_mask_gt[row : row + BLK, :] <<= ub_mask_gt[idx]
            out_scalar_eq[row : row + BLK, :] <<= ub_scalar_eq[idx]
            out_sel[row : row + BLK, :] <<= ub_sel[idx]
            out_sel_alias[row : row + BLK, :] <<= ub_sel_alias[idx]
            idx += 1
    return out_mask_gt, out_scalar_eq, out_sel, out_sel_alias


def _vec_num_for_device() -> int:
    device = str(globvars.device_type).lower()
    if device in ("b3", "b4"):
        return 40
    if device in ("b1", "b2"):
        return 48
    if device == "950":
        return 64
    raise ValueError(f"Unsupported device_type for simulator test: {device}")


def _assert_equal(actual: torch.Tensor, expected: torch.Tensor, label: str) -> None:
    if torch.equal(actual, expected):
        return
    mismatch = actual != expected
    if bool(mismatch.any()):
        idx = mismatch.nonzero(as_tuple=False)[0].tolist()
        raise AssertionError(
            f"{label} mismatch at index {idx}: "
            f"actual={actual[tuple(idx)].item()} expected={expected[tuple(idx)].item()}"
        )
    raise AssertionError(f"{label} mismatch with no explicit mismatch index")


def test_compare_scalar_modes() -> None:
    rows = BLK * _vec_num_for_device()
    cols = LANES
    base = torch.arange(rows * cols, dtype=torch.int32).view(rows, cols)
    src = ((base % 9) - 3).to(torch.float16)

    outs = [torch.zeros_like(src) for _ in builtins.range(6)]
    op = OpExec(run_compare_modes, out_dir="test_cust_op", simulator=True)
    result = op(src, *outs, rows, cols)
    if not isinstance(result, tuple) or len(result) != 6:
        raise TypeError(f"Expected 6-tuple simulator result, got: {type(result)}")

    out_lt, out_le, out_gt, out_ge, out_eq, out_ne = result
    scalar = torch.tensor(2.0, dtype=src.dtype)

    exp_lt = (src < scalar).to(dtype=src.dtype)
    exp_le = (src <= scalar).to(dtype=src.dtype)
    exp_gt = (src > scalar).to(dtype=src.dtype)
    exp_ge = (src >= scalar).to(dtype=src.dtype)
    exp_eq = (src == scalar).to(dtype=src.dtype)
    exp_ne = (src != scalar).to(dtype=src.dtype)

    _assert_equal(out_lt, exp_lt, "micro_compares_lt")
    _assert_equal(out_le, exp_le, "micro_compares_le")
    _assert_equal(out_gt, exp_gt, "micro_compares_gt")
    _assert_equal(out_ge, exp_ge, "micro_compares_ge")
    _assert_equal(out_eq, exp_eq, "micro_compares_eq")
    _assert_equal(out_ne, exp_ne, "micro_compares_ne")


def test_compare_masked_select_and_alias() -> None:
    rows = BLK * _vec_num_for_device()
    cols = LANES
    base = torch.arange(rows * cols, dtype=torch.int32).view(rows, cols)
    src1 = ((base % 17) - 8).to(torch.float16)
    src2 = (((base * 3 + 5) % 19) - 9).to(torch.float16)

    outs = [torch.zeros_like(src1) for _ in builtins.range(4)]
    op = OpExec(run_compare_select, out_dir="test_cust_op", simulator=True)
    result = op(src1, src2, *outs, rows, cols)
    if not isinstance(result, tuple) or len(result) != 4:
        raise TypeError(f"Expected 4-tuple simulator result, got: {type(result)}")

    out_mask_gt, out_scalar_eq, out_sel, out_sel_alias = result

    gate = torch.zeros((cols,), dtype=torch.bool)
    gate[:8] = True

    exp_mask_gt = torch.zeros((rows, cols), dtype=torch.bool)
    exp_mask_gt[:, gate] = src1[:, gate] > src2[:, gate]
    exp_mask_gt_tensor = exp_mask_gt.to(dtype=src1.dtype)

    exp_scalar_eq = (src1 == torch.tensor(3.0, dtype=src1.dtype)).to(dtype=src1.dtype)

    exp_sel = torch.where(exp_mask_gt, src1, src2).to(dtype=src1.dtype)

    _assert_equal(out_mask_gt, exp_mask_gt_tensor, "micro_compare_masked_gt")
    _assert_equal(out_scalar_eq, exp_scalar_eq, "micro_compares_eq_scalar")
    _assert_equal(out_sel, exp_sel, "micro_select")
    _assert_equal(out_sel_alias, exp_sel, "micro_select_alias_dst_src1")


import logging

_LOGGER = logging.getLogger(__name__)
if __name__ == "__main__":
    test_compare_scalar_modes()
    test_compare_masked_select_and_alias()
    _LOGGER.info("test_sim_micro_compare_select passed")
