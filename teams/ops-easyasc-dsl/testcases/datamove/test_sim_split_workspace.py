import torch

from easyasc import globvars
from easyasc.a5 import *


BLK = 1
COLS = 128


@kernel()
def run_split_workspace_vec(src: GMTensor, out: GMTensor, rows: Var, cols: Var):
    workspace = split_workspace(DT.half, [rows, cols], name="workspace")
    ub = Tensor(DT.half, [BLK, cols], Position.UB)

    rows_per_vec = CeilDiv(rows, GetVecNum())
    begin = Var(rows_per_vec * GetVecIdx())
    end = Min(begin + rows_per_vec, rows)

    with auto_sync():
        for row in range(begin, end, BLK):
            ub <<= src[row : row + BLK, :]
            workspace[row : row + BLK, :] <<= ub
            ub <<= workspace[row : row + BLK, :]
            out[row : row + BLK, :] <<= ub
    return out


@kernel()
def run_split_workspace_vec_nd(src: GMTensor, out: GMTensor, depth: Var, rows: Var, cols: Var):
    workspace = split_workspace(DT.half, [depth, rows, cols], name="workspace_nd")
    ub = Tensor(DT.half, [BLK, cols], Position.UB)

    with auto_sync():
        with If(GetVecIdx() == 0):
            for depth_idx in range(depth):
                for row in range(rows):
                    ub <<= src[depth_idx, row : row + BLK, :]
                    workspace[depth_idx, row : row + BLK, :] <<= ub
                    ub <<= workspace[depth_idx, row : row + BLK, :]
                    out[depth_idx, row : row + BLK, :] <<= ub
    return out


@kernel()
def run_split_workspace_multi(src: GMTensor, out0: GMTensor, out1: GMTensor, rows: Var, cols: Var):
    workspace0 = split_workspace(DT.half, [rows, cols], name="workspace0")
    workspace1 = split_workspace(DT.half, [rows, cols], name="workspace1")
    ub = Tensor(DT.half, [BLK, cols], Position.UB)

    rows_per_vec = CeilDiv(rows, GetVecNum())
    begin = Var(rows_per_vec * GetVecIdx())
    end = Min(begin + rows_per_vec, rows)

    with auto_sync():
        for row in range(begin, end, BLK):
            ub <<= src[row : row + BLK, :]
            workspace0[row : row + BLK, :] <<= ub
            ub <<= workspace0[row : row + BLK, :]
            workspace1[row : row + BLK, :] <<= ub
            ub <<= workspace0[row : row + BLK, :]
            out0[row : row + BLK, :] <<= ub
            ub <<= workspace1[row : row + BLK, :]
            out1[row : row + BLK, :] <<= ub
    return out0, out1


@kernel()
def run_split_workspace_cube(out: GMTensor, rows: Var, cols: Var):
    workspace = split_workspace(DT.half, [rows, cols], name="workspace_cube")
    l1 = Tensor(DT.half, [16, 16], Position.L1)
    l0a = Tensor(DT.half, [16, 16], Position.L0A)
    ub = Tensor(DT.half, [BLK, cols], Position.UB)
    l0a <<= l1

    with auto_sync():
        with If(GetVecIdx() == 0):
            for row in range(rows):
                ub <<= workspace[row : row + BLK, :]
                out[row : row + BLK, :] <<= ub
    return out


@kernel()
def run_split_workspace_cube_nd(out: GMTensor, depth: Var, rows: Var, cols: Var):
    workspace = split_workspace(DT.half, [depth, rows, cols], name="workspace_cube_nd")
    l1 = Tensor(DT.half, [16, 16], Position.L1)
    l0a = Tensor(DT.half, [16, 16], Position.L0A)
    ub = Tensor(DT.half, [BLK, cols], Position.UB)
    l0a <<= l1

    with auto_sync():
        with If(GetVecIdx() == 0):
            for depth_idx in range(depth):
                for row in range(rows):
                    ub <<= workspace[depth_idx, row : row + BLK, :]
                    out[depth_idx, row : row + BLK, :] <<= ub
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


