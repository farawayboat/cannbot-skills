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
    Generate input tensors for the MseLossGrad operator's forward method.
    """
    input_shape = eval(param.get('input_shape', '[1]'))
    dtype_str = param.get('dtype', 'float32')
    dtype = getattr(torch, dtype_str)

    input_predict = torch.rand(input_shape, device=device, dtype=dtype) * 200 - 100 # Range -100 to 100
    input_label = torch.rand(input_shape, device=device, dtype=dtype) * 200 - 100
    input_dout = torch.rand(input_shape, device=device, dtype=dtype) * 200 - 100

    return (input_dout, input_predict, input_label) # Order: gradOutput, self, target as per aclnn signature

def get_init_inputs(param, device=None):
    """
    Extract initialization parameters (reduction) for the MseLossGrad model.
    """
    reduction = param.get('reduction', 'mean') # String
    return [reduction]