import importlib

import torch

from easyasc import globvars


SHAPE_BINDINGS_STD = {0: [0, 2], 1: [1, 2], 2: [0, 1]}
SHAPE_BINDINGS_B_T = {0: [0, 2], 1: [2, 1], 2: [0, 1]}
SHAPE_BINDINGS_A_T = {0: [2, 0], 1: [1, 2], 2: [0, 1]}
SHAPE_BINDINGS_BOTH_T = {0: [2, 0], 1: [2, 1], 2: [0, 1]}


def _install_a2():
    saved_device_type = globvars.device_type
    saved_ns = globals().get("_A2_TEST")
    globals()["_A2_TEST"] = importlib.import_module("easyasc.a2")
    globvars.device_type = "b3"
    return saved_device_type, saved_ns


def _restore_a2(saved_device_type, saved_ns) -> None:
    if saved_ns is None:
        globals().pop("_A2_TEST", None)
    else:
        globals()["_A2_TEST"] = saved_ns
    globvars.device_type = saved_device_type


def _run_case(
    kernel_fn,
    x: torch.Tensor,
    y: torch.Tensor,
    z: torch.Tensor,
    args,
    ref: torch.Tensor,
    shape_bindings=None,
) -> None:
    out = _A2_TEST.OpExec(kernel_fn, simulator=True)(x, y, z, *args, shape_bindings=shape_bindings)
    torch.testing.assert_close(out, ref, rtol=3e-3, atol=3e-3)


def test_shortcut_matmul_a2_half_simulator() -> None:
    saved_device_type, saved_ns = _install_a2()
    try:

        @_A2_TEST.kernel()
        def a2_half_matmul_kernel(x, y, z, m, n, k):
            l1x = _A2_TEST.Tensor(_A2_TEST.DT.half, [m, k], _A2_TEST.Position.L1)
            l1y = _A2_TEST.Tensor(_A2_TEST.DT.half, [n, k], _A2_TEST.Position.L1)
            l0c = _A2_TEST.Tensor(_A2_TEST.DT.float, [m, n], _A2_TEST.Position.L0C)
            l1x <<= x[:, :]
            l1y <<= y[:, :]
            _A2_TEST.matmul(l0c, l1x, l1y, m=m, n=n, k=k, is_init=True)
            z[:, :] <<= l0c
            return z

        m, n, k = 32, 48, 16
        torch.manual_seed(0)
        x = torch.randn((m, k), dtype=torch.float16)
        y = torch.randn((n, k), dtype=torch.float16)
        z = torch.zeros((m, n), dtype=torch.float32)
        ref = x.float() @ y.float().t()
        _run_case(
            a2_half_matmul_kernel,
            x,
            y,
            z,
            (m, n, k),
            ref,
            shape_bindings=SHAPE_BINDINGS_STD,
        )
    finally:
        _restore_a2(saved_device_type, saved_ns)


def test_shortcut_matmul_a2_b_transpose_simulator() -> None:
    saved_device_type, saved_ns = _install_a2()
    try:

        @_A2_TEST.kernel()
        def a2_b_t_kernel(x, y, z, m, n, k):
            l1x = _A2_TEST.Tensor(_A2_TEST.DT.half, [m, k], _A2_TEST.Position.L1)
            l1y = _A2_TEST.Tensor(_A2_TEST.DT.half, [k, n], _A2_TEST.Position.L1)
            l0c = _A2_TEST.Tensor(_A2_TEST.DT.float, [m, n], _A2_TEST.Position.L0C)
            l1x <<= x[:, :]
            l1y <<= y[:, :]
            _A2_TEST.matmul(l0c, l1x, l1y.T, m=m, n=n, k=k, is_init=True)
            z[:, :] <<= l0c
            return z

        m, n, k = 32, 48, 16
        torch.manual_seed(1)
        x = torch.randn((m, k), dtype=torch.float16)
        y = torch.randn((k, n), dtype=torch.float16)
        z = torch.zeros((m, n), dtype=torch.float32)
        ref = x.float() @ y.float()
        _run_case(a2_b_t_kernel, x, y, z, (m, n, k), ref, shape_bindings=SHAPE_BINDINGS_B_T)
    finally:
        _restore_a2(saved_device_type, saved_ns)


def test_shortcut_matmul_a2_a_transpose_simulator() -> None:
    saved_device_type, saved_ns = _install_a2()
    try:

        @_A2_TEST.kernel()
        def a2_a_t_kernel(x, y, z, m, n, k):
            l1x = _A2_TEST.Tensor(_A2_TEST.DT.half, [k, m], _A2_TEST.Position.L1)
            l1y = _A2_TEST.Tensor(_A2_TEST.DT.half, [n, k], _A2_TEST.Position.L1)
            l0c = _A2_TEST.Tensor(_A2_TEST.DT.float, [m, n], _A2_TEST.Position.L0C)
            l1x <<= x[:, :]
            l1y <<= y[:, :]
            _A2_TEST.matmul(l0c, l1x.T, l1y, m=m, n=n, k=k, is_init=True)
            z[:, :] <<= l0c
            return z

        m, n, k = 32, 48, 64
        torch.manual_seed(2)
        x = torch.randn((k, m), dtype=torch.float16)
        y = torch.randn((n, k), dtype=torch.float16)
        z = torch.zeros((m, n), dtype=torch.float32)
        ref = x.float().t() @ y.float().t()
        _run_case(a2_a_t_kernel, x, y, z, (m, n, k), ref, shape_bindings=SHAPE_BINDINGS_A_T)
    finally:
        _restore_a2(saved_device_type, saved_ns)