def test_sim_split_workspace_vec_roundtrip() -> None:
    rows = _vec_num_for_device()
    src = torch.randn(rows, COLS, dtype=torch.float16)
    out_init = torch.zeros_like(src)

    op = OpExec(
        run_split_workspace_vec,
        "test_sim_split_workspace_vec_roundtrip",
        simulator=True,
    )
    out = op(src, out_init, rows, COLS)

    if out.dtype != src.dtype:
        raise AssertionError(f"split workspace dtype mismatch: out={out.dtype}, src={src.dtype}")
    if not torch.equal(out, src):
        diff = torch.max(torch.abs(out - src)).item()
        raise AssertionError(f"split workspace vec roundtrip mismatch, max_abs_diff={diff}")


def test_sim_split_workspace_vec_nd_roundtrip() -> None:
    depth = 3
    rows = 4
    src = torch.randn(depth, rows, COLS, dtype=torch.float16)
    out_init = torch.zeros_like(src)

    op = OpExec(
        run_split_workspace_vec_nd,
        "test_sim_split_workspace_vec_nd_roundtrip",
        simulator=True,
    )
    out = op(src, out_init, depth, rows, COLS)

    if out.dtype != src.dtype:
        raise AssertionError(f"split workspace nd dtype mismatch: out={out.dtype}, src={src.dtype}")
    if out.shape != src.shape:
        raise AssertionError(f"split workspace nd shape mismatch: out={tuple(out.shape)}, src={tuple(src.shape)}")
    if not torch.equal(out, src):
        diff = torch.max(torch.abs(out - src)).item()
        raise AssertionError(f"split workspace nd roundtrip mismatch, max_abs_diff={diff}")


def test_sim_split_workspace_multiple_segments() -> None:
    rows = _vec_num_for_device()
    src = torch.randn(rows, COLS, dtype=torch.float16)
    out0_init = torch.zeros_like(src)
    out1_init = torch.zeros_like(src)

    op = OpExec(
        run_split_workspace_multi,
        "test_sim_split_workspace_multiple_segments",
        simulator=True,
    )
    out0, out1 = op(src, out0_init, out1_init, rows, COLS)

    if not torch.equal(out0, src):
        diff0 = torch.max(torch.abs(out0 - src)).item()
        raise AssertionError(f"workspace0 mismatch, max_abs_diff={diff0}")
    if not torch.equal(out1, src):
        diff1 = torch.max(torch.abs(out1 - src)).item()
        raise AssertionError(f"workspace1 mismatch, max_abs_diff={diff1}")


def test_sim_split_workspace_cube_path_allocates_output() -> None:
    rows = 4
    cols = 8
    expected = torch.zeros((rows, cols), dtype=torch.float16)
    out_init = torch.full((rows, cols), 7.0, dtype=torch.float16)

    op = OpExec(
        run_split_workspace_cube,
        "test_sim_split_workspace_cube_path_allocates_output",
        simulator=True,
    )
    out = op(out_init, rows, cols)

    if out.shape != expected.shape:
        raise AssertionError(f"split workspace cube output shape mismatch: {out.shape} vs {expected.shape}")
    if not torch.equal(out, expected):
        diff = torch.max(torch.abs(out - expected)).item()
        raise AssertionError(f"split workspace cube output mismatch, max_abs_diff={diff}")


def test_sim_split_workspace_cube_nd_path_allocates_output() -> None:
    depth = 2
    rows = 4
    cols = 8
    expected = torch.zeros((depth, rows, cols), dtype=torch.float16)
    out_init = torch.full((depth, rows, cols), 7.0, dtype=torch.float16)

    op = OpExec(
        run_split_workspace_cube_nd,
        "test_sim_split_workspace_cube_nd_path_allocates_output",
        simulator=True,
    )
    out = op(out_init, depth, rows, cols)

    if out.shape != expected.shape:
        raise AssertionError(f"split workspace cube nd output shape mismatch: {out.shape} vs {expected.shape}")
    if not torch.equal(out, expected):
        diff = torch.max(torch.abs(out - expected)).item()
        raise AssertionError(f"split workspace cube nd output mismatch, max_abs_diff={diff}")
