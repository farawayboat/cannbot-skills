#!/usr/bin/env python3
# coding: utf-8
# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ----------------------------------------------------------------------------------------------------------
# Reference 实现模板.
#
# 根据算子数学公式生成 CPU reference 实现.
#
# 严格按照 ops-precision-standard 精度标准，使用 MERE/MARE 指标进行验证.

# 标准库导入
from typing import Optional, Tuple, List, Union, Callable
import sys
from pathlib import Path

# 第三方库导入
import numpy as np

# 应用程序自定义模块导入

# 添加 scripts 路径
scripts_path = Path(__file__).parent.parent / "scripts"
sys.path.insert(0, str(scripts_path))

from precision_loader import (
    get_community_tolerance,
    get_dtype_from_string,
    PrecisionStandard,
)


# ─────────────────────────────────────────────
# MERE/MARE 指标计算
# ─────────────────────────────────────────────

def compute_mere(actual: np.ndarray, expected: np.ndarray) -> float:
    """计算平均相对误差（MERE）.

    MERE = avg(|actual - expected| / (|expected| + 1e-7))

    Args:
        actual: NPU 输出
        expected: Reference 输出

    Returns:
        MERE 值
    """
    relative_error = np.abs(actual - expected) / (np.abs(expected) + 1e-7)
    return float(np.mean(relative_error))


def compute_mare(actual: np.ndarray, expected: np.ndarray) -> float:
    """计算最大相对误差（MARE）.

    MARE = max(|actual - expected| / (|expected| + 1e-7))

    Args:
        actual: NPU 输出
        expected: Reference 输出

    Returns:
        MARE 值
    """
    relative_error = np.abs(actual - expected) / (np.abs(expected) + 1e-7)
    return float(np.max(relative_error))


# ─────────────────────────────────────────────
# 数值稳定性辅助函数
# ─────────────────────────────────────────────

def safe_divide(a: np.ndarray, b: np.ndarray, eps: float = 1e-8) -> np.ndarray:
    """带零保护的除法."""
    return a / (b + eps)


def safe_log(x: np.ndarray, eps: float = 1e-8) -> np.ndarray:
    """带零保护的对数."""
    return np.log(np.maximum(x, eps))


def safe_sqrt(x: np.ndarray) -> np.ndarray:
    """非负保护的平方根."""
    return np.sqrt(np.maximum(x, 0))


def max_sub_exp(x: np.ndarray, axis: int = -1) -> np.ndarray:
    """max-sub 后的 exp（数值稳定）.

    用于 softmax 等需要 exp 操作的场景：
        exp(x - max(x)) 防止溢出
    """
    max_x = np.max(x, axis=axis, keepdims=True)
    return np.exp(x - max_x)


def logsumexp(x: np.ndarray, axis: int = -1) -> np.ndarray:
    """数值稳定的 log(sum(exp(x))).

    使用 log-sum-exp 技巧：
        log(sum(exp(x))) = max + log(sum(exp(x - max)))
    """
    max_x = np.max(x, axis=axis, keepdims=True)
    return max_x + np.log(np.sum(np.exp(x - max_x), axis=axis, keepdims=True))


def kahan_sum(x: np.ndarray, axis: Optional[int] = None) -> np.ndarray:
    """Kahan 补偿求和（高精度归约）.

    适用场景：
        - FP16 精度的归约操作
        - 大量小数累加
    """
    if axis is None:
        # 单维 Kahan 求和
        s = 0.0
        c = 0.0  # 补偿项
        for xi in np.nditer(x):
            y = xi - c
            t = s + y
            c = (t - s) - y
            s = t
        return s
    else:
        # 多轴 Kahan 求和
        result = np.zeros(x.shape[:axis] + x.shape[axis+1:])
        for idx in np.ndindex(result.shape):
            slice_idx = idx[:axis] + (slice(None),) + idx[axis:]
            result[idx] = kahan_sum(x[slice_idx])
        return result


# ─────────────────────────────────────────────
# 对拍辅助函数
# ─────────────────────────────────────────────

def cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    """计算余弦相似度.

    Note: 仅用于特殊场景，默认使用 MERE/MARE 指标
    """
    return np.dot(a.flatten(), b.flatten()) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-7)


