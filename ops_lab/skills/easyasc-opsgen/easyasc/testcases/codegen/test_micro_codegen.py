import re
from pathlib import Path

from easyasc.a5 import *
from easyasc.parser.asc import translate


def test_temp_reg_is_declared_before_use_in_micro_codegen() -> None:
    @vf()
    def simple_micro(x: Tensor, out: Tensor, n_loops: Var):
        xreg = Reg(DT.float)
        for i in range(n_loops):
            xreg <<= x[i * 64]
            xreg <<= xreg.abs() + 1.0
            out[i * 64] <<= xreg

    x = Tensor(DT.float, [128, 64], Position.UB)
    out = Tensor(DT.float, [128, 64], Position.UB)
    n_loops = Var(1)

    simple_micro(x, out, n_loops)
    code = translate(simple_micro.instructions)

    decl_match = re.search(r"MicroAPI::RegTensor<float>\s+(_tmp_reg_\d+);", code)
    assert decl_match is not None
    tmp_reg_name = decl_match.group(1)

    abs_use = f"MicroAPI::Abs({tmp_reg_name}, xreg, "
    adds_use = f"MicroAPI::Adds(xreg, {tmp_reg_name}, 1.0f, "

    assert abs_use in code
    assert adds_use in code
    assert code.find(decl_match.group(0)) < code.find(abs_use)


WIDTH = 64


@vf()
def _add_once_vf(dst: Tensor, src: Tensor):
    dst_reg = Reg(DT.float)
    src_reg = Reg(DT.float)
    dst_reg <<= dst[0:1, 0:WIDTH]
    src_reg <<= src[0:1, 0:WIDTH]
    dst_reg <<= dst_reg + src_reg
    dst[0:1, 0:WIDTH] <<= dst_reg


@kernel()
def _call_add_twice_kernel(src: GMTensor, dst: GMTensor, n: Var):
    lhs = Tensor(DT.float, [1, WIDTH], Position.UB)
    rhs = Tensor(DT.float, [1, WIDTH], Position.UB)
    with If(GetSubBlockIdx() == 0):
        lhs[0:1, 0:n] <<= src[0:1, 0:n]
        rhs[0:1, 0:n] <<= src[0:1, 0:n]
        _add_once_vf(lhs[0:1, 0:n], rhs[0:1, 0:n])
        _add_once_vf(lhs[0:1, 0:n], rhs[0:1, 0:n])
        dst[0:1, 0:n] <<= lhs[0:1, 0:n]
    return dst


def test_micro_module_body_is_built_once_when_called_twice(tmp_path: Path) -> None:
    src = GMTensor(DT.float, [1, WIDTH])
    dst = GMTensor(DT.float, [1, WIDTH])
    _call_add_twice_kernel(src, dst, Var(WIDTH))

    call_count = sum(
        1
        for inst in _call_add_twice_kernel.instructions
        if inst.opname == "call_micro" and inst.kwargs.get("name") == _add_once_vf.name
    )
    assert call_count == 2

    micro_path = tmp_path / "add_once_vf.h"
    _add_once_vf.gen_code(str(micro_path))
    code = micro_path.read_text(encoding="utf-8")
    assert code.count("MicroAPI::Add(") == 1
