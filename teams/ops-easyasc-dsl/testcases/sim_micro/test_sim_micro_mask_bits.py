import torch

from easyasc import globvars
from easyasc.a5 import *


BLK = 64
LANES = 128
C0 = 16
BLK_STRIDE_C0 = 2


@vf()
def unary_m3_micro(src: Tensor, dst: Tensor, stride: Var):
    src_reg = Reg(src.dtype)
    dst_reg = Reg(dst.dtype)
    mask = MaskReg(src.dtype, init_mode=MaskType.MULTI3)
    for i in range(BLK):
        src_reg <<= src[i * stride]
        exp(dst_reg, src_reg, mask=mask)
        dst[i * stride] <<= dst_reg


@vf()
def ub2reg_c0_micro(src: Tensor, dst: Tensor, stride: Var):
    reg = Reg(src.dtype)
    mask = MaskReg(src.dtype, init_mode=MaskType.LOWEST1)
    for i in range(BLK):
        ub_to_reg(reg, src[i * stride], mask=mask)
        dst[i * stride] <<= reg


@vf()
def reg2ub_c0_micro(src: Tensor, dst: Tensor, stride: Var):
    reg = Reg(src.dtype)
    mask = MaskReg(src.dtype, init_mode=MaskType.LOWEST1)
    for i in range(BLK):
        reg <<= src[i * stride]
        reg_to_ub(dst[i * stride], reg, mask=mask)


@vf()
def ub2reg_blk_stride_micro(src: Tensor, dst: Tensor, stride: Var):
    reg = Reg(src.dtype)
    mask = MaskReg(src.dtype)
    for i in range(BLK):
        ub_to_reg(reg, src[i * stride], blk_stride=BLK_STRIDE_C0, mask=mask)
        reg_to_ub(dst[i * stride], reg, mask=mask)


@vf()
def reg2ub_blk_stride_micro(src: Tensor, dst: Tensor, stride: Var):
    reg = Reg(src.dtype)
    mask = MaskReg(src.dtype)
    for i in range(BLK):
        reg <<= src[i * stride]
        reg_to_ub(dst[i * stride], reg, blk_stride=BLK_STRIDE_C0, mask=mask)


@kernel()
def run_unary_m3(src: GMTensor, out: GMTensor, rows: Var, cols: Var):
    ub_src = DBuff(src.dtype, [BLK, cols], Position.UB)
    ub_out = DBuff(out.dtype, [BLK, cols], Position.UB)
    cnt = Var(0)

    rows_per_vec = CeilDiv(rows, GetVecNum())
    begin = Var(rows_per_vec * GetVecIdx())
    end = Min(begin + rows_per_vec, rows)
    with auto_sync():
        for row in range(begin, end, BLK):
            ub_src[cnt] <<= src[row : row + BLK, :]
            unary_m3_micro(ub_src[cnt], ub_out[cnt], cols)
            out[row : row + BLK, :] <<= ub_out[cnt]
            cnt += 1
    return out


@kernel()
def run_ub2reg_c0(src: GMTensor, out: GMTensor, rows: Var, cols: Var):
    ub_src = DBuff(src.dtype, [BLK, cols], Position.UB)
    ub_out = DBuff(out.dtype, [BLK, cols], Position.UB)
    cnt = Var(0)

    rows_per_vec = CeilDiv(rows, GetVecNum())
    begin = Var(rows_per_vec * GetVecIdx())
    end = Min(begin + rows_per_vec, rows)
    with auto_sync():
        for row in range(begin, end, BLK):
            ub_src[cnt] <<= src[row : row + BLK, :]
            ub2reg_c0_micro(ub_src[cnt], ub_out[cnt], cols)
            out[row : row + BLK, :] <<= ub_out[cnt]
            cnt += 1
    return out


@kernel()
def run_reg2ub_c0(src: GMTensor, out: GMTensor, rows: Var, cols: Var):
    ub_src = DBuff(src.dtype, [BLK, cols], Position.UB)
    ub_out = DBuff(out.dtype, [BLK, cols], Position.UB)
    cnt = Var(0)

    rows_per_vec = CeilDiv(rows, GetVecNum())
    begin = Var(rows_per_vec * GetVecIdx())
    end = Min(begin + rows_per_vec, rows)
    with auto_sync():
        for row in range(begin, end, BLK):
            ub_src[cnt] <<= src[row : row + BLK, :]
            ub_out[cnt] <<= out[row : row + BLK, :]
            reg2ub_c0_micro(ub_src[cnt], ub_out[cnt], cols)
            out[row : row + BLK, :] <<= ub_out[cnt]
            cnt += 1
    return out


@kernel()
def run_ub2reg_blk_stride(src: GMTensor, out: GMTensor, rows: Var, cols: Var):
    ub_src = DBuff(src.dtype, [BLK, cols], Position.UB)
    ub_out = DBuff(out.dtype, [BLK, cols], Position.UB)
    cnt = Var(0)

    rows_per_vec = CeilDiv(rows, GetVecNum())
    begin = Var(rows_per_vec * GetVecIdx())
    end = Min(begin + rows_per_vec, rows)
    with auto_sync():
        for row in range(begin, end, BLK):
            ub_src[cnt] <<= src[row : row + BLK, :]
            ub_out[cnt] <<= out[row : row + BLK, :]
            ub2reg_blk_stride_micro(ub_src[cnt], ub_out[cnt], cols)
            out[row : row + BLK, :] <<= ub_out[cnt]
            cnt += 1
    return out


