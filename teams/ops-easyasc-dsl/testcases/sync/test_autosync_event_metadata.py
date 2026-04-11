import builtins
import torch
import contextlib
import io

from easyasc import globvars
from easyasc.a5 import *
from easyasc.parser.asc import split_instructions, translate_split
from easyasc.parser.asc_autosync import insert_auto_sync


TILES = 2
WIDTH = 16
NESTED_WIDTH = 64
OUTER_TILES = 2
INNER_TILES = 3
SAME_STREAM_INNER_REPEATS = 3


@contextlib.contextmanager
def _device_type(device_type: str):
    saved_device_type = globvars.device_type
    globvars.device_type = device_type
    try:
        yield
    finally:
        globvars.device_type = saved_device_type


@vf()
def double_row_vf(src: Tensor, dst: Tensor, n: Var):
    value = Reg(DT.half)
    for col in range(n):
        ub_to_reg_single(value, src[0:1, col : col + 1])
        value <<= value + value
        reg_to_ub_single(dst[0:1, col : col + 1], value)


@kernel()
def autosync_vec_roundtrip(x: GMTensor, y: GMTensor, tiles: Var, n: Var):
    in_ub = DBuff(DT.half, [1, WIDTH], Position.UB)
    out_ub = DBuff(DT.half, [1, WIDTH], Position.UB)

    cnt = Var(0)

    with auto_sync():
        if GetVecIdx() == 0:
            if GetSubBlockIdx() == 0:
                for tile_idx in range(0, tiles, 1):
                    in_ub[cnt] <<= x[tile_idx : tile_idx + 1, 0:n]
                    double_row_vf(in_ub[cnt], out_ub[cnt], n)
                    y[tile_idx : tile_idx + 1, 0:n] <<= out_ub[cnt]
                    cnt += 1

    return y


def _build_kernel():
    x = GMTensor(DT.half, [TILES, WIDTH])
    y = GMTensor(DT.half, [TILES, WIDTH])
    autosync_vec_roundtrip(x, y, Var(TILES), Var(WIDTH))


@kernel()
def autosync_vec_dma_roundtrip(x: GMTensor, y: GMTensor, tiles: Var, n: Var):
    relay_ub = DBuff(DT.half, [1, WIDTH], Position.UB)
    cnt = Var(0)

    with auto_sync():
        if GetVecIdx() == 0:
            if GetSubBlockIdx() == 0:
                for tile_idx in range(0, tiles, 1):
                    relay_ub[cnt] <<= x[tile_idx : tile_idx + 1, 0:n]
                    y[tile_idx : tile_idx + 1, 0:n] <<= relay_ub[cnt]
                    cnt += 1

    return y


def _build_dma_kernel() -> None:
    x = GMTensor(DT.half, [TILES, WIDTH])
    y = GMTensor(DT.half, [TILES, WIDTH])
    autosync_vec_dma_roundtrip(x, y, Var(TILES), Var(WIDTH))


@kernel()
def autosync_vec_b_device_value_dependency(x: GMTensor, y: GMTensor, n: Var):
    in_ub = DBuff(DT.float, [1, WIDTH], Position.UB)
    mid_ub = DBuff(DT.float, [1, WIDTH], Position.UB)
    out_ub = DBuff(DT.float, [1, WIDTH], Position.UB)
    cnt = Var(0)

    with auto_sync():
        in_ub[cnt][0:1, 0:n] <<= x[0:1, 0:n]
        mid_ub[cnt][0:1, 0:n] <<= in_ub[cnt][0:1, 0:n] + in_ub[cnt][0:1, 0:n]
        out_ub[cnt][0:1, 0:n] <<= mid_ub[cnt][0:1, 0:n] + mid_ub[cnt][0:1, 0:n]
        y[0:1, 0:n] <<= out_ub[cnt][0:1, 0:n]

    return y


def _build_b_device_value_dependency_kernel() -> None:
    x = GMTensor(DT.float, [1, WIDTH])
    y = GMTensor(DT.float, [1, WIDTH])
    autosync_vec_b_device_value_dependency(x, y, Var(WIDTH))


