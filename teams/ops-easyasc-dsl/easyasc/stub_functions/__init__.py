# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ----------------------------------------------------------------------------------------------------------

from .var_op import (
    CeilDiv, GetCubeNum, GetCubeIdx, GetVecNum, GetVecIdx, GetSubBlockIdx,         # var_op.py
    scalar_sqrt,                                                                   # var_op.py
    Align8, Align16, Align32, Align64, Align128, Align256,                         # var_op.py
    var_mul, var_add, var_sub, var_div, var_mod, Min, Max,                         # var_op.py
)
from .cube import (
    gm_to_l1_nd2nz, set_constant_to_l1, l1_to_l0, mmad, l0c_to_gm_nz2nd, l0c_to_l1, l0c_to_ub,  # cube.py
)
from .barrier import bar_m, bar_v, bar_mte3, bar_mte2, bar_mte1, bar_fix, bar_all  # barrier.py
from .atomic import atomic_add, atomic_max, atomic_min                             # atomic.py
from .misc import reinterpret, split_workspace, reset_cache, clean_dcache, sim_print, kernel_print, sim_dump_tensor, kernel_dump_tensor, inline # misc.py
from .flags import setflag, waitflag                                               # flags.py
from .crosscore import (
    cube_ready, vec_ready, wait_cube, wait_vec,                                    # crosscore.py
    allcube_ready, allvec_ready, allcube_wait, allvec_wait,                        # crosscore.py
)
from .vec import (
    add, sub, mul, div, vmax, vmin, vand, vor, muladddst,                          # vec/binary.py
    exp, ln, abs, rec, sqrt, rsqrt, vnot, relu,                                    # vec/unary.py
    adds, muls, vmaxs, vmins, lrelu, axpy,                                         # vec/unaryscalar.py
    dup, brcb,                                                                     # vec/dupbrcb.py
    gather, scatter,                                                               # vec/gatherscatter.py
    cmax, cgmax, cmin, cgmin, cadd, cgadd, cpadd,                                  # vec/group.py
    sort32, mergesort4, mergesort_2seq,                                            # vec/sort.py
    set_mask, reset_mask,                                                          # vec/vecmask.py
    gm_to_ub_pad, ub_to_gm_pad, ub_to_ub, ub_to_l1_nd2nz, ub_to_l1_nz,             # vec/datamove.py
    cast,                                                                          # vec/cast.py
    compare, compare_scalar, set_cmpmask,                                          # vec/compare.py
    select,                                                                        # vec/select.py
)

from . import micro
