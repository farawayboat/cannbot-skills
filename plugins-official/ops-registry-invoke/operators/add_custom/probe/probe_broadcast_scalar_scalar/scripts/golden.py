# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ----------------------------------------------------------------------------------------------------------

# ============================================================================
# Golden 计算 - probe_broadcast_scalar_scalar
# 数学公式: output = input1 + input2 (element-wise add with broadcast)
# 双标量场景: input1=[], input2=[], output=[]
# TilingKey: TK_BROADCAST (0x01)
# Dtype: float32
# 路径: OneDim / Adds
# ============================================================================

import numpy as np


def compute_golden(x1, x2):
    """计算算子的参考输出（双标量加法，遵循 numpy 广播语义）。

    Args:
        x1: numpy array, shape=[] (scalar)
        x2: numpy array, shape=[] (scalar)

    Returns:
        shape=[] 的 numpy array (scalar), dtype=float32
    """
    # numpy 广播: [] + [] → []
    return x1 + x2