def test_shortcut_matmul_a2_both_transpose_simulator() -> None:
    saved_device_type, saved_ns = _install_a2()
    try:

        @_A2_TEST.kernel()
        def a2_both_t_kernel(x, y, z, m, n, k):
            l1x = _A2_TEST.Tensor(_A2_TEST.DT.half, [k, m], _A2_TEST.Position.L1)
            l1y = _A2_TEST.Tensor(_A2_TEST.DT.half, [k, n], _A2_TEST.Position.L1)
            l0c = _A2_TEST.Tensor(_A2_TEST.DT.float, [m, n], _A2_TEST.Position.L0C)
            l1x <<= x[:, :]
            l1y <<= y[:, :]
            _A2_TEST.matmul(l0c, l1x.T, l1y.T, m=m, n=n, k=k, is_init=True)
            z[:, :] <<= l0c
            return z

        m, n, k = 32, 48, 64
        torch.manual_seed(3)
        x = torch.randn((k, m), dtype=torch.float16)
        y = torch.randn((k, n), dtype=torch.float16)
        z = torch.zeros((m, n), dtype=torch.float32)
        ref = x.float().t() @ y.float()
        _run_case(
            a2_both_t_kernel,
            x,
            y,
            z,
            (m, n, k),
            ref,
            shape_bindings=SHAPE_BINDINGS_BOTH_T,
        )
    finally:
        _restore_a2(saved_device_type, saved_ns)


def test_shortcut_matmul_a2_splitn_b_transpose_simulator() -> None:
    saved_device_type, saved_ns = _install_a2()
    try:

        @_A2_TEST.kernel()
        def a2_splitn_b_t_kernel(x, y, z, m, n, k):
            l1x = _A2_TEST.Tensor(_A2_TEST.DT.half, [m, k], _A2_TEST.Position.L1)
            l1y = _A2_TEST.Tensor(_A2_TEST.DT.half, [k, n], _A2_TEST.Position.L1)
            l0c = _A2_TEST.Tensor(_A2_TEST.DT.float, [m, n], _A2_TEST.Position.L0C)
            l1x <<= x[:, :]
            l1y <<= y[:, :]
            _A2_TEST.matmul(l0c, l1x, l1y.T, splitn=32, m=m, n=n, k=k, is_init=True)
            z[:, :] <<= l0c
            return z

        m, n, k = 32, 96, 32
        torch.manual_seed(4)
        x = torch.randn((m, k), dtype=torch.float16)
        y = torch.randn((k, n), dtype=torch.float16)
        z = torch.zeros((m, n), dtype=torch.float32)
        ref = x.float() @ y.float()
        _run_case(
            a2_splitn_b_t_kernel,
            x,
            y,
            z,
            (m, n, k),
            ref,
            shape_bindings=SHAPE_BINDINGS_B_T,
        )
    finally:
        _restore_a2(saved_device_type, saved_ns)


def test_shortcut_matmul_a2_splitk_both_transpose_simulator() -> None:
    saved_device_type, saved_ns = _install_a2()
    try:

        @_A2_TEST.kernel()
        def a2_splitk_both_t_kernel(x, y, z, m, n, k):
            l1x = _A2_TEST.Tensor(_A2_TEST.DT.half, [k, m], _A2_TEST.Position.L1)
            l1y = _A2_TEST.Tensor(_A2_TEST.DT.half, [k, n], _A2_TEST.Position.L1)
            l0c = _A2_TEST.Tensor(_A2_TEST.DT.float, [m, n], _A2_TEST.Position.L0C)
            l1x <<= x[:, :]
            l1y <<= y[:, :]
            _A2_TEST.matmul(l0c, l1x.T, l1y.T, splitk=32, m=m, n=n, k=k, is_init=True)
            z[:, :] <<= l0c
            return z

        m, n, k = 32, 48, 64
        torch.manual_seed(5)
        x = torch.randn((k, m), dtype=torch.float16)
        y = torch.randn((k, n), dtype=torch.float16)
        z = torch.zeros((m, n), dtype=torch.float32)
        ref = x.float().t() @ y.float()
        _run_case(
            a2_splitk_both_t_kernel,
            x,
            y,
            z,
            (m, n, k),
            ref,
            shape_bindings=SHAPE_BINDINGS_BOTH_T,
        )
    finally:
        _restore_a2(saved_device_type, saved_ns)
