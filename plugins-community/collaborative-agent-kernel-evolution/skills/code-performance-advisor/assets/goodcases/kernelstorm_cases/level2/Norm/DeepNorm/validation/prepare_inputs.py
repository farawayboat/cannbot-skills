# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ----------------------------------------------------------------------------------------------------------

import torch

def get_inputs(param, device=None):
    """
    Generate input tensors for the DeepNorm operator.
    """
    input_shape = eval(param.get('input_shape', '[1]'))
    dtype_str = param.get('dtype', 'float16')
    dtype = getattr(torch, dtype_str)

    x = torch.rand(input_shape, device=device, dtype=dtype)
    gx = torch.rand(input_shape, device=device, dtype=dtype) # gx has same shape as x

    return (x, gx)

def get_init_inputs(param, device=None):
    """
    Extract initialization parameters (beta, gamma, alpha, epsilon) for the model.
    """
    normalized_shape = eval(param.get('normalized_shape', '[1]')) # Assuming beta/gamma shape comes from here
    dtype_str = param.get('dtype', 'float16')
    dtype = getattr(torch, dtype_str)
    alpha = param.get('alpha', 0.3)
    epsilon = param.get('epsilon', 1e-6)

    beta = torch.rand(normalized_shape, device=device, dtype=dtype)
    gamma = torch.rand(normalized_shape, device=device, dtype=dtype)
    
    return [beta, gamma, alpha, epsilon]