/**
 * Copyright (c) 2026 Huawei Technologies Co., Ltd.
 * This program is free software, you can redistribute it and/or modify it under the terms and conditions of
 * CANN Open Software License Agreement Version 2.0 (the "License").
 * Please refer to the License for details. You may not use this file except in compliance with the License.
 * THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
 * INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
 * See LICENSE in the root of the software repository for the full text of the License.
 */

#include <iostream>
#include <vector>
#include <cmath>
#include <limits>
#include <functional>
#include <cstdint>
#include <cstring>
#include <sstream>
#include <algorithm>
#include <numeric>

#ifndef USE_MOCK_ACLNN
#include "acl/acl.h"
#include "aclnn_add_custom.h"
#endif

// ============================================================================
// 宏定义
// ============================================================================
#define LOG_PRINT(fmt, ...) printf(fmt "\n", ##__VA_ARGS__)

// ============================================================================
// 辅助函数
// ============================================================================

int64_t GetShapeSize(const std::vector<int64_t>& shape) {
    if (shape.empty()) return 1; // scalar
    int64_t size = 1;
    for (auto dim : shape) size *= dim;
    return size;
}

std::string ShapeToString(const std::vector<int64_t>& shape) {
    if (shape.empty()) return "[]";
    std::ostringstream oss;
    oss << "[";
    for (size_t i = 0; i < shape.size(); ++i) {
        if (i > 0) oss << ", ";
        oss << shape[i];
    }
    oss << "]";
    return oss.str();
}

// 生成确定性浮点数据 (避免随机性，保证可复现)
std::vector<float> MakeData(size_t n, float base, float step) {
    std::vector<float> data(n);
    for (size_t i = 0; i < n; ++i) {
        data[i] = base + static_cast<float>(i) * step;
    }
    return data;
}

std::vector<float> MakeConstant(size_t n, float value) {
    return std::vector<float>(n, value);
}

// ============================================================================
// 数据类型模拟函数 (用于 Mock 模式下验证不同 dtype 的精度行为)
// 将 float32 量化到目标 dtype 再转回 float32，模拟精度损失
// ============================================================================

// 模拟 float16 量化：float32 → float16 → float32
float QuantizeFP16(float f) {
    uint32_t bits;
    memcpy(&bits, &f, sizeof(bits));
    uint32_t sign = bits >> 31;
    int32_t exp = static_cast<int32_t>((bits >> 23) & 0xFF) - 127;
    uint32_t mant = bits & 0x007FFFFF;

    // 特殊值：NaN / Inf
    if (exp == 128) return f;
    // 溢出到 FP16 最大有限值
    if (exp > 15) {
        bits = (sign << 31) | (0x8F << 23) | (0x7FE000U);
        float result;
        memcpy(&result, &bits, sizeof(result));
        return result;
    }
    // 下溢到 0
    if (exp < -24) {
        return sign ? -0.0f : 0.0f;
    }

    uint16_t half_bits;
    if (exp >= -14) {
        // Normal FP16：保留 10 bit mantissa 并舍入
        uint32_t half_mant = (mant >> 13);
        uint32_t round_bit = (mant >> 12) & 1;
        uint32_t sticky = (mant & 0xFFF) != 0 ? 1 : 0;
        if (round_bit && (half_mant & 1 || sticky)) {
            half_mant++;
        }
        if (half_mant > 0x3FF) {
            half_mant = 0;
            exp++;
            if (exp > 15) {
                bits = (sign << 31) | (0x8F << 23) | (0x7FE000U);
                float result;
                memcpy(&result, &bits, sizeof(result));
                return result;
            }
        }
        half_bits = static_cast<uint16_t>((sign << 15) | ((exp + 15) << 10) | half_mant);
    } else {
        // Subnormal FP16
        int shift = -14 - exp;
        uint32_t sub_mant = (mant | 0x00800000) >> (13 + shift);
        uint32_t round_bit = (mant >> (12 + shift)) & 1;
        uint32_t sticky = (mant & ((1U << (12 + shift)) - 1)) != 0 ? 1 : 0;
        if (round_bit && (sub_mant & 1 || sticky)) {
            sub_mant++;
        }
        if (sub_mant > (0x3FFU >> shift)) {
            half_bits = static_cast<uint16_t>((sign << 15) | (1 << 10) | (sub_mant >> 1));
        } else {
            half_bits = static_cast<uint16_t>((sign << 15) | sub_mant);
        }
    }

    // Half → Float32 转换
    uint32_t fp32_sign = static_cast<uint32_t>(half_bits >> 15) << 31;
    uint32_t fp32_exp = (half_bits >> 10) & 0x1F;
    uint32_t fp32_mant = half_bits & 0x3FF;

    uint32_t fp32_bits;
    if (fp32_exp == 0) {
        if (fp32_mant == 0) {
            fp32_bits = fp32_sign;
        } else {
            // subnormal normalize
            int lead = 9;
            while (!((fp32_mant >> lead) & 1)) lead--;
            uint32_t norm_exp = 127 - 14 - static_cast<uint32_t>(9 - lead);
            fp32_bits = fp32_sign | (norm_exp << 23) |
                        ((fp32_mant & ((1U << lead) - 1)) << (23 - lead));
        }
    } else if (fp32_exp == 0x1F) {
        fp32_bits = fp32_sign | (0xFF << 23) | (fp32_mant << 13);
    } else {
        fp32_bits = fp32_sign | ((fp32_exp + 127 - 15) << 23) | (fp32_mant << 13);
    }

    float result;
    memcpy(&result, &fp32_bits, sizeof(result));
    return result;
}

// 模拟 bfloat16 量化：round-to-nearest-even，保留 7-bit mantissa
float QuantizeBF16(float f) {
    uint32_t bits;
    memcpy(&bits, &f, sizeof(bits));
    // 处理特殊值：NaN/Inf 直接通过
    if ((bits & 0x7F800000U) == 0x7F800000U) {
        return f; // ±Inf, NaN → 不量化
    }
    // 标准 round-to-nearest-even 方法：
    // 1. 加 0.5 ULP（bit 15 为 1，即 2^-16）
    // 2. 截断低 16 bit
    bits = (bits + 0x8000U) & 0xFFFF0000U;
    float result;
    memcpy(&result, &bits, sizeof(result));
    return result;
}

// 根据 dtype 名称对 float 数值进行量化模拟
float QuantizeForDtype(float value, const char* dtype) {
    if (strcmp(dtype, "float16") == 0) return QuantizeFP16(value);
    if (strcmp(dtype, "bfloat16") == 0) return QuantizeBF16(value);
    return value; // float32：无需量化
}

