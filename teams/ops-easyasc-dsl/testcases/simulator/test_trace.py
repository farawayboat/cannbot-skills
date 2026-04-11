import json

import torch

from easyasc.a5 import *


BLK = 128
LANES = 4


@vf()
def simple_micro(x: Tensor, out: Tensor, n_loops: Var):
    xreg = Reg(DT.float)
    for i in range(n_loops):
        xreg <<= x[i * 64]
        xreg <<= xreg.abs() + 1.0
        out[i * 64] <<= xreg


@kernel()
def cubefunc(x: GMTensor, y: GMTensor, z: GMTensor, M: Var, N: Var, K: Var):
    # Producer: l0c_to_ub finishes on FIX. Consumer: simple_micro runs on V.
    cvmutex = CvMutex(0, src_end_pipe=Pipe.FIX, dst_end_pipe=Pipe.V)

    l1x = DBuff(DT.half, [BLK, K], Position.L1)
    l1y = DBuff(DT.half, [N, K], Position.L1)
    l0c = DBuff(DT.float, [BLK, N], Position.L0C)
    xbuf = DBuff(DT.float, [BLK // 2, N], Position.UB)
    outbuf = DBuff(DT.float, [BLK // 2, N], Position.UB)

    cnt = Var(0)

    m_per_core = CeilDiv(M, GetCubeNum())
    m1 = Var(m_per_core * GetCubeIdx())
    m2 = Min(m1 + m_per_core, M)

    with auto_sync():
        for m in range(m1, m2, BLK):
            l1x[cnt] <<= x[m : m + BLK, :]
            l1y[cnt] <<= y[:, :]
            matmul(l0c[cnt], l1x[cnt], l1y[cnt])

            cvmutex.lock()
            xbuf[cnt] <<= l0c[cnt]
            cvmutex.ready()

            cvmutex.wait()
            simple_micro(xbuf[cnt], outbuf[cnt], BLK // 2 * N // 64)
            cvmutex.free()
            valid_m = Min(BLK, m2 - m)
            half_rows = CeilDiv(valid_m, 2)
            sb_idx = GetSubBlockIdx()
            row_begin = sb_idx * half_rows
            row_end = Min(row_begin + half_rows, valid_m)
            row_count = row_end - row_begin
            z[m + row_begin : m + row_end, :] <<= outbuf[cnt][0:row_count, :]
            cnt += 1

    return z


def test_trace_generation(tmp_path) -> None:
    out_dir = tmp_path / "trace_case"
    trace_path = out_dir / "trace.json"

    M = 64 * 64 * 2
    N = 64
    K = 128
    torch.manual_seed(0)
    x = torch.randn(M, K).half()
    y = torch.randn(N, K).half()
    z = torch.abs(x.float() @ y.float().t()) + 1.0

    op = OpExec(cubefunc, str(out_dir), simulator=True, trace=str(trace_path))
    z_kernel = op(x, y, z, M, N, K)

    torch.testing.assert_close(z_kernel, z, rtol=1e-3, atol=1e-3)
    assert trace_path.is_file(), f"trace file was not generated: {trace_path}"
    trace_data = json.loads(trace_path.read_text(encoding="utf-8"))
    trace_events = trace_data.get("traceEvents", [])
    assert isinstance(trace_events, list) and len(trace_events) > 0, "traceEvents is empty"
    timed_events = [event for event in trace_events if event.get("ph") == "X"]
    assert timed_events, "trace does not contain timed instruction events"
