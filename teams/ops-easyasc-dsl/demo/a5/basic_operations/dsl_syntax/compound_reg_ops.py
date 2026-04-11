import sys
from pathlib import Path

for _parent in Path(__file__).resolve().parents:
    if (_parent / "easyasc" / "a2.py").exists() or (_parent / "easyasc" / "a5.py").exists():
        if str(_parent) not in sys.path:
            sys.path.insert(0, str(_parent))
        break

from easyasc.a5 import *


BLK = 64


@vf()
def addmic(x: Tensor, y: Tensor, n_rows: Var, u8_buf: Tensor):
    r_x = Reg(x.dtype)
    r_y = Reg(y.dtype)
    r_out = Reg(y.dtype)
    MaskReg(x.dtype)
    Var(1.0, DT.half)
    CastConfig()

    r1 = Reg(x.dtype)
    r2 = Reg(x.dtype)
    r3 = Reg(x.dtype)
    r4 = Reg(x.dtype)
    Reg(x.dtype)
    Reg(x.dtype)
    MaskReg(x.dtype)
    MaskReg(x.dtype)
    MaskReg(x.dtype)
    MaskReg(x.dtype)
    Reg(DT.uint16)
    Var(0, DT.uint32)
    Reg(DT.uint8)
    Reg(DT.uint8)
    MaskReg(DT.uint8)
    r_f = Reg(DT.float)

    # Cast
    r1 <<= ((r2 + r3) * (r4 - r1)).exp().sqrt()
    r_f <<= x[10]

    r_x <<= x[8]
    r_y <<= y[8]
    if n_rows > 64:
        r_out <<= r_x + r_y
    elif n_rows > 0:
        r_out <<= r_x - r_y
    else:
        r_out <<= r_x * r_y
    y[8] <<= r_out

    for i in range(0, n_rows):
        r1 <<= x[i]
        y[i] <<= r1

    x[12] <<= r_f


@kernel()
def cubefunc(x: GMTensor, y: GMTensor, z: GMTensor, m_size: Var, n_size: Var, k_size: Var):
    z.bind_cv_mutex(0)

    l1x = DBuff(DT.half, [BLK, k_size], Position.L1)
    l1y = DBuff(DT.half, [n_size, k_size], Position.L1)
    l0c = DBuff(DT.float, [BLK, n_size], Position.L0C)
    xub = DBuff(DT.half, [BLK, n_size], Position.UB)
    outub = DBuff(DT.half, [BLK, n_size], Position.UB)
    u8ub = Tensor(DT.uint8, [1, BLK], Position.UB)

    cnt = Var(0)

    m_per_core = CeilDiv(m_size, GetCubeNum())
    m1 = Var(m_per_core * GetCubeIdx())
    m2 = Min(m1 + m_per_core, m_size)

    with auto_sync():
        for m in range(m1, m2, BLK):
            l1x[cnt] <<= x[m : m + BLK, :]
            l1y[cnt] <<= y[:, :]

            matmul(l0c[cnt], l1x[cnt], l1y[cnt])
            z.lock()
            z[m : m + BLK, :] <<= l0c[cnt]
            z.ready()
            z.wait()
            xub[cnt] <<= z[m : m + BLK, :]
            z.free()

            if GetSubBlockIdx() == 0:
                addmic(xub[0], outub[1], m_per_core, u8ub)
                z[m : m + BLK, :] <<= outub[cnt]

    return z


if __name__ == "__main__":
    import torch

    out_dir = "test_cust_op"

    M = 64 * 20
    N = 64
    K = 128
    x = torch.randn(M, K).half()
    y = torch.randn(N, K).half()
    z = torch.randn(M, N).half()

    op = OpExec(cubefunc, out_dir, gen_only=True)
    op(x, y, z, M, N, K)
