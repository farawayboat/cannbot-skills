import builtins
import torch

from easyasc import globvars
from easyasc.a5 import *


BLK = 1
LANES = 128


@vf()
def group_reduce_micro(
    src: Tensor,
    out_vcadd: Tensor,
    out_vcmax: Tensor,
    out_vcmin: Tensor,
    out_vcgadd: Tensor,
    out_vcgmax: Tensor,
    out_vcgmin: Tensor,
    out_vcpadd: Tensor,
    out_alias: Tensor,
):
    src_reg = Reg(src.dtype)
    vcadd_reg = Reg(src.dtype)
    vcmax_reg = Reg(src.dtype)
    vcmin_reg = Reg(src.dtype)
    vcgadd_reg = Reg(src.dtype)
    vcgmax_reg = Reg(src.dtype)
    vcgmin_reg = Reg(src.dtype)
    vcpadd_reg = Reg(src.dtype)
    alias_reg = Reg(src.dtype)
    mask = MaskReg(src.dtype, init_mode=MaskType.LOWHALF)

    src_reg <<= src
    cadd(vcadd_reg, src_reg, mask=mask)
    cmax(vcmax_reg, src_reg, mask=mask)
    cmin(vcmin_reg, src_reg, mask=mask)
    cgadd(vcgadd_reg, src_reg, mask=mask)
    cgmax(vcgmax_reg, src_reg, mask=mask)
    cgmin(vcgmin_reg, src_reg, mask=mask)
    cpadd(vcpadd_reg, src_reg, mask=mask)

    alias_reg <<= src_reg
    cadd(alias_reg, alias_reg, mask=mask)

    out_vcadd <<= vcadd_reg
    out_vcmax <<= vcmax_reg
    out_vcmin <<= vcmin_reg
    out_vcgadd <<= vcgadd_reg
    out_vcgmax <<= vcgmax_reg
    out_vcgmin <<= vcgmin_reg
    out_vcpadd <<= vcpadd_reg
    out_alias <<= alias_reg


@kernel()
def run_group_reduce(
    src: GMTensor,
    out_vcadd: GMTensor,
    out_vcmax: GMTensor,
    out_vcmin: GMTensor,
    out_vcgadd: GMTensor,
    out_vcgmax: GMTensor,
    out_vcgmin: GMTensor,
    out_vcpadd: GMTensor,
    out_alias: GMTensor,
    rows: Var,
    cols: Var,
):
    ub_src = DBuff(src.dtype, [BLK, cols], Position.UB)
    ub_vcadd = DBuff(out_vcadd.dtype, [BLK, cols], Position.UB)
    ub_vcmax = DBuff(out_vcmax.dtype, [BLK, cols], Position.UB)
    ub_vcmin = DBuff(out_vcmin.dtype, [BLK, cols], Position.UB)
    ub_vcgadd = DBuff(out_vcgadd.dtype, [BLK, cols], Position.UB)
    ub_vcgmax = DBuff(out_vcgmax.dtype, [BLK, cols], Position.UB)
    ub_vcgmin = DBuff(out_vcgmin.dtype, [BLK, cols], Position.UB)
    ub_vcpadd = DBuff(out_vcpadd.dtype, [BLK, cols], Position.UB)
    ub_alias = DBuff(out_alias.dtype, [BLK, cols], Position.UB)
    idx = Var(0)

    rows_per_vec = CeilDiv(rows, GetVecNum())
    begin = Var(rows_per_vec * GetVecIdx())
    end = Min(begin + rows_per_vec, rows)
    with auto_sync():
        for row in range(begin, end, BLK):
            ub_src[idx] <<= src[row : row + BLK, :]
            group_reduce_micro(
                ub_src[idx],
                ub_vcadd[idx],
                ub_vcmax[idx],
                ub_vcmin[idx],
                ub_vcgadd[idx],
                ub_vcgmax[idx],
                ub_vcgmin[idx],
                ub_vcpadd[idx],
                ub_alias[idx],
            )
            out_vcadd[row : row + BLK, :] <<= ub_vcadd[idx]
            out_vcmax[row : row + BLK, :] <<= ub_vcmax[idx]
            out_vcmin[row : row + BLK, :] <<= ub_vcmin[idx]
            out_vcgadd[row : row + BLK, :] <<= ub_vcgadd[idx]
            out_vcgmax[row : row + BLK, :] <<= ub_vcgmax[idx]
            out_vcgmin[row : row + BLK, :] <<= ub_vcgmin[idx]
            out_vcpadd[row : row + BLK, :] <<= ub_vcpadd[idx]
            out_alias[row : row + BLK, :] <<= ub_alias[idx]
            idx += 1
    return (
        out_vcadd,
        out_vcmax,
        out_vcmin,
        out_vcgadd,
        out_vcgmax,
        out_vcgmin,
        out_vcpadd,
        out_alias,
    )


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


