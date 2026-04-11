import torch

from easyasc import globvars
from easyasc.a5 import *
from easyasc.utils.castconfig import RegLayout


BLK = 1
SRC_COLS_F32 = 64
SRC_COLS_F16 = 128
SRC_COLS_FP8 = 256
SRC_COLS_I16 = 128
DST_COLS_F16 = 128
DST_COLS_F32 = 64
DST_COLS_FP8_PACKED = 64
DST_COLS_I8 = 256
DST_COLS_I32 = 64


@vf()
def cast_wide_to_narrow_micro(src: Tensor, out_zero: Tensor, out_one: Tensor):
    src_reg = Reg(DT.float)
    dst_zero = Reg(DT.half)
    dst_one = Reg(DT.half)
    mask = MaskReg(DT.half)
    cfg_zero = CastConfig(reg_layout=RegLayout.ZERO, name="cfg_zero")
    cfg_one = CastConfig(reg_layout=RegLayout.ONE, name="cfg_one")

    src_reg <<= src[0]
    cast(dst_zero, src_reg, cfg_zero, mask)
    cast(dst_one, src_reg, cfg_one, mask)
    out_zero[0] <<= dst_zero
    out_one[0] <<= dst_one


@kernel()
def run_cast_wide_to_narrow(src: GMTensor, out_zero: GMTensor, out_one: GMTensor, rows: Var):
    ub_src = DBuff(src.dtype, [BLK, SRC_COLS_F32], Position.UB)
    ub_zero = DBuff(out_zero.dtype, [BLK, DST_COLS_F16], Position.UB)
    ub_one = DBuff(out_one.dtype, [BLK, DST_COLS_F16], Position.UB)
    idx = Var(0)

    rows_per_vec = CeilDiv(rows, GetVecNum())
    begin = Var(rows_per_vec * GetVecIdx())
    end = Min(begin + rows_per_vec, rows)
    with auto_sync():
        for row in range(begin, end, BLK):
            ub_src[idx] <<= src[row : row + BLK, :]
            cast_wide_to_narrow_micro(ub_src[idx], ub_zero[idx], ub_one[idx])
            out_zero[row : row + BLK, :] <<= ub_zero[idx]
            out_one[row : row + BLK, :] <<= ub_one[idx]
            idx += 1
    return out_zero, out_one


@vf()
def cast_narrow_to_wide_micro(src: Tensor, out_zero: Tensor, out_one: Tensor):
    src_reg = Reg(DT.half)
    dst_zero = Reg(DT.float)
    dst_one = Reg(DT.float)
    mask = MaskReg(DT.float)
    cfg_zero = CastConfig(reg_layout=RegLayout.ZERO, name="cfg_zero")
    cfg_one = CastConfig(reg_layout=RegLayout.ONE, name="cfg_one")

    src_reg <<= src[0]
    cast(dst_zero, src_reg, cfg_zero, mask)
    cast(dst_one, src_reg, cfg_one, mask)
    out_zero[0] <<= dst_zero
    out_one[0] <<= dst_one


@kernel()
def run_cast_narrow_to_wide(src: GMTensor, out_zero: GMTensor, out_one: GMTensor, rows: Var):
    ub_src = DBuff(src.dtype, [BLK, SRC_COLS_F16], Position.UB)
    ub_zero = DBuff(out_zero.dtype, [BLK, DST_COLS_F32], Position.UB)
    ub_one = DBuff(out_one.dtype, [BLK, DST_COLS_F32], Position.UB)
    idx = Var(0)

    rows_per_vec = CeilDiv(rows, GetVecNum())
    begin = Var(rows_per_vec * GetVecIdx())
    end = Min(begin + rows_per_vec, rows)
    with auto_sync():
        for row in range(begin, end, BLK):
            ub_src[idx] <<= src[row : row + BLK, :]
            cast_narrow_to_wide_micro(ub_src[idx], ub_zero[idx], ub_one[idx])
            out_zero[row : row + BLK, :] <<= ub_zero[idx]
            out_one[row : row + BLK, :] <<= ub_one[idx]
            idx += 1
    return out_zero, out_one


@vf()
def cast_same_width_snapshot_micro(src: Tensor, out: Tensor):
    reg = Reg(DT.half)
    mask = MaskReg(DT.half, init_mode=MaskType.LOWEST8)
    cfg = CastConfig(reg_layout=RegLayout.THREE, name="cfg_same")

    reg <<= src[0]
    cast(reg, reg, cfg, mask)
    out[0] <<= reg


