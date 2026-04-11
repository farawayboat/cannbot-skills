import sys
from pathlib import Path

for _parent in Path(__file__).resolve().parents:
    if (_parent / "easyasc" / "a2.py").exists() or (_parent / "easyasc" / "a5.py").exists():
        if str(_parent) not in sys.path:
            sys.path.insert(0, str(_parent))
        break

import easyasc as ea
from easyasc import *


BLK = 128


@ea.kernel()
def cubefunc(x: GMTensor, y: GMTensor, z: GMTensor, m_size: Var, n_size: Var, k_size: Var):
    l1q = DBuff(DT.half, [BLK, k_size], Position.L1)
    l1k = DBuff(DT.half, [BLK, k_size], Position.L1)
    Tensor(DT.half, [BLK, k_size], Position.L1)
    l0a = DBuff(DT.half, [BLK, k_size], Position.L0A)
    l0b = DBuff(DT.half, [BLK, k_size], Position.L0B)
    l0c = DBuff(DT.float, [BLK, k_size], Position.L0C)
    xub = DBuff(DT.float, [BLK, k_size], Position.UB)
    DBuff(DT.int, [BLK, k_size], Position.UB)
    Tensor(DT.half, [BLK, k_size], Position.UB)
    Tensor(DT.uint8, [BLK, k_size], Position.UB)
    Tensor(DT.uint32, [BLK, k_size], Position.UB)
    Var(0, dtype=DT.uint64)
    Var(0, dtype=DT.uint64)

    in_ready = DEvent(Pipe.MTE2, Pipe.MTE1)
    in_valid = DEvent(Pipe.MTE1, Pipe.MTE2)
    l1_ready = DEvent(Pipe.MTE1, Pipe.M)
    DEvent(Pipe.M, Pipe.MTE1)
    DEvent(Pipe.M, Pipe.FIX)
    DEvent(Pipe.FIX, Pipe.M)
    ubin_ready = DEvent(Pipe.MTE2, Pipe.V)
    ubin_valid = DEvent(Pipe.V, Pipe.MTE2)

    cnt = Var(0)
    cnt2 = Var(0)
    ubcnt = Var(0)

    m_per_core = CeilDiv(m_size, GetCubeNum())
    m1 = Var(m_per_core * GetCubeIdx())
    m2 = Min(m1 + m_per_core, m_size)

    for m in range(m1, m2, BLK):
        wait_vec()
        in_valid.wait()
        l1q[cnt] <<= x[m : m + BLK, 0:k_size]
        in_ready.set()
        l1_ready.wait()
        l0a[cnt] <<= l1q[cnt][BLK // 2 : BLK, 0:k_size]
        l0b[cnt] <<= l1k[cnt][0 : BLK // 2, 0:k_size]
        in_valid.set()

        mmad(l0c[cnt], l0a[cnt], l0b[cnt])

        if (m == 0) and (k_size > 0):
            l1q[cnt] <<= x[m : m + BLK, 0:k_size]
        elif (m > 1) or (k_size == 0):
            l1k[cnt] <<= y[0:k_size, 0:n_size]
        else:
            l1q[cnt] <<= x[m + BLK : m + 2 * BLK, 0:k_size]

        if not (m == 0):
            l1q[cnt] <<= x[m : m + BLK, 0:k_size]
        if (not (m == 0)) and ((k_size > 0) or (n_size > 0)):
            l1k[cnt] <<= y[0:k_size, 0:n_size]

        cnt += 1

        cube_ready()
        allcube_ready()
        allcube_wait()

    for m in range(m1, m2, BLK):
        cnt2 += 1

    for m in range(m1, m2, BLK):
        wait_cube()
        ubin_valid.wait()
        ubin_ready.set()
        add(xub[ubcnt], xub[ubcnt], xub[ubcnt])
        if cnt2 > 1:
            add(xub[ubcnt][:32, :64], xub[ubcnt][:32, :64], xub[ubcnt][:32, :64])
        ubcnt += 1


if __name__ == "__main__":
    M = Var(64)
    N = Var(64)
    K = Var(64)
    x = GMTensor(DT.half, [M, K])
    y = GMTensor(DT.half, [K, N])
    z = GMTensor(DT.half, [M, N])
    cubefunc(x, y, z, M, N, K)
    # cubefunc.print_instructions()
    cubefunc.dump_asc("test")
