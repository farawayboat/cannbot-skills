#!/usr/bin/env python3
"""
Precision Verify 工具函数模板

提供 BF16、FP8 (E4M3/E5M2)、E8M0 (MXFP8 共享指数) 的编解码函数，
以及 MXFP8 block 量化模拟和精度对比报告生成函数。

使用方法：
    在 golden reference 脚本中 import 本文件中的函数，
    或直接复制所需函数到 golden 脚本中。

平台：ascend950（cannsim）+ ascend910b（真机/TTK）。
"""

import numpy as np
import struct


# ============================================================
# BF16 编解码
# ============================================================

def float_to_bf16(value: float) -> int:
    """将 float32 转换为 bf16 的 16-bit 表示（truncation 模式）。

    BF16 = float32 的高 16 位（1 sign + 8 exp + 7 mantissa）。
    硬件实现使用 truncation（直接截断低 16 位），不是 round-to-nearest。
    """
    f32_bits = struct.unpack('>I', struct.pack('>f', value))[0]
    bf16_bits = (f32_bits >> 16) & 0xFFFF
    return bf16_bits


def bf16_to_float(bf16_bits: int) -> float:
    """将 bf16 的 16-bit 表示转换回 float32。"""
    f32_bits = bf16_bits << 16
    return struct.unpack('>f', struct.pack('>I', f32_bits))[0]


def simulate_bf16_truncation(arr: np.ndarray) -> np.ndarray:
    """模拟 BF16 truncation：将 float32 数组截断到 BF16 精度。

    用于模拟硬件的 Cast<bfloat16_t, float, CAST_B32_TO_B16> 行为。
    """
    result = np.empty_like(arr, dtype=np.float32)
    flat_in = arr.flatten()
    flat_out = result.reshape(-1)
    for i in range(len(flat_in)):
        bf16 = float_to_bf16(float(flat_in[i]))
        flat_out[i] = bf16_to_float(bf16)
    return result


# ============================================================
# FP8 E4M3 编解码
# ============================================================

# FP8 E4M3 格式：1 sign + 4 exponent + 3 mantissa
# 范围：±448, 最小正规数 2^-6 = 0.015625
# 特殊值：无 inf，NaN = 0x7F / 0xFF（S111_1111）
FP8_E4M3_BIAS = 7
FP8_E4M3_MAX = 448.0
FP8_E4M3_MIN_NORMAL = 2**-6


def float_to_fp8_e4m3(value: float) -> int:
    """将 float32 转换为 FP8 E4M3 的 8-bit 表示。

    使用饱和（saturation）模式：超出范围时 clamp 到 ±max。
    """
    if np.isnan(value):
        return 0x7F  # NaN

    sign = 0
    if value < 0:
        sign = 1
        value = -value

    # 饱和处理
    if value > FP8_E4M3_MAX:
        value = FP8_E4M3_MAX

    if value == 0:
        return sign << 7

    # 计算指数和尾数
    exp_val = int(np.floor(np.log2(value)))
    exp_val = max(exp_val, -FP8_E4M3_BIAS)  # 下限
    exp_val = min(exp_val, 8)  # 上限 (15 - bias)

    biased_exp = exp_val + FP8_E4M3_BIAS

    if biased_exp <= 0:
        # 次正规数
        mantissa = value / (2 ** (1 - FP8_E4M3_BIAS))
        mantissa_bits = int(mantissa * 8)  # 3-bit mantissa
        mantissa_bits = min(mantissa_bits, 7)
        return (sign << 7) | mantissa_bits
    else:
        # 正规数
        mantissa = value / (2 ** exp_val) - 1.0
        mantissa_bits = int(mantissa * 8)  # 3-bit mantissa (truncation)
        mantissa_bits = min(mantissa_bits, 7)
        biased_exp = min(biased_exp, 15)

        # 检查是否超过最大值（exp=15, mantissa=6 是最大正常值，7=NaN）
        if biased_exp == 15 and mantissa_bits >= 7:
            mantissa_bits = 6  # clamp to max, not NaN

        return (sign << 7) | (biased_exp << 3) | mantissa_bits