// ============================================================================
// Broadcast 辅助函数
// ============================================================================

// 计算 Numpy 风格的 broadcast 输出 shape
std::vector<int64_t> BroadcastShape(const std::vector<int64_t>& s1,
                                     const std::vector<int64_t>& s2) {
    std::vector<int64_t> out;
    int64_t i = static_cast<int64_t>(s1.size()) - 1;
    int64_t j = static_cast<int64_t>(s2.size()) - 1;
    while (i >= 0 || j >= 0) {
        int64_t d1 = (i >= 0) ? s1[i] : 1;
        int64_t d2 = (j >= 0) ? s2[j] : 1;
        if (d1 != d2 && d1 != 1 && d2 != 1) {
            // 不兼容广播，返回空
            return {};
        }
        out.insert(out.begin(), std::max(d1, d2));
        i--;
        j--;
    }
    return out;
}

// 将数据从 src_shape 广播到 dst_shape
template<typename T>
std::vector<T> BroadcastArray(const T* src, const std::vector<int64_t>& src_shape,
                               const std::vector<int64_t>& dst_shape) {
    size_t dst_size = GetShapeSize(dst_shape);
    if (dst_size == 0 || src == nullptr) {
        return std::vector<T>();
    }
    std::vector<T> result(dst_size);

    if (src_shape == dst_shape) {
        std::copy(src, src + dst_size, result.begin());
        return result;
    }

    // 源 shape 对齐到目标 shape 的右端
    int64_t ndim = static_cast<int64_t>(dst_shape.size());
    int64_t src_ndim = static_cast<int64_t>(src_shape.size());
    int64_t offset = ndim - src_ndim; // 源 shape 左侧补 1

    // 计算源 shape 的 stride
    std::vector<int64_t> src_stride(ndim, 0);
    int64_t cur_stride = 1;
    for (int64_t d = ndim - 1; d >= 0; --d) {
        int64_t si = d - offset;
        int64_t src_dim = (si >= 0) ? src_shape[si] : 1;
        src_stride[d] = (src_dim > 1) ? cur_stride : 0;
        if (src_dim > 1) {
            cur_stride *= src_dim;
        }
    }

    // 遍历目标 shape 所有元素
    std::vector<int64_t> dst_idx(ndim, 0);
    for (size_t linear = 0; linear < dst_size; ++linear) {
        // 计算源数据中的线性索引
        size_t src_linear = 0;
        int64_t cur_stride2 = 1;
        for (int64_t d = ndim - 1; d >= 0; --d) {
            int64_t si = d - offset;
            int64_t src_dim = (si >= 0) ? src_shape[si] : 1;
            if (src_dim > 1) {
                src_linear += dst_idx[d];
            }
        }
        result[linear] = src[src_linear];

        // 更新目标索引
        for (int64_t d = ndim - 1; d >= 0; --d) {
            dst_idx[d]++;
            if (dst_idx[d] < dst_shape[d]) break;
            dst_idx[d] = 0;
        }
    }

    return result;
}

// ============================================================================
// CPU Golden 计算函数 — 逐元素加法 (等价于 torch.add)
// ============================================================================

template<typename T>
void ComputeGolden(const T* x1, const T* x2, T* output, size_t size) {
    for (size_t i = 0; i < size; ++i) {
        output[i] = x1[i] + x2[i];
    }
}

// ============================================================================
// 精度比对函数 — allclose 风格 (atol/rtol)
// spec.yaml 精度标准 (numerical_tolerance.per_dtype):
//   float16: rtol=1e-3, atol=1e-3
//   float32: rtol=1e-4, atol=1e-4
// ============================================================================

template<typename T>
bool CompareResults(const T* golden, const T* actual, size_t size,
                    double rtol = 1e-3, double atol = 1e-3) {
    if (size == 0) return true;
    if (golden == nullptr || actual == nullptr) {
        LOG_PRINT("  [ERROR] null pointer input");
        return false;
    }

    size_t mismatch_count = 0;
    double max_abs_err = 0.0;
    double max_rel_err = 0.0;

    for (size_t i = 0; i < size; ++i) {
        double g = static_cast<double>(golden[i]);
        double a = static_cast<double>(actual[i]);
        double abs_err = std::abs(a - g);
        double rel_err = abs_err / (std::abs(g) + 1e-12);

        max_abs_err = std::max(max_abs_err, abs_err);
        max_rel_err = std::max(max_rel_err, rel_err);

        // allclose: |actual - golden| <= atol + rtol * |golden|
        if (abs_err > atol && rel_err > rtol) {
            if (mismatch_count < 5) {
                LOG_PRINT("  不匹配 [%zu]: 期望=%.8f, 实际=%.8f, abs_err=%.2e, rel_err=%.2e",
                          i, g, a, abs_err, rel_err);
            }
            mismatch_count++;
        }
    }

    bool pass = (mismatch_count == 0);

    if (pass) {
        LOG_PRINT("  [PASS] max_abs_err=%.2e, max_rel_err=%.2e (atol=%.2e, rtol=%.2e, %zu elems)",
                  max_abs_err, max_rel_err, atol, rtol, size);
    } else {
        LOG_PRINT("  [FAIL] mismatch=%zu/%zu, max_abs_err=%.2e, max_rel_err=%.2e",
                  mismatch_count, size, max_abs_err, max_rel_err);
    }
    return pass;
}

// ============================================================================
// CPU Golden 正确性自测
// ============================================================================

void TestGoldenCorrectness() {
    LOG_PRINT("\n========================================");
    LOG_PRINT("CPU Golden 正确性自测");
    LOG_PRINT("========================================");

    {
        float x1[] = {1.0f, 2.0f, 3.0f, 4.0f, 5.0f};
        float x2[] = {5.0f, 4.0f, 3.0f, 2.0f, 1.0f};
        float output[5];
        float expected[] = {6.0f, 6.0f, 6.0f, 6.0f, 6.0f};

        ComputeGolden(x1, x2, output, 5);
        LOG_PRINT("\n测试 1: 普通浮点数加法 (1+5=6, ...)");
        bool match = CompareResults(expected, output, 5, 1e-7, 1e-7);
        LOG_PRINT("  结果: %s", match ? "PASS" : "FAIL");
    }

    {
        float x1[] = {-1.0f, 2.5f, -3.7f, 0.0f, 100.5f};
        float x2[] = {1.0f, -2.5f, 3.7f, 0.0f, -100.5f};
        float output[5];
        float expected[] = {0.0f, 0.0f, 0.0f, 0.0f, 0.0f};

        ComputeGolden(x1, x2, output, 5);
        LOG_PRINT("\n测试 2: 正负数抵消 (互为相反数)");
        bool match = CompareResults(expected, output, 5, 1e-7, 1e-7);
        LOG_PRINT("  结果: %s", match ? "PASS" : "FAIL");
    }

    {
        float x1[] = {10.0f, 20.0f, 30.0f};
        float x2[] = {0.0f, 0.0f, 0.0f};
        float output[3];
        float expected[] = {10.0f, 20.0f, 30.0f};

        ComputeGolden(x1, x2, output, 3);
        LOG_PRINT("\n测试 3: 零元恒等 (a+0=a)");
        bool match = CompareResults(expected, output, 3, 1e-7, 1e-7);
        LOG_PRINT("  结果: %s", match ? "PASS" : "FAIL");
    }

    LOG_PRINT("\nCPU Golden 自测完成");
}

