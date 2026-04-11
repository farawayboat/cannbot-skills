import builtins
import torch

from easyasc import globvars
from easyasc.a5 import *


BLK = 1
LANES = 128
ACTIVE_LANES = 16


@vf()
def masked_math_micro(
    src: Tensor,
    base: Tensor,
    out_binary: Tensor,
    out_unary: Tensor,
    out_scalar: Tensor,
    out_axpy: Tensor,
):
    src_reg = Reg(src.dtype)
    base_reg = Reg(base.dtype)
    binary_reg = Reg(src.dtype)
    unary_reg = Reg(src.dtype)
    scalar_reg = Reg(src.dtype)
    axpy_reg = Reg(src.dtype)
    mask = MaskReg(src.dtype, init_mode=MaskType.LOWEST16)

    src_reg <<= src
    base_reg <<= base

    add(binary_reg, src_reg, src_reg, mask=mask)
    neg(unary_reg, src_reg, mask=mask)
    adds(scalar_reg, src_reg, 2.0, mask=mask)
    axpy_reg <<= base_reg
    axpy(axpy_reg, src_reg, 0.5, mask=mask)

    out_binary <<= binary_reg
    out_unary <<= unary_reg
    out_scalar <<= scalar_reg
    out_axpy <<= axpy_reg


@vf()
def masked_math_alias_micro(
    src: Tensor,
    out_unary_alias: Tensor,
    out_binary_alias: Tensor,
    out_scalar_alias: Tensor,
):
    src_reg = Reg(src.dtype)
    unary_alias = Reg(src.dtype)
    binary_alias = Reg(src.dtype)
    scalar_alias = Reg(src.dtype)
    mask = MaskReg(src.dtype, init_mode=MaskType.LOWEST16)

    src_reg <<= src

    unary_alias <<= src_reg
    exp(unary_alias, unary_alias, mask=mask)

    binary_alias <<= src_reg
    add(binary_alias, binary_alias, src_reg, mask=mask)

    scalar_alias <<= src_reg
    adds(scalar_alias, scalar_alias, 2.0, mask=mask)

    out_unary_alias <<= unary_alias
    out_binary_alias <<= binary_alias
    out_scalar_alias <<= scalar_alias


@kernel()
def run_masked_math(
    src: GMTensor,
    base: GMTensor,
    out_binary: GMTensor,
    out_unary: GMTensor,
    out_scalar: GMTensor,
    out_axpy: GMTensor,
    rows: Var,
    cols: Var,
):
    ub_src = DBuff(src.dtype, [BLK, cols], Position.UB)
    ub_base = DBuff(base.dtype, [BLK, cols], Position.UB)
    ub_binary = DBuff(out_binary.dtype, [BLK, cols], Position.UB)
    ub_unary = DBuff(out_unary.dtype, [BLK, cols], Position.UB)
    ub_scalar = DBuff(out_scalar.dtype, [BLK, cols], Position.UB)
    ub_axpy = DBuff(out_axpy.dtype, [BLK, cols], Position.UB)
    idx = Var(0)

    rows_per_vec = CeilDiv(rows, GetVecNum())
    begin = Var(rows_per_vec * GetVecIdx())
    end = Min(begin + rows_per_vec, rows)
    with auto_sync():
        for row in range(begin, end, BLK):
            ub_src[idx] <<= src[row : row + BLK, :]
            ub_base[idx] <<= base[row : row + BLK, :]
            masked_math_micro(
                ub_src[idx],
                ub_base[idx],
                ub_binary[idx],
                ub_unary[idx],
                ub_scalar[idx],
                ub_axpy[idx],
            )
            out_binary[row : row + BLK, :] <<= ub_binary[idx]
            out_unary[row : row + BLK, :] <<= ub_unary[idx]
            out_scalar[row : row + BLK, :] <<= ub_scalar[idx]
            out_axpy[row : row + BLK, :] <<= ub_axpy[idx]
            idx += 1
    return out_binary, out_unary, out_scalar, out_axpy


@kernel()
def run_masked_math_alias(
    src: GMTensor,
    out_unary_alias: GMTensor,
    out_binary_alias: GMTensor,
    out_scalar_alias: GMTensor,
    rows: Var,
    cols: Var,
):
    ub_src = DBuff(src.dtype, [BLK, cols], Position.UB)
    ub_unary_alias = DBuff(out_unary_alias.dtype, [BLK, cols], Position.UB)
    ub_binary_alias = DBuff(out_binary_alias.dtype, [BLK, cols], Position.UB)
    ub_scalar_alias = DBuff(out_scalar_alias.dtype, [BLK, cols], Position.UB)
    idx = Var(0)

    rows_per_vec = CeilDiv(rows, GetVecNum())
    begin = Var(rows_per_vec * GetVecIdx())
    end = Min(begin + rows_per_vec, rows)
    with auto_sync():
        for row in range(begin, end, BLK):
            ub_src[idx] <<= src[row : row + BLK, :]
            masked_math_alias_micro(
                ub_src[idx],
                ub_unary_alias[idx],
                ub_binary_alias[idx],
                ub_scalar_alias[idx],
            )
            out_unary_alias[row : row + BLK, :] <<= ub_unary_alias[idx]
            out_binary_alias[row : row + BLK, :] <<= ub_binary_alias[idx]
            out_scalar_alias[row : row + BLK, :] <<= ub_scalar_alias[idx]
            idx += 1
    return out_unary_alias, out_binary_alias, out_scalar_alias


