import torch

from easyasc import globvars
from easyasc.a5 import *


BLK = 64
MASK_SCALAR_LANES = 16
MASK_REG_LANES = 32


@vf()
def dup_scalar_micro(src: Tensor, dst: Tensor, stride: Var, value: Var):
    src_reg = Reg(src.dtype)
    dst_reg = Reg(src.dtype)
    mask = MaskReg(src.dtype, init_mode=MaskType.LOWEST16)
    for i in range(BLK):
        src_reg <<= src[i * stride]
        dst_reg <<= src_reg
        dup(dst_reg, value, mask=mask)
        dst[i * stride] <<= dst_reg


@vf()
def dup_reg_micro(src: Tensor, dst: Tensor, stride: Var):
    src_reg = Reg(src.dtype)
    dst_reg = Reg(src.dtype)
    mask = MaskReg(src.dtype, init_mode=MaskType.LOWEST32)
    for i in range(BLK):
        src_reg <<= src[i * stride]
        dst_reg <<= src_reg
        dup(dst_reg, src_reg, mask=mask)
        dst[i * stride] <<= dst_reg


@vf()
def dup_reg_alias_micro(src: Tensor, dst: Tensor, stride: Var):
    reg = Reg(src.dtype)
    mask = MaskReg(src.dtype, init_mode=MaskType.LOWEST32)
    for i in range(BLK):
        reg <<= src[i * stride]
        dup(reg, reg, mask=mask)
        dst[i * stride] <<= reg


@kernel()
def run_dup_scalar(
    src: GMTensor,
    out: GMTensor,
    rows: Var,
    cols: Var,
    value: Var,
):
    ub_src = DBuff(src.dtype, [BLK, cols], Position.UB)
    ub_out = DBuff(out.dtype, [BLK, cols], Position.UB)
    cnt = Var(0)

    rows_per_vec = CeilDiv(rows, GetVecNum())
    begin = Var(rows_per_vec * GetVecIdx())
    end = Min(begin + rows_per_vec, rows)
    with auto_sync():
        for row in range(begin, end, BLK):
            ub_src[cnt] <<= src[row : row + BLK, :]
            dup_scalar_micro(ub_src[cnt], ub_out[cnt], cols, value)
            out[row : row + BLK, :] <<= ub_out[cnt]
            cnt += 1
    return out


@kernel()
def run_dup_reg(
    src: GMTensor,
    out: GMTensor,
    rows: Var,
    cols: Var,
):
    ub_src = DBuff(src.dtype, [BLK, cols], Position.UB)
    ub_out = DBuff(out.dtype, [BLK, cols], Position.UB)
    cnt = Var(0)

    rows_per_vec = CeilDiv(rows, GetVecNum())
    begin = Var(rows_per_vec * GetVecIdx())
    end = Min(begin + rows_per_vec, rows)
    with auto_sync():
        for row in range(begin, end, BLK):
            ub_src[cnt] <<= src[row : row + BLK, :]
            dup_reg_micro(ub_src[cnt], ub_out[cnt], cols)
            out[row : row + BLK, :] <<= ub_out[cnt]
            cnt += 1
    return out


@kernel()
def run_dup_reg_alias(
    src: GMTensor,
    out: GMTensor,
    rows: Var,
    cols: Var,
):
    ub_src = DBuff(src.dtype, [BLK, cols], Position.UB)
    ub_out = DBuff(out.dtype, [BLK, cols], Position.UB)
    cnt = Var(0)

    rows_per_vec = CeilDiv(rows, GetVecNum())
    begin = Var(rows_per_vec * GetVecIdx())
    end = Min(begin + rows_per_vec, rows)
    with auto_sync():
        for row in range(begin, end, BLK):
            ub_src[cnt] <<= src[row : row + BLK, :]
            dup_reg_alias_micro(ub_src[cnt], ub_out[cnt], cols)
            out[row : row + BLK, :] <<= ub_out[cnt]
            cnt += 1
    return out


def _vec_num_for_device() -> int:
    device = str(globvars.device_type).lower()
    if device in ("b3", "b4"):
        return 40
    if device in ("b1", "b2"):
        return 48
    if device == "950":
        return 64
    raise ValueError(f"Unsupported device_type for simulator test: {device}")


def _lane_count(torch_dtype: torch.dtype) -> int:
    if torch_dtype == torch.float16:
        return 128
    if torch_dtype == torch.int8:
        return 256
    raise ValueError(f"Unsupported torch dtype for test: {torch_dtype}")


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


def test_dup_scalar_masked_zeros_inactive_lanes() -> None:
    rows = BLK * _vec_num_for_device()
    cols = _lane_count(torch.float16)
    base = torch.arange(rows * cols, dtype=torch.float32).view(rows, cols)
    src = (base * 0.125 - 17.0).to(torch.float16)
    out = torch.zeros_like(src)
    value = 3.5

    op = OpExec(run_dup_scalar, out_dir="test_cust_op", simulator=True)
    actual = op(src, out, rows, cols, value)

    expected = torch.zeros_like(src)
    expected[:, :MASK_SCALAR_LANES] = torch.tensor(value, dtype=expected.dtype)
    _assert_equal(actual, expected, "dup_scalar")


def test_dup_reg_source_broadcasts_first_lane() -> None:
    rows = BLK * _vec_num_for_device()
    cols = _lane_count(torch.int8)
    base = torch.arange(rows * cols, dtype=torch.int32).view(rows, cols)
    src = ((base % 127) - 63).to(torch.int8)
    out = torch.zeros_like(src)

    op = OpExec(run_dup_reg, out_dir="test_cust_op", simulator=True)
    actual = op(src, out, rows, cols)

    expected = torch.zeros_like(src)
    expected[:, :MASK_REG_LANES] = src[:, :1].expand(-1, MASK_REG_LANES)
    _assert_equal(actual, expected, "dup_reg")


def test_dup_reg_alias_source_broadcasts_first_lane() -> None:
    rows = BLK * _vec_num_for_device()
    cols = _lane_count(torch.int8)
    base = torch.arange(rows * cols, dtype=torch.int32).view(rows, cols)
    src = ((base % 127) - 63).to(torch.int8)
    out = torch.zeros_like(src)

    op = OpExec(run_dup_reg_alias, out_dir="test_cust_op", simulator=True)
    actual = op(src, out, rows, cols)

    expected = torch.zeros_like(src)
    expected[:, :MASK_REG_LANES] = src[:, :1].expand(-1, MASK_REG_LANES)
    _assert_equal(actual, expected, "dup_reg_alias")


import logging

_LOGGER = logging.getLogger(__name__)
if __name__ == "__main__":
    test_dup_scalar_masked_zeros_inactive_lanes()
    test_dup_reg_source_broadcasts_first_lane()
    test_dup_reg_alias_source_broadcasts_first_lane()
    _LOGGER.info("test_sim_micro_dup passed")