@kernel()
def run_cast_same_width_snapshot(src: GMTensor, out: GMTensor, rows: Var):
    ub_src = DBuff(src.dtype, [BLK, SRC_COLS_F16], Position.UB)
    ub_out = DBuff(out.dtype, [BLK, DST_COLS_F16], Position.UB)
    idx = Var(0)

    rows_per_vec = CeilDiv(rows, GetVecNum())
    begin = Var(rows_per_vec * GetVecIdx())
    end = Min(begin + rows_per_vec, rows)
    with auto_sync():
        for row in range(begin, end, BLK):
            ub_src[idx] <<= src[row : row + BLK, :]
            cast_same_width_snapshot_micro(ub_src[idx], ub_out[idx])
            out[row : row + BLK, :] <<= ub_out[idx]
            idx += 1
    return out


@vf()
def cast_saturate_micro(src: Tensor, out_sat: Tensor, out_inf: Tensor):
    src_reg = Reg(DT.float)
    dst_sat = Reg(DT.int8)
    dst_inf = Reg(DT.half)
    mask_sat = MaskReg(DT.int8)
    mask_inf = MaskReg(DT.half)
    cfg_sat = CastConfig(reg_layout=RegLayout.ZERO, saturate=True, name="cfg_sat")
    cfg_inf = CastConfig(reg_layout=RegLayout.ZERO, saturate=False, name="cfg_inf")

    src_reg <<= src[0]
    cast(dst_sat, src_reg, cfg_sat, mask_sat)
    cast(dst_inf, src_reg, cfg_inf, mask_inf)
    out_sat[0] <<= dst_sat
    out_inf[0] <<= dst_inf


@kernel()
def run_cast_saturate(src: GMTensor, out_sat: GMTensor, out_inf: GMTensor, rows: Var):
    ub_src = DBuff(src.dtype, [BLK, SRC_COLS_F32], Position.UB)
    ub_sat = DBuff(out_sat.dtype, [BLK, DST_COLS_I8], Position.UB)
    ub_inf = DBuff(out_inf.dtype, [BLK, DST_COLS_F16], Position.UB)
    idx = Var(0)

    rows_per_vec = CeilDiv(rows, GetVecNum())
    begin = Var(rows_per_vec * GetVecIdx())
    end = Min(begin + rows_per_vec, rows)
    with auto_sync():
        for row in range(begin, end, BLK):
            ub_src[idx] <<= src[row : row + BLK, :]
            cast_saturate_micro(ub_src[idx], ub_sat[idx], ub_inf[idx])
            out_sat[row : row + BLK, :] <<= ub_sat[idx]
            out_inf[row : row + BLK, :] <<= ub_inf[idx]
            idx += 1
    return out_sat, out_inf


@vf()
def cast_invalid_layout_micro(src: Tensor, out: Tensor):
    src_reg = Reg(DT.float)
    dst_reg = Reg(DT.half)
    mask = MaskReg(DT.half)
    cfg_bad = CastConfig(reg_layout=RegLayout.TWO, name="cfg_bad")

    src_reg <<= src[0]
    cast(dst_reg, src_reg, cfg_bad, mask)
    out[0] <<= dst_reg


@kernel()
def run_cast_invalid_layout(src: GMTensor, out: GMTensor, rows: Var):
    ub_src = DBuff(src.dtype, [BLK, SRC_COLS_F32], Position.UB)
    ub_out = DBuff(out.dtype, [BLK, DST_COLS_F16], Position.UB)
    idx = Var(0)

    rows_per_vec = CeilDiv(rows, GetVecNum())
    begin = Var(rows_per_vec * GetVecIdx())
    end = Min(begin + rows_per_vec, rows)
    with auto_sync():
        for row in range(begin, end, BLK):
            ub_src[idx] <<= src[row : row + BLK, :]
            cast_invalid_layout_micro(ub_src[idx], ub_out[idx])
            out[row : row + BLK, :] <<= ub_out[idx]
            idx += 1
    return out


@vf()
def cast_unsupported_dtype_micro(src: Tensor, out: Tensor):
    src_reg = Reg(DT.int16)
    dst_reg = Reg(DT.int)
    mask = MaskReg(DT.int)
    cfg = CastConfig(reg_layout=RegLayout.ZERO, name="cfg_i16")

    src_reg <<= src[0]
    cast(dst_reg, src_reg, cfg, mask)
    out[0] <<= dst_reg


