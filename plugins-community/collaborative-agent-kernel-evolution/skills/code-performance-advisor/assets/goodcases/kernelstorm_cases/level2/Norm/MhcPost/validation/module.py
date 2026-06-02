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
import torch.nn as nn
from typing import List
import torch_npu
from torch_npu.contrib import transfer_to_npu

class Model(nn.Module):
    """
    Model that performs a hierachical combination operation with post-processing.
    Combines input tensor with residual connections with post and comb weights.
    """
    def __init__(self):
        """
        Initializes the Model class.
        """
        super(Model, self).__init__()

    def forward(self, x: torch.Tensor, residual: torch.Tensor, post: torch.Tensor, comb: torch.Tensor) -> List[torch.Tensor]:
        """
        Applies hierarchical combination with post-processing.

        Args:
            x (torch.Tensor): Input tensor of shape [b, s, d]
            residual (torch.Tensor): Residual tensor of shape [b, s, hc, d].
            post (torch.Tensor): Post-processing weights of shape [b, s, hc]
            comb (torch.Tensor): Combination weights of shape [b, s, hc, hc]
        Returns:
            torch.Tensor: Output tensor of shape [b, s, hc, d]
        """
        # x: [b, s, d] -> [b, s, 1, d]
        # post: [b, s, hc] -> [b, s, hc, 1]
        # residual: [b, s, hc, d] -> [b, s, hc, 1, d]
        # comb: [b, s, hc, hc] -> [b, s, hc, hc, 1]

        # Golden logic (MUST match official reference implementation):
        # Term1: post[..., hc] gates x[..., d] via broadcasting.
        # Term2: broadcast-multiply comb and residual, then reduce-sum on dim=2.
        y = post.unsqueeze(-1) * x.unsqueeze(-2) + torch.sum(
            comb.unsqueeze(-1) * residual.unsqueeze(-2), dim=2
        )
        return [y.type_as(x)]


class ModelNew(nn.Module):
    def __init__(self):
        super(ModelNew, self).__init__()

    def forward(self, x: torch.Tensor, residual: torch.Tensor, post: torch.Tensor, comb: torch.Tensor) -> List[torch.Tensor]:
        import kernel_gen_ops
        return kernel_gen_ops.mhc_post(x, residual, post, comb)