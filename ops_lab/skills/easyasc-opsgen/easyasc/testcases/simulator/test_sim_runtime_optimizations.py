import torch

from easyasc.a5 import *
from easyasc import globvars
from easyasc.simulator import core as sim_core


def test_simulator_skips_vec_for_cube_only_kernel(monkeypatch) -> None:
    @kernel()
    def cube_only_kernel(x: GMTensor, y: GMTensor, z: GMTensor, m: Var, n: Var, k: Var):
        l1x = DBuff(DT.half, [64, k], Position.L1)
        l1y = DBuff(DT.half, [n, k], Position.L1)
        l0c = DBuff(DT.float, [64, n], Position.L0C)

        with auto_sync():
            if GetCubeIdx() == 0:
                l1x[0] <<= x[0:m, :]
                l1y[0] <<= y[:, :]
                matmul(l0c[0], l1x[0], l1y[0])
                z[0:m, :] <<= l0c[0]
        return z

    run_vec_flags = []
    original_run = sim_core.Core.run

    def wrapped_run(
        self,
        instructions,
        bound_args=None,
        vec_instructions=None,
        run_cube=True,
        run_vec=True,
        micro_defs=None,
    ):
        run_vec_flags.append(bool(run_vec))
        return original_run(
            self,
            instructions,
            bound_args=bound_args,
            vec_instructions=vec_instructions,
            run_cube=run_cube,
            run_vec=run_vec,
            micro_defs=micro_defs,
        )

    monkeypatch.setattr(sim_core.Core, "run", wrapped_run)

    m = 64
    n = 64
    k = 128
    torch.manual_seed(0)
    x = torch.randn((m, k), dtype=torch.float16)
    y = torch.randn((n, k), dtype=torch.float16)
    z = torch.zeros((m, n), dtype=torch.float16)

    out = OpExec(cube_only_kernel, simulator=True)(
        x,
        y,
        z,
        m,
        n,
        k,
        shape_bindings={
            0: [0, 2],
            1: [1, 2],
            2: [0, 1],
        },
    )
    golden = (x.float() @ y.float().t()).half()

    assert run_vec_flags
    assert all(flag is False for flag in run_vec_flags)
    torch.testing.assert_close(out, golden, rtol=1e-3, atol=1e-2)


def test_simulator_keeps_vec_when_vec_only_ops_exist(monkeypatch) -> None:
    @kernel()
    def vec_required_kernel(x: GMTensor, z: GMTensor, n: Var):
        ub = DBuff(DT.half, [1, n], Position.UB)
        with auto_sync():
            if GetSubBlockIdx() == 0:
                ub[0] <<= x[0:1, :]
                z[0:1, :] <<= ub[0]
        return z

    run_vec_flags = []
    original_run = sim_core.Core.run

    def wrapped_run(
        self,
        instructions,
        bound_args=None,
        vec_instructions=None,
        run_cube=True,
        run_vec=True,
        micro_defs=None,
    ):
        run_vec_flags.append(bool(run_vec))
        return original_run(
            self,
            instructions,
            bound_args=bound_args,
            vec_instructions=vec_instructions,
            run_cube=run_cube,
            run_vec=run_vec,
            micro_defs=micro_defs,
        )

    monkeypatch.setattr(sim_core.Core, "run", wrapped_run)

    n = 64
    torch.manual_seed(0)
    x = torch.randn((1, n), dtype=torch.float16)
    z = torch.zeros((1, n), dtype=torch.float16)

    out = OpExec(vec_required_kernel, simulator=True)(x, z, n)

    assert run_vec_flags
    assert all(flag is True for flag in run_vec_flags)
    torch.testing.assert_close(out, x, rtol=0.0, atol=0.0)


def test_simulator_honors_globvars_core_num_override(monkeypatch) -> None:
    @kernel()
    def core_num_override_kernel(out: GMTensor):
        ub_cube = Tensor(DT.int, [1, 8], Position.UB)
        ub_vec = Tensor(DT.int, [1, 8], Position.UB)

        cube_num = GetCubeNum()
        vec_num = GetVecNum()

        if GetVecIdx() == 0:
            cube_num.SetValueTo(ub_cube)
            vec_num.SetValueTo(ub_vec)
            out[0:1, 0:8] <<= ub_cube
            out[0:1, 8:16] <<= ub_vec
        return out

    run_core_count = 0
    original_run = sim_core.Core.run

    def wrapped_run(
        self,
        instructions,
        bound_args=None,
        vec_instructions=None,
        run_cube=True,
        run_vec=True,
        micro_defs=None,
    ):
        nonlocal run_core_count
        run_core_count += 1
        return original_run(
            self,
            instructions,
            bound_args=bound_args,
            vec_instructions=vec_instructions,
            run_cube=run_cube,
            run_vec=run_vec,
            micro_defs=micro_defs,
        )

    monkeypatch.setattr(sim_core.Core, "run", wrapped_run)
    monkeypatch.setattr(globvars, "core_num", 3)

    out = OpExec(core_num_override_kernel, simulator=True)(
        torch.zeros((1, 16), dtype=torch.int32)
    )

    assert run_core_count == 3
    assert int(out[0, 0].item()) == 3
    assert int(out[0, 8].item()) == 6


def test_kernel_instructions_reset_between_invocations() -> None:
    @kernel()
    def repeat_kernel(x: GMTensor, y: GMTensor, z: GMTensor, m: Var, n: Var, k: Var):
        l1x = DBuff(DT.half, [64, k], Position.L1)
        l1y = DBuff(DT.half, [n, k], Position.L1)
        l0c = DBuff(DT.float, [64, n], Position.L0C)
        l1x[0] <<= x[0:64, :]
        l1y[0] <<= y[:, :]
        matmul(l0c[0], l1x[0], l1y[0])
        z[0:64, :] <<= l0c[0]
        return z

    m = 64
    n = 64
    k = 64
    torch.manual_seed(0)
    x = torch.randn((m, k), dtype=torch.float16)
    y = torch.randn((n, k), dtype=torch.float16)
    z = torch.zeros((m, n), dtype=torch.float16)
    op = OpExec(repeat_kernel, simulator=True)

    out1 = op(
        x,
        y,
        z.clone(),
        m,
        n,
        k,
        shape_bindings={
            0: [0, 2],
            1: [1, 2],
            2: [0, 1],
        },
    )
    len_after_first = len(op.op_func.instructions)
    out2 = op(
        x,
        y,
        z.clone(),
        m,
        n,
        k,
        shape_bindings={
            0: [0, 2],
            1: [1, 2],
            2: [0, 1],
        },
    )
    len_after_second = len(op.op_func.instructions)

    assert len_after_first > 0
    assert len_after_second == len_after_first
    torch.testing.assert_close(out1, out2, rtol=0.0, atol=0.0)