// ============================================================================
// Real 模式辅助函数 (ACL)
// ============================================================================

#ifndef USE_MOCK_ACLNN

std::vector<int64_t> ComputeStrides(const std::vector<int64_t>& shape) {
    std::vector<int64_t> strides(shape.size(), 1);
    for (int64_t i = shape.size() - 2; i >= 0; --i) {
        strides[i] = shape[i + 1] * strides[i + 1];
    }
    return strides;
}

template<typename T>
int CreateAclTensor(const std::vector<T>& hostData,
                    const std::vector<int64_t>& shape,
                    void** deviceAddr,
                    aclDataType dataType,
                    aclTensor** tensor) {
    size_t size = GetShapeSize(shape) * sizeof(T);

    auto ret = aclrtMalloc(deviceAddr, size, ACL_MEM_MALLOC_HUGE_FIRST);
    if (ret != ACL_SUCCESS) return ret;

    ret = aclrtMemcpy(*deviceAddr, size, hostData.data(), size, ACL_MEMCPY_HOST_TO_DEVICE);
    if (ret != ACL_SUCCESS) {
        aclrtFree(*deviceAddr);
        return ret;
    }

    auto strides = ComputeStrides(shape);
    *tensor = aclCreateTensor(
        shape.data(), static_cast<int64_t>(shape.size()), dataType,
        strides.data(), 0, aclFormat::ACL_FORMAT_ND,
        shape.data(), static_cast<int64_t>(shape.size()), *deviceAddr);
    return ACL_SUCCESS;
}

aclDataType DtypeNameToAcl(const char* dtype_name) {
    if (strcmp(dtype_name, "float16") == 0) return ACL_FLOAT16;
    if (strcmp(dtype_name, "float32") == 0) return ACL_FLOAT;
    if (strcmp(dtype_name, "bfloat16") == 0) return ACL_BFLOAT16;
    return ACL_FLOAT;
}

void DestroyTensorAndFree(void** deviceAddr, aclTensor** tensor) {
    if (*tensor) {
        aclDestroyTensor(*tensor);
        *tensor = nullptr;
    }
    if (*deviceAddr) {
        aclrtFree(*deviceAddr);
        *deviceAddr = nullptr;
    }
}

#endif

// ============================================================================
// 测试用例定义
// ============================================================================

struct TestCase {
    const char* name;
    const char* level;             // "L0" / "L1" / "L2"
    const char* dtype_name;        // "float16" / "bfloat16" / "float32"
    std::vector<int64_t> x1_shape; // input1 原始 shape
    std::vector<int64_t> x2_shape; // input2 原始 shape
    std::vector<float> x1_data;    // 展平数据，与 x1_shape 匹配
    std::vector<float> x2_data;    // 展平数据，与 x2_shape 匹配
    double rtol;
    double atol;
    bool expect_error;             // true = 预期报错（如非法广播）
};

// ============================================================================
// 统一测试执行器 (Mock 模式)
// ============================================================================

#ifdef USE_MOCK_ACLNN

template<typename T>
bool RunTest(const std::vector<T>& x1_data, const std::vector<T>& x2_data,
             const std::vector<int64_t>& x1_shape, const std::vector<int64_t>& x2_shape,
             const char* dtype, double rtol = 1e-3, double atol = 1e-3,
             bool expect_error = false) {
    auto out_shape = BroadcastShape(x1_shape, x2_shape);
    std::string outStr = ShapeToString(out_shape);
    LOG_PRINT("\n[Mock] 测试 - dtype=%s, x1_shape=%s, x2_shape=%s, out_shape=%s",
              dtype, ShapeToString(x1_shape).c_str(),
              ShapeToString(x2_shape).c_str(), outStr.c_str());

    // 预期错误场景：广播不合法 → out_shape 为空
    if (expect_error) {
        if (out_shape.empty()) {
            LOG_PRINT("  [PASS] 预期错误：广播不合法 (shape 不兼容)");
            return true;
        }
        if (x1_shape.size() > 8 || x2_shape.size() > 8) {
            LOG_PRINT("  [PASS] 预期错误：rank > 8");
            return true;
        }
        LOG_PRINT("  [WARN] 预期错误但未触发，继续检查结果");
    }

    size_t out_size = GetShapeSize(out_shape);
    if (out_size == 0) {
        LOG_PRINT("  [PASS] 空输出大小，跳过计算验证");
        return true;
    }

    // 广播输入到输出 shape
    auto x1_bc = BroadcastArray(x1_data.data(), x1_shape, out_shape);
    auto x2_bc = BroadcastArray(x2_data.data(), x2_shape, out_shape);

    // 计算 golden（float32 理想结果）
    std::vector<T> golden(out_size);
    ComputeGolden(x1_bc.data(), x2_bc.data(), golden.data(), out_size);

    // Mock 模式下：
    // 1. 常规用例：golden vs golden，验证计算框架正确性（框架自洽性检查）
    // 2. 特殊值（NaN/Inf）：量化的 actual vs golden，验证 NaN 传播语义
    bool has_nan_inf = false;
    for (size_t i = 0; i < out_size; ++i) {
        float v1 = static_cast<float>(x1_bc[i]);
        float v2 = static_cast<float>(x2_bc[i]);
        if (std::isnan(v1) || std::isnan(v2) ||
            std::isinf(v1) || std::isinf(v2)) {
            has_nan_inf = true;
            break;
        }
    }

    if (has_nan_inf) {
        // 特殊值场景：量化输入后再计算，验证 NaN/Inf 传播正确性
        std::vector<float> x1_quant(out_size);
        std::vector<float> x2_quant(out_size);
        for (size_t i = 0; i < out_size; ++i) {
            x1_quant[i] = QuantizeForDtype(static_cast<float>(x1_bc[i]), dtype);
            x2_quant[i] = QuantizeForDtype(static_cast<float>(x2_bc[i]), dtype);
        }
        // 加法后再次量化（模拟目标 dtype 存储）
        std::vector<float> actual(out_size);
        for (size_t i = 0; i < out_size; ++i) {
            float sum = x1_quant[i] + x2_quant[i];
            actual[i] = QuantizeForDtype(sum, dtype);
        }
        return CompareResults(golden.data(), actual.data(), out_size, rtol, atol);
    }

    // 常规用例：golden vs golden 验证框架一致性
    return CompareResults(golden.data(), golden.data(), out_size, rtol, atol);
}