def test_group_reduce_zero_tail_semantics() -> None:
    rows = BLK * _vec_num_for_device()
    cols = LANES
    c0 = 16
    pair_count = cols // 2
    mask = torch.zeros((cols,), dtype=torch.bool)
    mask[: cols // 2] = True

    base = torch.arange(rows * cols, dtype=torch.float32).view(rows, cols)
    src = ((base % 37.0) - 18.0).to(torch.float16)
    outputs = [torch.zeros_like(src) for _ in builtins.range(8)]

    op = OpExec(run_group_reduce, out_dir="test_cust_op", simulator=True)
    result = op(src, *outputs, rows, cols)
    if not isinstance(result, tuple) or len(result) != 8:
        raise TypeError(f"Expected 8-tuple simulator result, got: {type(result)}")

    (
        out_vcadd,
        out_vcmax,
        out_vcmin,
        out_vcgadd,
        out_vcgmax,
        out_vcgmin,
        out_vcpadd,
        out_alias,
    ) = result

    exp_vcadd = torch.zeros_like(src)
    exp_vcmax = torch.zeros_like(src)
    exp_vcmin = torch.zeros_like(src)
    exp_vcgadd = torch.zeros_like(src)
    exp_vcgmax = torch.zeros_like(src)
    exp_vcgmin = torch.zeros_like(src)
    exp_vcpadd = torch.zeros_like(src)
    exp_alias = torch.zeros_like(src)

    active_values = src[:, mask]
    exp_vcadd[:, 0] = active_values.sum(dim=1).to(src.dtype)
    exp_vcmax[:, 0] = active_values.max(dim=1).values.to(src.dtype)
    exp_vcmin[:, 0] = active_values.min(dim=1).values.to(src.dtype)

    for block_idx in builtins.range(8):
        start = block_idx * c0
        end = start + c0
        block_mask = mask[start:end]
        if not bool(block_mask.any()):
            continue
        block_values = src[:, start:end][:, block_mask]
        exp_vcgadd[:, block_idx] = block_values.sum(dim=1).to(src.dtype)
        exp_vcgmax[:, block_idx] = block_values.max(dim=1).values.to(src.dtype)
        exp_vcgmin[:, block_idx] = block_values.min(dim=1).values.to(src.dtype)

    pair_values = src.view(rows, pair_count, 2)
    pair_mask = mask.view(pair_count, 2).view(1, pair_count, 2).expand(rows, -1, -1)
    masked_pair_values = torch.where(pair_mask, pair_values, torch.zeros_like(pair_values))
    exp_vcpadd[:, :pair_count] = masked_pair_values.sum(dim=2).to(src.dtype)

    exp_alias[:, 0] = exp_vcadd[:, 0]

    _assert_equal(out_vcadd, exp_vcadd, "micro_vcadd")
    _assert_equal(out_vcmax, exp_vcmax, "micro_vcmax")
    _assert_equal(out_vcmin, exp_vcmin, "micro_vcmin")
    _assert_equal(out_vcgadd, exp_vcgadd, "micro_vcgadd")
    _assert_equal(out_vcgmax, exp_vcgmax, "micro_vcgmax")
    _assert_equal(out_vcgmin, exp_vcgmin, "micro_vcgmin")
    _assert_equal(out_vcpadd, exp_vcpadd, "micro_vcpadd")
    _assert_equal(out_alias, exp_alias, "micro_cadd_alias")


import logging

_LOGGER = logging.getLogger(__name__)
if __name__ == "__main__":
    test_group_reduce_zero_tail_semantics()
    _LOGGER.info("test_sim_micro_group passed")
