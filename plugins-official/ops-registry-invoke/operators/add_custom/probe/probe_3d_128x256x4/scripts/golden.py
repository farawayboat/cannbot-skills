# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# ... license ...

# ============================================================================
# Golden 计算 - AddCustom 穿刺验证 (probe_3d_128x256x4)
# Shape: [4, 128, 256], dtype: float16
# 计算: output = input1 + input2 (element-wise add)
# ============================================================================

import numpy as np


def compute_golden(x1, x2):
    """计算算子的参考输出。

    Args:
        x1: numpy array (float16) with shape [4, 128, 256]
        x2: numpy array (float16) with shape [4, 128, 256]

    Returns:
        同 shape 的参考输出 (float16)
    """
    return x1 + x2