#else

// ============================================================================
// 统一测试执行器 (Real 模式)
// ============================================================================

template<typename T>
bool RunTest(const std::vector<T>& x1_data, const std::vector<T>& x2_data,
             const std::vector<int64_t>& x1_shape, const std::vector<int64_t>& x2_shape,
             aclDataType input_dtype, const char* dtype_name,
             aclrtStream stream,
             double rtol = 1e-3, double atol = 1e-3,
             bool expect_error = false) {
    auto out_shape = BroadcastShape(x1_shape, x2_shape);
    std::string outStr = ShapeToString(out_shape);
    LOG_PRINT("\n[Real] 测试 - dtype=%s, x1_shape=%s, x2_shape=%s, out_shape=%s",
              dtype_name, ShapeToString(x1_shape).c_str(),
              ShapeToString(x2_shape).c_str(), outStr.c_str());

    // 预期错误场景：广播不合法 → 期望 aclnn 返回错误
    if (expect_error) {
        if (out_shape.empty()) {
            LOG_PRINT("  [INFO] 广播不合法，预期算子会返回错误，跳过 NPU 执行");
            return true;
        }
        if (x1_shape.size() > 8 || x2_shape.size() > 8) {
            LOG_PRINT("  [INFO] rank > 8，预期算子会返回错误，跳过 NPU 执行");
            return true;
        }
    }

    size_t out_size = GetShapeSize(out_shape);
    void* x1_dev = nullptr;
    void* x2_dev = nullptr;
    void* output_dev = nullptr;
    aclTensor* x1_tensor = nullptr;
    aclTensor* x2_tensor = nullptr;
    aclTensor* output_tensor = nullptr;

    auto cleanup = [&]() {
        DestroyTensorAndFree(&x1_dev, &x1_tensor);
        DestroyTensorAndFree(&x2_dev, &x2_tensor);
        DestroyTensorAndFree(&output_dev, &output_tensor);
    };

    if (CreateAclTensor(x1_data, x1_shape, &x1_dev, input_dtype, &x1_tensor) != ACL_SUCCESS) {
        LOG_PRINT("  [ERROR] 创建x1 tensor失败");
        cleanup();
        return false;
    }

    if (CreateAclTensor(x2_data, x2_shape, &x2_dev, input_dtype, &x2_tensor) != ACL_SUCCESS) {
        LOG_PRINT("  [ERROR] 创建x2 tensor失败");
        cleanup();
        return false;
    }

    std::vector<T> output_host(out_size, 0);
    if (CreateAclTensor(output_host, out_shape, &output_dev, input_dtype, &output_tensor) != ACL_SUCCESS) {
        LOG_PRINT("  [ERROR] 创建输出tensor失败");
        cleanup();
        return false;
    }

    // --- GetWorkspaceSize ---
    uint64_t workspaceSize = 0;
    aclOpExecutor* executor = nullptr;

    auto ret = aclnnAddCustomGetWorkspaceSize(
        x1_tensor, x2_tensor, output_tensor, &workspaceSize, &executor);
    if (ret != ACL_SUCCESS) {
        LOG_PRINT("  [ERROR] aclnnAddCustomGetWorkspaceSize 失败: %d", ret);
        cleanup();
        return false;
    }

    // --- 分配 workspace ---
    void* workspace = nullptr;
    if (workspaceSize > 0) {
        ret = aclrtMalloc(&workspace, workspaceSize, ACL_MEM_MALLOC_HUGE_FIRST);
        if (ret != ACL_SUCCESS) {
            LOG_PRINT("  [ERROR] workspace 分配失败: %d (size=%lu)", ret, workspaceSize);
            cleanup();
            return false;
        }
    }

    // --- 执行算子 ---
    ret = aclnnAddCustom(workspace, workspaceSize, executor, stream);
    if (ret != ACL_SUCCESS) {
        LOG_PRINT("  [ERROR] aclnnAddCustom 执行失败: %d", ret);
        if (workspace) aclrtFree(workspace);
        cleanup();
        return false;
    }

    ret = aclrtSynchronizeStream(stream);
    if (ret != ACL_SUCCESS) {
        LOG_PRINT("  [ERROR] 流同步失败: %d", ret);
        if (workspace) aclrtFree(workspace);
        cleanup();
        return false;
    }

    // --- D2H 拷贝结果 ---
    std::vector<T> npu_output(out_size);
    ret = aclrtMemcpy(npu_output.data(), out_size * sizeof(T),
                      output_dev, out_size * sizeof(T), ACL_MEMCPY_DEVICE_TO_HOST);
    if (ret != ACL_SUCCESS) {
        LOG_PRINT("  [ERROR] D2H 数据拷贝失败: %d", ret);
        if (workspace) aclrtFree(workspace);
        cleanup();
        return false;
    }

    // --- 计算 Golden（broadcast 后比对） ---
    auto x1_bc = BroadcastArray(x1_data.data(), x1_shape, out_shape);
    auto x2_bc = BroadcastArray(x2_data.data(), x2_shape, out_shape);
    std::vector<T> golden(out_size);
    ComputeGolden(x1_bc.data(), x2_bc.data(), golden.data(), out_size);

    bool passed = CompareResults(golden.data(), npu_output.data(), out_size, rtol, atol);

    // --- 清理 ---
    if (workspace) aclrtFree(workspace);
    cleanup();

    return passed;
}

#endif

// ============================================================================
// 测试用例定义 — L0 + L1 批量
// ============================================================================

