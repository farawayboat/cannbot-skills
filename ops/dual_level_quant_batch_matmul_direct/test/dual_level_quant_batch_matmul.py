# !/usr/bin/env python3
# -*- coding: UTF-8 -*-
"""DualLevelQuantBatchMatmul Golden"""
# Standard Packages

# Third-Party Packages
import tbetoolkits
import numpy as np
from .registry import register_golden
from tbetoolkits.utilities import get
from ._utils import ceil_div


# kn : n1 k1 k0 n0
# nk : k1 n1 n0 k0
def trans_nz2nd(input_data):
    nd_data = input_data.transpose(1, 2, 0, 3).reshape(input_data.shape[1] * input_data.shape[2],
                                                       input_data.shape[0] * input_data.shape[3])
    return nd_data


def preprocess_x1_and_scale(trans_a, x1, x1_level0_scale, x1_level1_scale):
    if trans_a:
        x1 = np.swapaxes(x1, -1, -2)
        # x2_level1_scale (k/64, m, 2) -> (k/64, 2, m) -> (k/32, m)
        x1_level1_scale = np.swapaxes(x1_level1_scale, -1, -2)
        if len(x1_level1_scale.shape) == 3:
            x1_level1_scale = x1_level1_scale.reshape(x1_level1_scale.shape[0] * x1_level1_scale.shape[1],
                                                      x1_level1_scale.shape[2])
        x1_level1_scale = np.swapaxes(x1_level1_scale, -1, -2)
    else:
        # x1_level1_scale (m, k/64, 2) -> (m, k/32)
        if len(x1_level1_scale.shape) == 3:
            x1_level1_scale = x1_level1_scale.reshape(x1_level1_scale.shape[0],
                                                      x1_level1_scale.shape[1] * x1_level1_scale.shape[2])
    print(f"x1.shape = {x1.shape}, x1_level0_scale.shape = {x1_level0_scale.shape}, x1_level1_scale.shape = "
          f"{x1_level1_scale.shape}")
    return x1, x1_level0_scale, x1_level1_scale


def preprocess_x2_and_scale(trans_b, x2, x2_ori, x2_level0_scale, x2_level1_scale):
    if trans_b:
        x2 = np.swapaxes(x2, -1, -2)
        # x2_level1_scale (n, k/64, 2) -> (n, k/32) -> (k/32, n)
        if len(x2_level1_scale.shape) == 3:
            x2_level1_scale = x2_level1_scale.reshape(x2_level1_scale.shape[0],
                                                      x2_level1_scale.shape[1] * x2_level1_scale.shape[2])
        x2_level1_scale = np.swapaxes(x2_level1_scale, -1, -2)
    else:
        # x2_level1_scale (k/64, n, 2) -> (k/64, 2, n) -> (k/32, n)
        x2_level1_scale = np.swapaxes(x2_level1_scale, -1, -2)
        if len(x2_level1_scale.shape) == 3:
            x2_level1_scale = x2_level1_scale.reshape(x2_level1_scale.shape[0] * x2_level1_scale.shape[1],
                                                      x2_level1_scale.shape[2])
    n = x2_ori.shape[-1] if not trans_b else x2_ori.shape[-2]
    x2 = x2[:, :n]
    print(f"x2.shape = {x2.shape}, x2_level0_scale.shape = {x2_level0_scale.shape}, x2_level1_scale.shape = "
          f"{x2_level1_scale.shape}")
    return x2, x2_level0_scale, x2_level1_scale


def mx_mmad(x1, x1_level1_scale, x2, x2_level1_scale, level1_group_size):
    import torch
    x1_level1_scale_broadcast = np.repeat(x1_level1_scale, level1_group_size, axis=-1)
    if x1.shape[1] != x1_level1_scale_broadcast.shape[1]: # k不对齐的情况
        x1_level1_scale_broadcast = x1_level1_scale_broadcast[:,:x1.shape[1]]
    x2_level1_scale_broadcast = np.repeat(x2_level1_scale, level1_group_size, axis=-2)
    if x2.shape[0] != x2_level1_scale_broadcast.shape[0]: # k不对齐的情况
        x2_level1_scale_broadcast = x2_level1_scale_broadcast[:x2.shape[0],:]
    x1 = x1 * x1_level1_scale_broadcast
    x2 = x2 * x2_level1_scale_broadcast
    x1 = torch.from_numpy(x1.astype(np.float32))
    x2 = torch.from_numpy(x2.astype(np.float32))
    out = torch.matmul(x1, x2)
    return out


@register_golden(["dual_level_quant_batch_matmul"], need_original_input_arrays=True)
def _dual_level_quant_batch_matmul(context: "tbetoolkits.UniversalTestcaseStructure"):
    import torch
    x1, x2, x1_level0_scale, x1_level1_scale, x2_level0_scale, x2_level1_scale, bias = context.input_arrays
    x2_ori = get(context.original_input_arrays, 1)
    y_dtype = context.output_dtypes[0]
    trans_a = context.other_compilation_params.get("transpose_x1", False)
    trans_b = context.other_compilation_params.get("transpose_x2", False)
    level0_group_size = context.other_compilation_params.get("level0_group_size", 512)
    level1_group_size = context.other_compilation_params.get("level1_group_size", 32)

    print(f"x1.dtype = {x1.dtype}, x2.dtype = {x2.dtype}, y_dtype = {y_dtype}")
    x1 = x1.astype(np.float32)
    x2 = x2.astype(np.float32)

    x2_format = get(context.stc_input_formats, 1)
    if x2_format == "FRACTAL_NZ":
        x2 = trans_nz2nd(x2)

    # 转置处理 + mx_scale三维转2维
    x1, x1_level0_scale, x1_level1_scale = preprocess_x1_and_scale(trans_a, x1, x1_level0_scale, x1_level1_scale)
    x2, x2_level0_scale, x2_level1_scale = preprocess_x2_and_scale(trans_b, x2, x2_ori, x2_level0_scale,
                                                                   x2_level1_scale)

    m, k, n = x1.shape[0], x1.shape[1], x2.shape[1]

    out = torch.zeros((m, n), dtype=torch.float32)
    k_loop_num = ceil_div(k, level0_group_size)
    for i in range(k_loop_num):
        k_start = int(i * level0_group_size)
        k_end = int(min((i + 1) * level0_group_size, k))

        x1_i = x1[:, k_start:k_end]  # (m, k)
        x2_i = x2[k_start:k_end, :]  # (k, n)

        x1_level0_scale_i = torch.from_numpy(x1_level0_scale[:, i:i + 1])  # (m, 1)
        x2_level0_scale_i = torch.from_numpy(x2_level0_scale[i:i + 1, :])  # (1, n)

        lv1_scale_k_start = int(k_start / level1_group_size)
        lv1_scale_k_end = ceil_div(k_end, level1_group_size)
        x1_level1_scale_i = x1_level1_scale[:, lv1_scale_k_start:lv1_scale_k_end]  # (m, k/32)
        x2_level1_scale_i = x2_level1_scale[lv1_scale_k_start:lv1_scale_k_end, :]  # (k/32, n)

        out += mx_mmad(x1_i, x1_level1_scale_i, x2_i, x2_level1_scale_i,
                       level1_group_size) * x1_level0_scale_i * x2_level0_scale_i

    if bias is not None:
        out += bias

    out = out.numpy().astype(y_dtype)
    return out
