import torch

from easyasc.a5 import *


def test_shortcut_matmul_passes_explicit_mnk_nosplit() -> None:
    @kernel()
    def stub(inp: GMTensor):
        l1a = Tensor(DT.half, [32, 16], Position.L1)
        l1b = Tensor(DT.half, [24, 16], Position.L1)
        l0c = Tensor(DT.float, [32, 24], Position.L0C)
        matmul(l0c, l1a, l1b, m=7, n=9, k=11, is_init=False)
        return inp

    inp = GMTensor(DT.half, [1, 1])
    stub(inp)
    found = [inst for inst in stub.instructions if inst.opname == "mmad"]
    assert len(found) == 1
    inst = found[0]
    assert int(inst.kwargs["M"]) == 7
    assert int(inst.kwargs["N"]) == 9
    assert int(inst.kwargs["K"]) == 11
    assert bool(inst.kwargs["is_init"]) is False


def test_shortcut_matmul_splitk_uses_explicit_k_for_mmad() -> None:
    @kernel()
    def stub(inp: GMTensor):
        l1a = Tensor(DT.half, [32, 32], Position.L1)
        l1b = Tensor(DT.half, [24, 32], Position.L1)
        l0c = Tensor(DT.float, [32, 24], Position.L0C)
        matmul(l0c, l1a, l1b, splitk=16, m=7, n=9, k=20)
        return inp

    inp = GMTensor(DT.half, [1, 1])
    stub(inp)
    found = [inst for inst in stub.instructions if inst.opname == "mmad"]
    assert len(found) == 2
    assert bool(found[0].kwargs["is_init"]) is True
    assert bool(found[1].kwargs["is_init"]) is False
    for inst in found:
        assert int(inst.kwargs["M"]) == 7
        assert int(inst.kwargs["N"]) == 9
        assert isinstance(inst.kwargs["K"], Var)
        assert int(inst.kwargs["K"].value) == 16


@kernel()
def _float_shortcut_kernel(x: GMTensor, y: GMTensor, z: GMTensor, m: Var, n: Var, k: Var):
    l1x = Tensor(DT.float, [m, k], Position.L1)
    l1y = Tensor(DT.float, [n, k], Position.L1)
    l0c = Tensor(DT.float, [m, n], Position.L0C)
    l1x <<= x[:, :]
    l1y <<= y[:, :]
    matmul(l0c, l1x, l1y)
    z[:, :] <<= l0c
    return z


def test_shortcut_matmul_float_simulator() -> None:
    m, n, k = 32, 16, 8
    torch.manual_seed(0)
    x = torch.randn((m, k), dtype=torch.float32)
    y = torch.randn((n, k), dtype=torch.float32)
    z = torch.zeros((m, n), dtype=torch.float32)

    out = OpExec(_float_shortcut_kernel, simulator=True)(
        x,
        y,
        z,
        m,
        n,
        k,
        shape_bindings={0: [0, 2], 1: [1, 2], 2: [0, 1]},
    )
    ref = x @ y.t()
    torch.testing.assert_close(out, ref, rtol=1e-6, atol=1e-6)