@kernel()
def run_reg2ub_blk_stride(src: GMTensor, out: GMTensor, rows: Var, cols: Var):
    ub_src = DBuff(src.dtype, [BLK, cols], Position.UB)
    ub_out = DBuff(out.dtype, [BLK, cols], Position.UB)
    cnt = Var(0)

    rows_per_vec = CeilDiv(rows, GetVecNum())
    begin = Var(rows_per_vec * GetVecIdx())
    end = Min(begin + rows_per_vec, rows)
    with auto_sync():
        for row in range(begin, end, BLK):
            ub_src[cnt] <<= src[row : row + BLK, :]
            ub_out[cnt] <<= out[row : row + BLK, :]
            reg2ub_blk_stride_micro(ub_src[cnt], ub_out[cnt], cols)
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


def _c0_blk_stride_indices(lanes: int, c0: int, blk_stride: int) -> torch.Tensor:
    lane_idx = torch.arange(lanes, dtype=torch.long)
    return (lane_idx // c0) * (blk_stride * c0) + (lane_idx % c0)


def test_unary_mask_m3_sparse_positions() -> None:
    rows = BLK * _vec_num_for_device()
    cols = LANES
    src = (torch.arange(rows * cols, dtype=torch.float32).view(rows, cols) % 40 - 20) / 8.0
    src = src.to(torch.float16)
    out = torch.zeros_like(src)

    op = OpExec(run_unary_m3, out_dir="test_cust_op", simulator=True)
    actual = op(src, out, rows, cols)

    expected = torch.zeros_like(src)
    active = (torch.arange(cols, dtype=torch.int64) % 3) == 0
    expected[:, active] = torch.exp(src[:, active].to(torch.float32)).to(expected.dtype)
    if not torch.allclose(actual, expected, rtol=1e-3, atol=1e-3):
        diff = torch.abs(actual - expected)
        idx = diff.argmax().item()
        row = idx // cols
        col = idx % cols
        raise AssertionError(
            "unary_m3 mismatch at "
            f"({row}, {col}): actual={actual[row, col].item()} expected={expected[row, col].item()}"
        )


def test_ub2reg_mask_c0_group_and_zero_skipped() -> None:
    rows = BLK * _vec_num_for_device()
    cols = LANES
    src = (torch.arange(rows * cols, dtype=torch.float32).view(rows, cols) - 13.0).to(torch.float16)
    out = torch.full_like(src, -999.0)

    op = OpExec(run_ub2reg_c0, out_dir="test_cust_op", simulator=True)
    actual = op(src, out, rows, cols)

    expected = torch.zeros_like(src)
    expected[:, :C0] = src[:, :C0]
    _assert_equal(actual, expected, "ub2reg_c0")


def test_reg2ub_mask_c0_group_and_preserve_skipped() -> None:
    rows = BLK * _vec_num_for_device()
    cols = LANES
    src = (torch.arange(rows * cols, dtype=torch.float32).view(rows, cols) * 0.25 - 2.0).to(torch.float16)
    base = (torch.arange(rows * cols, dtype=torch.float32).view(rows, cols) * -0.1 + 7.0).to(torch.float16)
    out = base.clone()

    op = OpExec(run_reg2ub_c0, out_dir="test_cust_op", simulator=True)
    actual = op(src, out, rows, cols)

    expected = base.clone()
    expected[:, :C0] = src[:, :C0]
    _assert_equal(actual, expected, "reg2ub_c0")


def test_ub2reg_blk_stride_uses_c0_blocks() -> None:
    rows = BLK * _vec_num_for_device()
    cols = 256
    src = (torch.arange(rows * cols, dtype=torch.float32).view(rows, cols) * 0.5 - 101.0).to(torch.float16)
    base = torch.full_like(src, -123.0)

    op = OpExec(run_ub2reg_blk_stride, out_dir="test_cust_op", simulator=True)
    actual = op(src, base.clone(), rows, cols)

    expected = base.clone()
    gather_idx = _c0_blk_stride_indices(LANES, C0, BLK_STRIDE_C0)
    expected[:, :LANES] = src[:, gather_idx]
    _assert_equal(actual, expected, "ub2reg_blk_stride_c0")


def test_reg2ub_blk_stride_uses_c0_blocks() -> None:
    rows = BLK * _vec_num_for_device()
    cols = 256
    src = (torch.arange(rows * cols, dtype=torch.float32).view(rows, cols) * 0.125 - 17.0).to(torch.float16)
    base = (torch.arange(rows * cols, dtype=torch.float32).view(rows, cols) * -0.03125 + 3.0).to(torch.float16)

    op = OpExec(run_reg2ub_blk_stride, out_dir="test_cust_op", simulator=True)
    actual = op(src, base.clone(), rows, cols)

    expected = base.clone()
    scatter_idx = _c0_blk_stride_indices(LANES, C0, BLK_STRIDE_C0)
    expected[:, scatter_idx] = src[:, :LANES]
    _assert_equal(actual, expected, "reg2ub_blk_stride_c0")


import logging

_LOGGER = logging.getLogger(__name__)
if __name__ == "__main__":
    test_unary_mask_m3_sparse_positions()
    test_ub2reg_mask_c0_group_and_zero_skipped()
    test_reg2ub_mask_c0_group_and_preserve_skipped()
    test_ub2reg_blk_stride_uses_c0_blocks()
    test_reg2ub_blk_stride_uses_c0_blocks()
    _LOGGER.info("test_sim_micro_mask_bits passed")