def fp8_e4m3_to_float(fp8_bits: int) -> float:
    """将 FP8 E4M3 的 8-bit 表示转换回 float32。"""
    sign = (fp8_bits >> 7) & 1
    exp = (fp8_bits >> 3) & 0xF
    mantissa = fp8_bits & 0x7

    # NaN
    if exp == 15 and mantissa == 7:
        return float('nan')

    if exp == 0:
        # 零或次正规数
        value = mantissa * (2 ** (1 - FP8_E4M3_BIAS - 3))
    else:
        # 正规数
        value = (1.0 + mantissa / 8.0) * (2 ** (exp - FP8_E4M3_BIAS))

    return -value if sign else value


# ============================================================
# FP8 E5M2 编解码
# ============================================================

# FP8 E5M2 格式：1 sign + 5 exponent + 2 mantissa
# 范围：±57344, 最小正规数 2^-14
FP8_E5M2_BIAS = 15
FP8_E5M2_MAX = 57344.0


def float_to_fp8_e5m2(value: float) -> int:
    """将 float32 转换为 FP8 E5M2 的 8-bit 表示。"""
    if np.isnan(value):
        return 0x7F
    if np.isinf(value):
        return (0x80 if value < 0 else 0x00) | 0x7C  # ±inf

    sign = 0
    if value < 0:
        sign = 1
        value = -value

    if value > FP8_E5M2_MAX:
        value = FP8_E5M2_MAX

    if value == 0:
        return sign << 7

    exp_val = int(np.floor(np.log2(value)))
    exp_val = max(exp_val, -FP8_E5M2_BIAS)
    exp_val = min(exp_val, 15)

    biased_exp = exp_val + FP8_E5M2_BIAS

    if biased_exp <= 0:
        mantissa = value / (2 ** (1 - FP8_E5M2_BIAS))
        mantissa_bits = int(mantissa * 4)
        mantissa_bits = min(mantissa_bits, 3)
        return (sign << 7) | mantissa_bits
    else:
        mantissa = value / (2 ** exp_val) - 1.0
        mantissa_bits = int(mantissa * 4)
        mantissa_bits = min(mantissa_bits, 3)
        biased_exp = min(biased_exp, 30)
        return (sign << 7) | (biased_exp << 2) | mantissa_bits


def fp8_e5m2_to_float(fp8_bits: int) -> float:
    """将 FP8 E5M2 的 8-bit 表示转换回 float32。"""
    sign = (fp8_bits >> 7) & 1
    exp = (fp8_bits >> 2) & 0x1F
    mantissa = fp8_bits & 0x3

    if exp == 31:
        if mantissa == 0:
            return float('-inf') if sign else float('inf')
        return float('nan')

    if exp == 0:
        value = mantissa * (2 ** (1 - FP8_E5M2_BIAS - 2))
    else:
        value = (1.0 + mantissa / 4.0) * (2 ** (exp - FP8_E5M2_BIAS))

    return -value if sign else value


# ============================================================
# E8M0 (MXFP8 共享指数) 编解码
# ============================================================

# E8M0 格式：8 位纯指数（无符号位、无尾数位）
# 值 = 2^(bits - 127)，其中 127 是 bias
# 范围：2^-127 到 2^127
# 特殊：0xFF = NaN
E8M0_BIAS = 127


def float_to_e8m0(value: float) -> int:
    """将 float32（正数）转换为 E8M0 的 8-bit 表示。

    E8M0 = floor(log2(value)) + bias。
    用于 MXFP8 的共享指数（shared exponent）。
    """
    if value <= 0 or np.isnan(value):
        return 0  # 零或无效值
    if np.isinf(value):
        return 0xFF  # NaN

    log2_val = np.floor(np.log2(value))
    biased = int(log2_val) + E8M0_BIAS
    biased = max(0, min(254, biased))  # clamp to [0, 254]，255=NaN
    return biased


