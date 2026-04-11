import builtins
import torch

from easyasc import globvars
from easyasc.a5 import *


BLK = 1
LANES = 128


@vf()
def mask_ops_micro(
    out_not: Tensor,
    out_and: Tensor,
    out_or: Tensor,
    out_xor: Tensor,
    out_mov: Tensor,
    out_sel: Tensor,
    out_inter0: Tensor,
    out_inter1: Tensor,
    out_dinter0: Tensor,
    out_dinter1: Tensor,
    out_pack_low: Tensor,
    out_pack_high: Tensor,
    out_unpack_low: Tensor,
    out_unpack_high: Tensor,
    out_upd0: Tensor,
    out_upd1: Tensor,
    out_upd2: Tensor,
    out_cnt: Tensor,
):
    dtype = out_not.dtype
    src_a = MaskReg(dtype, init_mode=MaskType.MULTI3)
    src_b = MaskReg(dtype, init_mode=MaskType.LOWEST32)
    gate = MaskReg(dtype, init_mode=MaskType.MULTI4)

    mask_not_out = MaskReg(dtype, init_mode=MaskType.ALL)
    mask_and_out = MaskReg(dtype, init_mode=MaskType.ALL)
    mask_or_out = MaskReg(dtype, init_mode=MaskType.ALL)
    mask_xor_out = MaskReg(dtype, init_mode=MaskType.ALL)
    mask_mov_out = MaskReg(dtype, init_mode=MaskType.ALL)
    mask_sel_out = MaskReg(dtype, init_mode=MaskType.NONE)

    inter0 = MaskReg(dtype, init_mode=MaskType.NONE)
    inter1 = MaskReg(dtype, init_mode=MaskType.NONE)
    dinter0 = MaskReg(dtype, init_mode=MaskType.NONE)
    dinter1 = MaskReg(dtype, init_mode=MaskType.NONE)

    pack_low = MaskReg(dtype, init_mode=MaskType.NONE)
    pack_high = MaskReg(dtype, init_mode=MaskType.NONE)
    unpack_low = MaskReg(dtype, init_mode=MaskType.NONE)
    unpack_high = MaskReg(dtype, init_mode=MaskType.NONE)

    upd = MaskReg(dtype, init_mode=MaskType.NONE)
    cnt = Var(300, DT.uint32)

    mask_not(mask_not_out, src_a, mask=gate)
    mask_and(mask_and_out, src_a, src_b, mask=gate)
    mask_or(mask_or_out, src_a, src_b, mask=gate)
    mask_xor(mask_xor_out, src_a, src_b, mask=gate)
    mask_mov(mask_mov_out, src_a, mask=gate)
    mask_sel(mask_sel_out, src_a, src_b, mask=gate)

    mask_interleave(inter0, inter1, src_a, src_b)
    mask_deinterleave(dinter0, dinter1, inter0, inter1)

    mask_pack(pack_low, src_a, low_part=True)
    mask_pack(pack_high, src_a, low_part=False)
    mask_unpack(unpack_low, pack_low, low_part=True)
    mask_unpack(unpack_high, pack_high, low_part=False)

    def emit_mask(mask: MaskReg, dst: Tensor) -> None:
        reg = Reg(dtype)
        dup(reg, 0.0)
        dup(reg, 1.0, mask=mask)
        dst[0] <<= reg

    emit_mask(mask_not_out, out_not)
    emit_mask(mask_and_out, out_and)
    emit_mask(mask_or_out, out_or)
    emit_mask(mask_xor_out, out_xor)
    emit_mask(mask_mov_out, out_mov)
    emit_mask(mask_sel_out, out_sel)
    emit_mask(inter0, out_inter0)
    emit_mask(inter1, out_inter1)
    emit_mask(dinter0, out_dinter0)
    emit_mask(dinter1, out_dinter1)
    emit_mask(pack_low, out_pack_low)
    emit_mask(pack_high, out_pack_high)
    emit_mask(unpack_low, out_unpack_low)
    emit_mask(unpack_high, out_unpack_high)

    update_mask(upd, cnt)
    emit_mask(upd, out_upd0)
    update_mask(upd, cnt)
    emit_mask(upd, out_upd1)
    update_mask(upd, cnt)
    emit_mask(upd, out_upd2)

    cnt_reg = Reg(dtype)
    dup(cnt_reg, cnt)
    out_cnt[0] <<= cnt_reg


@vf()
def movemaskspr_micro(out: Tensor):
    mask = MaskReg(out.dtype, init_mode=MaskType.NONE)
    move_mask_spr(mask)
    reg = Reg(out.dtype)
    dup(reg, 0.0)
    out[0] <<= reg