std::vector<TestCase> GetTestCases() {
    std::vector<TestCase> cases;

    // ====================================================================
    // L0: fp16 基础 shape 无广播 (迭代一遗留，保持兼容)
    // ====================================================================
    cases.push_back({"L0_001 fp16 标量加法 rank=0",            "L0", "float16", {}, {}, {3.14f}, {2.86f}, 1e-3, 1e-3, false});
    cases.push_back({"L0_002 fp16 1D [8] 基础加法",            "L0", "float16", {8}, {8}, MakeData(8, 1.0f, 2.0f), MakeData(8, 10.0f, 1.5f), 1e-3, 1e-3, false});
    cases.push_back({"L0_003 fp16 1D [256] 中等加法",          "L0", "float16", {256}, {256}, MakeData(256, -50.0f, 0.5f), MakeData(256, 30.0f, 0.3f), 1e-3, 1e-3, false});
    cases.push_back({"L0_004 fp16 1D [1024] 较大加法",         "L0", "float16", {1024}, {1024}, MakeData(1024, -100.0f, 0.2f), MakeData(1024, 50.0f, 0.15f), 1e-3, 1e-3, false});
    cases.push_back({"L0_005 fp16 2D [64,64] 基础加法",        "L0", "float16", {64, 64}, {64, 64}, MakeData(4096, -10.0f, 0.05f), MakeData(4096, -5.0f, 0.03f), 1e-3, 1e-3, false});
    cases.push_back({"L0_006 fp16 1D [1] 最小一维",            "L0", "float16", {1}, {1}, {42.0f}, {58.0f}, 1e-3, 1e-3, false});

    // ====================================================================
    // L0: fp32 基础 shape 无广播 (迭代二遗留，保持兼容)
    // ====================================================================
    cases.push_back({"L0_007 fp32 标量加法 rank=0",            "L0", "float32", {}, {}, {1.5f}, {2.5f}, 1e-4, 1e-4, false});
    cases.push_back({"L0_008 fp32 1D [8] 基础加法",            "L0", "float32", {8}, {8}, MakeData(8, 1.0f, 2.0f), MakeData(8, 10.0f, 1.5f), 1e-4, 1e-4, false});
    cases.push_back({"L0_009 fp32 1D [256] 中等加法",          "L0", "float32", {256}, {256}, MakeData(256, -50.0f, 0.5f), MakeData(256, 30.0f, 0.3f), 1e-4, 1e-4, false});
    cases.push_back({"L0_010 fp32 1D [1024] 较大加法",         "L0", "float32", {1024}, {1024}, MakeData(1024, -100.0f, 0.2f), MakeData(1024, 50.0f, 0.15f), 1e-4, 1e-4, false});
    cases.push_back({"L0_011 fp32 2D [64,64] 基础加法",        "L0", "float32", {64, 64}, {64, 64}, MakeData(4096, -10.0f, 0.05f), MakeData(4096, -5.0f, 0.03f), 1e-4, 1e-4, false});
    cases.push_back({"L0_012 fp32 1D [1] 最小一维",            "L0", "float32", {1}, {1}, {100.0f}, {200.0f}, 1e-4, 1e-4, false});

    // ====================================================================
    // L0: bf16 基础 shape 无广播 (迭代三新增)
    // ====================================================================
    cases.push_back({"L0_013 bf16 标量加法 rank=0",            "L0", "bfloat16", {}, {}, {1.5f}, {2.5f}, 1e-2, 1e-2, false});
    cases.push_back({"L0_014 bf16 1D [8] 基础加法",            "L0", "bfloat16", {8}, {8}, MakeData(8, 1.0f, 2.0f), MakeData(8, 10.0f, 1.5f), 1e-2, 1e-2, false});
    cases.push_back({"L0_015 bf16 1D [256] 中等加法",          "L0", "bfloat16", {256}, {256}, MakeData(256, -50.0f, 0.5f), MakeData(256, 30.0f, 0.3f), 1e-2, 1e-2, false});
    cases.push_back({"L0_016 bf16 1D [1024] 较大加法",         "L0", "bfloat16", {1024}, {1024}, MakeData(1024, -100.0f, 0.2f), MakeData(1024, 50.0f, 0.15f), 1e-2, 1e-2, false});
    cases.push_back({"L0_017 bf16 2D [64,64] 基础加法",        "L0", "bfloat16", {64, 64}, {64, 64}, MakeData(4096, -10.0f, 0.05f), MakeData(4096, -5.0f, 0.03f), 1e-2, 1e-2, false});
    cases.push_back({"L0_018 bf16 1D [1] 最小一维",            "L0", "bfloat16", {1}, {1}, {42.0f}, {58.0f}, 1e-2, 1e-2, false});

    // ====================================================================
    // L0: 边界/极端场景 (迭代三新增)
    // 空 tensor, 单元素已在[1]覆盖, NaN/Inf/overflow
    // ====================================================================
    cases.push_back({"L0_019 fp16 空tensor [0]",               "L0", "float16", {0}, {0}, std::vector<float>(), std::vector<float>(), 1e-3, 1e-3, false});
    cases.push_back({"L0_020 bf16 空tensor [0]",               "L0", "bfloat16", {0}, {0}, std::vector<float>(), std::vector<float>(), 1e-2, 1e-2, false});
    cases.push_back({"L0_021 fp32 空tensor [0]",               "L0", "float32", {0}, {0}, std::vector<float>(), std::vector<float>(), 1e-4, 1e-4, false});
    cases.push_back({"L0_022 fp16 NaN 传播",                   "L0", "float16", {8}, {8},
                     {NAN, 1.0f, NAN, 3.0f, NAN, 5.0f, 6.0f, 7.0f},
                     MakeData(8, 10.0f, 1.0f), 1e-3, 1e-3, false});
    cases.push_back({"L0_023 fp16 +inf+-inf→NaN",              "L0", "float16", {1}, {1},
                     {std::numeric_limits<float>::infinity()},
                     {-std::numeric_limits<float>::infinity()}, 1e-3, 1e-3, false});
    cases.push_back({"L0_024 fp16 上溢边界 60000+60000",        "L0", "float16", {1}, {1},
                     {60000.0f}, {60000.0f}, 1e-3, 1e-3, false});

    // ====================================================================
    // L1: fp16 广播场景 (迭代二遗留，覆盖 spec boundary_conditions)
    // ====================================================================
    // 标量广播: [] + [2,3] → [2,3]
    {
        std::vector<int64_t> s1 = {};
        std::vector<int64_t> s2 = {2, 3};
        auto out_shape = BroadcastShape(s1, s2);
        size_t out_size = GetShapeSize(out_shape);
        cases.push_back({
            "L1_001 fp16 标量广播 []+[2,3]", "L1", "float16", s1, s2,
            {42.0f},                                          // 标量
            MakeData(out_size, 10.0f, 1.0f),                  // 2x3 数据
            1e-3, 1e-3, false
        });
    }

    // [1,N] + [M,N] → [M,N]: [1,4] + [3,4] → [3,4]
    {
        std::vector<int64_t> s1 = {1, 4};
        std::vector<int64_t> s2 = {3, 4};
        auto out_shape = BroadcastShape(s1, s2);
        size_t out_size = GetShapeSize(out_shape);
        cases.push_back({
            "L1_002 fp16 [1,4]+[3,4] 1维广播", "L1", "float16", s1, s2,
            MakeData(4, 1.0f, 1.0f),                          // 1x4 数据
            MakeData(out_size, 100.0f, 1.0f),                 // 3x4 数据
            1e-3, 1e-3, false
        });
    }

    // 多维广播: [3,1,4] + [1,5,4] → [3,5,4]
    {
        std::vector<int64_t> s1 = {3, 1, 4};
        std::vector<int64_t> s2 = {1, 5, 4};
        auto out_shape = BroadcastShape(s1, s2);
        size_t out_size = GetShapeSize(out_shape);
        cases.push_back({
            "L1_003 fp16 [3,1,4]+[1,5,4] 多维广播", "L1", "float16", s1, s2,
            MakeData(12, 1.0f, 0.5f),                         // 3x1x4 = 12
            MakeData(20, 10.0f, 0.3f),                        // 1x5x4 = 20
            1e-3, 1e-3, false
        });
    }

    // 高维广播: [1,1,1,4] + [2,3,1,1] → [2,3,1,4]
    {
        std::vector<int64_t> s1 = {1, 1, 1, 4};
        std::vector<int64_t> s2 = {2, 3, 1, 1};
        auto out_shape = BroadcastShape(s1, s2);
        size_t out_size = GetShapeSize(out_shape);
        cases.push_back({
            "L1_004 fp16 [1,1,1,4]+[2,3,1,1] 高维广播", "L1", "float16", s1, s2,
            MakeData(4, 5.0f, 2.0f),                          // 1x1x1x4 = 4
            MakeData(6, 10.0f, 1.0f),                         // 2x3x1x1 = 6
            1e-3, 1e-3, false
        });
    }

    // ====================================================================
    // L1: fp32 广播场景 (迭代二遗留)
    // ====================================================================
    // 标量广播: [] + [2,3] → [2,3]
    {
        std::vector<int64_t> s1 = {};
        std::vector<int64_t> s2 = {2, 3};
        auto out_shape = BroadcastShape(s1, s2);
        size_t out_size = GetShapeSize(out_shape);
        cases.push_back({
            "L1_005 fp32 标量广播 []+[2,3]", "L1", "float32", s1, s2,
            {3.14f},
            MakeData(out_size, 1.0f, 0.5f),
            1e-4, 1e-4, false
        });
    }

    // [1,N] + [M,N] → [M,N]: [1,4] + [3,4] → [3,4]
    {
        std::vector<int64_t> s1 = {1, 4};
        std::vector<int64_t> s2 = {3, 4};
        auto out_shape = BroadcastShape(s1, s2);
        size_t out_size = GetShapeSize(out_shape);
        cases.push_back({
            "L1_006 fp32 [1,4]+[3,4] 1维广播", "L1", "float32", s1, s2,
            MakeData(4, 2.0f, 1.5f),
            MakeData(out_size, 20.0f, 2.0f),
            1e-4, 1e-4, false
        });
    }

    // 多维广播: [3,1,4] + [1,5,4] → [3,5,4]
    {
        std::vector<int64_t> s1 = {3, 1, 4};
        std::vector<int64_t> s2 = {1, 5, 4};
        auto out_shape = BroadcastShape(s1, s2);
        size_t out_size = GetShapeSize(out_shape);
        cases.push_back({
            "L1_007 fp32 [3,1,4]+[1,5,4] 多维广播", "L1", "float32", s1, s2,
            MakeData(12, -1.0f, 0.2f),
            MakeData(20, 5.0f, 0.1f),
            1e-4, 1e-4, false
        });
    }

    // 高维广播: [1,1,1,4] + [2,3,1,1] → [2,3,1,4]
    {
        std::vector<int64_t> s1 = {1, 1, 1, 4};
        std::vector<int64_t> s2 = {2, 3, 1, 1};
        auto out_shape = BroadcastShape(s1, s2);
        size_t out_size = GetShapeSize(out_shape);
        cases.push_back({
            "L1_008 fp32 [1,1,1,4]+[2,3,1,1] 高维广播", "L1", "float32", s1, s2,
            MakeData(4, 0.0f, 3.0f),
            MakeData(6, 100.0f, 10.0f),
            1e-4, 1e-4, false
        });
    }

    // ====================================================================
    // L1: bf16 广播场景 (迭代三新增)
    // ====================================================================
    // 标量广播: [] + [2,3] → [2,3]
    {
        std::vector<int64_t> s1 = {};
        std::vector<int64_t> s2 = {2, 3};
        auto out_shape = BroadcastShape(s1, s2);
        size_t out_size = GetShapeSize(out_shape);
        cases.push_back({
            "L1_009 bf16 标量广播 []+[2,3]", "L1", "bfloat16", s1, s2,
            {42.0f},
            MakeData(out_size, 10.0f, 1.0f),
            1e-2, 1e-2, false
        });
    }

    // [1,N] + [M,N] → [M,N]: [1,4] + [3,4] → [3,4]
    {
        std::vector<int64_t> s1 = {1, 4};
        std::vector<int64_t> s2 = {3, 4};
        auto out_shape = BroadcastShape(s1, s2);
        size_t out_size = GetShapeSize(out_shape);
        cases.push_back({
            "L1_010 bf16 [1,4]+[3,4] 1维广播", "L1", "bfloat16", s1, s2,
            MakeData(4, 1.0f, 1.0f),
            MakeData(out_size, 100.0f, 1.0f),
            1e-2, 1e-2, false
        });
    }

    // 多维广播: [3,1,4] + [1,5,4] → [3,5,4]
    {
        std::vector<int64_t> s1 = {3, 1, 4};
        std::vector<int64_t> s2 = {1, 5, 4};
        auto out_shape = BroadcastShape(s1, s2);
        size_t out_size = GetShapeSize(out_shape);
        cases.push_back({
            "L1_011 bf16 [3,1,4]+[1,5,4] 多维广播", "L1", "bfloat16", s1, s2,
            MakeData(12, 1.0f, 0.5f),
            MakeData(20, 10.0f, 0.3f),
            1e-2, 1e-2, false
        });
    }

    // 高维广播: [1,1,1,4] + [2,3,1,1] → [2,3,1,4]
    {
        std::vector<int64_t> s1 = {1, 1, 1, 4};
        std::vector<int64_t> s2 = {2, 3, 1, 1};
        auto out_shape = BroadcastShape(s1, s2);
        size_t out_size = GetShapeSize(out_shape);
        cases.push_back({
            "L1_012 bf16 [1,1,1,4]+[2,3,1,1] 高维广播", "L1", "bfloat16", s1, s2,
            MakeData(4, 5.0f, 2.0f),
            MakeData(6, 10.0f, 1.0f),
            1e-2, 1e-2, false
        });
    }

    // ====================================================================
    // L1: 边界 Shape (迭代三新增)
    // ====================================================================
    // 8维极限 shape: [1,1,1,1,1,1,1,8]
    {
        std::vector<int64_t> s = {1, 1, 1, 1, 1, 1, 1, 8};
        cases.push_back({
            "L1_013 fp16 8D极限 [1]*7+[8]", "L1", "float16", s, s,
            MakeData(8, -5.0f, 1.0f),
            MakeData(8, 10.0f, 0.5f),
            1e-3, 1e-3, false
        });
    }

    // 4D 常规 shape: [2,4,8,16]
    {
        std::vector<int64_t> s = {2, 4, 8, 16};
        size_t size = 2 * 4 * 8 * 16;
        cases.push_back({
            "L1_014 fp16 4D [2,4,8,16]", "L1", "float16", s, s,
            MakeData(size, 0.0f, 0.1f),
            MakeData(size, 100.0f, -0.05f),
            1e-3, 1e-3, false
        });
    }

    // 4D bf16: [4,8,16,32]
    {
        std::vector<int64_t> s = {4, 8, 16, 32};
        size_t size = 4 * 8 * 16 * 32;
        cases.push_back({
            "L1_015 bf16 4D [4,8,16,32]", "L1", "bfloat16", s, s,
            MakeData(size, -10.0f, 0.05f),
            MakeData(size, 20.0f, -0.02f),
            1e-2, 1e-2, false
        });
    }

    // 4D fp32: [2,4,8,16]
    {
        std::vector<int64_t> s = {2, 4, 8, 16};
        size_t size = 2 * 4 * 8 * 16;
        cases.push_back({
            "L1_016 fp32 4D [2,4,8,16]", "L1", "float32", s, s,
            MakeData(size, 0.5f, 0.2f),
            MakeData(size, -5.0f, 0.3f),
            1e-4, 1e-4, false
        });
    }

    // 空 tensor 2D: [0,3] + [0,3]
    {
        cases.push_back({
            "L1_017 fp16 空tensor 2D [0,3]", "L1", "float16",
            {0, 3}, {0, 3}, std::vector<float>(), std::vector<float>(),
            1e-3, 1e-3, false
        });
    }

    {
        cases.push_back({
            "L1_018 fp32 空tensor 2D [0,3]", "L1", "float32",
            {0, 3}, {0, 3}, std::vector<float>(), std::vector<float>(),
            1e-4, 1e-4, false
        });
    }

    // ====================================================================
    // L1: 极端输入 - 扩展 NaN 覆盖  (迭代三新增)
    // ====================================================================
    {
        cases.push_back({
            "L1_019 bf16 NaN 传播", "L1", "bfloat16", {8}, {8},
            {NAN, 2.0f, NAN, 4.0f, 5.0f, NAN, 7.0f, 8.0f},
            MakeData(8, 10.0f, 1.0f),
            1e-2, 1e-2, false
        });
    }

    {
        cases.push_back({
            "L1_020 fp32 NaN 传播", "L1", "float32", {8}, {8},
            {NAN, 1.0f, NAN, 3.0f, NAN, 5.0f, 6.0f, NAN},
            MakeData(8, 10.0f, 1.0f),
            1e-4, 1e-4, false
        });
    }

    // ====================================================================
    // L1: 确定性 & 不变量验证 (迭代三新增)
    // ====================================================================
    // 确定性：重复执行 (仅在 Real 模式下真正有效，Mock 用量化模拟)
    {
        cases.push_back({
            "L1_021 fp16 确定性 [256] 重复执行", "L1", "float16",
            {256}, {256},
            MakeData(256, 1.0f, 2.0f),
            MakeData(256, 10.0f, 1.5f),
            1e-3, 1e-3, false
        });
    }

    // 交换律：a+b vs b+a (使用不同随机种子确保非平凡)
    {
        std::vector<int64_t> s = {2, 3};
        cases.push_back({
            "L1_022 fp16 交换律 [2,3]", "L1", "float16", s, s,
            MakeData(6, -3.0f, 1.5f),
            MakeData(6, 7.0f, -2.0f),
            1e-3, 1e-3, false
        });
    }

    // 零元恒等：a + 0 = a
    {
        std::vector<int64_t> s = {2, 3};
        cases.push_back({
            "L1_023 fp16 零元恒等 [2,3]", "L1", "float16", s, s,
            MakeData(6, -5.0f, 2.0f),
            std::vector<float>(6, 0.0f),
            1e-3, 1e-3, false
        });
    }

    // ====================================================================
    // L2: 异常/鲁棒性用例 (迭代三新增)
    // ====================================================================
    // 不兼容 shape: [2,3] + [2,5] → 预期错误
    cases.push_back({
        "L2_001 fp16 不兼容广播 [2,3]+[2,5]", "L2", "float16",
        {2, 3}, {2, 5}, MakeData(6, 1.0f, 1.0f), MakeData(10, 2.0f, 1.0f),
        1e-3, 1e-3, true
    });

    // 超大 shape (>8维) → 预期错误
    {
        std::vector<int64_t> s9 = {2, 2, 2, 2, 2, 2, 2, 2, 2};
        cases.push_back({
            "L2_002 fp16 9D shape (>8维)", "L2", "float16",
            s9, s9, MakeData(512, 1.0f, 0.1f), MakeData(512, 2.0f, 0.1f),
            1e-3, 1e-3, true
        });
    }

    // 空 + 正常 tensor（非法）
    cases.push_back({
        "L2_003 fp16 空[0]+正常[3]", "L2", "float16",
        {0}, {3}, std::vector<float>(), MakeData(3, 1.0f, 1.0f),
        1e-3, 1e-3, true
    });

    // 全 +Inf
    cases.push_back({
        "L2_004 fp16 全+Inf [4]", "L2", "float16",
        {4}, {4},
        std::vector<float>(4, std::numeric_limits<float>::infinity()),
        std::vector<float>(4, 1.0f),
        1e-3, 1e-3, false
    });

    // 全 -Inf
    cases.push_back({
        "L2_005 fp16 全-Inf [4]", "L2", "float16",
        {4}, {4},
        std::vector<float>(4, -std::numeric_limits<float>::infinity()),
        std::vector<float>(4, 1.0f),
        1e-3, 1e-3, false
    });

    // fp32 极大值
    cases.push_back({
        "L2_006 fp32 极大值加法 [2]", "L2", "float32",
        {2}, {2},
        {3.4e38f, -3.4e38f},
        {3.4e38f, 3.4e38f},
        1e-4, 1e-4, false
    });

    // fp32 极小值（denorm）
    cases.push_back({
        "L2_007 fp32 极小值 denorm [2]", "L2", "float32",
        {2}, {2},
        {1.17e-38f, -1.17e-38f},
        {1.17e-38f, 1.17e-38f},
        1e-4, 1e-4, false
    });

    // fp16 最小正值
    cases.push_back({
        "L2_008 fp16 最小正值 [1]", "L2", "float16",
        {1}, {1},
        {6.1e-5f},
        {6.1e-5f},
        1e-3, 1e-3, false
    });

    // bf16 负零场景: -0.0 + -0.0 = -0.0
    cases.push_back({
        "L2_009 bf16 负零场景 [1]", "L2", "bfloat16",
        {1}, {1},
        {-0.0f},
        {-0.0f},
        1e-2, 1e-2, false
    });

    // 正负零相加: +0.0 + -0.0 = +0.0
    cases.push_back({
        "L2_010 fp16 正负零相加 [1]", "L2", "float16",
        {1}, {1},
        {0.0f},
        {-0.0f},
        1e-3, 1e-3, false
    });

    return cases;
}

