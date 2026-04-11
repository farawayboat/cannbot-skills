import torch
import pytest

from easyasc.a5 import *


@kernel()
def _valid_signature_kernel(inp: GMTensor, out: GMTensor, m: Var):
    return out


@kernel()
def _var_between_tensors_kernel(inp: GMTensor, m: Var, out: GMTensor):
    return out


@kernel()
def _output_before_input_kernel(out: GMTensor, inp: GMTensor, m: Var):
    return out


@kernel()
def _misordered_output_return_kernel(inp: GMTensor, out2: GMTensor, out1: GMTensor, m: Var):
    return out1, out2


@kernel()
def _aligned_multi_output_kernel(inp: GMTensor, out1: GMTensor, out2: GMTensor, m: Var):
    return out1, out2


def _patch_generate(monkeypatch: pytest.MonkeyPatch, kernel_fn) -> None:
    monkeypatch.setattr(kernel_fn, "generate", lambda *args, **kwargs: None)


def test_opexec_accepts_input_output_var_order(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    _patch_generate(monkeypatch, _valid_signature_kernel)
    inp = torch.randn(1, 1).float()
    out = torch.zeros(1, 1).float()

    result = OpExec(_valid_signature_kernel, out_dir=str(tmp_path), gen_only=True)(inp, out, 1)

    assert isinstance(result, GMTensor)


def test_opexec_rejects_tensor_after_var_parameter(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    _patch_generate(monkeypatch, _var_between_tensors_kernel)
    inp = torch.randn(1, 1).float()
    out = torch.zeros(1, 1).float()

    with pytest.raises(ValueError, match="GMTensor parameter after Var parameters"):
        OpExec(_var_between_tensors_kernel, out_dir=str(tmp_path), gen_only=True)(inp, out, 1)


def test_opexec_rejects_input_after_output_parameter(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    _patch_generate(monkeypatch, _output_before_input_kernel)
    inp = torch.randn(1, 1).float()
    out = torch.zeros(1, 1).float()

    with pytest.raises(ValueError, match="input GMTensor after output/Var parameters"):
        OpExec(_output_before_input_kernel, out_dir=str(tmp_path), gen_only=True)(inp, out, 1)


def test_opexec_rejects_output_parameter_order_mismatch(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    _patch_generate(monkeypatch, _misordered_output_return_kernel)
    inp = torch.randn(1, 1).float()
    out1 = torch.zeros(1, 1).float()
    out2 = torch.zeros(1, 1).float()

    with pytest.raises(
        ValueError,
        match="Output GMTensor order in function signature does not match return order",
    ):
        OpExec(_misordered_output_return_kernel, out_dir=str(tmp_path), gen_only=True)(inp, out2, out1, 1)


def test_opexec_accepts_aligned_multi_output_order(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    _patch_generate(monkeypatch, _aligned_multi_output_kernel)
    inp = torch.randn(1, 1).float()
    out1 = torch.zeros(1, 1).float()
    out2 = torch.zeros(1, 1).float()

    result = OpExec(_aligned_multi_output_kernel, out_dir=str(tmp_path), gen_only=True)(inp, out1, out2, 1)

    assert isinstance(result, tuple)
    assert len(result) == 2
