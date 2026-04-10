import time

import pytest
import torch

from easyasc.a5 import *


def _make_deadlock_wait_vec_kernel():
    @kernel()
    def deadlock_wait_vec(src: GMTensor):
        wait_vec(flag_id=1, pipe=Pipe.S)
        return src

    return deadlock_wait_vec


def _run_deadlock_wait_vec() -> float:
    src = torch.zeros((1, 16), dtype=torch.float16)
    fn = _make_deadlock_wait_vec_kernel()
    op = OpExec(fn, "test_sim_timeout_override_deadlock", simulator=True)

    begin = time.monotonic()
    with pytest.raises(RuntimeError, match="deadlock"):
        op(src)
    return time.monotonic() - begin


def test_crosscore_timeout_override_shortens_deadlock_detection(monkeypatch) -> None:
    monkeypatch.delenv("EASYASC_SIM_WAIT_TIMEOUT_S", raising=False)
    monkeypatch.delenv("EASYASC_SIM_CROSSCORE_WAIT_TIMEOUT_S", raising=False)
    default_elapsed = _run_deadlock_wait_vec()

    monkeypatch.setenv("EASYASC_SIM_CROSSCORE_WAIT_TIMEOUT_S", "0.05")
    override_elapsed = _run_deadlock_wait_vec()

    assert default_elapsed > 1.5
    assert override_elapsed < 1.0
    assert override_elapsed < default_elapsed