@kernel()
def run_cast_unsupported_dtype(src: GMTensor, out: GMTensor, rows: Var):
    ub_src = DBuff(src.dtype, [BLK, SRC_COLS_I16], Position.UB)
    ub_out = DBuff(out.dtype, [BLK, DST_COLS_I32], Position.UB)
    idx = Var(0)

    rows_per_vec = CeilDiv(rows, GetVecNum())
    begin = Var(rows_per_vec * GetVecIdx())
    end = Min(begin + rows_per_vec, rows)
    with auto_sync():
        for row in range(begin, end, BLK):
            ub_src[idx] <<= src[row : row + BLK, :]
            cast_unsupported_dtype_micro(ub_src[idx], ub_out[idx])
            out[row : row + BLK, :] <<= ub_out[idx]
            idx += 1
    return out


@vf()
def cast_float_to_fp8_pack4_micro(src: Tensor, out_e5m2: Tensor, out_e4m3: Tensor):
    src_reg = Reg(DT.float)
    dst_e5m2 = Reg(DT.e5m2)
    dst_e4m3 = Reg(DT.e4m3)
    mask_e5m2 = MaskReg(DT.e5m2)
    mask_e4m3 = MaskReg(DT.e4m3)
    cfg_zero = CastConfig(reg_layout=RegLayout.ZERO, name="cfg_zero")

    src_reg <<= src[0]
    cast(dst_e5m2, src_reg, cfg_zero, mask_e5m2)
    cast(dst_e4m3, src_reg, cfg_zero, mask_e4m3)
    out_e5m2[0] <<= dst_e5m2.pack4()
    out_e4m3[0] <<= dst_e4m3.pack4()


@kernel()
def run_cast_float_to_fp8_pack4(src: GMTensor, out_e5m2: GMTensor, out_e4m3: GMTensor, rows: Var):
    ub_src = DBuff(src.dtype, [BLK, SRC_COLS_F32], Position.UB)
    ub_e5m2 = DBuff(out_e5m2.dtype, [BLK, DST_COLS_FP8_PACKED], Position.UB)
    ub_e4m3 = DBuff(out_e4m3.dtype, [BLK, DST_COLS_FP8_PACKED], Position.UB)
    idx = Var(0)

    rows_per_vec = CeilDiv(rows, GetVecNum())
    begin = Var(rows_per_vec * GetVecIdx())
    end = Min(begin + rows_per_vec, rows)
    with auto_sync():
        for row in range(begin, end, BLK):
            ub_src[idx] <<= src[row : row + BLK, :]
            cast_float_to_fp8_pack4_micro(ub_src[idx], ub_e5m2[idx], ub_e4m3[idx])
            out_e5m2[row : row + BLK, :] <<= ub_e5m2[idx]
            out_e4m3[row : row + BLK, :] <<= ub_e4m3[idx]
            idx += 1
    return out_e5m2, out_e4m3


@vf()
def cast_fp8_to_float_micro(src_e5m2: Tensor, src_e4m3: Tensor, out_e5m2: Tensor, out_e4m3: Tensor):
    src_e5m2_reg = Reg(DT.e5m2)
    src_e4m3_reg = Reg(DT.e4m3)
    dst_e5m2 = Reg(DT.float)
    dst_e4m3 = Reg(DT.float)
    mask = MaskReg(DT.float)
    cfg_zero = CastConfig(reg_layout=RegLayout.ZERO, name="cfg_zero")

    src_e5m2_reg <<= src_e5m2[0]
    src_e4m3_reg <<= src_e4m3[0]
    cast(dst_e5m2, src_e5m2_reg, cfg_zero, mask)
    cast(dst_e4m3, src_e4m3_reg, cfg_zero, mask)
    out_e5m2[0] <<= dst_e5m2
    out_e4m3[0] <<= dst_e4m3


