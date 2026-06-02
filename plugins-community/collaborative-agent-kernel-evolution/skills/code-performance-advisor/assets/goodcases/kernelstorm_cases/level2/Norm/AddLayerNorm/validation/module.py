# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ----------------------------------------------------------------------------------------------------------

from typing import List

import torch
import torch_npu
from torch_npu.contrib import transfer_to_npu
import torch.nn as nn



class Model(nn.Module):

    def __init__(self, gamma: torch.Tensor, beta: torch.Tensor, epsilon: float, additional_out: bool):
        super(Model, self).__init__()
        self.layer_norm = torch.nn.LayerNorm(
            gamma.shape,
            eps=epsilon,
            elementwise_affine=True
        )
        self.layer_norm.weight.data = gamma
        self.layer_norm.bias.data = beta
        self.additional_out = additional_out

    def forward(self, x1: torch.Tensor, x2: torch.Tensor, bias: torch.Tensor) -> List[torch.Tensor]:
        x = x1 + x2
        if bias is not None:
            x = x + bias
        if self.additional_out:
            return [x, self.layer_norm(x)]
        else:
            return [self.layer_norm(x)]


class ModelNew(nn.Module):
    def __init__(self, gamma, beta, epsilon: float, additional_out: bool):
        super(ModelNew, self).__init__()
        self.gamma = gamma
        self.beta = beta
        self.epsilon = epsilon
        self.additional_out = additional_out

    def forward(self, x1: torch.Tensor, x2: torch.Tensor, bias: torch.Tensor) -> List[torch.Tensor]:
        import kernel_gen_ops
        return kernel_gen_ops.add_layer_norm(x1, x2, bias, self.gamma, self.beta, self.epsilon, self.additional_out)