@kernel()
def run_mask_ops(
    out_not: GMTensor,
    out_and: GMTensor,
    out_or: GMTensor,
    out_xor: GMTensor,
    out_mov: GMTensor,
    out_sel: GMTensor,
    out_inter0: GMTensor,
    out_inter1: GMTensor,
    out_dinter0: GMTensor,
    out_dinter1: GMTensor,
    out_pack_low: GMTensor,
    out_pack_high: GMTensor,
    out_unpack_low: GMTensor,
    out_unpack_high: GMTensor,
    out_upd0: GMTensor,
    out_upd1: GMTensor,
    out_upd2: GMTensor,
    out_cnt: GMTensor,
    rows: Var,
    cols: Var,
):
    ub_not = DBuff(out_not.dtype, [BLK, cols], Position.UB)
    ub_and = DBuff(out_and.dtype, [BLK, cols], Position.UB)
    ub_or = DBuff(out_or.dtype, [BLK, cols], Position.UB)
    ub_xor = DBuff(out_xor.dtype, [BLK, cols], Position.UB)
    ub_mov = DBuff(out_mov.dtype, [BLK, cols], Position.UB)
    ub_sel = DBuff(out_sel.dtype, [BLK, cols], Position.UB)
    ub_inter0 = DBuff(out_inter0.dtype, [BLK, cols], Position.UB)
    ub_inter1 = DBuff(out_inter1.dtype, [BLK, cols], Position.UB)
    ub_dinter0 = DBuff(out_dinter0.dtype, [BLK, cols], Position.UB)
    ub_dinter1 = DBuff(out_dinter1.dtype, [BLK, cols], Position.UB)
    ub_pack_low = DBuff(out_pack_low.dtype, [BLK, cols], Position.UB)
    ub_pack_high = DBuff(out_pack_high.dtype, [BLK, cols], Position.UB)
    ub_unpack_low = DBuff(out_unpack_low.dtype, [BLK, cols], Position.UB)
    ub_unpack_high = DBuff(out_unpack_high.dtype, [BLK, cols], Position.UB)
    ub_upd0 = DBuff(out_upd0.dtype, [BLK, cols], Position.UB)
    ub_upd1 = DBuff(out_upd1.dtype, [BLK, cols], Position.UB)
    ub_upd2 = DBuff(out_upd2.dtype, [BLK, cols], Position.UB)
    ub_cnt = DBuff(out_cnt.dtype, [BLK, cols], Position.UB)
    idx = Var(0)

    rows_per_vec = CeilDiv(rows, GetVecNum())
    begin = Var(rows_per_vec * GetVecIdx())
    end = Min(begin + rows_per_vec, rows)
    with auto_sync():
        for row in range(begin, end, BLK):
            mask_ops_micro(
                ub_not[idx],
                ub_and[idx],
                ub_or[idx],
                ub_xor[idx],
                ub_mov[idx],
                ub_sel[idx],
                ub_inter0[idx],
                ub_inter1[idx],
                ub_dinter0[idx],
                ub_dinter1[idx],
                ub_pack_low[idx],
                ub_pack_high[idx],
                ub_unpack_low[idx],
                ub_unpack_high[idx],
                ub_upd0[idx],
                ub_upd1[idx],
                ub_upd2[idx],
                ub_cnt[idx],
            )
            out_not[row : row + BLK, :] <<= ub_not[idx]
            out_and[row : row + BLK, :] <<= ub_and[idx]
            out_or[row : row + BLK, :] <<= ub_or[idx]
            out_xor[row : row + BLK, :] <<= ub_xor[idx]
            out_mov[row : row + BLK, :] <<= ub_mov[idx]
            out_sel[row : row + BLK, :] <<= ub_sel[idx]
            out_inter0[row : row + BLK, :] <<= ub_inter0[idx]
            out_inter1[row : row + BLK, :] <<= ub_inter1[idx]
            out_dinter0[row : row + BLK, :] <<= ub_dinter0[idx]
            out_dinter1[row : row + BLK, :] <<= ub_dinter1[idx]
            out_pack_low[row : row + BLK, :] <<= ub_pack_low[idx]
            out_pack_high[row : row + BLK, :] <<= ub_pack_high[idx]
            out_unpack_low[row : row + BLK, :] <<= ub_unpack_low[idx]
            out_unpack_high[row : row + BLK, :] <<= ub_unpack_high[idx]
            out_upd0[row : row + BLK, :] <<= ub_upd0[idx]
            out_upd1[row : row + BLK, :] <<= ub_upd1[idx]
            out_upd2[row : row + BLK, :] <<= ub_upd2[idx]
            out_cnt[row : row + BLK, :] <<= ub_cnt[idx]
            idx += 1
    return (
        out_not,
        out_and,
        out_or,
        out_xor,
        out_mov,
        out_sel,
        out_inter0,
        out_inter1,
        out_dinter0,
        out_dinter1,
        out_pack_low,
        out_pack_high,
        out_unpack_low,
        out_unpack_high,
        out_upd0,
        out_upd1,
        out_upd2,
        out_cnt,
    )


