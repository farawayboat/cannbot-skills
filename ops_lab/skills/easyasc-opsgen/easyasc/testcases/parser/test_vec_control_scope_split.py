import contextlib
import importlib.util
import io
from pathlib import Path

from easyasc.parser.asc import translate_split
from easyasc.utils.Tensor import GMTensor
from easyasc.utils.datatype import Datatype as DT
from easyasc.utils.var import Var
from easyasc import globvars


def _load_kernel_module(rel_path: str, module_name: str):
    file = Path(__file__).resolve().parent.parent / rel_path
    spec = importlib.util.spec_from_file_location(module_name, file)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _translate_silently(instructions, name: str):
    captured = io.StringIO()
    with contextlib.redirect_stdout(captured):
        return translate_split(instructions, name)


def test_vec_control_flow_stays_on_vec_side_for_vec_intrinsics() -> None:
    globvars.device_type = '950'
    mod = _load_kernel_module('kernels/a5/vec_unaligned_gm_to_ub_pad.py', 'vec_unaligned_gm_to_ub_pad_test')

    x = GMTensor(DT.half, [128, 128], name='x')
    y = GMTensor(DT.half, [128, 128], name='y')
    M = Var(128, name='M')
    K = Var(128, name='K')

    mod.cubefunc(x, y, M, K)
    cube_code, vec_code = _translate_silently(mod.cubefunc.instructions, 'cubefunc_vec_scope_regression')

    assert '_tmp_var_' not in cube_code
    assert '_tmp_var_' not in vec_code
    assert 'CeilDiv(M, 0)' not in cube_code
    assert 'CeilDiv(M, 0)' not in vec_code
    assert 'GetBlockIdx()' in vec_code
    assert '2*GetBlockNum()' in vec_code
    assert 'for (int m = m1; m < m2; m += 64)' in vec_code
    assert 'for (int m = m1; m < m2; m += 64)' not in cube_code
    assert 'if (GetBlockIdx() == 0)' in vec_code
    assert 'if (' not in cube_code
