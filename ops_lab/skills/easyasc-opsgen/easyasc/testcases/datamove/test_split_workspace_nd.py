import torch

from easyasc.a5 import *


BLK = 1
COLS = 128


@kernel()
def split_workspace_nd_kernel(src: GMTensor, out: GMTensor, depth: Var, rows: Var, cols: Var):
    workspace = split_workspace(DT.half, [depth, rows, cols], name="workspace_nd")
    ub = Tensor(DT.half, [BLK, cols], Position.UB)

    if GetVecIdx() == 0:
        for depth_idx in range(depth):
            for row in range(rows):
                ub <<= src[depth_idx, row : row + BLK, :]
                bar_all()
                workspace[depth_idx, row : row + BLK, :] <<= ub
                bar_all()
                ub <<= workspace[depth_idx, row : row + BLK, :]
                bar_all()
                out[depth_idx, row : row + BLK, :] <<= ub
    return out


def test_split_workspace_nd_roundtrip(tmp_path) -> None:
    torch.manual_seed(0)

    depth = 3
    rows = 4
    cols = COLS
    src = torch.randn(depth, rows, cols, dtype=torch.float16)
    out_init = torch.zeros_like(src)

    out = OpExec(
        split_workspace_nd_kernel,
        str(tmp_path / "split_workspace_nd"),
        simulator=True,
        gen_only=True,
    )(
        src,
        out_init,
        depth,
        rows,
        cols,
    )

    torch.testing.assert_close(out, src, rtol=0.0, atol=0.0)


def test_split_workspace_codegen_uses_dtype_sized_workspace(tmp_path) -> None:
    torch.manual_seed(0)

    depth = 3
    rows = 4
    cols = COLS
    src = torch.randn(depth, rows, cols, dtype=torch.float16)
    out_init = torch.zeros_like(src)
    out_dir = tmp_path / "split_workspace_nd_codegen"

    OpExec(
        split_workspace_nd_kernel,
        str(out_dir),
        gen_only=True,
    )(
        src,
        out_init,
        depth,
        rows,
        cols,
    )

    host_text = (out_dir / "op_host" / "split_workspace_nd_kernel.cpp").read_text(encoding="utf-8")
    assert "size_t userWorkspaceSize = (depth * rows * cols) * sizeof(uint16_t);" in host_text