@kernel()
def run_movemaskspr_not_supported(out: GMTensor, rows: Var, cols: Var):
    ub_out = DBuff(out.dtype, [BLK, cols], Position.UB)
    idx = Var(0)

    rows_per_vec = CeilDiv(rows, GetVecNum())
    begin = Var(rows_per_vec * GetVecIdx())
    end = Min(begin + rows_per_vec, rows)
    with auto_sync():
        for row in range(begin, end, BLK):
            movemaskspr_micro(ub_out[idx])
            out[row : row + BLK, :] <<= ub_out[idx]
            idx += 1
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


def _mask_mode_bits(mode: str, lanes: int) -> torch.Tensor:
    out = torch.zeros((lanes,), dtype=torch.bool)
    if mode == "ALL":
        out.fill_(True)
    elif mode == "ALLF":
        pass
    elif mode.startswith("VL"):
        count = min(max(int(mode[2:]), 0), lanes)
        if count > 0:
            out[:count] = True
    elif mode == "H":
        out[: lanes // 2] = True
    elif mode == "Q":
        out[: lanes // 4] = True
    elif mode == "M3":
        out[::3] = True
    elif mode == "M4":
        out[::4] = True
    else:
        raise ValueError(f"Unsupported mode: {mode}")
    return out


def _mask_to_tensor_rows(bits: torch.Tensor, rows: int, dtype: torch.dtype) -> torch.Tensor:
    row = bits.to(dtype=dtype)
    return row.view(1, -1).expand(rows, -1).clone()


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


def test_mask_ops_and_updatemask() -> None:
    rows = BLK * _vec_num_for_device()
    cols = LANES
    dtype = torch.float16
    outs = [torch.zeros((rows, cols), dtype=dtype) for _ in builtins.range(18)]

    op = OpExec(run_mask_ops, out_dir="test_cust_op", simulator=True)
    result = op(*outs, rows, cols)
    if not isinstance(result, tuple) or len(result) != 18:
        raise TypeError(f"Expected 18-tuple simulator result, got: {type(result)}")

    (
        out_not,
        out_and,
        out_or,
        out_xor,
        out_mov,
        out_sel,
        out_inter0,
        out_inter1,
        out_dinter0,
        out_dinter1,
        out_pack_low,
        out_pack_high,
        out_unpack_low,
        out_unpack_high,
        out_upd0,
        out_upd1,
        out_upd2,
        out_cnt,
    ) = result

    src_a = _mask_mode_bits("M3", cols)
    src_b = _mask_mode_bits("VL32", cols)
    gate = _mask_mode_bits("M4", cols)

    exp_not = torch.ones((cols,), dtype=torch.bool)
    exp_not[gate] = torch.logical_not(src_a[gate])

    exp_and = torch.ones((cols,), dtype=torch.bool)
    exp_and[gate] = torch.logical_and(src_a[gate], src_b[gate])

    exp_or = torch.ones((cols,), dtype=torch.bool)
    exp_or[gate] = torch.logical_or(src_a[gate], src_b[gate])

    exp_xor = torch.ones((cols,), dtype=torch.bool)
    exp_xor[gate] = torch.logical_xor(src_a[gate], src_b[gate])

    exp_mov = torch.ones((cols,), dtype=torch.bool)
    exp_mov[gate] = src_a[gate]

    exp_sel = torch.where(gate, src_a, src_b)

    half = cols // 2
    exp_inter0 = torch.empty((cols,), dtype=torch.bool)
    exp_inter1 = torch.empty((cols,), dtype=torch.bool)
    exp_inter0[0::2] = src_a[:half]
    exp_inter0[1::2] = src_b[:half]
    exp_inter1[0::2] = src_a[half:]
    exp_inter1[1::2] = src_b[half:]

    exp_dinter0 = torch.empty((cols,), dtype=torch.bool)
    exp_dinter1 = torch.empty((cols,), dtype=torch.bool)
    exp_dinter0[:half] = exp_inter0[0::2]
    exp_dinter1[:half] = exp_inter0[1::2]
    exp_dinter0[half:] = exp_inter1[0::2]
    exp_dinter1[half:] = exp_inter1[1::2]

    exp_pack_low = torch.zeros((cols,), dtype=torch.bool)
    exp_pack_high = torch.zeros((cols,), dtype=torch.bool)
    exp_pack_low[:half] = src_a[0::2]
    exp_pack_high[half:] = src_a[0::2]

    exp_unpack_low = torch.zeros((cols,), dtype=torch.bool)
    exp_unpack_high = torch.zeros((cols,), dtype=torch.bool)
    exp_unpack_low[0::2] = exp_pack_low[:half]
    exp_unpack_high[0::2] = exp_pack_high[half:]

    cnt0 = 300
    active0 = min(max(cnt0, 0), cols)
    cnt1 = max(cnt0 - cols, 0)
    active1 = min(max(cnt1, 0), cols)
    cnt2 = max(cnt1 - cols, 0)
    active2 = min(max(cnt2, 0), cols)
    cnt3 = max(cnt2 - cols, 0)

    exp_upd0 = torch.zeros((cols,), dtype=torch.bool)
    exp_upd1 = torch.zeros((cols,), dtype=torch.bool)
    exp_upd2 = torch.zeros((cols,), dtype=torch.bool)
    exp_upd0[:active0] = True
    exp_upd1[:active1] = True
    exp_upd2[:active2] = True

    exp_cnt = torch.full((rows, cols), float(cnt3), dtype=dtype)

    _assert_equal(out_not, _mask_to_tensor_rows(exp_not, rows, dtype), "mask_not")
    _assert_equal(out_and, _mask_to_tensor_rows(exp_and, rows, dtype), "mask_and")
    _assert_equal(out_or, _mask_to_tensor_rows(exp_or, rows, dtype), "mask_or")
    _assert_equal(out_xor, _mask_to_tensor_rows(exp_xor, rows, dtype), "mask_xor")
    _assert_equal(out_mov, _mask_to_tensor_rows(exp_mov, rows, dtype), "mask_mov")
    _assert_equal(out_sel, _mask_to_tensor_rows(exp_sel, rows, dtype), "mask_sel")
    _assert_equal(
        out_inter0,
        _mask_to_tensor_rows(exp_inter0, rows, dtype),
        "mask_interleave_dst0",
    )
    _assert_equal(
        out_inter1,
        _mask_to_tensor_rows(exp_inter1, rows, dtype),
        "mask_interleave_dst1",
    )
    _assert_equal(
        out_dinter0,
        _mask_to_tensor_rows(exp_dinter0, rows, dtype),
        "mask_deinterleave_dst0",
    )
    _assert_equal(
        out_dinter1,
        _mask_to_tensor_rows(exp_dinter1, rows, dtype),
        "mask_deinterleave_dst1",
    )
    _assert_equal(out_pack_low, _mask_to_tensor_rows(exp_pack_low, rows, dtype), "mask_pack_low")
    _assert_equal(
        out_pack_high,
        _mask_to_tensor_rows(exp_pack_high, rows, dtype),
        "mask_pack_high",
    )
    _assert_equal(
        out_unpack_low,
        _mask_to_tensor_rows(exp_unpack_low, rows, dtype),
        "mask_unpack_low",
    )
    _assert_equal(
        out_unpack_high,
        _mask_to_tensor_rows(exp_unpack_high, rows, dtype),
        "mask_unpack_high",
    )
    _assert_equal(out_upd0, _mask_to_tensor_rows(exp_upd0, rows, dtype), "update_mask_0")
    _assert_equal(out_upd1, _mask_to_tensor_rows(exp_upd1, rows, dtype), "update_mask_1")
    _assert_equal(out_upd2, _mask_to_tensor_rows(exp_upd2, rows, dtype), "update_mask_2")
    _assert_equal(out_cnt, exp_cnt, "update_mask_cnt")


def test_movemaskspr_not_supported() -> None:
    rows = BLK * _vec_num_for_device()
    cols = LANES
    out = torch.zeros((rows, cols), dtype=torch.float16)

    op = OpExec(run_movemaskspr_not_supported, out_dir="test_cust_op", simulator=True)
    try:
        op(out, rows, cols)
    except NotImplementedError as exc:
        if "SPR-related mask ops" not in str(exc):
            raise AssertionError(f"Unexpected movemaskspr exception: {exc}")
        return
    raise AssertionError("Expected movemaskspr simulator path to raise NotImplementedError")


import logging

_LOGGER = logging.getLogger(__name__)
if __name__ == "__main__":
    test_mask_ops_and_updatemask()
    test_movemaskspr_not_supported()
    _LOGGER.info("test_sim_micro_mask_ops passed")