def compare_results(
    actual: np.ndarray,
    expected: np.ndarray,
    dtype: np.dtype,
    method: str = "mere_mare",
) -> dict:
    """对拍结果比较（使用 MERE/MARE 指标）.

    Args:
        actual: NPU 输出
        expected: Reference 输出
        dtype: 数据类型
        method: 比对方法（mere_mare/cosine/max_diff）

    Returns:
        对拍结果字典

    Note:
        默认使用 MERE/MARE 指标，严格按照 ops-precision-standard
        阈值来源：ops-precision-standard/reference/float_compute_community.md
    """
    # shape 检查
    if actual.shape != expected.shape:
        return {
            "pass": False,
            "error": "shape_mismatch",
            "actual_shape": list(actual.shape),
            "expected_shape": list(expected.shape),
        }

    if method == "mere_mare":
        # 使用 MERE/MARE 指标
        threshold, mare_threshold = get_community_tolerance(dtype)

        mere = compute_mere(actual, expected)
        mare = compute_mare(actual, expected)

        mere_pass = mere < threshold
        mare_pass = mare < mare_threshold
        is_pass = mere_pass and mare_pass

        return {
            "pass": is_pass,
            "mere": mere,
            "mare": mare,
            "threshold": threshold,
            "mare_threshold": mare_threshold,
            "mere_pass": mere_pass,
            "mare_pass": mare_pass,
            "dtype": str(dtype),
            "method": "mere_mare",
        }

    elif method == "cosine":
        # 余弦相似度（特殊场景使用）
        sim = cosine_similarity(actual, expected)
        return {
            "pass": sim > 0.999,
            "similarity": float(sim),
            "method": "cosine",
        }

    elif method == "max_diff":
        # 最大绝对差（特殊场景使用）
        threshold, _ = get_community_tolerance(dtype)
        max_diff = np.max(np.abs(actual - expected))
        return {
            "pass": max_diff < threshold,
            "max_diff": float(max_diff),
            "threshold": threshold,
            "method": "max_diff",
        }

    else:
        raise ValueError(f"Unknown compare method: {method}")


def get_tolerance(dtype: np.dtype) -> Tuple[float, float]:
    """根据 dtype 获取容差（兼容接口）.

    Args:
        dtype: 数据类型

    Returns:
        (threshold, mare_threshold) 元组

    Note:
        阈值来源：ops-precision-standard/reference/float_compute_community.md
        推荐直接使用 get_community_tolerance() 替代
    """
    return get_community_tolerance(dtype)


# ─────────────────────────────────────────────
# Gradient Check（Backward 验证）
# ─────────────────────────────────────────────

def gradient_check(
    forward_func: Callable,
    backward_func: Callable,
    x: np.ndarray,
    eps: float = 1e-5,
) -> bool:
    """使用有限差分验证梯度正确性.

    Args:
        forward_func: 前向函数，签名为 forward_func(x) -> y
        backward_func: 反向函数，签名为 backward_func(x, grad_output) -> grad_x
        x: 输入点
        eps: 差分步长

    Returns:
        梯度是否正确
    """
    # 前向计算
    y = forward_func(x)

    # 创建输出梯度（全1）
    grad_output = np.ones_like(y)

    # 解析梯度
    grad_analytical = backward_func(x, grad_output)

    # 数值梯度（中心差分）
    grad_numerical = np.zeros_like(x)
    it = np.nditer(x, flags=['multi_index'])
    while not it.finished:
        idx = it.multi_index
        x_plus = x.copy()
        x_minus = x.copy()
        x_plus[idx] += eps
        x_minus[idx] -= eps

        y_plus = forward_func(x_plus)
        y_minus = forward_func(x_minus)

        grad_numerical[idx] = (y_plus - y_minus) / (2 * eps)
        it.iternext()

    # 比较（使用 MERE/MARE 指标）
    threshold, mare_threshold = get_community_tolerance(x.dtype)

    mere = compute_mere(grad_analytical, grad_numerical)
    mare = compute_mare(grad_analytical, grad_numerical)

    return (mere < threshold) and (mare < mare_threshold)


# ─────────────────────────────────────────────
# 常见算子 Reference 实现
# ─────────────────────────────────────────────

def add_reference(x: np.ndarray, y: np.ndarray, dtype: np.dtype = None) -> np.ndarray:
    """Add 算子 reference.

    数学公式：out = x + y
    支持广播
    """
    if dtype is not None:
        x = x.astype(dtype)
        y = y.astype(dtype)
    return x + y


def mul_reference(x: np.ndarray, y: np.ndarray, dtype: np.dtype = None) -> np.ndarray:
    """Mul 算子 reference.

    数学公式：out = x * y
    支持广播
    """
    if dtype is not None:
        x = x.astype(dtype)
        y = y.astype(dtype)
    return x * y


def reduce_sum_reference(
    x: np.ndarray,
    axis: Optional[int] = None,
    keepdims: bool = False,
    dtype: np.dtype = None,
) -> np.ndarray:
    """ReduceSum 算子 reference.

    数学公式：out = sum(x, axis=axis)
    """
    if dtype is not None:
        x = x.astype(dtype)
    return np.sum(x, axis=axis, keepdims=keepdims)