@kernel()
def autosync_vec_b_device_manual_barrier(x: GMTensor, y: GMTensor, n: Var):
    in_ub = DBuff(DT.float, [1, WIDTH], Position.UB)
    mid_ub = DBuff(DT.float, [1, WIDTH], Position.UB)
    out_ub = DBuff(DT.float, [1, WIDTH], Position.UB)
    cnt = Var(0)

    with auto_sync():
        in_ub[cnt][0:1, 0:n] <<= x[0:1, 0:n]
        mid_ub[cnt][0:1, 0:n] <<= in_ub[cnt][0:1, 0:n] + in_ub[cnt][0:1, 0:n]
        bar_v()
        out_ub[cnt][0:1, 0:n] <<= mid_ub[cnt][0:1, 0:n] + mid_ub[cnt][0:1, 0:n]
        y[0:1, 0:n] <<= out_ub[cnt][0:1, 0:n]

    return y


def _build_b_device_manual_barrier_kernel() -> None:
    x = GMTensor(DT.float, [1, WIDTH])
    y = GMTensor(DT.float, [1, WIDTH])
    autosync_vec_b_device_manual_barrier(x, y, Var(WIDTH))


def test_insert_auto_sync_event_metadata_matches_create_ops() -> None:
    _build_kernel()
    _, vec_insts = split_instructions(list(autosync_vec_roundtrip.instructions))
    vec_insts = insert_auto_sync(vec_insts, mode="vec")

    created = {}
    for inst in vec_insts:
        if inst.opname not in ("create_devent", "create_sevent"):
            continue
        event = inst.kwargs["val"]
        created[event.name] = (
            str(event.src_pipe),
            str(event.dst_pipe),
            bool(getattr(event, "preset", False)),
        )

    checked = 0
    for inst in vec_insts:
        if inst.opname not in ("event_wait", "event_set"):
            continue
        event = inst.kwargs["event"]
        assert event.name in created
        assert created[event.name] == (
            str(event.src_pipe),
            str(event.dst_pipe),
            bool(getattr(event, "preset", False)),
        )
        checked += 1

    assert checked > 0


def test_translate_split_emits_expected_vec_event_declarations() -> None:
    _build_kernel()
    _, vec_code = translate_split(
        autosync_vec_roundtrip.instructions,
        "autosync_vec_roundtrip_codegen",
    )

    assert "DEvent<PIPE_V, PIPE_MTE2, true> _tmp_devent_valid_ubin_0;" in vec_code
    assert "DEvent<PIPE_MTE2, PIPE_V, false> _tmp_devent_ready_ubin_0;" in vec_code
    assert "DEvent<PIPE_MTE3, PIPE_V, true> _tmp_devent_valid_ubout_0;" in vec_code
    assert "DEvent<PIPE_V, PIPE_MTE3, false> _tmp_devent_ready_ubout_0;" in vec_code


def test_simulator_runs_vec_autosync_roundtrip() -> None:
    torch.manual_seed(0)
    x = torch.randn((TILES, WIDTH), dtype=torch.float16)
    y = torch.zeros((TILES, WIDTH), dtype=torch.float16)

    out = OpExec(autosync_vec_roundtrip, simulator=True)(
        x,
        y,
        TILES,
        WIDTH,
        shape_bindings={
            0: [0, 1],
            1: [0, 1],
        },
    )

    torch.testing.assert_close(out, x + x, rtol=0.0, atol=0.0)


def test_insert_auto_sync_vec_dma_scope_uses_direct_mte2_mte3_events() -> None:
    _build_dma_kernel()
    _, vec_insts = split_instructions(list(autosync_vec_dma_roundtrip.instructions))
    vec_insts = insert_auto_sync(vec_insts, mode="vec")

    created = {inst.kwargs["val"].name for inst in vec_insts if inst.opname in ("create_devent", "create_sevent")}
    assert "_tmp_devent_valid_ubrelay_0" in created
    assert "_tmp_devent_ready_ubrelay_0" in created
    assert "_tmp_devent_valid_ubin_0" not in created
    assert "_tmp_devent_ready_ubin_0" not in created
    assert "_tmp_devent_valid_ubout_0" not in created
    assert "_tmp_devent_ready_ubout_0" not in created


def test_translate_split_emits_expected_vec_dma_event_declarations() -> None:
    _build_dma_kernel()
    _, vec_code = translate_split(
        autosync_vec_dma_roundtrip.instructions,
        "autosync_vec_dma_roundtrip_codegen",
    )

    assert "DEvent<PIPE_MTE3, PIPE_MTE2, true> _tmp_devent_valid_ubrelay_0;" in vec_code
    assert "DEvent<PIPE_MTE2, PIPE_MTE3, false> _tmp_devent_ready_ubrelay_0;" in vec_code
    assert "_tmp_devent_valid_ubin_0" not in vec_code
    assert "_tmp_devent_valid_ubout_0" not in vec_code