@kernel()
def run_cast_fp8_to_float(
    src_e5m2: GMTensor,
    src_e4m3: GMTensor,
    out_e5m2: GMTensor,
    out_e4m3: GMTensor,
    rows: Var,
):
    ub_src_e5m2 = DBuff(src_e5m2.dtype, [BLK, SRC_COLS_FP8], Position.UB)
    ub_src_e4m3 = DBuff(src_e4m3.dtype, [BLK, SRC_COLS_FP8], Position.UB)
    ub_out_e5m2 = DBuff(out_e5m2.dtype, [BLK, DST_COLS_F32], Position.UB)
    ub_out_e4m3 = DBuff(out_e4m3.dtype, [BLK, DST_COLS_F32], Position.UB)
    idx = Var(0)

    rows_per_vec = CeilDiv(rows, GetVecNum())
    begin = Var(rows_per_vec * GetVecIdx())
    end = Min(begin + rows_per_vec, rows)
    with auto_sync():
        for row in range(begin, end, BLK):
            ub_src_e5m2[idx] <<= src_e5m2[row : row + BLK, :]
            ub_src_e4m3[idx] <<= src_e4m3[row : row + BLK, :]
            cast_fp8_to_float_micro(ub_src_e5m2[idx], ub_src_e4m3[idx], ub_out_e5m2[idx], ub_out_e4m3[idx])
            out_e5m2[row : row + BLK, :] <<= ub_out_e5m2[idx]
            out_e4m3[row : row + BLK, :] <<= ub_out_e4m3[idx]
            idx += 1
    return out_e5m2, out_e4m3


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
    lhs = actual
    rhs = expected
    if str(lhs.dtype).startswith("torch.float8_") or str(rhs.dtype).startswith("torch.float8_"):
        lhs = lhs.float()
        rhs = rhs.float()

    if torch.equal(lhs, rhs):
        return

    mismatch = lhs != rhs
    if lhs.is_floating_point() and rhs.is_floating_point():
        same_nan = torch.isnan(lhs) & torch.isnan(rhs)
        mismatch = mismatch & (~same_nan)
    if not bool(mismatch.any()):
        return
    idx = mismatch.nonzero(as_tuple=False)[0].tolist()
    raise AssertionError(
        f"{label} mismatch at index {idx}: actual={lhs[tuple(idx)].item()} expected={rhs[tuple(idx)].item()}"
    )


def _assert_equal_allow_nan(actual: torch.Tensor, expected: torch.Tensor, label: str) -> None:
    same_nan = torch.isnan(actual) == torch.isnan(expected)
    if not bool(torch.all(same_nan).item()):
        idx = (same_nan == 0).nonzero(as_tuple=False)[0].tolist()
        raise AssertionError(f"{label} NaN pattern mismatch at index {idx}")
    finite_mask = ~torch.isnan(expected)
    if not bool(finite_mask.any().item()):
        return
    if torch.equal(actual[finite_mask], expected[finite_mask]):
        return
    diff_idx = (actual[finite_mask] != expected[finite_mask]).nonzero(as_tuple=False)[0].item()
    flat = finite_mask.view(-1).nonzero(as_tuple=False)[diff_idx].item()
    row = flat // int(actual.shape[1])
    col = flat % int(actual.shape[1])
    raise AssertionError(
        f"{label} mismatch at ({row}, {col}): actual={actual[row, col].item()} expected={expected[row, col].item()}"
    )


def _float8_is_supported() -> bool:
    return hasattr(torch, "float8_e5m2") and hasattr(torch, "float8_e4m3fn")


def test_cast_layout_wide_to_narrow() -> None:
    rows = BLK * _vec_num_for_device()
    src = (torch.arange(rows * SRC_COLS_F32, dtype=torch.float32).view(rows, SRC_COLS_F32) * 0.25) - 9.0
    out_zero = torch.zeros((rows, DST_COLS_F16), dtype=torch.float16)
    out_one = torch.zeros((rows, DST_COLS_F16), dtype=torch.float16)

    op = OpExec(run_cast_wide_to_narrow, out_dir="test_cust_op", simulator=True)
    result = op(src, out_zero, out_one, rows)
    if not isinstance(result, tuple) or len(result) != 2:
        raise TypeError(f"Expected 2-tuple simulator result, got: {type(result)}")

    actual_zero, actual_one = result
    src_half = src.to(torch.float16)
    expected_zero = torch.zeros_like(actual_zero)
    expected_one = torch.zeros_like(actual_one)
    expected_zero[:, 0::2] = src_half
    expected_one[:, 1::2] = src_half

    _assert_equal(actual_zero, expected_zero, "micro_cast_f32_to_f16_zero")
    _assert_equal(actual_one, expected_one, "micro_cast_f32_to_f16_one")


