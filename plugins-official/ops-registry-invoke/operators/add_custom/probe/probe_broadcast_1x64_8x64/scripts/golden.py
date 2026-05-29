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
# Golden 计算函数 - 供 gen_data.py 与 test_torch.py 共用
# 配置: TK_BROADCAST, float16, Shape input1=[1,64], input2=[8,64]
# ============================================================================

import numpy as np


def compute_golden(x, y):
    """
    Compute reference golden output for add_custom with broadcast.
    
    Args:
        x: np.ndarray, shape [1, 64], float16
        y: np.ndarray, shape [8, 64], float16
    
    Returns:
        np.ndarray, shape [8, 64], float16
        result = broadcast(x) + y  (numpy broadcast semantics)
    """
    return x + y