def test_simulator_runs_vec_dma_autosync_roundtrip() -> None:
    torch.manual_seed(0)
    x = torch.randn((TILES, WIDTH), dtype=torch.float16)
    y = torch.zeros((TILES, WIDTH), dtype=torch.float16)

    out = OpExec(autosync_vec_dma_roundtrip, simulator=True)(
        x,
        y,
        TILES,
        WIDTH,
        shape_bindings={
            0: [0, 1],
            1: [0, 1],
        },
    )

    torch.testing.assert_close(out, x, rtol=0.0, atol=0.0)


def test_insert_auto_sync_vec_scope_with_v_does_not_use_direct_mte2_mte3_events() -> None:
    _build_kernel()
    _, vec_insts = split_instructions(list(autosync_vec_roundtrip.instructions))
    vec_insts = insert_auto_sync(vec_insts, mode="vec")

    created = {inst.kwargs["val"].name for inst in vec_insts if inst.opname in ("create_devent", "create_sevent")}
    assert "_tmp_devent_valid_ubrelay_0" not in created
    assert "_tmp_devent_ready_ubrelay_0" not in created
    assert "_tmp_devent_valid_ubin_0" in created
    assert "_tmp_devent_ready_ubout_0" in created


def test_insert_auto_sync_b_device_inserts_bar_v_before_vec_read_after_vec_write() -> None:
    with _device_type("b3"):
        _build_b_device_value_dependency_kernel()
        _, vec_insts = split_instructions(list(autosync_vec_b_device_value_dependency.instructions))
        vec_insts = insert_auto_sync(vec_insts, mode="vec")

    add_indices = [idx for idx, inst in enumerate(vec_insts) if inst.opname == "add"]
    barrier_indices = [
        idx
        for idx, inst in enumerate(vec_insts)
        if inst.opname == "barrier" and str(inst.kwargs.get("pipe", "")) == str(Pipe.V)
    ]

    assert len(add_indices) == 2
    assert len(barrier_indices) == 1
    assert add_indices[0] < barrier_indices[0] < add_indices[1]


def test_insert_auto_sync_b_device_manual_bar_v_clears_pending_vec_writes() -> None:
    with _device_type("b3"):
        _build_b_device_manual_barrier_kernel()
        _, vec_insts = split_instructions(list(autosync_vec_b_device_manual_barrier.instructions))
        vec_insts = insert_auto_sync(vec_insts, mode="vec")

    barrier_indices = [
        idx
        for idx, inst in enumerate(vec_insts)
        if inst.opname == "barrier" and str(inst.kwargs.get("pipe", "")) == str(Pipe.V)
    ]
    add_indices = [idx for idx, inst in enumerate(vec_insts) if inst.opname == "add"]

    assert len(barrier_indices) == 1
    assert len(add_indices) == 2
    assert add_indices[0] < barrier_indices[0] < add_indices[1]


def test_insert_auto_sync_950_keeps_existing_vec_sequence_without_bar_v() -> None:
    with _device_type("950"):
        _build_b_device_value_dependency_kernel()
        _, vec_insts = split_instructions(list(autosync_vec_b_device_value_dependency.instructions))
        vec_insts = insert_auto_sync(vec_insts, mode="vec")

    barrier_count = sum(
        1 for inst in vec_insts if inst.opname == "barrier" and str(inst.kwargs.get("pipe", "")) == str(Pipe.V)
    )
    assert barrier_count == 0


@vf()
def nested_state_accum_vf(state: Tensor, token: Tensor, out: Tensor):
    reg_count = NESTED_WIDTH // 64
    if reg_count == 1:
        state_reg = Reg(DT.float)
        token_reg = Reg(DT.float)

        state_reg <<= state[0:1, 0:NESTED_WIDTH]
        token_reg <<= token[0:1, 0:NESTED_WIDTH]
        state_reg <<= state_reg + token_reg
        state[0:1, 0:NESTED_WIDTH] <<= state_reg
        out[0:1, 0:NESTED_WIDTH] <<= state_reg
        return

    state_regs = RegList(DT.float, reg_count)
    token_regs = RegList(DT.float, reg_count)

    state_regs <<= state[0:1, 0:NESTED_WIDTH]
    token_regs <<= token[0:1, 0:NESTED_WIDTH]
    state_regs <<= state_regs + token_regs
    state[0:1, 0:NESTED_WIDTH] <<= state_regs
    out[0:1, 0:NESTED_WIDTH] <<= state_regs