def test_cast_layout_narrow_to_wide() -> None:
    rows = BLK * _vec_num_for_device()
    src = (torch.arange(rows * SRC_COLS_F16, dtype=torch.float32).view(rows, SRC_COLS_F16) % 31 - 15).to(torch.float16)
    out_zero = torch.zeros((rows, DST_COLS_F32), dtype=torch.float32)
    out_one = torch.zeros((rows, DST_COLS_F32), dtype=torch.float32)

    op = OpExec(run_cast_narrow_to_wide, out_dir="test_cust_op", simulator=True)
    result = op(src, out_zero, out_one, rows)
    if not isinstance(result, tuple) or len(result) != 2:
        raise TypeError(f"Expected 2-tuple simulator result, got: {type(result)}")

    actual_zero, actual_one = result
    expected_zero = src[:, 0::2].to(torch.float32)
    expected_one = src[:, 1::2].to(torch.float32)

    _assert_equal(actual_zero, expected_zero, "micro_cast_f16_to_f32_zero")
    _assert_equal(actual_one, expected_one, "micro_cast_f16_to_f32_one")


def test_cast_same_width_snapshot_and_mask_zeroing() -> None:
    rows = BLK * _vec_num_for_device()
    src = ((torch.arange(rows * SRC_COLS_F16, dtype=torch.float32).view(rows, SRC_COLS_F16) * 0.1) - 2.0).to(
        torch.float16
    )
    out = torch.zeros((rows, DST_COLS_F16), dtype=torch.float16)

    op = OpExec(run_cast_same_width_snapshot, out_dir="test_cust_op", simulator=True)
    actual = op(src, out, rows)

    expected = torch.zeros_like(src)
    expected[:, :8] = src[:, :8]
    _assert_equal(actual, expected, "micro_cast_same_width_snapshot")


def test_cast_saturate_and_inf_behavior() -> None:
    rows = BLK * _vec_num_for_device()
    src = torch.zeros((rows, SRC_COLS_F32), dtype=torch.float32)
    pattern = torch.tensor(
        [
            -300.0,
            -129.0,
            -128.0,
            -1.5,
            0.0,
            1.2,
            127.0,
            128.0,
            300.0,
            65504.0,
            70000.0,
            -70000.0,
            float("inf"),
            float("-inf"),
            float("nan"),
            42.0,
        ],
        dtype=torch.float32,
    )
    src[:, : int(pattern.numel())] = pattern

    out_sat = torch.zeros((rows, DST_COLS_I8), dtype=torch.int8)
    out_inf = torch.zeros((rows, DST_COLS_F16), dtype=torch.float16)

    op = OpExec(run_cast_saturate, out_dir="test_cust_op", simulator=True)
    result = op(src, out_sat, out_inf, rows)
    if not isinstance(result, tuple) or len(result) != 2:
        raise TypeError(f"Expected 2-tuple simulator result, got: {type(result)}")

    actual_sat, actual_inf = result

    work = src.to(torch.float64)
    finite = torch.isfinite(work)
    if bool(finite.any().item()):
        work[finite] = torch.clamp(work[finite], min=-128.0, max=127.0)
    pos_inf = work == float("inf")
    if bool(pos_inf.any().item()):
        work[pos_inf] = 127.0
    neg_inf = work == float("-inf")
    if bool(neg_inf.any().item()):
        work[neg_inf] = -128.0
    nan_mask = torch.isnan(work)
    if bool(nan_mask.any().item()):
        work[nan_mask] = 0.0

    sat_values = work.to(torch.int8)
    expected_sat = torch.zeros_like(actual_sat)
    expected_sat[:, 0::4] = sat_values

    expected_inf = torch.zeros_like(actual_inf)
    expected_inf[:, 0::2] = src.to(torch.float16)

    _assert_equal(actual_sat, expected_sat, "micro_cast_saturate_int8")
    _assert_equal_allow_nan(actual_inf, expected_inf, "micro_cast_nonsat_half")


def test_cast_invalid_layout_raises() -> None:
    rows = BLK * _vec_num_for_device()
    src = torch.zeros((rows, SRC_COLS_F32), dtype=torch.float32)
    out = torch.zeros((rows, DST_COLS_F16), dtype=torch.float16)

    op = OpExec(run_cast_invalid_layout, out_dir="test_cust_op", simulator=True)
    try:
        op(src, out, rows)
    except ValueError as exc:
        if "RegLayout TWO is invalid for ratio 2" not in str(exc):
            raise AssertionError(f"unexpected ValueError message: {exc}")
    else:
        raise AssertionError("Expected ValueError for invalid RegLayout in ratio-2 cast")


