import pytest
import torch

from easyasc.a5 import *
from easyasc.parser.asc import translate_split


COLS = 128


@kernel()
def run_inline_passthrough(src: GMTensor, dst: GMTensor, cols: Var):
    ub = Tensor(DT.half, [1, cols], Position.UB)
    ub <<= src[0:1, :]
    inline("/* inline codegen marker */")
    dst[0:1, :] <<= ub
    return dst


def test_inline_rejects_non_string_code() -> None:
    with pytest.raises(TypeError, match="code must be str type"):
        inline(123)  # type: ignore[arg-type]


def test_inline_codegen_emits_raw_text() -> None:
    @kernel()
    def stub_only(inp: GMTensor):
        inline("int __inline_token = 7;")
        return inp

    inp = GMTensor(DT.float, [1, 1])
    stub_only(inp)

    found = [inst for inst in stub_only.instructions if inst.opname == "inline"]
    assert len(found) == 1

    cube_code, vec_code = translate_split(stub_only.instructions, "stub_only_inline_codegen")
    assert "int __inline_token = 7;" in cube_code
    assert "int __inline_token = 7;" in vec_code


def test_sim_inline_is_ignored() -> None:
    src = torch.randn((1, COLS), dtype=torch.float16)
    dst = torch.zeros_like(src)

    op = OpExec(run_inline_passthrough, "test_sim_inline_is_ignored", simulator=True)
    out = op(src, dst, COLS)

    assert torch.equal(out, src)