@kernel()
def autosync_vec_parent_preload_child_mixed(
    state_in: GMTensor,
    token_in: GMTensor,
    state_out: GMTensor,
    token_out: GMTensor,
    outer_tiles: Var,
    inner_tiles: Var,
):
    state_ub = DBuff(DT.float, [1, NESTED_WIDTH], Position.UB)
    token_ub = DBuff(DT.float, [1, NESTED_WIDTH], Position.UB)
    out_ub = DBuff(DT.float, [1, NESTED_WIDTH], Position.UB)
    state_idx = Var(0)
    token_idx = Var(0)

    with auto_sync():
        for outer_idx in range(0, outer_tiles):
            state_ub[state_idx][0:1, 0:NESTED_WIDTH] <<= state_in[outer_idx : outer_idx + 1, 0:NESTED_WIDTH]
            for inner_idx in range(0, inner_tiles):
                flat_idx = Var(outer_idx * inner_tiles + inner_idx)
                token_ub[token_idx][0:1, 0:NESTED_WIDTH] <<= token_in[flat_idx : flat_idx + 1, 0:NESTED_WIDTH]
                nested_state_accum_vf(state_ub[state_idx], token_ub[token_idx], out_ub[token_idx])
                token_out[flat_idx : flat_idx + 1, 0:NESTED_WIDTH] <<= out_ub[token_idx][0:1, 0:NESTED_WIDTH]
                token_idx += 1
            state_out[outer_idx : outer_idx + 1, 0:NESTED_WIDTH] <<= state_ub[state_idx][0:1, 0:NESTED_WIDTH]

    return state_out, token_out


def _build_nested_vec_parent_preload_child_mixed() -> None:
    state_in = GMTensor(DT.float, [OUTER_TILES, NESTED_WIDTH])
    token_in = GMTensor(DT.float, [OUTER_TILES * INNER_TILES, NESTED_WIDTH])
    state_out = GMTensor(DT.float, [OUTER_TILES, NESTED_WIDTH])
    token_out = GMTensor(DT.float, [OUTER_TILES * INNER_TILES, NESTED_WIDTH])
    autosync_vec_parent_preload_child_mixed(
        state_in,
        token_in,
        state_out,
        token_out,
        Var(OUTER_TILES),
        Var(INNER_TILES),
    )


def test_insert_auto_sync_nested_vec_parent_preload_child_mixed_has_no_warning() -> None:
    _build_nested_vec_parent_preload_child_mixed()
    _, vec_insts = split_instructions(list(autosync_vec_parent_preload_child_mixed.instructions))

    captured = io.StringIO()
    with contextlib.redirect_stdout(captured):
        vec_insts = insert_auto_sync(vec_insts, mode="vec")

    assert "NOT balanced auto_sync events" not in captured.getvalue()

    created = {inst.kwargs["val"].name for inst in vec_insts if inst.opname in ("create_devent", "create_sevent")}
    assert "_tmp_devent_valid_ubin_0" in created
    assert "_tmp_devent_ready_ubin_0" in created
    assert "_tmp_devent_valid_ubin_1" in created
    assert "_tmp_devent_ready_ubin_1" in created


def test_translate_split_nested_vec_parent_preload_child_mixed_codegen_has_no_warning() -> None:
    _build_nested_vec_parent_preload_child_mixed()

    captured = io.StringIO()
    with contextlib.redirect_stdout(captured):
        _, vec_code = translate_split(
            autosync_vec_parent_preload_child_mixed.instructions,
            "autosync_vec_parent_preload_child_mixed_codegen",
        )

    assert "NOT balanced auto_sync events" not in captured.getvalue()
    assert "DEvent<PIPE_V, PIPE_MTE2, true> _tmp_devent_valid_ubin_0;" in vec_code
    assert "DEvent<PIPE_MTE2, PIPE_V, false> _tmp_devent_ready_ubin_0;" in vec_code
    assert "DEvent<PIPE_V, PIPE_MTE2, true> _tmp_devent_valid_ubin_1;" in vec_code
    assert "DEvent<PIPE_MTE2, PIPE_V, false> _tmp_devent_ready_ubin_1;" in vec_code