def test_cast_unsupported_dtype_raises() -> None:
    rows = BLK * _vec_num_for_device()
    src = torch.zeros((rows, SRC_COLS_I16), dtype=torch.int16)
    out = torch.zeros((rows, DST_COLS_I32), dtype=torch.int32)

    op = OpExec(run_cast_unsupported_dtype, out_dir="test_cust_op", simulator=True)
    try:
        op(src, out, rows)
    except NotImplementedError as exc:
        if "src dtype is not supported yet" not in str(exc):
            raise AssertionError(f"unexpected NotImplementedError message: {exc}")
    else:
        raise AssertionError("Expected NotImplementedError for unsupported dtype cast")


def test_cast_float_to_fp8_pack4() -> None:
    if not _float8_is_supported():
        return

    rows = BLK * _vec_num_for_device()
    src = (torch.arange(rows * SRC_COLS_F32, dtype=torch.float32).view(rows, SRC_COLS_F32) * 0.125) - 5.0
    out_e5m2 = torch.zeros((rows, DST_COLS_FP8_PACKED), dtype=torch.float8_e5m2)  # type: ignore[attr-defined]
    out_e4m3 = torch.zeros((rows, DST_COLS_FP8_PACKED), dtype=torch.float8_e4m3fn)  # type: ignore[attr-defined]

    op = OpExec(run_cast_float_to_fp8_pack4, out_dir="test_cust_op", simulator=True)
    result = op(src, out_e5m2, out_e4m3, rows)
    if not isinstance(result, tuple) or len(result) != 2:
        raise TypeError(f"Expected 2-tuple simulator result, got: {type(result)}")

    actual_e5m2, actual_e4m3 = result
    expected_e5m2 = src.to(torch.float8_e5m2)  # type: ignore[attr-defined]
    expected_e4m3 = src.to(torch.float8_e4m3fn)  # type: ignore[attr-defined]

    _assert_equal(actual_e5m2, expected_e5m2, "micro_cast_f32_to_e5m2_pack4")
    _assert_equal(actual_e4m3, expected_e4m3, "micro_cast_f32_to_e4m3_pack4")


def test_cast_fp8_to_float_layout_zero() -> None:
    if not _float8_is_supported():
        return

    rows = BLK * _vec_num_for_device()
    torch.manual_seed(0)
    src_e5m2 = torch.randn((rows, SRC_COLS_FP8), dtype=torch.float32).to(torch.float8_e5m2)  # type: ignore[attr-defined]
    src_e4m3 = torch.randn((rows, SRC_COLS_FP8), dtype=torch.float32).to(torch.float8_e4m3fn)  # type: ignore[attr-defined]
    out_e5m2 = torch.zeros((rows, DST_COLS_F32), dtype=torch.float32)
    out_e4m3 = torch.zeros((rows, DST_COLS_F32), dtype=torch.float32)

    op = OpExec(run_cast_fp8_to_float, out_dir="test_cust_op", simulator=True)
    result = op(src_e5m2, src_e4m3, out_e5m2, out_e4m3, rows)
    if not isinstance(result, tuple) or len(result) != 2:
        raise TypeError(f"Expected 2-tuple simulator result, got: {type(result)}")

    actual_e5m2, actual_e4m3 = result
    expected_e5m2 = src_e5m2[:, 0::4].to(torch.float32)
    expected_e4m3 = src_e4m3[:, 0::4].to(torch.float32)

    _assert_equal(actual_e5m2, expected_e5m2, "micro_cast_e5m2_to_f32_layout_zero")
    _assert_equal(actual_e4m3, expected_e4m3, "micro_cast_e4m3_to_f32_layout_zero")


import logging

_LOGGER = logging.getLogger(__name__)
if __name__ == "__main__":
    test_cast_layout_wide_to_narrow()
    test_cast_layout_narrow_to_wide()
    test_cast_same_width_snapshot_and_mask_zeroing()
    test_cast_saturate_and_inf_behavior()
    test_cast_invalid_layout_raises()
    test_cast_unsupported_dtype_raises()
    test_cast_float_to_fp8_pack4()
    test_cast_fp8_to_float_layout_zero()
    _LOGGER.info("test_sim_micro_cast passed")