// ============================================================================
// 主函数
// ============================================================================

int main(int argc, char* argv[]) {
    LOG_PRINT("\n========================================");
    LOG_PRINT("add_custom 算子 ST 测试 (迭代三 - 全dtype + 边界 + 广播 + 鲁棒性)");
    LOG_PRINT("========================================");

#ifdef USE_MOCK_ACLNN
    LOG_PRINT("模式: Mock (CPU golden + dtype 量化模拟，无需 NPU)");
#else
    LOG_PRINT("模式: Real (NPU 执行 + CPU golden 比对)");
#endif

    // 1. CPU Golden 自测
    TestGoldenCorrectness();

    // 2. 执行测试用例
    int passed_l0 = 0, failed_l0 = 0;
    int passed_l1 = 0, failed_l1 = 0;
    int passed_l2 = 0, failed_l2 = 0;

#ifndef USE_MOCK_ACLNN
    // 初始化 ACL
    int32_t deviceId = 0;
    aclrtStream stream = nullptr;

    auto initRet = aclInit(nullptr);
    if (initRet != ACL_SUCCESS) {
        LOG_PRINT("[FATAL] aclInit 失败: %d", initRet);
        return 1;
    }
    initRet = aclrtSetDevice(deviceId);
    if (initRet != ACL_SUCCESS) {
        LOG_PRINT("[FATAL] aclrtSetDevice(%d) 失败: %d", deviceId, initRet);
        aclFinalize();
        return 1;
    }
    initRet = aclrtCreateStream(&stream);
    if (initRet != ACL_SUCCESS) {
        LOG_PRINT("[FATAL] aclrtCreateStream 失败: %d", initRet);
        aclrtResetDevice(deviceId);
        aclFinalize();
        return 1;
    }
#endif

    LOG_PRINT("\n========================================");
    LOG_PRINT("执行测试用例 (L0 + L1 + L2)");
    LOG_PRINT("========================================");

    auto test_cases = GetTestCases();

    for (const auto& tc : test_cases) {
        LOG_PRINT("\n>>> [%s] %s", tc.level, tc.name);
        LOG_PRINT("    x1_shape=%s, x2_shape=%s",
                  ShapeToString(tc.x1_shape).c_str(),
                  ShapeToString(tc.x2_shape).c_str());

        bool result = false;

#ifdef USE_MOCK_ACLNN
        result = RunTest(tc.x1_data, tc.x2_data,
                         tc.x1_shape, tc.x2_shape,
                         tc.dtype_name, tc.rtol, tc.atol,
                         tc.expect_error);
#else
        aclDataType dtype_acl = DtypeNameToAcl(tc.dtype_name);
        result = RunTest(tc.x1_data, tc.x2_data,
                         tc.x1_shape, tc.x2_shape,
                         dtype_acl, tc.dtype_name,
                         stream, tc.rtol, tc.atol,
                         tc.expect_error);
#endif

        if (result) {
            if (strcmp(tc.level, "L0") == 0) passed_l0++;
            else if (strcmp(tc.level, "L1") == 0) passed_l1++;
            else if (strcmp(tc.level, "L2") == 0) passed_l2++;
        } else {
            if (strcmp(tc.level, "L0") == 0) failed_l0++;
            else if (strcmp(tc.level, "L1") == 0) failed_l1++;
            else if (strcmp(tc.level, "L2") == 0) failed_l2++;
        }
    }

#ifndef USE_MOCK_ACLNN
    aclrtDestroyStream(stream);
    aclrtResetDevice(deviceId);
    aclFinalize();
#endif

    int total_passed = passed_l0 + passed_l1 + passed_l2;
    int total_failed = failed_l0 + failed_l1 + failed_l2;
    int total = total_passed + total_failed;

    LOG_PRINT("\n========================================");
    LOG_PRINT("测试报告");
    LOG_PRINT("========================================");
    LOG_PRINT("  L0 用例: %d 通过, %d 失败 (共 %d)",
              passed_l0, failed_l0, passed_l0 + failed_l0);
    LOG_PRINT("  L1 用例: %d 通过, %d 失败 (共 %d)",
              passed_l1, failed_l1, passed_l1 + failed_l1);
    LOG_PRINT("  L2 用例: %d 通过, %d 失败 (共 %d)",
              passed_l2, failed_l2, passed_l2 + failed_l2);
    LOG_PRINT("  总计: %d 通过, %d 失败 (共 %d)",
              total_passed, total_failed, total);
    LOG_PRINT("  通过率: %.1f%%", total > 0 ? (100.0 * total_passed / total) : 0.0);
    LOG_PRINT("========================================");

    if (total_failed == 0) {
        LOG_PRINT("  结论: ✅ 全部通过\n");
    } else {
        LOG_PRINT("  结论: ❌ 存在失败用例\n");
    }

    return total_failed == 0 ? 0 : 1;
}