def _vec_num_for_device() -> int:
    device = str(globvars.device_type).lower()
    if device in ("b3", "b4"):
        return 40
    if device in ("b1", "b2"):
        return 48
    if device == "950":
        return 64
    raise ValueError("Unsupported device_type for simulator test: %s" % device)


def _assert_close(actual: torch.Tensor, expected: torch.Tensor, label: str) -> None:
    if torch.equal(actual, expected):
        return
    if torch.allclose(actual, expected, rtol=1e-3, atol=1e-3):
        return
    diff = torch.abs(actual.to(torch.float32) - expected.to(torch.float32))
    idx = diff.argmax().item()
    cols = actual.shape[1]
    row = idx // cols
    col = idx % cols
    raise AssertionError(
        "%s mismatch at (%d, %d): actual=%s expected=%s"
        % (label, row, col, actual[row, col].item(), expected[row, col].item())
    )


def test_masked_micro_math_zeroes_inactive_lanes() -> None:
    rows = BLK * _vec_num_for_device()
    cols = LANES
    base_src = torch.arange(rows * cols, dtype=torch.float32).view(rows, cols)
    src = ((base_src % 29.0) - 14.0).to(torch.float16)
    base = (base_src * 0.125 + 3.0).to(torch.float16)
    outputs = [torch.full_like(src, -999.0) for _ in builtins.range(4)]

    op = OpExec(run_masked_math, out_dir="test_cust_op", simulator=True)
    result = op(src, base, *outputs, rows, cols)
    if not isinstance(result, tuple) or len(result) != 4:
        raise TypeError("Expected 4-tuple simulator result, got: %s" % (type(result),))

    out_binary, out_unary, out_scalar, out_axpy = result

    active = torch.arange(cols, dtype=torch.long) < ACTIVE_LANES

    exp_binary = torch.zeros_like(src)
    exp_unary = torch.zeros_like(src)
    exp_scalar = torch.zeros_like(src)
    exp_axpy = torch.zeros_like(src)

    exp_binary[:, active] = (src[:, active] + src[:, active]).to(src.dtype)
    exp_unary[:, active] = (-src[:, active]).to(src.dtype)
    exp_scalar[:, active] = (src[:, active] + 2.0).to(src.dtype)
    exp_axpy[:, active] = (base[:, active] + src[:, active] * 0.5).to(src.dtype)

    _assert_close(out_binary, exp_binary, "micro_add_mask_zero")
    _assert_close(out_unary, exp_unary, "micro_neg_mask_zero")
    _assert_close(out_scalar, exp_scalar, "micro_adds_mask_zero")
    _assert_close(out_axpy, exp_axpy, "micro_axpy_mask_zero")


def test_masked_micro_math_alias_uses_original_source_values() -> None:
    rows = BLK * _vec_num_for_device()
    cols = LANES
    base_src = torch.arange(rows * cols, dtype=torch.float32).view(rows, cols)
    src = ((base_src % 29.0) - 14.0).to(torch.float16)
    outputs = [torch.full_like(src, -999.0) for _ in builtins.range(3)]

    op = OpExec(run_masked_math_alias, out_dir="test_cust_op", simulator=True)
    result = op(src, *outputs, rows, cols)
    if not isinstance(result, tuple) or len(result) != 3:
        raise TypeError("Expected 3-tuple simulator result, got: %s" % (type(result),))

    out_unary_alias, out_binary_alias, out_scalar_alias = result

    active = torch.arange(cols, dtype=torch.long) < ACTIVE_LANES

    exp_unary_alias = torch.zeros_like(src)
    exp_binary_alias = torch.zeros_like(src)
    exp_scalar_alias = torch.zeros_like(src)

    exp_unary_alias[:, active] = torch.exp(src[:, active].to(torch.float32)).to(src.dtype)
    exp_binary_alias[:, active] = (src[:, active] + src[:, active]).to(src.dtype)
    exp_scalar_alias[:, active] = (src[:, active] + 2.0).to(src.dtype)

    _assert_close(out_unary_alias, exp_unary_alias, "micro_exp_alias")
    _assert_close(out_binary_alias, exp_binary_alias, "micro_add_alias")
    _assert_close(out_scalar_alias, exp_scalar_alias, "micro_adds_alias")


import logging

_LOGGER = logging.getLogger(__name__)
if __name__ == "__main__":
    test_masked_micro_math_zeroes_inactive_lanes()
    test_masked_micro_math_alias_uses_original_source_values()
    _LOGGER.info("test_sim_micro_math_mask_zero passed")