def test_simulator_runs_nested_vec_parent_preload_child_mixed() -> None:
    torch.manual_seed(0)
    state_in = torch.randn((OUTER_TILES, NESTED_WIDTH), dtype=torch.float32)
    token_in = torch.randn((OUTER_TILES * INNER_TILES, NESTED_WIDTH), dtype=torch.float32)
    state_out = torch.zeros_like(state_in)
    token_out = torch.zeros_like(token_in)

    state_ref = state_in.clone()
    token_ref = torch.zeros_like(token_in)
    for outer_idx in builtins.range(OUTER_TILES):
        state_row = state_ref[outer_idx].clone()
        for inner_idx in builtins.range(INNER_TILES):
            flat_idx = outer_idx * INNER_TILES + inner_idx
            state_row = state_row + token_in[flat_idx]
            token_ref[flat_idx] = state_row
        state_ref[outer_idx] = state_row

    state_kernel, token_kernel = OpExec(autosync_vec_parent_preload_child_mixed, simulator=True)(
        state_in,
        token_in,
        state_out,
        token_out,
        OUTER_TILES,
        INNER_TILES,
        shape_bindings={
            0: [0, None],
            2: [0, None],
        },
    )

    torch.testing.assert_close(state_kernel, state_ref, rtol=0.0, atol=0.0)
    torch.testing.assert_close(token_kernel, token_ref, rtol=0.0, atol=0.0)


@kernel()
def autosync_vec_parent_child_same_ubout_stream(x: GMTensor, y: GMTensor, tiles: Var, n: Var, repeats: Var):
    in_ub = DBuff(DT.half, [1, WIDTH], Position.UB)
    out_ub = DBuff(DT.half, [1, WIDTH], Position.UB)
    cnt = Var(0)

    with auto_sync():
        for tile_idx in range(0, tiles):
            in_ub[cnt][0:1, 0:n] <<= x[tile_idx : tile_idx + 1, 0:n]
            for repeat_idx in range(0, repeats):
                double_row_vf(in_ub[cnt], out_ub[cnt], n)
                y[tile_idx : tile_idx + 1, 0:n] <<= out_ub[cnt][0:1, 0:n]
            double_row_vf(in_ub[cnt], out_ub[cnt], n)
            y[tile_idx : tile_idx + 1, 0:n] <<= out_ub[cnt][0:1, 0:n]
            cnt += 1

    return y


def _build_nested_same_ubout_stream() -> None:
    x = GMTensor(DT.half, [TILES, WIDTH])
    y = GMTensor(DT.half, [TILES, WIDTH])
    autosync_vec_parent_child_same_ubout_stream(
        x,
        y,
        Var(TILES),
        Var(WIDTH),
        Var(SAME_STREAM_INNER_REPEATS),
    )


def test_insert_auto_sync_nested_same_ubout_stream_reuses_event_group() -> None:
    _build_nested_same_ubout_stream()
    _, vec_insts = split_instructions(list(autosync_vec_parent_child_same_ubout_stream.instructions))
    vec_insts = insert_auto_sync(vec_insts, mode="vec")

    created = {inst.kwargs["val"].name for inst in vec_insts if inst.opname in ("create_devent", "create_sevent")}
    assert "_tmp_devent_valid_ubout_0" in created
    assert "_tmp_devent_ready_ubout_0" in created
    assert "_tmp_devent_valid_ubout_1" not in created
    assert "_tmp_devent_ready_ubout_1" not in created


@kernel()
def autosync_cube_splitn_roundtrip(x: GMTensor, y: GMTensor, z: GMTensor, n: Var, k: Var):
    l1a = DBuff(DT.half, [1, WIDTH], Position.L1)
    l1b = DBuff(DT.half, [WIDTH, WIDTH], Position.L1)
    l0c = DBuff(DT.float, [1, WIDTH], Position.L0C)
    ub = DBuff(DT.float, [1, WIDTH], Position.UB)
    cnt = Var(0)

    with auto_sync():
        l1a[cnt][0:1, 0:k] <<= x[0:1, 0:k]
        l1b[cnt][0:n, 0:k] <<= y[0:n, 0:k]
        matmul(
            l0c[cnt][0:1, 0:n],
            l1a[cnt],
            l1b[cnt],
            splitn=WIDTH,
            m=1,
            n=n,
            k=k,
            is_init=True,
        )
        ub[cnt][0:1, 0:n] <<= l0c[cnt][0:1, 0:n]

    return z