def e8m0_to_float(e8m0_bits: int) -> float:
    """将 E8M0 的 8-bit 表示转换回 float32（power of 2）。"""
    if e8m0_bits == 0xFF:
        return float('nan')
    return 2.0 ** (e8m0_bits - E8M0_BIAS)


# ============================================================
# MXFP8 Block 量化模拟
# ============================================================

def simulate_mxfp8_block(
    data: np.ndarray,
    block_size: int = 32,
    fp8_format: str = "e4m3"
) -> tuple:
    """模拟 MXFP8 block 量化的完整流程。

    MXFP8 三步量化：
    1. 将数据分成 block_size 大小的块
    2. 对每个块取绝对值最大值，计算共享指数（E8M0）
    3. 用共享指数归一化后，将每个元素量化为 FP8

    Args:
        data: 输入数据（float32 或 float64）
        block_size: 每个 block 的元素数（默认 32）
        fp8_format: "e4m3" 或 "e5m2"

    Returns:
        (fp8_data, e8m0_scales):
            fp8_data: uint8 数组，量化后的 FP8 值
            e8m0_scales: uint8 数组，每个 block 的共享指数
    """
    flat = data.flatten().astype(np.float32)
    n = len(flat)

    # Pad to block_size boundary
    n_padded = ((n + block_size - 1) // block_size) * block_size
    padded = np.zeros(n_padded, dtype=np.float32)
    padded[:n] = flat

    num_blocks = n_padded // block_size
    fp8_data = np.zeros(n_padded, dtype=np.uint8)
    e8m0_scales = np.zeros(num_blocks, dtype=np.uint8)

    float_to_fp8 = float_to_fp8_e4m3 if fp8_format == "e4m3" else float_to_fp8_e5m2

    for b in range(num_blocks):
        block = padded[b * block_size : (b + 1) * block_size]

        # Step 1: 取 block 内绝对值最大值
        abs_max = np.max(np.abs(block))

        if abs_max == 0:
            e8m0_scales[b] = 0
            # fp8_data 已是全零
            continue

        # Step 2: 计算共享指数 (E8M0)
        e8m0_scales[b] = float_to_e8m0(abs_max)
        shared_scale = e8m0_to_float(e8m0_scales[b])

        # Step 3: 归一化 + 量化为 FP8
        for i in range(block_size):
            normalized = block[i] / shared_scale
            fp8_data[b * block_size + i] = float_to_fp8(normalized)

    return fp8_data[:n], e8m0_scales


# ============================================================
# 精度对比函数
# ============================================================

def compare_results(
    golden: np.ndarray,
    actual: np.ndarray,
    dtype: str,
    name: str = "output"
) -> dict:
    """对比 golden reference 和实际结果。

    Args:
        golden: Golden reference 值
        actual: 实际计算结果
        dtype: 数据类型（"fp8_e4m3", "fp8_e5m2", "e8m0", "bf16", "fp16", "fp32", "int8", "int32"）
        name: 输出名称（用于报告）

    Returns:
        dict: 对比结果，包含 pass/fail、最大误差、不匹配列表等
    """
    golden_flat = golden.flatten()
    actual_flat = actual.flatten()

    if len(golden_flat) != len(actual_flat):
        return {
            "name": name,
            "dtype": dtype,
            "pass": False,
            "error": f"Shape mismatch: golden={golden.shape}, actual={actual.shape}",
            "total": len(golden_flat),
            "matched": 0,
            "max_diff": float('inf'),
            "mismatches": []
        }

    total = len(golden_flat)
    mismatches = []

    if dtype in ("fp8_e4m3", "fp8_e5m2", "e8m0", "int8", "int32"):
        # Bit-exact comparison
        for i in range(total):
            if int(golden_flat[i]) != int(actual_flat[i]):
                mismatches.append({
                    "index": i,
                    "golden": int(golden_flat[i]),
                    "actual": int(actual_flat[i]),
                    "diff": abs(int(golden_flat[i]) - int(actual_flat[i]))
                })

        max_diff = max((m["diff"] for m in mismatches), default=0)
        return {
            "name": name,
            "dtype": dtype,
            "pass": len(mismatches) == 0,
            "total": total,
            "matched": total - len(mismatches),
            "max_diff": max_diff,
            "mismatches": mismatches[:20]  # 仅保留前 20 个
        }

    elif dtype in ("bf16", "fp16"):
        # ULP comparison (1 ULP tolerance)
        to_bits = float_to_bf16  # bf16 default
        for i in range(total):
            g = float(golden_flat[i])
            a = float(actual_flat[i])
            g_bits = to_bits(g)
            a_bits = to_bits(a)
            ulp = abs(int(g_bits) - int(a_bits))
            if ulp > 1:
                mismatches.append({
                    "index": i,
                    "golden": g,
                    "actual": a,
                    "diff_ulp": ulp
                })

        max_diff = max((m["diff_ulp"] for m in mismatches), default=0)
        return {
            "name": name,
            "dtype": dtype,
            "pass": len(mismatches) == 0,
            "total": total,
            "matched": total - len(mismatches),
            "max_diff_ulp": max_diff,
            "mismatches": mismatches[:20]
        }

    elif dtype == "fp32":
        # Relative error comparison (1e-6 tolerance)
        for i in range(total):
            g = float(golden_flat[i])
            a = float(actual_flat[i])
            if g == 0:
                rel_err = abs(a)
            else:
                rel_err = abs((g - a) / g)
            if rel_err > 1e-6:
                mismatches.append({
                    "index": i,
                    "golden": g,
                    "actual": a,
                    "rel_error": rel_err
                })

        max_diff = max((m["rel_error"] for m in mismatches), default=0.0)
        return {
            "name": name,
            "dtype": dtype,
            "pass": len(mismatches) == 0,
            "total": total,
            "matched": total - len(mismatches),
            "max_rel_error": max_diff,
            "mismatches": mismatches[:20]
        }

    else:
        return {
            "name": name,
            "dtype": dtype,
            "pass": False,
            "error": f"Unknown dtype: {dtype}"
        }


def generate_report(results: list, op_name: str) -> str:
    """生成精度验证报告的 Markdown 文本。

    Args:
        results: compare_results 返回的 dict 列表
        op_name: 算子名称

    Returns:
        str: Markdown 格式的报告文本
    """
    lines = [
        f"# 精度验证报告: {op_name}",
        "",
        "## 验证结果总览",
        "",
    ]

    all_pass = all(r.get("pass", False) for r in results)
    lines.append(f"**总体状态**: {'PASS' if all_pass else 'FAIL'}")
    lines.append("")

    for r in results:
        status = "PASS" if r.get("pass") else "FAIL"
        lines.append(f"### {r['name']} ({r['dtype']})")
        lines.append(f"- 状态: **{status}**")
        lines.append(f"- 总元素数: {r.get('total', 'N/A')}")
        lines.append(f"- 匹配元素数: {r.get('matched', 'N/A')}")

        if "max_diff" in r:
            lines.append(f"- 最大差异: {r['max_diff']}")
        if "max_diff_ulp" in r:
            lines.append(f"- 最大 ULP 差异: {r['max_diff_ulp']}")
        if "max_rel_error" in r:
            lines.append(f"- 最大相对误差: {r['max_rel_error']:.2e}")
        if "error" in r:
            lines.append(f"- 错误: {r['error']}")

        mismatches = r.get("mismatches", [])
        if mismatches:
            lines.append("")
            lines.append("**不匹配元素（前 20 个）**:")
            lines.append("")
            lines.append("| Index | Golden | Actual | Diff |")
            lines.append("|-------|--------|--------|------|")
            for m in mismatches:
                idx = m["index"]
                g = m.get("golden", "N/A")
                a = m.get("actual", "N/A")
                d = m.get("diff", m.get("diff_ulp", m.get("rel_error", "N/A")))
                if isinstance(d, float):
                    d = f"{d:.6e}"
                lines.append(f"| {idx} | {g} | {a} | {d} |")

        lines.append("")

    return "\n".join(lines)
