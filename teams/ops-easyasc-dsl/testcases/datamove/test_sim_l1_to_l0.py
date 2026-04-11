import builtins

import torch

from easyasc import globvars
from easyasc.a5 import *
from easyasc.simulator.cube import Cube
from easyasc.simulator.pipe import MTE1Pipe, SimInstruction
from easyasc.simulator.pipe_mte2 import MTE2Pipe
from easyasc.utils.instruction import Instruction


def _align16(value: int) -> int:
    return ((value + 15) // 16) * 16


def _align_to(value: int, align: int) -> int:
    if align <= 0:
        raise ValueError(f"align must be positive, got: {align}")
    return ((value + align - 1) // align) * align


def _encode_nd_to_nz(src_nd: torch.Tensor, m_src: int) -> torch.Tensor:
    if src_nd.dim() != 2:
        raise ValueError(f"src_nd must be 2D, got dim={src_nd.dim()}")
    m_rows = int(src_nd.shape[0])
    n_cols = int(src_nd.shape[1])
    elem_size = int(src_nd.element_size())
    if elem_size <= 0 or (32 % elem_size) != 0:
        raise ValueError(f"Unsupported dtype element size for NZ encode: {elem_size}")
    if m_rows > m_src:
        raise ValueError(f"m_rows={m_rows} cannot exceed m_src={m_src}")
    c0 = 32 // elem_size
    stride_m = _align16(m_src)
    block_count = (n_cols + c0 - 1) // c0
    panel = src_nd.new_zeros((block_count, stride_m, c0))

    full_blocks = n_cols // c0
    if full_blocks > 0:
        panel[:full_blocks, :m_rows, :].copy_(
            src_nd[:, : full_blocks * c0].reshape(m_rows, full_blocks, c0).permute(1, 0, 2)
        )
    tail = n_cols - full_blocks * c0
    if tail > 0:
        panel[full_blocks, :m_rows, :tail].copy_(src_nd[:, full_blocks * c0 :])

    flat = panel.reshape(-1)
    if m_src <= 0:
        raise ValueError(f"m_src must be positive, got: {m_src}")
    if int(flat.numel()) % m_src != 0:
        raise ValueError(f"Cannot reshape NZ flat buffer into 2D with m_src={m_src}, numel={int(flat.numel())}")
    return flat.reshape(m_src, int(flat.numel()) // m_src).contiguous()


def _decode_nz_to_nd(src_nz: torch.Tensor, m_rows: int, n_cols: int) -> torch.Tensor:
    if src_nz.dim() != 2:
        raise ValueError(f"src_nz must be 2D, got dim={src_nz.dim()}")
    elem_size = int(src_nz.element_size())
    if elem_size <= 0 or (32 % elem_size) != 0:
        raise ValueError(f"Unsupported dtype element size for NZ decode: {elem_size}")
    c0 = 32 // elem_size
    stride_m = _align16(m_rows)
    block_count = (n_cols + c0 - 1) // c0
    needed = block_count * stride_m * c0
    flat = src_nz.reshape(-1)
    if needed > int(flat.numel()):
        raise MemoryError(
            f"NZ decode source too small: need={needed}, have={int(flat.numel())}, "
            f"m_rows={m_rows}, n_cols={n_cols}, c0={c0}, aligned_m_rows={stride_m}"
        )
    panel = flat[:needed].reshape(block_count, stride_m, c0)
    out = src_nz.new_zeros((m_rows, n_cols))
    full_blocks = n_cols // c0
    if full_blocks > 0:
        out[:, : full_blocks * c0].copy_(
            panel[:full_blocks, :m_rows, :].permute(1, 0, 2).reshape(m_rows, full_blocks * c0)
        )
    tail = n_cols - full_blocks * c0
    if tail > 0:
        out[:, full_blocks * c0 :].copy_(panel[full_blocks, :m_rows, :tail])
    return out


def _encode_nd_to_zz(src_nd: torch.Tensor) -> torch.Tensor:
    if src_nd.dim() != 2:
        raise ValueError(f"src_nd must be 2D, got dim={src_nd.dim()}")
    elem_size = int(src_nd.element_size())
    if elem_size <= 0 or (32 % elem_size) != 0:
        raise ValueError(f"Unsupported dtype element size for ZZ encode: {elem_size}")
    m_rows = int(src_nd.shape[0])
    n_cols = int(src_nd.shape[1])
    c0 = 32 // elem_size
    n_align = _align_to(n_cols, c0)
    row_block = 16
    block_count = (m_rows + row_block - 1) // row_block
    panel = src_nd.new_zeros((block_count, n_align, row_block))
    for block_idx in builtins.range(block_count):
        row0 = block_idx * row_block
        row1 = builtins.min(row0 + row_block, m_rows)
        rows = row1 - row0
        panel[block_idx, :n_cols, :rows].copy_(src_nd[row0:row1, :].transpose(0, 1))
    return panel.reshape(-1)


def _decode_zz_to_nd(src_zz: torch.Tensor, m_rows: int, n_cols: int) -> torch.Tensor:
    flat = src_zz.reshape(-1)
    elem_size = int(flat.element_size())
    if elem_size <= 0 or (32 % elem_size) != 0:
        raise ValueError(f"Unsupported dtype element size for ZZ decode: {elem_size}")
    c0 = 32 // elem_size
    n_align = _align_to(n_cols, c0)
    row_block = 16
    block_count = (m_rows + row_block - 1) // row_block
    needed = block_count * n_align * row_block
    if needed > int(flat.numel()):
        raise MemoryError(
            f"ZZ decode source too small: need={needed}, have={int(flat.numel())}, "
            f"m_rows={m_rows}, n_cols={n_cols}, n_align={n_align}"
        )
    panel = flat[:needed].reshape(block_count, n_align, row_block)
    out = flat.new_zeros((m_rows, n_cols))
    for block_idx in builtins.range(block_count):
        row0 = block_idx * row_block
        row1 = builtins.min(row0 + row_block, m_rows)
        rows = row1 - row0
        out[row0:row1, :].copy_(panel[block_idx, :n_cols, :rows].transpose(0, 1))
    return out


def _linear_view_from_pointer(tensor: torch.Tensor) -> torch.Tensor:
    elem_size = int(tensor.element_size())
    if elem_size <= 0:
        raise ValueError(f"tensor element size must be positive, got: {elem_size}")
    storage_elems = int(tensor.untyped_storage().nbytes()) // elem_size
    available = storage_elems - int(tensor.storage_offset())
    if available < 0:
        raise MemoryError(
            "tensor storage offset exceeds storage capacity: "
            f"offset={int(tensor.storage_offset())}, storage_elems={storage_elems}"
        )
    return tensor.as_strided((available,), (1,), storage_offset=int(tensor.storage_offset()))


def _run_gm_to_l1_nd2nz_case(
    rows_total: int,
    n_src: int,
    row0: int,
    col0: int,
    m_copy: int,
    n_copy: int,
    m_dst: int,
    dtype: torch.dtype = torch.float16,
) -> torch.Tensor:
    if row0 < 0 or col0 < 0 or m_copy < 0 or n_copy < 0:
        raise ValueError("row0/col0/m_copy/n_copy must be non-negative")
    if row0 + m_copy > rows_total:
        raise ValueError(f"requested rows exceed source: row0={row0}, m_copy={m_copy}, rows_total={rows_total}")
    if col0 + n_copy > n_src:
        raise ValueError(f"requested cols exceed source: col0={col0}, n_copy={n_copy}, n_src={n_src}")

    torch.manual_seed(0)
    if dtype == torch.float16:
        src_nd = torch.randn((rows_total, n_src), dtype=dtype)
    else:
        src_nd = torch.randn((rows_total, n_src), dtype=torch.float32).to(dtype)
    src_linear = _linear_view_from_pointer(src_nd)[row0 * n_src + col0 :]

    elem_size = int(src_nd.element_size())
    c0 = 32 // elem_size
    dst_needed = ((n_copy + c0 - 1) // c0) * _align16(m_dst) * c0
    if m_dst <= 0 or dst_needed % m_dst != 0:
        raise ValueError(f"invalid m_dst/dst_needed for 2D NZ buffer: m_dst={m_dst}, needed={dst_needed}")
    dst = torch.zeros((m_dst, dst_needed // m_dst), dtype=src_nd.dtype)

    inst = SimInstruction(
        opname="gm_to_l1_nd2nz",
        args={
            "M": m_copy,
            "N": n_copy,
            "N_src": n_src,
            "M_dst": m_dst,
        },
        tensors={
            "dst": _linear_view_from_pointer(dst),
            "src": src_linear,
        },
    )
    pipe = MTE2Pipe(core_idx=0)
    pipe.execute_instruction(inst)

    got_full = _decode_nz_to_nd(dst, m_rows=m_dst, n_cols=n_copy)
    got = got_full[:m_copy, :]
    expected = src_nd[row0 : row0 + m_copy, col0 : col0 + n_copy]
    if got.dtype in tuple(
        dt
        for dt in (
            getattr(torch, "float8_e4m3fn", None),
            getattr(torch, "float8_e5m2", None),
        )
        if dt is not None
    ):
        assert torch.equal(got.view(torch.uint8), expected.view(torch.uint8))
    else:
        assert torch.equal(got, expected)
    return got


def test_sim_l1_to_l0_accepts_compact_source_for_large_m_src_arg() -> None:
    m_dst = 128
    n_dst = 128
    logical = torch.arange(m_dst * n_dst, dtype=torch.float16).reshape(m_dst, n_dst)
    src_compact = _encode_nd_to_nz(logical, m_src=m_dst)
    dst = torch.zeros((m_dst, n_dst), dtype=torch.float16)

    inst = SimInstruction(
        opname="l1_to_l0",
        args={
            "m_dst": m_dst,
            "n_dst": n_dst,
            "m_src": 512,
            "n_src": n_dst,
            "src_is_transpose": False,
        },
        tensors={
            "dst": _linear_view_from_pointer(dst),
            "src": _linear_view_from_pointer(src_compact),
        },
    )
    pipe = MTE1Pipe(core_idx=0)
    pipe.execute_instruction(inst)

    got = _decode_nz_to_nd(dst, m_rows=m_dst, n_cols=n_dst)
    assert torch.equal(got, logical)


def test_sim_l1_to_l0_full_source_still_matches() -> None:
    m_src = 512
    m_dst = 128
    n_dst = 128
    logical_full = torch.zeros((m_src, n_dst), dtype=torch.float16)
    logical_full[:m_dst, :] = torch.arange(m_dst * n_dst, dtype=torch.float16).reshape(m_dst, n_dst)
    src_full = _encode_nd_to_nz(logical_full, m_src=m_src)
    dst = torch.zeros((m_dst, n_dst), dtype=torch.float16)

    inst = SimInstruction(
        opname="l1_to_l0",
        args={
            "m_dst": m_dst,
            "n_dst": n_dst,
            "m_src": m_src,
            "n_src": n_dst,
            "src_is_transpose": False,
        },
        tensors={
            "dst": _linear_view_from_pointer(dst),
            "src": _linear_view_from_pointer(src_full),
        },
    )
    pipe = MTE1Pipe(core_idx=0)
    pipe.execute_instruction(inst)

    got = _decode_nz_to_nd(dst, m_rows=m_dst, n_cols=n_dst)
    expected = logical_full[:m_dst, :]
    assert torch.equal(got, expected)


def test_sim_l1_to_l0_slice_aligned_matches_expected() -> None:
    m_src = 64
    n_src = 96
    m_dst = 64
    n_dst = 64
    src_col0 = 16
    logical = torch.arange(m_src * n_src, dtype=torch.float16).reshape(m_src, n_src)
    src_nz = _encode_nd_to_nz(logical, m_src=m_src)
    dst = torch.zeros((m_dst, n_dst), dtype=torch.float16)

    inst = SimInstruction(
        opname="l1_to_l0",
        args={
            "m_dst": m_dst,
            "n_dst": n_dst,
            "m_src": m_src,
            "n_src": n_src,
            "src_is_transpose": False,
            "l1_slice_offset": [0, src_col0],
            "l1_slice_step": [1, 1],
        },
        tensors={
            "dst": _linear_view_from_pointer(dst),
            "src": _linear_view_from_pointer(src_nz),
        },
    )
    pipe = MTE1Pipe(core_idx=0)
    pipe.execute_instruction(inst)

    got = _decode_nz_to_nd(dst, m_rows=m_dst, n_cols=n_dst)
    expected = logical[:, src_col0 : src_col0 + n_dst]
    assert torch.equal(got, expected)


def test_sim_l1_to_l0_slice_misaligned_matches_expected() -> None:
    m_src = 64
    n_src = 96
    m_dst = 64
    n_dst = 64
    src_col0 = 5
    logical = torch.arange(m_src * n_src, dtype=torch.float16).reshape(m_src, n_src)
    src_nz = _encode_nd_to_nz(logical, m_src=m_src)
    dst = torch.zeros((m_dst, n_dst), dtype=torch.float16)

    inst = SimInstruction(
        opname="l1_to_l0",
        args={
            "m_dst": m_dst,
            "n_dst": n_dst,
            "m_src": m_src,
            "n_src": n_src,
            "src_is_transpose": False,
            "l1_slice_offset": [0, src_col0],
            "l1_slice_step": [1, 1],
        },
        tensors={
            "dst": _linear_view_from_pointer(dst),
            "src": _linear_view_from_pointer(src_nz),
        },
    )
    pipe = MTE1Pipe(core_idx=0)
    pipe.execute_instruction(inst)

    got = _decode_nz_to_nd(dst, m_rows=m_dst, n_cols=n_dst)
    expected = logical[:, src_col0 : src_col0 + n_dst]
    assert torch.equal(got, expected)


def test_sim_l1_to_l0_b_device_l0a_encodes_zz_for_half() -> None:
    saved_device_type = globvars.device_type
    globvars.device_type = "b3"
    try:
        m_src = 32
        n_src = 48
        logical = torch.arange(m_src * n_src, dtype=torch.float16).reshape(m_src, n_src)
        src_nz = _encode_nd_to_nz(logical, m_src=m_src)
        dst = torch.zeros((((m_src + 15) // 16) * _align_to(n_src, 16) * 16,), dtype=torch.float16)

        inst = SimInstruction(
            opname="l1_to_l0",
            args={
                "m_dst": m_src,
                "n_dst": n_src,
                "m_src": m_src,
                "n_src": n_src,
                "src_is_transpose": False,
                "src_position": "L1",
                "dst_position": "L0A",
            },
            tensors={"dst": dst, "src": _linear_view_from_pointer(src_nz)},
            tensor_dtypes={"src": "half", "dst": "half"},
        )
        pipe = MTE1Pipe(core_idx=0)
        pipe.execute_instruction(inst)

        got = _decode_zz_to_nd(dst, m_rows=m_src, n_cols=n_src)
        assert torch.equal(got, logical)
    finally:
        globvars.device_type = saved_device_type


def test_sim_l1_to_l0_b_device_float_l1_to_l0b_decodes_zz_source() -> None:
    saved_device_type = globvars.device_type
    globvars.device_type = "b3"
    try:
        m_src = 32
        n_src = 24
        logical = torch.arange(m_src * n_src, dtype=torch.float32).reshape(m_src, n_src)
        src_zz = _encode_nd_to_zz(logical)
        dst_needed = ((n_src + 7) // 8) * _align16(m_src) * 8
        dst = torch.zeros((m_src, dst_needed // m_src), dtype=torch.float32)

        inst = SimInstruction(
            opname="l1_to_l0",
            args={
                "m_dst": m_src,
                "n_dst": n_src,
                "m_src": m_src,
                "n_src": n_src,
                "src_is_transpose": False,
                "src_position": "L1",
                "dst_position": "L0B",
            },
            tensors={"dst": _linear_view_from_pointer(dst), "src": src_zz},
            tensor_dtypes={"src": "float", "dst": "float"},
        )
        pipe = MTE1Pipe(core_idx=0)
        pipe.execute_instruction(inst)

        got = _decode_nz_to_nd(dst, m_rows=m_src, n_cols=n_src)
        assert torch.equal(got, logical)
    finally:
        globvars.device_type = saved_device_type


def test_sim_gm_to_l1_nd2nz_strided_slice_tail_rows_matches_expected() -> None:
    _run_gm_to_l1_nd2nz_case(
        rows_total=510,
        n_src=512,
        row0=256,
        col0=128,
        m_copy=254,
        n_copy=128,
        m_dst=256,
    )


def test_sim_gm_to_l1_nd2nz_strided_slice_non_tail_matches_expected() -> None:
    _run_gm_to_l1_nd2nz_case(
        rows_total=512,
        n_src=512,
        row0=64,
        col0=128,
        m_copy=128,
        n_copy=128,
        m_dst=256,
    )


def test_sim_gm_to_l1_nd2nz_e4m3_matches_expected() -> None:
    if not hasattr(torch, "float8_e4m3fn"):
        return

    _run_gm_to_l1_nd2nz_case(
        rows_total=64,
        n_src=64,
        row0=16,
        col0=8,
        m_copy=32,
        n_copy=32,
        m_dst=32,
        dtype=torch.float8_e4m3fn,  # type: ignore[attr-defined]
    )


def test_sim_cube_slice_tensor_nested_local_offsets_accumulate() -> None:
    cube = Cube(
        core_idx=0,
        core_num=1,
        l1=torch.empty((256 * 1024,), dtype=torch.uint8),
        l0a=torch.empty((64 * 1024,), dtype=torch.uint8),
        l0b=torch.empty((64 * 1024,), dtype=torch.uint8),
        l0c=torch.empty((64 * 1024,), dtype=torch.uint8),
        ub1=torch.empty((64 * 1024,), dtype=torch.uint8),
        ub2=torch.empty((64 * 1024,), dtype=torch.uint8),
    )

    src = Tensor(DT.half, [64, 96], Position.L1, name="src_l1")
    mid = Tensor(DT.half, [64, 96], Position.L1, name="mid_l1")
    out = Tensor(DT.half, [64, 96], Position.L1, name="out_l1")
    base_view = torch.zeros((64, 96), dtype=torch.float16).contiguous()
    cube.buffer_views[src.name] = _linear_view_from_pointer(base_view)

    cube._execute_inst(
        Instruction(
            "slice_tensor",
            src=src,
            out=mid,
            offset=[7, 5],
            span=[50, 70],
            step=[1, 1],
        )
    )
    cube._execute_inst(
        Instruction(
            "slice_tensor",
            src=mid,
            out=out,
            offset=[3, 4],
            span=[20, 30],
            step=[1, 1],
        )
    )

    out_view = cube.buffer_views[out.name]
    assert isinstance(out_view, torch.Tensor)
    assert out_view.dim() == 1
    base_linear = _linear_view_from_pointer(base_view)
    total_row = 10
    total_col = 9
    c0 = 32 // int(base_view.element_size())
    stride_m = _align16(64)
    expected_rel_offset = (total_col // c0) * stride_m * c0 + total_row * c0 + (total_col % c0)
    assert int(out_view.storage_offset()) == int(base_linear.storage_offset()) + expected_rel_offset


def test_sim_cube_slice_tensor_float_l1_on_b_device_uses_zz_offsets() -> None:
    saved_device_type = globvars.device_type
    globvars.device_type = "b3"
    try:
        cube = Cube(
            core_idx=0,
            core_num=1,
            l1=torch.empty((256 * 1024,), dtype=torch.uint8),
            l0a=torch.empty((64 * 1024,), dtype=torch.uint8),
            l0b=torch.empty((64 * 1024,), dtype=torch.uint8),
            l0c=torch.empty((64 * 1024,), dtype=torch.uint8),
            ub1=torch.empty((64 * 1024,), dtype=torch.uint8),
            ub2=torch.empty((64 * 1024,), dtype=torch.uint8),
        )

        src = Tensor(DT.float, [64, 95], Position.L1, name="src_l1_float")
        mid = Tensor(DT.float, [64, 95], Position.L1, name="mid_l1_float")
        out = Tensor(DT.float, [64, 95], Position.L1, name="out_l1_float")
        base_view = torch.zeros((64, 96), dtype=torch.float32).contiguous()
        cube.buffer_views[src.name] = _linear_view_from_pointer(base_view)

        cube._execute_inst(
            Instruction(
                "slice_tensor",
                src=src,
                out=mid,
                offset=[7, 5],
                span=[50, 70],
                step=[1, 1],
            )
        )
        cube._execute_inst(
            Instruction(
                "slice_tensor",
                src=mid,
                out=out,
                offset=[3, 4],
                span=[20, 30],
                step=[1, 1],
            )
        )

        out_view = cube.buffer_views[out.name]
        assert isinstance(out_view, torch.Tensor)
        assert out_view.dim() == 1
        base_linear = _linear_view_from_pointer(base_view)
        total_row = 10
        total_col = 9
        expected_rel_offset = (total_row // 16) * 16 * 96 + total_col * 16 + (total_row % 16)
        assert int(out_view.storage_offset()) == int(base_linear.storage_offset()) + expected_rel_offset
    finally:
        globvars.device_type = saved_device_type


def test_sim_matmul_splitn_l0c_slice_destination() -> None:
    @kernel()
    def splitn_kernel(x: GMTensor, y: GMTensor, z: GMTensor, m: Var, n: Var, k: Var):
        l1x = DBuff(DT.half, [64, k], Position.L1)
        l1y = DBuff(DT.half, [n, k], Position.L1)
        l0c = DBuff(DT.float, [64, n], Position.L0C)
        cnt = Var(0)
        m_per_core = CeilDiv(m, GetCubeNum())
        m1 = Var(m_per_core * GetCubeIdx())
        m2 = Min(m1 + m_per_core, m)

        with auto_sync():
            for row in range(m1, m2, 64):
                l1x[cnt] <<= x[row : row + 64, :]
                l1y[cnt] <<= y[:, :]
                matmul(l0c[cnt], l1x[cnt], l1y[cnt], splitn=128)
                z[row : row + 64, :] <<= l0c[cnt]
                cnt += 1
        return z

    m = 64 * 64
    n = 512
    k = 128
    x = torch.ones((m, k), dtype=torch.float16)
    y = torch.ones((n, k), dtype=torch.float16)
    z = torch.zeros((m, n), dtype=torch.float32)

    out = OpExec(splitn_kernel, "test_cust_op", simulator=True)(x, y, z, m, n, k)
    golden = x.float() @ y.float().t()
    assert torch.allclose(out, golden, atol=0.0, rtol=0.0)