def reduce_max_reference(
    x: np.ndarray,
    axis: Optional[int] = None,
    keepdims: bool = False,
    dtype: np.dtype = None,
) -> np.ndarray:
    """ReduceMax 算子 reference.

    数学公式：out = max(x, axis=axis)
    """
    if dtype is not None:
        x = x.astype(dtype)
    return np.max(x, axis=axis, keepdims=keepdims)


def softmax_reference(x: np.ndarray, axis: int = -1, dtype: np.dtype = None) -> np.ndarray:
    """Softmax 算子 reference.

    数学公式：
        softmax(x_i) = exp(x_i - max(x)) / sum(exp(x_j - max(x)))

    数值稳定性：使用 max-sub 技巧
    """
    if dtype is not None:
        x = x.astype(dtype)

    # max-sub 防止溢出
    max_x = np.max(x, axis=axis, keepdims=True)
    exp_x = np.exp(x - max_x)
    sum_exp = np.sum(exp_x, axis=axis, keepdims=True)

    return exp_x / sum_exp


def layer_norm_reference(
    x: np.ndarray,
    normalized_shape: Tuple[int, ...],
    weight: Optional[np.ndarray] = None,
    bias: Optional[np.ndarray] = None,
    eps: float = 1e-5,
) -> np.ndarray:
    """LayerNorm 算子 reference.

    数学公式：
        y = (x - mean) / sqrt(var + eps) * weight + bias

    其中：
        mean = mean(x, axes=-len(normalized_shape))
        var = variance(x, axes=-len(normalized_shape))
    """
    # 计算归约轴
    axes = tuple(range(-len(normalized_shape), 0))

    # mean 和 var
    mean = np.mean(x, axis=axes, keepdims=True)
    var = np.var(x, axis=axes, keepdims=True)

    # 归一化
    normalized = (x - mean) / np.sqrt(var + eps)

    # affine 变换
    if weight is not None:
        normalized = normalized * weight
    if bias is not None:
        normalized = normalized + bias

    return normalized


def gelu_reference(x: np.ndarray, dtype: np.dtype = None) -> np.ndarray:
    """GELU 激活函数 reference.

    数学公式：
        GELU(x) = x * Φ(x)
        其中 Φ(x) = 0.5 * (1 + tanh(sqrt(2/pi) * (x + 0.044715 * x^3)))

    近似公式：
        GELU(x) ≈ 0.5 * x * (1 + tanh(sqrt(2/pi) * (x + 0.044715 * x^3)))
    """
    if dtype is not None:
        x = x.astype(dtype)

    return 0.5 * x * (1 + np.tanh(np.sqrt(2 / np.pi) * (x + 0.044715 * x ** 3)))


def silu_reference(x: np.ndarray, dtype: np.dtype = None) -> np.ndarray:
    """SiLU 激活函数 reference.

    数学公式：SiLU(x) = x * sigmoid(x)
    其中 sigmoid(x) = 1 / (1 + exp(-x))
    """
    if dtype is not None:
        x = x.astype(dtype)

    return x * (1 / (1 + np.exp(-x)))


# ─────────────────────────────────────────────
# 模板使用说明
# ─────────────────────────────────────────────

"""
使用本模板实现算子 reference 时：

1. 定义 {operator_name}_reference 函数
   - 签名与 REQUIREMENTS.md 中的输入输出规格匹配
   - 严格实现数学公式
   - 应用数值稳定性技巧（如需要）

2. 如果需要 backward：
   - 定义 {operator_name}_backward_reference 函数
   - 使用 gradient_check 验证梯度正确性

3. 对拍验证：
   - 使用 compare_results() 进行对拍
   - 默认使用 MERE/MARE 指标（method="mere_mare"）
   - 阈值从 ops-precision-standard 自动获取

4. 运行验证：
   - 在 if __name__ == "__main__" 中添加简单测试
   - 确保输出 shape 正确
   - 检查数值稳定性

5. 注意事项：
   - 使用固定随机种子（np.random.seed(42)）
   - 处理所有边界条件
   - 不要使用任何加速库（仅 numpy）
   - 精度标准来源：ops-precision-standard/reference/float_compute_community.md

示例：
    result = compare_results(npu_output, ref_output, np.dtype("float16"))
    if result["pass"]:
        print("✅ 精度验证通过")
    else:
        print(f"❌ 精度验证失败: MERE={result['mere']:.6f}, MARE={result['mare']:.6f}")
"""
