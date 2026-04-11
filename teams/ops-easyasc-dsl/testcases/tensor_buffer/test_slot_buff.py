import pytest
import torch

from easyasc.a5 import *
from easyasc.parser.asc import translate_split


VEC_BLK = 64
CUBE_BLK = 128


def _make_vec_micro(buff_cls):
    @vf()
    def vec_micro(src: Tensor, dst: Tensor):
        reg = Reg(DT.half)
        for i in range(VEC_BLK):
            reg <<= src[i * 128]
            reg <<= reg.exp() + 2.0
            dst[i * 128] <<= reg

    return vec_micro


def _make_vec_kernel(buff_cls):
    micro = _make_vec_micro(buff_cls)

    @kernel()
    def vec_kern(x: GMTensor, y: GMTensor, m: Var, k: Var):
        xbuf = buff_cls(DT.half, [VEC_BLK, k], Position.UB)
        outbuf = buff_cls(DT.half, [VEC_BLK, k], Position.UB)
        cnt = Var(0)
        with auto_sync():
            for row in range(0, m, VEC_BLK):
                xbuf[cnt] <<= x[row : row + VEC_BLK, :]
                micro(xbuf[cnt], outbuf[cnt])
                y[row : row + VEC_BLK, :] <<= outbuf[cnt]
                cnt += 1
        return y

    return vec_kern


def _make_cube_kernel(buff_cls):
    @kernel()
    def cube_kern(x: GMTensor, y: GMTensor, z: GMTensor, m: Var, n: Var, k: Var):
        z.bind_cv_mutex(0)
        l1x = buff_cls(DT.half, [CUBE_BLK, k], Position.L1)
        l1y = buff_cls(DT.half, [n, k], Position.L1)
        l0c = buff_cls(DT.float, [CUBE_BLK, n], Position.L0C)
        cnt = Var(0)
        with auto_sync():
            for row in range(0, m, CUBE_BLK):
                l1x[cnt] <<= x[row : row + CUBE_BLK, :]
                l1y[cnt] <<= y[:, :]
                matmul(l0c[cnt], l1x[cnt], l1y[cnt])
                z[row : row + CUBE_BLK, :] <<= l0c[cnt]
                cnt += 1
        return z

    return cube_kern


_BUFF_PARAMS = [
    pytest.param(TBuff, "create_tbuf", "TBuff<", 4, id="TBuff-3slot"),
    pytest.param(QBuff, "create_qbuf", "QBuff<", 5, id="QBuff-4slot"),
]


@pytest.mark.parametrize("buff_cls,create_op,template_str,tile_factor", _BUFF_PARAMS)
def test_codegen_emits_buff_template(buff_cls, create_op, template_str, tile_factor) -> None:
    @kernel()
    def stub(inp: GMTensor):
        ub = buff_cls(DT.half, [64, 128], Position.UB)
        _ = ub[1]
        return inp

    inp = GMTensor(DT.half, [1, 1])
    stub(inp)

    assert any(inst.opname == create_op for inst in stub.instructions)
    cube_code, vec_code = translate_split(stub.instructions, f"{buff_cls.__name__}_codegen")
    generated = cube_code + vec_code
    assert template_str in generated
    assert "ub.Init(" in generated


@pytest.mark.parametrize("buff_cls,create_op,template_str,tile_factor", _BUFF_PARAMS)
def test_vec_simulator_cycles_slots(buff_cls, create_op, template_str, tile_factor) -> None:
    m = VEC_BLK * tile_factor
    k = 128
    x = torch.randn(m, k).half()
    y = torch.zeros(m, k).half()

    vec_kern = _make_vec_kernel(buff_cls)
    out = OpExec(vec_kern, out_dir=f"test_{buff_cls.__name__}_vec_sim", simulator=True)(x, y, m, k)
    expected = torch.exp(x) + 2.0
    assert torch.allclose(out, expected.half(), atol=1e-3, rtol=1e-3)


@pytest.mark.parametrize("buff_cls,create_op,template_str,tile_factor", _BUFF_PARAMS)
def test_cube_simulator_cycles_slots(buff_cls, create_op, template_str, tile_factor) -> None:
    m = CUBE_BLK * tile_factor
    n = 64
    k = 128
    x = torch.randn(m, k).half()
    y = torch.randn(n, k).half()
    z = torch.zeros(m, n).half()

    cube_kern = _make_cube_kernel(buff_cls)
    out = OpExec(cube_kern, out_dir=f"test_{buff_cls.__name__}_cube_sim", simulator=True)(x, y, z, m, n, k)
    expected = (x.float() @ y.float().t()).half()
    assert torch.allclose(out, expected, atol=5e-2, rtol=5e-2)