def _build_cube_splitn_roundtrip():
    x = GMTensor(DT.half, [1, WIDTH])
    y = GMTensor(DT.half, [WIDTH, WIDTH])
    z = GMTensor(DT.float, [1, WIDTH])
    autosync_cube_splitn_roundtrip(x, y, z, Var(WIDTH), Var(WIDTH))


def test_insert_auto_sync_cube_splitn_child_does_not_duplicate_l0_events() -> None:
    _build_cube_splitn_roundtrip()
    cube_insts, _ = split_instructions(list(autosync_cube_splitn_roundtrip.instructions))

    captured = io.StringIO()
    with contextlib.redirect_stdout(captured):
        cube_insts = insert_auto_sync(cube_insts, mode="cube")

    assert "NOT balanced auto_sync events" not in captured.getvalue()

    ready_l0_set = 0
    ready_l0_wait = 0
    valid_l0_set = 0
    valid_l0_wait = 0
    for inst in cube_insts:
        if inst.opname not in ("event_wait", "event_set"):
            continue
        event = inst.kwargs["event"]
        if event.name == "_tmp_devent_ready_l0_0":
            if inst.opname == "event_set":
                ready_l0_set += 1
            else:
                ready_l0_wait += 1
        if event.name == "_tmp_devent_valid_l0_0":
            if inst.opname == "event_set":
                valid_l0_set += 1
            else:
                valid_l0_wait += 1

    assert ready_l0_set == 1
    assert ready_l0_wait == 1
    assert valid_l0_set == 1
    assert valid_l0_wait == 1


@kernel()
def autosync_cube_reacquires_valid_between_rounds(x: GMTensor, y: GMTensor, z: GMTensor, n: Var, k: Var):
    l1a = DBuff(DT.half, [1, WIDTH], Position.L1)
    l1b = DBuff(DT.half, [WIDTH, WIDTH], Position.L1)
    l0c = DBuff(DT.float, [1, WIDTH], Position.L0C)
    cnt = Var(0)

    with auto_sync():
        l1a[cnt][0:1, 0:k] <<= x[0:1, 0:k]
        l1b[cnt][0:n, 0:k] <<= y[0:n, 0:k]
        matmul(
            l0c[cnt][0:1, 0:n],
            l1a[cnt],
            l1b[cnt],
            splitn=WIDTH,
            m=1,
            n=n,
            k=k,
            is_init=True,
        )
        z[0:1, 0:n] <<= l0c[cnt][0:1, 0:n]
        l1a[cnt][0:1, 0:k] <<= x[0:1, 0:k]
        l1b[cnt][0:n, 0:k] <<= y[0:n, 0:k]
        matmul(
            l0c[cnt][0:1, 0:n],
            l1a[cnt],
            l1b[cnt],
            splitn=WIDTH,
            m=1,
            n=n,
            k=k,
            is_init=True,
        )
        z[0:1, 0:n] <<= l0c[cnt][0:1, 0:n]

    return z


def _build_cube_reacquire_valid_between_rounds() -> None:
    x = GMTensor(DT.half, [1, WIDTH])
    y = GMTensor(DT.half, [WIDTH, WIDTH])
    z = GMTensor(DT.float, [1, WIDTH])
    autosync_cube_reacquires_valid_between_rounds(x, y, z, Var(WIDTH), Var(WIDTH))


def test_insert_auto_sync_cube_reacquires_valid_between_rounds() -> None:
    _build_cube_reacquire_valid_between_rounds()
    cube_insts, _ = split_instructions(list(autosync_cube_reacquires_valid_between_rounds.instructions))

    captured = io.StringIO()
    with contextlib.redirect_stdout(captured):
        cube_insts = insert_auto_sync(cube_insts, mode="cube")

    assert "NOT balanced auto_sync events" not in captured.getvalue()

    counts = {}
    for inst in cube_insts:
        if inst.opname not in ("event_wait", "event_set"):
            continue
        event = inst.kwargs["event"]
        if event.name not in ("_tmp_devent_valid_l0_0", "_tmp_devent_valid_fix_0"):
            continue
        key = (event.name, inst.opname)
        counts[key] = counts.get(key, 0) + 1

    assert counts.get(("_tmp_devent_valid_l0_0", "event_wait"), 0) == 2
    assert counts.get(("_tmp_devent_valid_l0_0", "event_set"), 0) == 2
    assert counts.get(("_tmp_devent_valid_fix_0", "event_wait"), 0) == 2
    assert counts.get(("_tmp_devent_valid_fix_0", "event_set"), 0) == 2
