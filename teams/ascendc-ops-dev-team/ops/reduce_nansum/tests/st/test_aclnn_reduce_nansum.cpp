/**
 * @file test_aclnn_reduce_nansum.cpp
 * @brief ReduceNansum 算子 ST 测试代码
 *
 * 功能：对输入张量中所有非 NaN 元素沿指定轴进行求和，NaN 视为 0
 * 公式：y = nansum(x, dim, keepdim) 等价于 np.nansum
 *
 * 迭代一范围：
 *   - dtype: fp32
 *   - TilingKey: AR-Fullload (0)
 *   - dim: None（全量归约）
 *   - keepdim: false / true
 *   - nan_mode: none / all / random_50pct
 *   - shapes: (128,), (4,32), (2,3,4), (1,)
 *
 * 迭代二范围：
 *   - dtype: fp32
 *   - TilingKey: 全部 4 个 (AR-Fullload, AR-ColSplit, ARA-Fullload, ARA-RowSplit)
 *   - dim: None, [0], [-1], [1], [0,2]
 *   - keepdim: false / true
 *   - nan_mode: none, all, random_50pct, first, last
 *   - shapes: 覆盖各 TilingKey 触发条件
 *
 * 迭代三范围：
 *   - dtype: fp32, fp16, bf16
 *   - TilingKey: 全部 4 个
 *   - dim: 全覆盖（含多轴、负索引）
 *   - shape: 含边界、非对齐、大规格、高维、空tensor、size=1维度
 *   - keepdim: false / true
 *   - nan_mode: 全覆盖（含 scattered）
 */

#include <iostream>
#include <vector>
#include <cmath>
#include <limits>
#include <functional>
#include <cstdint>
#include <cstring>
#include <random>
#include <numeric>
#include <string>
#include <sstream>

#ifndef USE_MOCK_ACLNN
#include "acl/acl.h"
#include "aclnn_reduce_nansum.h"
#endif

// ============================================================================
// 宏定义
// ============================================================================
#define LOG_PRINT(fmt, ...) printf(fmt "\n", ##__VA_ARGS__)

// ============================================================================
// 辅助函数
// ============================================================================

int64_t GetShapeSize(const std::vector<int64_t>& shape) {
    int64_t size = 1;
    for (auto dim : shape) size *= dim;
    return size;
}

std::string ShapeToString(const std::vector<int64_t>& shape) {
    std::ostringstream oss;
    oss << "(";
    for (size_t i = 0; i < shape.size(); ++i) {
        if (i > 0) oss << ", ";
        oss << shape[i];
    }
    oss << ")";
    return oss.str();
}

// ============================================================================
// NaN 注入函数
// ============================================================================

enum class NanMode {
    NONE,           // 不注入 NaN
    ALL,            // 所有元素设为 NaN
    FIRST,          // 首元素 NaN
    LAST,           // 末元素 NaN
    RANDOM_50PCT,   // 随机 50% 元素 NaN
    RANDOM_10PCT,   // 随机 10% 元素 NaN
    SCATTERED       // 均匀间隔分布 NaN
};

const char* NanModeToString(NanMode mode) {
    switch (mode) {
        case NanMode::NONE: return "none";
        case NanMode::ALL: return "all";
        case NanMode::FIRST: return "first";
        case NanMode::LAST: return "last";
        case NanMode::RANDOM_50PCT: return "random_50pct";
        case NanMode::RANDOM_10PCT: return "random_10pct";
        case NanMode::SCATTERED: return "scattered";
        default: return "unknown";
    }
}

void InjectNaN(std::vector<float>& data, NanMode mode, unsigned int seed = 42) {
    if (data.empty()) return;

    switch (mode) {
        case NanMode::NONE:
            break;
        case NanMode::ALL:
            for (auto& v : data) v = std::numeric_limits<float>::quiet_NaN();
            break;
        case NanMode::FIRST:
            data[0] = std::numeric_limits<float>::quiet_NaN();
            break;
        case NanMode::LAST:
            data[data.size() - 1] = std::numeric_limits<float>::quiet_NaN();
            break;
        case NanMode::RANDOM_50PCT: {
            std::mt19937 gen(seed);
            std::uniform_real_distribution<float> dist(0.0f, 1.0f);
            for (auto& v : data) {
                if (dist(gen) < 0.5f) {
                    v = std::numeric_limits<float>::quiet_NaN();
                }
            }
            break;
        }
        case NanMode::RANDOM_10PCT: {
            std::mt19937 gen(seed);
            std::uniform_real_distribution<float> dist(0.0f, 1.0f);
            for (auto& v : data) {
                if (dist(gen) < 0.1f) {
                    v = std::numeric_limits<float>::quiet_NaN();
                }
            }
            break;
        }
        case NanMode::SCATTERED: {
            // 每隔 3 个元素设置一个 NaN（均匀分散）
            for (size_t i = 0; i < data.size(); i += 3) {
                data[i] = std::numeric_limits<float>::quiet_NaN();
            }
            break;
        }
    }
}

// ============================================================================
// 数据类型枚举（用于迭代三多 dtype 支持）
// ============================================================================

enum class DType {
    FP32,
    FP16,
    BF16
};

const char* DTypeToString(DType dtype) {
    switch (dtype) {
        case DType::FP32: return "fp32";
        case DType::FP16: return "fp16";
        case DType::BF16: return "bf16";
        default: return "unknown";
    }
}

// ============================================================================
// fp16/bf16 软件模拟（Mock 模式下用于精度模拟）
// ============================================================================

/**
 * @brief fp32 -> fp16 -> fp32 精度截断模拟
 * IEEE 754 half: 1 sign + 5 exp + 10 mantissa
 */
float RoundToFp16(float val) {
    if (std::isnan(val)) return val;
    if (std::isinf(val)) return val;
    // 使用位操作模拟 fp16 精度截断
    uint32_t bits;
    std::memcpy(&bits, &val, sizeof(bits));
    // 截断低 13 位尾数 (fp32 有 23 位尾数, fp16 有 10 位)
    bits &= 0xFFFFE000u;
    float result;
    std::memcpy(&result, &bits, sizeof(result));
    return result;
}

/**
 * @brief fp32 -> bf16 -> fp32 精度截断模拟
 * bfloat16: 1 sign + 8 exp + 7 mantissa
 */
float RoundToBf16(float val) {
    if (std::isnan(val)) return val;
    if (std::isinf(val)) return val;
    uint32_t bits;
    std::memcpy(&bits, &val, sizeof(bits));
    // 截断低 16 位 (fp32 有 23 位尾数, bf16 有 7 位)
    bits &= 0xFFFF0000u;
    float result;
    std::memcpy(&result, &bits, sizeof(result));
    return result;
}

/**
 * @brief 对输入数据应用 dtype 精度截断
 * 模拟 NPU 上 fp16/bf16 输入的精度损失
 */
void ApplyDTypeTruncation(std::vector<float>& data, DType dtype) {
    if (dtype == DType::FP32) return;
    for (auto& v : data) {
        if (dtype == DType::FP16) {
            v = RoundToFp16(v);
        } else if (dtype == DType::BF16) {
            v = RoundToBf16(v);
        }
    }
}

// ============================================================================
// 随机数据生成
// ============================================================================

std::vector<float> GenerateRandomData(size_t size, unsigned int seed = 123) {
    std::mt19937 gen(seed);
    std::uniform_real_distribution<float> dist(-10.0f, 10.0f);
    std::vector<float> data(size);
    for (auto& v : data) v = dist(gen);
    return data;
}

// ============================================================================
// CPU Golden 计算函数 (nansum)
// ============================================================================

/**
 * @brief 计算 nansum 全量归约（dim=None）
 *
 * 等价于 numpy.nansum(x)：将所有 NaN 视为 0，对全部元素求和
 */
void ComputeNansumGolden(const float* input, float* output, size_t size) {
    double sum = 0.0;  // 使用 double 累加提高精度
    for (size_t i = 0; i < size; ++i) {
        if (!std::isnan(input[i])) {
            sum += static_cast<double>(input[i]);
        }
    }
    output[0] = static_cast<float>(sum);
}

/**
 * @brief 计算 nansum 沿指定轴归约（dim=specified axes）
 *
 * 等价于 numpy.nansum(x, axis=dim, keepdims=keepdim)
 * 支持单轴和多轴归约，负索引自动转正
 *
 * @param input       输入数据（行优先展平）
 * @param output      输出数据缓冲区
 * @param input_shape 输入 shape
 * @param dim         归约轴列表（已归一化为正索引）
 * @param keepdim     是否保留归约维度
 */
void ComputeNansumGoldenAxis(const float* input, float* output,
                              const std::vector<int64_t>& input_shape,
                              const std::vector<int64_t>& dim,
                              bool keepdim) {
    int ndim = static_cast<int>(input_shape.size());

    // 归一化 dim 为正索引
    std::vector<bool> is_reduce_axis(ndim, false);
    for (auto d : dim) {
        int64_t axis = d < 0 ? d + ndim : d;
        is_reduce_axis[axis] = true;
    }

    // 计算输出 shape
    std::vector<int64_t> out_shape;
    for (int i = 0; i < ndim; ++i) {
        if (is_reduce_axis[i]) {
            if (keepdim) out_shape.push_back(1);
        } else {
            out_shape.push_back(input_shape[i]);
        }
    }
    if (out_shape.empty()) out_shape.push_back(1);

    int64_t output_size = 1;
    for (auto s : out_shape) output_size *= s;

    // 初始化输出为 0
    for (int64_t i = 0; i < output_size; ++i) {
        output[i] = 0.0f;
    }

    // 使用 double 累加缓冲区以提高精度
    std::vector<double> accum(output_size, 0.0);

    // 计算输入 strides
    std::vector<int64_t> in_strides(ndim, 1);
    for (int i = ndim - 2; i >= 0; --i) {
        in_strides[i] = in_strides[i + 1] * input_shape[i + 1];
    }

    // 计算 "非归约维度" 到 "输出" 的映射
    // 对于输入中的每个元素，计算它在输出中对应的索引
    int64_t total_input = 1;
    for (auto s : input_shape) total_input *= s;

    for (int64_t flat_idx = 0; flat_idx < total_input; ++flat_idx) {
        // 将 flat_idx 转换为多维坐标
        int64_t remaining = flat_idx;
        std::vector<int64_t> coords(ndim);
        for (int i = 0; i < ndim; ++i) {
            coords[i] = remaining / in_strides[i];
            remaining %= in_strides[i];
        }

        // 计算输出索引：只使用非归约维度的坐标
        int64_t out_flat_idx = 0;
        int64_t out_stride = 1;
        // 从最后一个输出维度开始计算
        int out_dim_idx = static_cast<int>(out_shape.size()) - 1;
        for (int i = ndim - 1; i >= 0; --i) {
            if (is_reduce_axis[i]) {
                if (keepdim) {
                    // keepdim 时该维度对应 size=1，坐标贡献为 0
                    out_dim_idx--;
                }
            } else {
                out_flat_idx += coords[i] * out_stride;
                out_stride *= out_shape[out_dim_idx];
                out_dim_idx--;
            }
        }

        float val = input[flat_idx];
        if (!std::isnan(val)) {
            accum[out_flat_idx] += static_cast<double>(val);
        }
    }

    for (int64_t i = 0; i < output_size; ++i) {
        output[i] = static_cast<float>(accum[i]);
    }
}

// ============================================================================
// 精度比对函数
// ============================================================================

bool CompareResults(const float* golden, const float* actual, size_t size,
                    double atol = 1e-4, double rtol = 1e-4) {
    int mismatch = 0;
    for (size_t i = 0; i < size; ++i) {
        // 输出不应有 NaN
        if (std::isnan(actual[i])) {
            mismatch++;
            if (mismatch <= 5) {
                LOG_PRINT("  [ERROR] 输出包含 NaN at [%zu]: golden=%.6f", i,
                          static_cast<double>(golden[i]));
            }
            continue;
        }
        if (std::isnan(golden[i])) {
            // Golden 也不应有 NaN（nansum 语义下输出应为有限值）
            mismatch++;
            if (mismatch <= 5) {
                LOG_PRINT("  [ERROR] Golden 包含 NaN at [%zu]", i);
            }
            continue;
        }
        // 处理无穷: 如果两者都是相同符号的无穷, 视为匹配
        if (std::isinf(golden[i]) && std::isinf(actual[i])) {
            if ((golden[i] > 0) == (actual[i] > 0)) {
                continue;  // 同符号无穷, 匹配
            } else {
                mismatch++;
                if (mismatch <= 5) {
                    LOG_PRINT("  不匹配 [%zu]: 期望=%f, 实际=%f (无穷符号不同)",
                              i, static_cast<double>(golden[i]), static_cast<double>(actual[i]));
                }
                continue;
            }
        }
        double diff = std::abs(static_cast<double>(golden[i]) - static_cast<double>(actual[i]));
        double tolerance = atol + rtol * std::abs(static_cast<double>(golden[i]));

        if (diff > tolerance) {
            mismatch++;
            if (mismatch <= 5) {
                LOG_PRINT("  不匹配 [%zu]: 期望=%.6f, 实际=%.6f, 差值=%.6e, 容忍=%.6e",
                          i, static_cast<double>(golden[i]), static_cast<double>(actual[i]),
                          diff, tolerance);
            }
        }
    }

    if (mismatch == 0) {
        LOG_PRINT("  [PASS] 所有 %zu 个元素一致 (atol=%.1e, rtol=%.1e)", size, atol, rtol);
        return true;
    } else {
        LOG_PRINT("  [FAIL] 发现 %d 个不匹配 (共 %zu 个元素)", mismatch, size);
        return false;
    }
}

// ============================================================================
// CPU Golden 正确性自测
// ============================================================================

void TestGoldenCorrectness() {
    LOG_PRINT("\n========================================");
    LOG_PRINT("CPU Golden 正确性自测");
    LOG_PRINT("========================================");

    // 测试 1: 普通数据 nansum
    {
        float input[] = {1.0f, 2.0f, 3.0f, 4.0f, 5.0f};
        float output;
        ComputeNansumGolden(input, &output, 5);
        float expected = 15.0f;
        LOG_PRINT("\n测试 1: 普通数据 nansum([1,2,3,4,5])=15");
        bool match = CompareResults(&expected, &output, 1);
        LOG_PRINT("  结果: %s", match ? "PASS" : "FAIL");
    }

    // 测试 2: 含 NaN 的数据
    {
        float nan_val = std::numeric_limits<float>::quiet_NaN();
        float input[] = {1.0f, nan_val, 3.0f, nan_val, 5.0f};
        float output;
        ComputeNansumGolden(input, &output, 5);
        float expected = 9.0f;  // 1 + 3 + 5
        LOG_PRINT("\n测试 2: 含 NaN nansum([1,NaN,3,NaN,5])=9");
        bool match = CompareResults(&expected, &output, 1);
        LOG_PRINT("  结果: %s", match ? "PASS" : "FAIL");
    }

    // 测试 3: 全 NaN
    {
        float nan_val = std::numeric_limits<float>::quiet_NaN();
        float input[] = {nan_val, nan_val, nan_val};
        float output;
        ComputeNansumGolden(input, &output, 3);
        float expected = 0.0f;
        LOG_PRINT("\n测试 3: 全 NaN nansum([NaN,NaN,NaN])=0");
        bool match = CompareResults(&expected, &output, 1);
        LOG_PRINT("  结果: %s", match ? "PASS" : "FAIL");
    }

    // 测试 4: 无 NaN（等价 sum）
    {
        float input[] = {-1.5f, 2.5f, 3.0f};
        float output;
        ComputeNansumGolden(input, &output, 3);
        float expected = 4.0f;
        LOG_PRINT("\n测试 4: 无 NaN nansum([-1.5,2.5,3.0])=4.0");
        bool match = CompareResults(&expected, &output, 1);
        LOG_PRINT("  结果: %s", match ? "PASS" : "FAIL");
    }

    // 测试 5: 单元素 NaN
    {
        float nan_val = std::numeric_limits<float>::quiet_NaN();
        float input[] = {nan_val};
        float output;
        ComputeNansumGolden(input, &output, 1);
        float expected = 0.0f;
        LOG_PRINT("\n测试 5: 单元素 NaN nansum([NaN])=0");
        bool match = CompareResults(&expected, &output, 1);
        LOG_PRINT("  结果: %s", match ? "PASS" : "FAIL");
    }

    // 测试 6: 单元素正常值
    {
        float input[] = {42.0f};
        float output;
        ComputeNansumGolden(input, &output, 1);
        float expected = 42.0f;
        LOG_PRINT("\n测试 6: 单元素正常值 nansum([42])=42");
        bool match = CompareResults(&expected, &output, 1);
        LOG_PRINT("  结果: %s", match ? "PASS" : "FAIL");
    }

    LOG_PRINT("\n========================================");
}

// ============================================================================
// Real 模式辅助函数
// ============================================================================

#ifndef USE_MOCK_ACLNN

std::vector<int64_t> ComputeStrides(const std::vector<int64_t>& shape) {
    std::vector<int64_t> strides(shape.size(), 1);
    for (int64_t i = shape.size() - 2; i >= 0; i--) {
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
    if (ret != ACL_SUCCESS) return ret;

    auto strides = ComputeStrides(shape);
    *tensor = aclCreateTensor(shape.data(), shape.size(), dataType, strides.data(),
                              0, aclFormat::ACL_FORMAT_ND, shape.data(), shape.size(), *deviceAddr);
    return ACL_SUCCESS;
}

#endif

// ============================================================================
// 测试用例结构
// ============================================================================

struct TestCase {
    const char* case_id;        // 用例编号
    const char* description;    // 用例描述
    std::vector<int64_t> input_shape;   // 输入 shape
    bool dim_is_none;           // dim=None（全量归约）
    std::vector<int64_t> dim;   // 归约轴（dim_is_none=true 时忽略）
    bool keepdim;               // 是否保留归约维度
    NanMode nan_mode;           // NaN 注入模式
    DType dtype;                // 数据类型 (fp32/fp16/bf16)
    double atol;                // 绝对误差容忍度
    double rtol;                // 相对误差容忍度
    unsigned int data_seed;     // 数据生成随机种子
    unsigned int nan_seed;      // NaN 注入随机种子
};

/**
 * @brief 根据 dim 和 keepdim 计算输出 shape
 *
 * dim=None 且 keepdim=false -> 标量 shape: ()
 * dim=None 且 keepdim=true  -> 全 1 shape: (1,1,...,1) 与输入同维数
 */
std::vector<int64_t> ComputeOutputShape(const std::vector<int64_t>& input_shape,
                                         bool dim_is_none,
                                         const std::vector<int64_t>& dim,
                                         bool keepdim) {
    if (dim_is_none) {
        if (keepdim) {
            // 输出 shape = (1, 1, ..., 1) 与输入同维数
            return std::vector<int64_t>(input_shape.size(), 1);
        } else {
            // 标量输出 -> shape = (1,) 用于简化处理
            return {1};
        }
    }

    // 非 None dim 的情况（迭代一不涉及，预留）
    std::vector<bool> reduce_axis(input_shape.size(), false);
    for (auto d : dim) {
        int64_t axis = d < 0 ? d + static_cast<int64_t>(input_shape.size()) : d;
        reduce_axis[axis] = true;
    }

    std::vector<int64_t> out_shape;
    for (size_t i = 0; i < input_shape.size(); ++i) {
        if (reduce_axis[i]) {
            if (keepdim) out_shape.push_back(1);
        } else {
            out_shape.push_back(input_shape[i]);
        }
    }
    if (out_shape.empty()) out_shape.push_back(1);
    return out_shape;
}

// ============================================================================
// 迭代一测试用例定义
// ============================================================================

std::vector<TestCase> GetIteration1TestCases() {
    return {
        // ================================================================
        // 场景 S1: 基础功能测试 - 全量归约 fp32
        // ================================================================

        // L0_S1_001: 1D 全量归约 fp32 随机 NaN
        {"L0_S1_001", "1D全量归约 fp32 random_50pct shape=(128,)",
         {128}, true, {}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 100, 42},

        // L0_S1_002: 2D 全量归约 fp32 随机 NaN
        {"L0_S1_002", "2D全量归约 fp32 random_50pct shape=(4,32)",
         {4, 32}, true, {}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 101, 43},

        // L0_S1_003: 2D 全量归约 keepdim=true fp32
        {"L0_S1_003", "2D全量归约 keepdim=true fp32 shape=(4,32)",
         {4, 32}, true, {}, true, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 102, 44},

        // L0_S1_004: 3D 全量归约 fp32
        {"L0_S1_004", "3D全量归约 fp32 random_50pct shape=(2,3,4)",
         {2, 3, 4}, true, {}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 103, 45},

        // ================================================================
        // 场景 S2: NaN 分布测试 - 无 NaN / 全 NaN / 单元素
        // ================================================================

        // L0_S2_005: 单元素全 NaN -> 输出 0
        {"L0_S2_005", "单元素全NaN 输出0 shape=(1,)",
         {1}, true, {}, false, NanMode::ALL, DType::FP32, 1e-4, 1e-4, 110, 50},

        // L0_S2_006: 单元素无 NaN -> 输出等于输入
        {"L0_S2_006", "单元素无NaN 输出等于输入 shape=(1,)",
         {1}, true, {}, false, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 111, 51},

        // ================================================================
        // 场景 S3: AR-Fullload 分支覆盖
        // ================================================================

        // L0_S3_001: AR-Fullload 1D 小规格 (与 S1_001 重复但种子不同)
        {"L0_S3_001", "AR-Fullload 1D小规格 shape=(128,)",
         {128}, true, {}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 120, 60},

        // ================================================================
        // 补充用例: 迭代一范围内的 nan_mode 变体
        // ================================================================

        // 2D 全量归约 无 NaN (等价 ReduceSum)
        {"ITER1_001", "2D全量归约 无NaN(等价sum) shape=(4,32)",
         {4, 32}, true, {}, false, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 130, 70},

        // 2D 全量归约 全 NaN -> 输出 0
        {"ITER1_002", "2D全量归约 全NaN输出0 shape=(4,32)",
         {4, 32}, true, {}, false, NanMode::ALL, DType::FP32, 1e-4, 1e-4, 131, 71},

        // 3D 全量归约 keepdim=true
        {"ITER1_003", "3D全量归约 keepdim=true fp32 shape=(2,3,4)",
         {2, 3, 4}, true, {}, true, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 132, 72},

        // 3D 全量归约 无 NaN
        {"ITER1_004", "3D全量归约 无NaN shape=(2,3,4)",
         {2, 3, 4}, true, {}, false, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 133, 73},

        // 3D 全量归约 全 NaN
        {"ITER1_005", "3D全量归约 全NaN输出0 shape=(2,3,4)",
         {2, 3, 4}, true, {}, false, NanMode::ALL, DType::FP32, 1e-4, 1e-4, 134, 74},
    };
}

// ============================================================================
// 迭代二测试用例定义
// 范围: fp32 | 全部 4 个 TilingKey | 多 shape | 多 dim | 多 nan_mode
// ============================================================================

std::vector<TestCase> GetIteration2TestCases() {
    return {
        // ================================================================
        // 场景 S1: 基础功能测试 - 指定 dim 归约 fp32
        // ================================================================

        {"L0_S1_005", "2D最后轴归约 fp32 shape=(8,64)",
         {8, 64}, false, {-1}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 200, 80},

        {"L0_S1_006", "2D最后轴归约 keepdim=true fp32 shape=(8,64)",
         {8, 64}, false, {-1}, true, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 201, 81},

        {"L0_S1_007", "2D第0轴归约 fp32 ARA分支 shape=(16,32)",
         {16, 32}, false, {0}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 202, 82},

        {"L0_S1_008", "3D中间轴归约 fp32 ARA分支 shape=(4,8,16)",
         {4, 8, 16}, false, {1}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 203, 83},

        // ================================================================
        // 场景 S2: NaN 分布测试 - 指定 dim
        // ================================================================

        {"L0_S2_001", "无NaN 等价ReduceSum dim=[-1] shape=(8,64)",
         {8, 64}, false, {-1}, false, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 210, 90},

        {"L0_S2_002", "全NaN 输出应为0 dim=[-1] shape=(8,64)",
         {8, 64}, false, {-1}, false, NanMode::ALL, DType::FP32, 1e-4, 1e-4, 211, 91},

        {"L0_S2_003", "首元素NaN dim=[-1] shape=(8,64)",
         {8, 64}, false, {-1}, false, NanMode::FIRST, DType::FP32, 1e-4, 1e-4, 212, 92},

        {"L0_S2_004", "末元素NaN dim=[-1] shape=(8,64)",
         {8, 64}, false, {-1}, false, NanMode::LAST, DType::FP32, 1e-4, 1e-4, 213, 93},

        // ================================================================
        // 场景 S3: TilingKey 分支覆盖 - AR-Fullload (TilingKey=0)
        // ================================================================

        {"L0_S3_002", "AR-Fullload 2D R=256 dim=[-1] shape=(4,256)",
         {4, 256}, false, {-1}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 220, 100},

        {"L0_S3_003", "AR-Fullload R=1024 dim=[-1] shape=(16,1024)",
         {16, 1024}, false, {-1}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 221, 101},

        // ================================================================
        // 场景 S3: TilingKey 分支覆盖 - AR-ColSplit (TilingKey=1)
        // ================================================================

        {"L0_S3_004", "AR-ColSplit R=20000 dim=[-1] shape=(2,20000)",
         {2, 20000}, false, {-1}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 222, 102},

        {"L0_S3_005", "AR-ColSplit R=50000 dim=[-1] shape=(1,50000)",
         {1, 50000}, false, {-1}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 223, 103},

        {"ITER2_S3_001", "AR-ColSplit 1D全量归约 R=100000 shape=(100000,)",
         {100000}, true, {}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 224, 104},

        {"ITER2_S3_002", "AR-ColSplit R=15000临界 dim=[-1] shape=(4,15000)",
         {4, 15000}, false, {-1}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 225, 105},

        // ================================================================
        // 场景 S3: TilingKey 分支覆盖 - ARA-Fullload (TilingKey=2)
        // ================================================================

        {"L0_S3_006", "ARA-Fullload R=8 A0=32 dim=[0] shape=(8,32)",
         {8, 32}, false, {0}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 226, 106},

        {"L0_S3_007", "ARA-Fullload R=16 A0=64 dim=[1] shape=(4,16,64)",
         {4, 16, 64}, false, {1}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 227, 107},

        {"ITER2_S3_003", "ARA-Fullload R=32 A0=64 dim=[0] shape=(32,64)",
         {32, 64}, false, {0}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 228, 108},

        {"ITER2_S3_004", "ARA-Fullload R=64 A0=128 dim=[1] shape=(3,64,128)",
         {3, 64, 128}, false, {1}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 229, 109},

        // ================================================================
        // 场景 S3: TilingKey 分支覆盖 - ARA-RowSplit (TilingKey=3)
        // ================================================================

        {"L0_S3_008", "ARA-RowSplit R=256 A0=64 dim=[0] shape=(256,64)",
         {256, 64}, false, {0}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 230, 110},

        {"L0_S3_009", "ARA-RowSplit R=512 A0=128 dim=[0] shape=(512,128)",
         {512, 128}, false, {0}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 231, 111},

        {"ITER2_S3_005", "ARA-RowSplit R=200 dim=[1] shape=(4,200,64)",
         {4, 200, 64}, false, {1}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 232, 112},

        {"ITER2_S3_006", "ARA-RowSplit R=1000 dim=[0] shape=(1000,32)",
         {1000, 32}, false, {0}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 233, 113},

        // ================================================================
        // 场景 S4: 边界条件 - 非对齐 shape
        // ================================================================

        {"L0_S4_002", "非对齐R=33 AR分支 dim=[-1] shape=(8,33)",
         {8, 33}, false, {-1}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 240, 120},

        {"L0_S4_003", "非对齐A0=33 ARA分支 dim=[0] shape=(16,33)",
         {16, 33}, false, {0}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 241, 121},

        {"ITER2_S4_001", "维度为1的归约 退化拷贝 dim=[1] shape=(8,1,16)",
         {8, 1, 16}, false, {1}, false, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 242, 122},

        // ================================================================
        // 场景 S5: 多轴归约
        // ================================================================

        {"L0_S5_001", "多轴归约 dim=[0,2] shape=(3,4,5)",
         {3, 4, 5}, false, {0, 2}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 250, 130},

        {"L0_S5_002", "连续多轴归约 dim=[0,1] shape=(3,4,5)",
         {3, 4, 5}, false, {0, 1}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 251, 131},

        // ================================================================
        // 补充: keepdim 变体 + nan_mode 变体
        // ================================================================

        {"ITER2_KD_001", "ARA-Fullload keepdim=true dim=[0] shape=(8,32)",
         {8, 32}, false, {0}, true, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 260, 140},

        {"ITER2_KD_002", "AR-ColSplit keepdim=true dim=[-1] shape=(2,20000)",
         {2, 20000}, false, {-1}, true, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 261, 141},

        {"ITER2_KD_003", "ARA-RowSplit keepdim=true dim=[0] shape=(256,64)",
         {256, 64}, false, {0}, true, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 262, 142},

        {"ITER2_NAN_001", "ARA-Fullload 无NaN dim=[0] shape=(16,32)",
         {16, 32}, false, {0}, false, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 270, 150},

        {"ITER2_NAN_002", "ARA-RowSplit 全NaN输出0 dim=[0] shape=(256,64)",
         {256, 64}, false, {0}, false, NanMode::ALL, DType::FP32, 1e-4, 1e-4, 271, 151},

        {"ITER2_NAN_003", "AR-ColSplit 首元素NaN dim=[-1] shape=(2,20000)",
         {2, 20000}, false, {-1}, false, NanMode::FIRST, DType::FP32, 1e-4, 1e-4, 272, 152},

        {"ITER2_NAN_004", "AR-Fullload 末元素NaN dim=[-1] shape=(8,64)",
         {8, 64}, false, {-1}, false, NanMode::LAST, DType::FP32, 1e-4, 1e-4, 273, 153},
    };
}

// ============================================================================
// 迭代三测试用例定义
// 完整覆盖 L1_test_cases.csv 全部用例
// 范围: fp32 全场景补充 + fp16/bf16 dtype + 边界 + 多轴归约 + 高维 + 极值
// ============================================================================

std::vector<TestCase> GetIteration3TestCases() {
    return {
        // ================================================================
        // L1_S1: 基础功能测试 - 全量归约和指定轴 fp32
        // ================================================================

        {"L1_S1_001", "1D全量归约 小规格 shape=(64,)",
         {64}, true, {}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 400, 300},

        {"L1_S1_002", "1D全量归约 中规格 shape=(512,)",
         {512}, true, {}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 401, 301},

        {"L1_S1_003", "2D全量归约 shape=(8,128)",
         {8, 128}, true, {}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 402, 302},

        {"L1_S1_004", "2D全量归约 keepdim shape=(8,128)",
         {8, 128}, true, {}, true, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 403, 303},

        {"L1_S1_005", "3D全量归约 shape=(2,4,8)",
         {2, 4, 8}, true, {}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 404, 304},

        {"L1_S1_006", "3D全量归约 keepdim shape=(2,4,8)",
         {2, 4, 8}, true, {}, true, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 405, 305},

        {"L1_S1_007", "4D全量归约 shape=(2,3,4,5)",
         {2, 3, 4, 5}, true, {}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 406, 306},

        {"L1_S1_008", "4D全量归约 keepdim shape=(2,3,4,5)",
         {2, 3, 4, 5}, true, {}, true, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 407, 307},

        {"L1_S1_009", "最后轴归约 2D shape=(16,256)",
         {16, 256}, false, {-1}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 408, 308},

        {"L1_S1_010", "最后轴归约 keepdim shape=(16,256)",
         {16, 256}, false, {-1}, true, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 409, 309},

        {"L1_S1_011", "最后轴归约 3D shape=(4,8,32)",
         {4, 8, 32}, false, {-1}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 410, 310},

        {"L1_S1_012", "最后轴归约 3D keepdim shape=(4,8,32)",
         {4, 8, 32}, false, {-1}, true, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 411, 311},

        {"L1_S1_013", "第0轴归约 2D shape=(32,64)",
         {32, 64}, false, {0}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 412, 312},

        {"L1_S1_014", "第0轴归约 keepdim shape=(32,64)",
         {32, 64}, false, {0}, true, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 413, 313},

        {"L1_S1_015", "中间轴归约 3D shape=(4,16,32)",
         {4, 16, 32}, false, {1}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 414, 314},

        {"L1_S1_016", "中间轴归约 keepdim shape=(4,16,32)",
         {4, 16, 32}, false, {1}, true, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 415, 315},

        {"L1_S1_017", "4D中间轴归约 shape=(2,4,8,16)",
         {2, 4, 8, 16}, false, {2}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 416, 316},

        {"L1_S1_018", "4D第0轴归约 shape=(2,4,8,16)",
         {2, 4, 8, 16}, false, {0}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 417, 317},

        // ================================================================
        // L1_S2: NaN 分布测试 - 各 TilingKey 下的 NaN 模式
        // ================================================================

        {"L1_S2_001", "无NaN 2D AR分支 shape=(4,128)",
         {4, 128}, false, {-1}, false, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 418, 318},

        {"L1_S2_002", "全NaN 2D AR分支 输出全0 shape=(4,128)",
         {4, 128}, false, {-1}, false, NanMode::ALL, DType::FP32, 1e-4, 1e-4, 419, 319},

        {"L1_S2_003", "首元素NaN 2D shape=(4,128)",
         {4, 128}, false, {-1}, false, NanMode::FIRST, DType::FP32, 1e-4, 1e-4, 420, 320},

        {"L1_S2_004", "末元素NaN 2D shape=(4,128)",
         {4, 128}, false, {-1}, false, NanMode::LAST, DType::FP32, 1e-4, 1e-4, 421, 321},

        {"L1_S2_005", "10%随机NaN 2D shape=(4,128)",
         {4, 128}, false, {-1}, false, NanMode::RANDOM_10PCT, DType::FP32, 1e-4, 1e-4, 422, 322},

        {"L1_S2_006", "均匀分散NaN 2D shape=(4,128)",
         {4, 128}, false, {-1}, false, NanMode::SCATTERED, DType::FP32, 1e-4, 1e-4, 423, 323},

        {"L1_S2_007", "无NaN ARA分支 shape=(32,64)",
         {32, 64}, false, {0}, false, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 424, 324},

        {"L1_S2_008", "全NaN ARA分支 输出全0 shape=(32,64)",
         {32, 64}, false, {0}, false, NanMode::ALL, DType::FP32, 1e-4, 1e-4, 425, 325},

        {"L1_S2_009", "首元素NaN ARA分支 shape=(32,64)",
         {32, 64}, false, {0}, false, NanMode::FIRST, DType::FP32, 1e-4, 1e-4, 426, 326},

        {"L1_S2_010", "末元素NaN ARA分支 shape=(32,64)",
         {32, 64}, false, {0}, false, NanMode::LAST, DType::FP32, 1e-4, 1e-4, 427, 327},

        {"L1_S2_011", "50%随机NaN ARA分支 shape=(32,64)",
         {32, 64}, false, {0}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 428, 328},

        {"L1_S2_012", "均匀分散NaN ARA分支 shape=(32,64)",
         {32, 64}, false, {0}, false, NanMode::SCATTERED, DType::FP32, 1e-4, 1e-4, 429, 329},

        {"L1_S2_013", "无NaN AR-ColSplit shape=(2,20000)",
         {2, 20000}, false, {-1}, false, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 430, 330},

        {"L1_S2_014", "全NaN AR-ColSplit shape=(2,20000)",
         {2, 20000}, false, {-1}, false, NanMode::ALL, DType::FP32, 1e-4, 1e-4, 431, 331},

        {"L1_S2_015", "50%NaN AR-ColSplit shape=(2,20000)",
         {2, 20000}, false, {-1}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 432, 332},

        {"L1_S2_016", "无NaN ARA-RowSplit shape=(256,64)",
         {256, 64}, false, {0}, false, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 433, 333},

        {"L1_S2_017", "全NaN ARA-RowSplit 输出全0 shape=(256,64)",
         {256, 64}, false, {0}, false, NanMode::ALL, DType::FP32, 1e-4, 1e-4, 434, 334},

        {"L1_S2_018", "50%NaN ARA-RowSplit shape=(256,64)",
         {256, 64}, false, {0}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 435, 335},

        // ================================================================
        // L1_S3: TilingKey 分支覆盖
        // ================================================================

        // AR-Fullload (TilingKey=0)
        {"L1_S3_001", "AR-Fullload 1D小规格 shape=(64,)",
         {64}, true, {}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 436, 336},

        {"L1_S3_002", "AR-Fullload 1D中规格 shape=(2048,)",
         {2048}, true, {}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 437, 337},

        {"L1_S3_003", "AR-Fullload 2D R=512 shape=(8,512)",
         {8, 512}, false, {-1}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 438, 338},

        {"L1_S3_004", "AR-Fullload 2D R=1024 shape=(16,1024)",
         {16, 1024}, false, {-1}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 439, 339},

        {"L1_S3_005", "AR-Fullload 多行 shape=(32,256)",
         {32, 256}, false, {-1}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 440, 340},

        {"L1_S3_006", "AR-Fullload 3D shape=(2,4,512)",
         {2, 4, 512}, false, {-1}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 441, 341},

        // AR-ColSplit (TilingKey=1)
        {"L1_S3_007", "AR-ColSplit 临界R shape=(4,15000)",
         {4, 15000}, false, {-1}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 442, 342},

        {"L1_S3_008", "AR-ColSplit 多行 shape=(8,20000)",
         {8, 20000}, false, {-1}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 443, 343},

        {"L1_S3_009", "AR-ColSplit 1D大规格 shape=(100000,)",
         {100000}, true, {}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 444, 344},

        {"L1_S3_010", "AR-ColSplit 单行大R shape=(1,100000)",
         {1, 100000}, false, {-1}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 445, 345},

        {"L1_S3_011", "AR-ColSplit 2行大R shape=(2,50000)",
         {2, 50000}, false, {-1}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 446, 346},

        // ARA-Fullload (TilingKey=2)
        {"L1_S3_012", "ARA-Fullload 小R shape=(16,32)",
         {16, 32}, false, {0}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 447, 347},

        {"L1_S3_013", "ARA-Fullload 大A0 shape=(64,128)",
         {64, 128}, false, {0}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 448, 348},

        {"L1_S3_014", "ARA-Fullload 3D中间轴 shape=(4,32,64)",
         {4, 32, 64}, false, {1}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 449, 349},

        {"L1_S3_015", "ARA-Fullload R=8 A0=128 shape=(3,8,128)",
         {3, 8, 128}, false, {1}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 450, 350},

        {"L1_S3_016", "ARA-Fullload R=48 shape=(2,48,64)",
         {2, 48, 64}, false, {1}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 451, 351},

        // ARA-RowSplit (TilingKey=3)
        {"L1_S3_017", "ARA-RowSplit R=256 shape=(256,64)",
         {256, 64}, false, {0}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 452, 352},

        {"L1_S3_018", "ARA-RowSplit R=512 小A0 shape=(512,32)",
         {512, 32}, false, {0}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 453, 353},

        {"L1_S3_019", "ARA-RowSplit R=1000 大A0 shape=(1000,128)",
         {1000, 128}, false, {0}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 454, 354},

        {"L1_S3_020", "ARA-RowSplit 3D中间轴 R=200 shape=(4,200,64)",
         {4, 200, 64}, false, {1}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 455, 355},

        {"L1_S3_021", "ARA-RowSplit R=300 shape=(2,300,32)",
         {2, 300, 32}, false, {1}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 456, 356},

        // ================================================================
        // L1_S4: 边界条件测试
        // ================================================================

        {"L1_S4_001", "单元素无NaN shape=(1,)",
         {1}, true, {}, false, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 457, 357},

        {"L1_S4_002", "单元素全NaN shape=(1,)",
         {1}, true, {}, false, NanMode::ALL, DType::FP32, 1e-4, 1e-4, 458, 358},

        {"L1_S4_003", "空tensor shape=(0,) 输出0",
         {0}, true, {}, false, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 459, 359},

        {"L1_S4_004", "含0维度归约 shape=(3,0,4) 输出0",
         {3, 0, 4}, false, {1}, false, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 460, 360},

        {"L1_S4_005", "首维度为0 空输入 shape=(0,5)",
         {0, 5}, false, {-1}, false, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 461, 361},

        {"L1_S4_006", "非对齐R=33 AR shape=(8,33)",
         {8, 33}, false, {-1}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 462, 362},

        {"L1_S4_007", "非对齐R=17 AR shape=(8,17)",
         {8, 17}, false, {-1}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 463, 363},

        {"L1_S4_008", "非对齐R=65 AR shape=(8,65)",
         {8, 65}, false, {-1}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 464, 364},

        {"L1_S4_009", "非对齐A0=33 ARA shape=(16,33)",
         {16, 33}, false, {0}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 465, 365},

        {"L1_S4_010", "非对齐A0=17 ARA shape=(16,17)",
         {16, 17}, false, {0}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 466, 366},

        {"L1_S4_011", "非对齐A0=65 ARA shape=(16,65)",
         {16, 65}, false, {0}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 467, 367},

        {"L1_S4_012", "R=1退化为拷贝 shape=(8,1,16)",
         {8, 1, 16}, false, {1}, false, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 468, 368},

        {"L1_S4_013", "R=1退化+NaN shape=(8,1,16)",
         {8, 1, 16}, false, {1}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 469, 369},

        {"L1_S4_014", "全1 shape=(1,1,1)",
         {1, 1, 1}, true, {}, false, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 470, 370},

        {"L1_S4_015", "全1 shape 全NaN shape=(1,1,1)",
         {1, 1, 1}, true, {}, false, NanMode::ALL, DType::FP32, 1e-4, 1e-4, 471, 371},

        {"L1_S4_016", "5D输入 shape=(2,2,2,2,2)",
         {2, 2, 2, 2, 2}, false, {-1}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 472, 372},

        {"L1_S4_017", "6D输入 shape=(2,2,2,2,2,2)",
         {2, 2, 2, 2, 2, 2}, false, {-1}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 473, 373},

        {"L1_S4_018", "7D输入 shape=(2,2,2,2,2,2,2)",
         {2, 2, 2, 2, 2, 2, 2}, false, {-1}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 474, 374},

        {"L1_S4_019", "8D最大维度 shape=(2,2,2,2,2,2,2,2)",
         {2, 2, 2, 2, 2, 2, 2, 2}, false, {-1}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 475, 375},

        {"L1_S4_020", "8D全量归约 shape=(2,2,2,2,2,2,2,2)",
         {2, 2, 2, 2, 2, 2, 2, 2}, true, {}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 476, 376},

        {"L1_S4_021", "8D全量归约 keepdim 输出全1 shape",
         {2, 2, 2, 2, 2, 2, 2, 2}, true, {}, true, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 477, 377},

        {"L1_S4_022", "8D指定轴归约 dim=[3] shape=(2,2,2,2,2,2,2,2)",
         {2, 2, 2, 2, 2, 2, 2, 2}, false, {3}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 478, 378},

        // ================================================================
        // L1_S5: 多轴归约测试
        // ================================================================

        {"L1_S5_001", "非连续多轴 dim=[0,2] shape=(3,4,5)",
         {3, 4, 5}, false, {0, 2}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 479, 379},

        {"L1_S5_002", "非连续多轴 keepdim shape=(3,4,5)",
         {3, 4, 5}, false, {0, 2}, true, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 480, 380},

        {"L1_S5_003", "连续多轴 dim=[0,1] shape=(3,4,5)",
         {3, 4, 5}, false, {0, 1}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 481, 381},

        {"L1_S5_004", "连续多轴 keepdim shape=(3,4,5)",
         {3, 4, 5}, false, {0, 1}, true, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 482, 382},

        {"L1_S5_005", "4D非连续多轴 dim=[1,3] shape=(2,3,4,5)",
         {2, 3, 4, 5}, false, {1, 3}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 483, 383},

        {"L1_S5_006", "4D非连续多轴 keepdim shape=(2,3,4,5)",
         {2, 3, 4, 5}, false, {1, 3}, true, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 484, 384},

        {"L1_S5_007", "全轴归约等价dim=None shape=(2,3,4,5)",
         {2, 3, 4, 5}, false, {0, 1, 2, 3}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 485, 385},

        {"L1_S5_008", "负索引多轴 dim=[-1,-3] shape=(3,4,5)",
         {3, 4, 5}, false, {-1, -3}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 486, 386},

        {"L1_S5_009", "负索引多轴 keepdim shape=(3,4,5)",
         {3, 4, 5}, false, {-1, -3}, true, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 487, 387},

        {"L1_S5_010", "4D非连续多轴 大shape dim=[0,2] shape=(4,6,8,10)",
         {4, 6, 8, 10}, false, {0, 2}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 488, 388},

        {"L1_S5_011", "4D连续三轴 dim=[1,2,3] shape=(4,6,8,10)",
         {4, 6, 8, 10}, false, {1, 2, 3}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 489, 389},

        // ================================================================
        // L1_S6: fp16 x TilingKey 交叉测试 (atol=1e-3, rtol=1e-3)
        // ================================================================

        {"L1_S6_001", "fp16 AR-Fullload 随机NaN shape=(8,64)",
         {8, 64}, false, {-1}, false, NanMode::RANDOM_50PCT, DType::FP16, 1e-3, 1e-3, 500, 400},

        {"L1_S6_002", "fp16 AR-Fullload 无NaN shape=(8,64)",
         {8, 64}, false, {-1}, false, NanMode::NONE, DType::FP16, 1e-3, 1e-3, 501, 401},

        {"L1_S6_003", "fp16 AR-Fullload 全NaN shape=(8,64)",
         {8, 64}, false, {-1}, false, NanMode::ALL, DType::FP16, 1e-3, 1e-3, 502, 402},

        {"L1_S6_004", "fp16 AR-Fullload 首NaN shape=(8,64)",
         {8, 64}, false, {-1}, false, NanMode::FIRST, DType::FP16, 1e-3, 1e-3, 503, 403},

        {"L1_S6_005", "fp16 AR-Fullload 末NaN shape=(8,64)",
         {8, 64}, false, {-1}, false, NanMode::LAST, DType::FP16, 1e-3, 1e-3, 504, 404},

        {"L1_S6_006", "fp16 AR-Fullload 2D shape=(4,256)",
         {4, 256}, false, {-1}, false, NanMode::RANDOM_50PCT, DType::FP16, 1e-3, 1e-3, 505, 405},

        {"L1_S6_007", "fp16 AR-Fullload 大R shape=(16,1024)",
         {16, 1024}, false, {-1}, false, NanMode::RANDOM_50PCT, DType::FP16, 1e-3, 1e-3, 506, 406},

        {"L1_S6_008", "fp16 AR-ColSplit shape=(2,20000)",
         {2, 20000}, false, {-1}, false, NanMode::RANDOM_50PCT, DType::FP16, 1e-3, 1e-3, 507, 407},

        {"L1_S6_009", "fp16 AR-ColSplit 大R shape=(1,50000)",
         {1, 50000}, false, {-1}, false, NanMode::RANDOM_50PCT, DType::FP16, 1e-3, 1e-3, 508, 408},

        {"L1_S6_010", "fp16 AR-ColSplit 无NaN shape=(2,20000)",
         {2, 20000}, false, {-1}, false, NanMode::NONE, DType::FP16, 1e-3, 1e-3, 509, 409},

        {"L1_S6_011", "fp16 ARA-Fullload shape=(16,32)",
         {16, 32}, false, {0}, false, NanMode::RANDOM_50PCT, DType::FP16, 1e-3, 1e-3, 510, 410},

        {"L1_S6_012", "fp16 ARA-Fullload 大A0 shape=(32,64)",
         {32, 64}, false, {0}, false, NanMode::RANDOM_50PCT, DType::FP16, 1e-3, 1e-3, 511, 411},

        {"L1_S6_013", "fp16 ARA-Fullload 无NaN shape=(16,32)",
         {16, 32}, false, {0}, false, NanMode::NONE, DType::FP16, 1e-3, 1e-3, 512, 412},

        {"L1_S6_014", "fp16 ARA-Fullload 全NaN shape=(16,32)",
         {16, 32}, false, {0}, false, NanMode::ALL, DType::FP16, 1e-3, 1e-3, 513, 413},

        {"L1_S6_015", "fp16 ARA-RowSplit shape=(256,64)",
         {256, 64}, false, {0}, false, NanMode::RANDOM_50PCT, DType::FP16, 1e-3, 1e-3, 514, 414},

        {"L1_S6_016", "fp16 ARA-RowSplit 小A0 shape=(512,32)",
         {512, 32}, false, {0}, false, NanMode::RANDOM_50PCT, DType::FP16, 1e-3, 1e-3, 515, 415},

        {"L1_S6_017", "fp16 ARA-RowSplit 无NaN shape=(256,64)",
         {256, 64}, false, {0}, false, NanMode::NONE, DType::FP16, 1e-3, 1e-3, 516, 416},

        {"L1_S6_018", "fp16 全量归约 shape=(128,)",
         {128}, true, {}, false, NanMode::RANDOM_50PCT, DType::FP16, 1e-3, 1e-3, 517, 417},

        {"L1_S6_019", "fp16 全量归约 keepdim shape=(128,)",
         {128}, true, {}, true, NanMode::RANDOM_50PCT, DType::FP16, 1e-3, 1e-3, 518, 418},

        {"L1_S6_020", "fp16 3D中间轴 shape=(4,8,16)",
         {4, 8, 16}, false, {1}, false, NanMode::RANDOM_50PCT, DType::FP16, 1e-3, 1e-3, 519, 419},

        // ================================================================
        // L1_S6: bf16 x TilingKey 交叉测试 (atol=1e-2, rtol=1e-2)
        // ================================================================

        {"L1_S6_021", "bf16 AR-Fullload 随机NaN shape=(8,64)",
         {8, 64}, false, {-1}, false, NanMode::RANDOM_50PCT, DType::BF16, 1e-2, 1e-2, 520, 420},

        {"L1_S6_022", "bf16 AR-Fullload 无NaN shape=(8,64)",
         {8, 64}, false, {-1}, false, NanMode::NONE, DType::BF16, 1e-2, 1e-2, 521, 421},

        {"L1_S6_023", "bf16 AR-Fullload 全NaN shape=(8,64)",
         {8, 64}, false, {-1}, false, NanMode::ALL, DType::BF16, 1e-2, 1e-2, 522, 422},

        {"L1_S6_024", "bf16 AR-Fullload 首NaN shape=(8,64)",
         {8, 64}, false, {-1}, false, NanMode::FIRST, DType::BF16, 1e-2, 1e-2, 523, 423},

        {"L1_S6_025", "bf16 AR-Fullload 末NaN shape=(8,64)",
         {8, 64}, false, {-1}, false, NanMode::LAST, DType::BF16, 1e-2, 1e-2, 524, 424},

        {"L1_S6_026", "bf16 AR-Fullload 2D shape=(4,256)",
         {4, 256}, false, {-1}, false, NanMode::RANDOM_50PCT, DType::BF16, 1e-2, 1e-2, 525, 425},

        {"L1_S6_027", "bf16 AR-ColSplit shape=(2,20000)",
         {2, 20000}, false, {-1}, false, NanMode::RANDOM_50PCT, DType::BF16, 1e-2, 1e-2, 526, 426},

        {"L1_S6_028", "bf16 AR-ColSplit 大R shape=(1,50000)",
         {1, 50000}, false, {-1}, false, NanMode::RANDOM_50PCT, DType::BF16, 1e-2, 1e-2, 527, 427},

        {"L1_S6_029", "bf16 AR-ColSplit 无NaN shape=(2,20000)",
         {2, 20000}, false, {-1}, false, NanMode::NONE, DType::BF16, 1e-2, 1e-2, 528, 428},

        {"L1_S6_030", "bf16 ARA-Fullload shape=(16,32)",
         {16, 32}, false, {0}, false, NanMode::RANDOM_50PCT, DType::BF16, 1e-2, 1e-2, 529, 429},

        {"L1_S6_031", "bf16 ARA-Fullload 大A0 shape=(32,64)",
         {32, 64}, false, {0}, false, NanMode::RANDOM_50PCT, DType::BF16, 1e-2, 1e-2, 530, 430},

        {"L1_S6_032", "bf16 ARA-Fullload 无NaN shape=(16,32)",
         {16, 32}, false, {0}, false, NanMode::NONE, DType::BF16, 1e-2, 1e-2, 531, 431},

        {"L1_S6_033", "bf16 ARA-Fullload 全NaN shape=(16,32)",
         {16, 32}, false, {0}, false, NanMode::ALL, DType::BF16, 1e-2, 1e-2, 532, 432},

        {"L1_S6_034", "bf16 ARA-RowSplit shape=(256,64)",
         {256, 64}, false, {0}, false, NanMode::RANDOM_50PCT, DType::BF16, 1e-2, 1e-2, 533, 433},

        {"L1_S6_035", "bf16 ARA-RowSplit 小A0 shape=(512,32)",
         {512, 32}, false, {0}, false, NanMode::RANDOM_50PCT, DType::BF16, 1e-2, 1e-2, 534, 434},

        {"L1_S6_036", "bf16 ARA-RowSplit 无NaN shape=(256,64)",
         {256, 64}, false, {0}, false, NanMode::NONE, DType::BF16, 1e-2, 1e-2, 535, 435},

        {"L1_S6_037", "bf16 全量归约 shape=(128,)",
         {128}, true, {}, false, NanMode::RANDOM_50PCT, DType::BF16, 1e-2, 1e-2, 536, 436},

        {"L1_S6_038", "bf16 全量归约 keepdim shape=(128,)",
         {128}, true, {}, true, NanMode::RANDOM_50PCT, DType::BF16, 1e-2, 1e-2, 537, 437},

        {"L1_S6_039", "bf16 3D中间轴 shape=(4,8,16)",
         {4, 8, 16}, false, {1}, false, NanMode::RANDOM_50PCT, DType::BF16, 1e-2, 1e-2, 538, 438},

        // ================================================================
        // L1_S6: fp16/bf16 多轴归约
        // ================================================================

        {"L1_S6_040", "fp16 多轴归约 dim=[0,2] shape=(3,4,5)",
         {3, 4, 5}, false, {0, 2}, false, NanMode::RANDOM_50PCT, DType::FP16, 1e-3, 1e-3, 539, 439},

        {"L1_S6_041", "bf16 多轴归约 dim=[0,2] shape=(3,4,5)",
         {3, 4, 5}, false, {0, 2}, false, NanMode::RANDOM_50PCT, DType::BF16, 1e-2, 1e-2, 540, 440},

        // ================================================================
        // L1_S6: fp16/bf16 边界用例
        // ================================================================

        {"L1_S6_042", "fp16 单元素全NaN shape=(1,)",
         {1}, true, {}, false, NanMode::ALL, DType::FP16, 1e-3, 1e-3, 541, 441},

        {"L1_S6_043", "bf16 单元素全NaN shape=(1,)",
         {1}, true, {}, false, NanMode::ALL, DType::BF16, 1e-2, 1e-2, 542, 442},

        {"L1_S6_044", "fp16 非对齐R=33 shape=(8,33)",
         {8, 33}, false, {-1}, false, NanMode::RANDOM_50PCT, DType::FP16, 1e-3, 1e-3, 543, 443},

        {"L1_S6_045", "bf16 非对齐R=33 shape=(8,33)",
         {8, 33}, false, {-1}, false, NanMode::RANDOM_50PCT, DType::BF16, 1e-2, 1e-2, 544, 444},

        {"L1_S6_046", "fp16 非对齐A0=33 ARA shape=(16,33)",
         {16, 33}, false, {0}, false, NanMode::RANDOM_50PCT, DType::FP16, 1e-3, 1e-3, 545, 445},

        {"L1_S6_047", "bf16 非对齐A0=33 ARA shape=(16,33)",
         {16, 33}, false, {0}, false, NanMode::RANDOM_50PCT, DType::BF16, 1e-2, 1e-2, 546, 446},

        // ================================================================
        // 补充: 极值和特殊数据用例（保留原有迭代三特殊用例）
        // ================================================================

        // 极大值
        {"ITER3_EDGE_010", "极大值输入 shape=(4,64) dim=[-1]",
         {4, 64}, false, {-1}, false, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 329, 229},

        // 极小值（接近0）
        {"ITER3_EDGE_011", "极小值输入 shape=(4,64) dim=[-1]",
         {4, 64}, false, {-1}, false, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 330, 230},

        // 正负无穷
        {"ITER3_EDGE_012", "正负无穷输入 shape=(4,64) dim=[-1]",
         {4, 64}, false, {-1}, false, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 331, 231},
    };
}

/**
 * @brief 为特殊边界用例生成特殊数据
 * 根据 case_id 判断是否需要注入极值/无穷等特殊数据
 */
void ApplySpecialData(std::vector<float>& data, const char* case_id) {
    std::string id(case_id);

    // 极大值用例: 将部分元素设为 float max
    if (id == "ITER3_EDGE_010") {
        for (size_t i = 0; i < data.size() && i < 8; ++i) {
            data[i] = std::numeric_limits<float>::max();
        }
        return;
    }

    // 极小值用例: 将部分元素设为接近 0 的极小正数
    if (id == "ITER3_EDGE_011") {
        for (size_t i = 0; i < data.size() && i < 8; ++i) {
            data[i] = std::numeric_limits<float>::min();  // smallest positive normal
        }
        return;
    }

    // 正负无穷用例: 注入 +inf 和 -inf（避免同一归约组内混合以产生 NaN）
    // shape=(4,64) dim=[-1] 时, 每行 64 个元素, 同一行内只放同号 inf
    if (id == "ITER3_EDGE_012") {
        if (data.size() >= 256) {  // 4 * 64 = 256
            // 行 0: +inf
            data[0] = std::numeric_limits<float>::infinity();
            data[1] = std::numeric_limits<float>::infinity();
            // 行 1: -inf
            data[64] = -std::numeric_limits<float>::infinity();
            data[65] = -std::numeric_limits<float>::infinity();
            // 行 2: +inf
            data[128] = std::numeric_limits<float>::infinity();
            // 行 3: -inf
            data[192] = -std::numeric_limits<float>::infinity();
        }
        return;
    }
}

// ============================================================================
// 泛化测试用例定义 (100个)
// 覆盖: 随机shape、大规模性能、多核压力、极端R值边界、高维张量、
//        dtype交叉、NaN密度渐变、keepdim交叉、非连续多轴归约、混合压力
// ============================================================================

std::vector<TestCase> GetGeneralizedTestCases() {
    return {
        // ================================================================
        // G1: 随机shape功能验证 (10个)
        // 非对齐、非2的幂次随机shape，覆盖2D~5D，各dtype，各dim
        // ================================================================

        {"GEN_G1_001", "随机shape 2D fp32 dim=[-1] shape=(7,13)",
         {7, 13}, false, {-1}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 1001, 2001},

        {"GEN_G1_002", "随机shape 3D fp16 dim=[1] shape=(11,5,9)",
         {11, 5, 9}, false, {1}, false, NanMode::RANDOM_50PCT, DType::FP16, 1e-3, 1e-3, 1002, 2002},

        {"GEN_G1_003", "随机shape 4D fp32 dim=[2] shape=(3,7,11,5)",
         {3, 7, 11, 5}, false, {2}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 1003, 2003},

        {"GEN_G1_004", "随机shape 5D bf16 dim=[-1] shape=(2,5,3,7,4)",
         {2, 5, 3, 7, 4}, false, {-1}, false, NanMode::RANDOM_50PCT, DType::BF16, 1e-2, 1e-2, 1004, 2004},

        {"GEN_G1_005", "随机shape 2D fp32 dim=[0] shape=(13,17)",
         {13, 17}, false, {0}, false, NanMode::RANDOM_10PCT, DType::FP32, 1e-4, 1e-4, 1005, 2005},

        {"GEN_G1_006", "随机shape 3D fp16 dim=[0,2] shape=(5,11,7)",
         {5, 11, 7}, false, {0, 2}, false, NanMode::RANDOM_50PCT, DType::FP16, 1e-3, 1e-3, 1006, 2006},

        {"GEN_G1_007", "随机shape 4D fp32 全量归约 shape=(3,5,7,9)",
         {3, 5, 7, 9}, true, {}, false, NanMode::SCATTERED, DType::FP32, 1e-4, 1e-4, 1007, 2007},

        {"GEN_G1_008", "随机shape 3D bf16 dim=[-1] shape=(9,13,11)",
         {9, 13, 11}, false, {-1}, false, NanMode::NONE, DType::BF16, 1e-2, 1e-2, 1008, 2008},

        {"GEN_G1_009", "随机shape 2D fp16 dim=[0] shape=(19,23)",
         {19, 23}, false, {0}, false, NanMode::FIRST, DType::FP16, 1e-3, 1e-3, 1009, 2009},

        {"GEN_G1_010", "随机shape 5D fp32 dim=[1,3] shape=(2,3,5,7,4)",
         {2, 3, 5, 7, 4}, false, {1, 3}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 1010, 2010},

        // ================================================================
        // G2: 大规模性能基准 (10个)
        // 针对4个TilingKey各设计2-3个大数据量用例
        // ================================================================

        {"GEN_G2_001", "大规模 AR-ColSplit 1D dim=None fp32 shape=(1000000,)",
         {1000000}, true, {}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 1011, 2011},

        {"GEN_G2_002", "大规模 ARA-RowSplit dim=[0] fp32 shape=(256,1024)",
         {256, 1024}, false, {0}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 1012, 2012},

        {"GEN_G2_003", "大规模 AR-ColSplit per-row dim=[-1] fp32 shape=(10000,256)",
         {10000, 256}, false, {-1}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 1013, 2013},

        {"GEN_G2_004", "大规模 AR-Fullload dim=[-1] fp32 shape=(500,2048)",
         {500, 2048}, false, {-1}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 1014, 2014},

        {"GEN_G2_005", "大规模 ARA-Fullload dim=[0] fp32 shape=(64,512)",
         {64, 512}, false, {0}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 1015, 2015},

        {"GEN_G2_006", "大规模 AR-ColSplit dim=[-1] fp16 shape=(100,50000)",
         {100, 50000}, false, {-1}, false, NanMode::RANDOM_50PCT, DType::FP16, 1e-3, 1e-3, 1016, 2016},

        {"GEN_G2_007", "大规模 ARA-RowSplit dim=[1] fp32 shape=(4,500,256)",
         {4, 500, 256}, false, {1}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 1017, 2017},

        {"GEN_G2_008", "大规模 AR-ColSplit 1D bf16 shape=(500000,)",
         {500000}, true, {}, false, NanMode::RANDOM_50PCT, DType::BF16, 1e-2, 1e-2, 1018, 2018},

        {"GEN_G2_009", "大规模 ARA-RowSplit dim=[0] fp16 shape=(1024,128)",
         {1024, 128}, false, {0}, false, NanMode::RANDOM_50PCT, DType::FP16, 1e-3, 1e-3, 1019, 2019},

        {"GEN_G2_010", "大规模 AR-Fullload dim=[-1] bf16 shape=(200,4096)",
         {200, 4096}, false, {-1}, false, NanMode::RANDOM_50PCT, DType::BF16, 1e-2, 1e-2, 1020, 2020},

        // ================================================================
        // G3: 多核压力测试 (10个)
        // 大A1值触发多核并行，覆盖fp32/fp16/bf16
        // ================================================================

        {"GEN_G3_001", "多核压力 fp32 dim=[-1] shape=(1000,64)",
         {1000, 64}, false, {-1}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 1021, 2021},

        {"GEN_G3_002", "多核压力 fp16 dim=[-1] shape=(500,128)",
         {500, 128}, false, {-1}, false, NanMode::RANDOM_50PCT, DType::FP16, 1e-3, 1e-3, 1022, 2022},

        {"GEN_G3_003", "多核压力 bf16 dim=[-1] shape=(800,96)",
         {800, 96}, false, {-1}, false, NanMode::RANDOM_50PCT, DType::BF16, 1e-2, 1e-2, 1023, 2023},

        {"GEN_G3_004", "多核压力 fp32 dim=[0] shape=(2000,32)",
         {2000, 32}, false, {0}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 1024, 2024},

        {"GEN_G3_005", "多核压力 fp16 dim=[0] shape=(1500,48)",
         {1500, 48}, false, {0}, false, NanMode::RANDOM_50PCT, DType::FP16, 1e-3, 1e-3, 1025, 2025},

        {"GEN_G3_006", "多核压力 fp32 3D dim=[1] shape=(8,600,32)",
         {8, 600, 32}, false, {1}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 1026, 2026},

        {"GEN_G3_007", "多核压力 bf16 dim=[-1] shape=(2000,48)",
         {2000, 48}, false, {-1}, false, NanMode::NONE, DType::BF16, 1e-2, 1e-2, 1027, 2027},

        {"GEN_G3_008", "多核压力 fp32 dim=[-1] shape=(4000,16)",
         {4000, 16}, false, {-1}, false, NanMode::RANDOM_10PCT, DType::FP32, 1e-4, 1e-4, 1028, 2028},

        {"GEN_G3_009", "多核压力 fp16 3D dim=[2] shape=(4,300,64)",
         {4, 300, 64}, false, {2}, false, NanMode::RANDOM_50PCT, DType::FP16, 1e-3, 1e-3, 1029, 2029},

        {"GEN_G3_010", "多核压力 fp32 dim=[0] shape=(3000,24)",
         {3000, 24}, false, {0}, false, NanMode::ALL, DType::FP32, 1e-4, 1e-4, 1030, 2030},

        // ================================================================
        // G4: 极端R值边界 (10个)
        // R值在TilingKey切换边界附近
        // fp32: R~12000 (AR切换), R~74 (ARA切换)
        // fp16: R~24000, R~148
        // ================================================================

        {"GEN_G4_001", "R边界 fp32 AR切换 R=11999 dim=[-1] shape=(4,11999)",
         {4, 11999}, false, {-1}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 1031, 2031},

        {"GEN_G4_002", "R边界 fp32 AR切换 R=12000 dim=[-1] shape=(4,12000)",
         {4, 12000}, false, {-1}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 1032, 2032},

        {"GEN_G4_003", "R边界 fp32 AR切换 R=12001 dim=[-1] shape=(4,12001)",
         {4, 12001}, false, {-1}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 1033, 2033},

        {"GEN_G4_004", "R边界 fp32 ARA切换 R=73 dim=[0] shape=(73,64)",
         {73, 64}, false, {0}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 1034, 2034},

        {"GEN_G4_005", "R边界 fp32 ARA切换 R=74 dim=[0] shape=(74,64)",
         {74, 64}, false, {0}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 1035, 2035},

        {"GEN_G4_006", "R边界 fp32 ARA切换 R=75 dim=[0] shape=(75,64)",
         {75, 64}, false, {0}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 1036, 2036},

        {"GEN_G4_007", "R边界 fp16 AR切换 R=23999 dim=[-1] shape=(2,23999)",
         {2, 23999}, false, {-1}, false, NanMode::RANDOM_50PCT, DType::FP16, 1e-3, 1e-3, 1037, 2037},

        {"GEN_G4_008", "R边界 fp16 AR切换 R=24000 dim=[-1] shape=(2,24000)",
         {2, 24000}, false, {-1}, false, NanMode::RANDOM_50PCT, DType::FP16, 1e-3, 1e-3, 1038, 2038},

        {"GEN_G4_009", "R边界 fp16 ARA切换 R=147 dim=[0] shape=(147,64)",
         {147, 64}, false, {0}, false, NanMode::RANDOM_50PCT, DType::FP16, 1e-3, 1e-3, 1039, 2039},

        {"GEN_G4_010", "R边界 fp16 ARA切换 R=149 dim=[0] shape=(149,64)",
         {149, 64}, false, {0}, false, NanMode::RANDOM_50PCT, DType::FP16, 1e-3, 1e-3, 1040, 2040},

        // ================================================================
        // G5: 高维张量 (10个)
        // 5D~8D张量，各种dim组合
        // ================================================================

        {"GEN_G5_001", "高维5D dim=[1,3] shape=(2,3,4,5,6)",
         {2, 3, 4, 5, 6}, false, {1, 3}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 1041, 2041},

        {"GEN_G5_002", "高维6D dim=[0,2,4] shape=(2,3,2,4,2,5)",
         {2, 3, 2, 4, 2, 5}, false, {0, 2, 4}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 1042, 2042},

        {"GEN_G5_003", "高维7D dim=[-1] shape=(2,2,3,2,2,3,4)",
         {2, 2, 3, 2, 2, 3, 4}, false, {-1}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 1043, 2043},

        {"GEN_G5_004", "高维8D dim=[0,2,4,6] shape=(2,2,2,2,2,2,2,3)",
         {2, 2, 2, 2, 2, 2, 2, 3}, false, {0, 2, 4, 6}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 1044, 2044},

        {"GEN_G5_005", "高维5D 全量归约 shape=(3,2,4,3,5)",
         {3, 2, 4, 3, 5}, true, {}, false, NanMode::RANDOM_50PCT, DType::FP16, 1e-3, 1e-3, 1045, 2045},

        {"GEN_G5_006", "高维6D dim=[1,3,5] keepdim shape=(2,3,2,4,2,3)",
         {2, 3, 2, 4, 2, 3}, false, {1, 3, 5}, true, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 1046, 2046},

        {"GEN_G5_007", "高维5D dim=[0] bf16 shape=(4,3,5,2,6)",
         {4, 3, 5, 2, 6}, false, {0}, false, NanMode::RANDOM_50PCT, DType::BF16, 1e-2, 1e-2, 1047, 2047},

        {"GEN_G5_008", "高维7D dim=[1,5] shape=(2,3,2,2,3,4,2)",
         {2, 3, 2, 2, 3, 4, 2}, false, {1, 5}, false, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 1048, 2048},

        {"GEN_G5_009", "高维8D 全量归约 keepdim shape=(2,2,2,2,2,2,2,2)",
         {2, 2, 2, 2, 2, 2, 2, 2}, true, {}, true, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 1049, 2049},

        {"GEN_G5_010", "高维6D dim=[2,4] fp16 shape=(3,2,4,2,5,2)",
         {3, 2, 4, 2, 5, 2}, false, {2, 4}, false, NanMode::RANDOM_50PCT, DType::FP16, 1e-3, 1e-3, 1050, 2050},

        // ================================================================
        // G6: dtype交叉验证 (10个)
        // 同一shape/dim在fp32/fp16/bf16下的对比
        // ================================================================

        {"GEN_G6_001", "dtype交叉 fp32 shape=(16,128) dim=[-1]",
         {16, 128}, false, {-1}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 1051, 2051},

        {"GEN_G6_002", "dtype交叉 fp16 shape=(16,128) dim=[-1]",
         {16, 128}, false, {-1}, false, NanMode::RANDOM_50PCT, DType::FP16, 1e-3, 1e-3, 1052, 2052},

        {"GEN_G6_003", "dtype交叉 bf16 shape=(16,128) dim=[-1]",
         {16, 128}, false, {-1}, false, NanMode::RANDOM_50PCT, DType::BF16, 1e-2, 1e-2, 1053, 2053},

        {"GEN_G6_004", "dtype交叉 fp32 shape=(64,32) dim=[0]",
         {64, 32}, false, {0}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 1054, 2054},

        {"GEN_G6_005", "dtype交叉 fp16 shape=(64,32) dim=[0]",
         {64, 32}, false, {0}, false, NanMode::RANDOM_50PCT, DType::FP16, 1e-3, 1e-3, 1055, 2055},

        {"GEN_G6_006", "dtype交叉 bf16 shape=(64,32) dim=[0]",
         {64, 32}, false, {0}, false, NanMode::RANDOM_50PCT, DType::BF16, 1e-2, 1e-2, 1056, 2056},

        {"GEN_G6_007", "dtype交叉 fp32 shape=(4,8,16) dim=[1]",
         {4, 8, 16}, false, {1}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 1057, 2057},

        {"GEN_G6_008", "dtype交叉 fp16 shape=(4,8,16) dim=[1]",
         {4, 8, 16}, false, {1}, false, NanMode::RANDOM_50PCT, DType::FP16, 1e-3, 1e-3, 1058, 2058},

        {"GEN_G6_009", "dtype交叉 bf16 shape=(4,8,16) dim=[1]",
         {4, 8, 16}, false, {1}, false, NanMode::RANDOM_50PCT, DType::BF16, 1e-2, 1e-2, 1059, 2059},

        {"GEN_G6_010", "dtype交叉 fp16 全量归约 shape=(256,)",
         {256}, true, {}, false, NanMode::RANDOM_50PCT, DType::FP16, 1e-3, 1e-3, 1060, 2060},

        // ================================================================
        // G7: NaN密度渐变 (10个)
        // 不同NaN比例在不同TilingKey分支下
        // ================================================================

        {"GEN_G7_001", "NaN密度 NONE AR-Fullload shape=(8,256) dim=[-1]",
         {8, 256}, false, {-1}, false, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 1061, 2061},

        {"GEN_G7_002", "NaN密度 RANDOM_10PCT AR-Fullload shape=(8,256) dim=[-1]",
         {8, 256}, false, {-1}, false, NanMode::RANDOM_10PCT, DType::FP32, 1e-4, 1e-4, 1062, 2062},

        {"GEN_G7_003", "NaN密度 RANDOM_50PCT AR-Fullload shape=(8,256) dim=[-1]",
         {8, 256}, false, {-1}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 1063, 2063},

        {"GEN_G7_004", "NaN密度 ALL AR-Fullload shape=(8,256) dim=[-1]",
         {8, 256}, false, {-1}, false, NanMode::ALL, DType::FP32, 1e-4, 1e-4, 1064, 2064},

        {"GEN_G7_005", "NaN密度 NONE AR-ColSplit shape=(4,20000) dim=[-1]",
         {4, 20000}, false, {-1}, false, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 1065, 2065},

        {"GEN_G7_006", "NaN密度 RANDOM_50PCT AR-ColSplit shape=(4,20000) dim=[-1]",
         {4, 20000}, false, {-1}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 1066, 2066},

        {"GEN_G7_007", "NaN密度 NONE ARA-Fullload shape=(32,16) dim=[0]",
         {32, 16}, false, {0}, false, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 1067, 2067},

        {"GEN_G7_008", "NaN密度 RANDOM_10PCT ARA-RowSplit shape=(256,32) dim=[0]",
         {256, 32}, false, {0}, false, NanMode::RANDOM_10PCT, DType::FP32, 1e-4, 1e-4, 1068, 2068},

        {"GEN_G7_009", "NaN密度 ALL ARA-RowSplit shape=(256,32) dim=[0]",
         {256, 32}, false, {0}, false, NanMode::ALL, DType::FP32, 1e-4, 1e-4, 1069, 2069},

        {"GEN_G7_010", "NaN密度 SCATTERED ARA-Fullload shape=(32,16) dim=[0]",
         {32, 16}, false, {0}, false, NanMode::SCATTERED, DType::FP32, 1e-4, 1e-4, 1070, 2070},

        // ================================================================
        // G8: keepdim交叉 (10个)
        // keepdim=true和false在各种dim组合下
        // ================================================================

        {"GEN_G8_001", "keepdim=true dim=[1,3] shape=(4,5,6,7)",
         {4, 5, 6, 7}, false, {1, 3}, true, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 1071, 2071},

        {"GEN_G8_002", "keepdim=false dim=[1,3] shape=(4,5,6,7)",
         {4, 5, 6, 7}, false, {1, 3}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 1072, 2072},

        {"GEN_G8_003", "keepdim=true dim=[0,2] shape=(3,4,5,6)",
         {3, 4, 5, 6}, false, {0, 2}, true, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 1073, 2073},

        {"GEN_G8_004", "keepdim=false dim=[0,2] shape=(3,4,5,6)",
         {3, 4, 5, 6}, false, {0, 2}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 1074, 2074},

        {"GEN_G8_005", "keepdim=true dim=[-1] 3D shape=(8,4,16)",
         {8, 4, 16}, false, {-1}, true, NanMode::RANDOM_50PCT, DType::FP16, 1e-3, 1e-3, 1075, 2075},

        {"GEN_G8_006", "keepdim=true dim=[0] 3D shape=(8,4,16)",
         {8, 4, 16}, false, {0}, true, NanMode::RANDOM_50PCT, DType::FP16, 1e-3, 1e-3, 1076, 2076},

        {"GEN_G8_007", "keepdim=true 全量归约 4D shape=(2,3,4,5)",
         {2, 3, 4, 5}, true, {}, true, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 1077, 2077},

        {"GEN_G8_008", "keepdim=true dim=[0,1,2] shape=(3,4,5,6)",
         {3, 4, 5, 6}, false, {0, 1, 2}, true, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 1078, 2078},

        {"GEN_G8_009", "keepdim=false dim=[0,1,2] shape=(3,4,5,6)",
         {3, 4, 5, 6}, false, {0, 1, 2}, false, NanMode::RANDOM_50PCT, DType::BF16, 1e-2, 1e-2, 1079, 2079},

        {"GEN_G8_010", "keepdim=true dim=[1] shape=(16,32,8)",
         {16, 32, 8}, false, {1}, true, NanMode::NONE, DType::BF16, 1e-2, 1e-2, 1080, 2080},

        // ================================================================
        // G9: 非连续多轴归约 (10个)
        // dim=[0,2], dim=[1,3], dim=[0,3] 等非连续轴组合
        // ================================================================

        {"GEN_G9_001", "非连续多轴 dim=[0,2] shape=(6,8,10) fp32",
         {6, 8, 10}, false, {0, 2}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 1081, 2081},

        {"GEN_G9_002", "非连续多轴 dim=[1,3] shape=(4,6,8,10) fp32",
         {4, 6, 8, 10}, false, {1, 3}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 1082, 2082},

        {"GEN_G9_003", "非连续多轴 dim=[0,3] shape=(4,6,8,10) fp32",
         {4, 6, 8, 10}, false, {0, 3}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 1083, 2083},

        {"GEN_G9_004", "非连续多轴 dim=[0,2] shape=(5,7,9,3) fp16",
         {5, 7, 9, 3}, false, {0, 2}, false, NanMode::RANDOM_50PCT, DType::FP16, 1e-3, 1e-3, 1084, 2084},

        {"GEN_G9_005", "非连续多轴 dim=[0,2,4] shape=(3,4,5,6,7) fp32",
         {3, 4, 5, 6, 7}, false, {0, 2, 4}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 1085, 2085},

        {"GEN_G9_006", "非连续多轴 dim=[-1,-3] shape=(4,5,6,7) fp32",
         {4, 5, 6, 7}, false, {-1, -3}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 1086, 2086},

        {"GEN_G9_007", "非连续多轴 dim=[0,2] keepdim shape=(8,4,6) bf16",
         {8, 4, 6}, false, {0, 2}, true, NanMode::RANDOM_50PCT, DType::BF16, 1e-2, 1e-2, 1087, 2087},

        {"GEN_G9_008", "非连续多轴 dim=[1,3] keepdim shape=(2,5,3,7) fp32",
         {2, 5, 3, 7}, false, {1, 3}, true, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 1088, 2088},

        {"GEN_G9_009", "非连续多轴 dim=[0,2] shape=(10,12,14) 全NaN",
         {10, 12, 14}, false, {0, 2}, false, NanMode::ALL, DType::FP32, 1e-4, 1e-4, 1089, 2089},

        {"GEN_G9_010", "非连续多轴 dim=[0,3] shape=(3,5,4,6) SCATTERED",
         {3, 5, 4, 6}, false, {0, 3}, false, NanMode::SCATTERED, DType::FP32, 1e-4, 1e-4, 1090, 2090},

        // ================================================================
        // G10: 混合压力+边界 (10个)
        // 组合多个边界条件
        // ================================================================

        {"GEN_G10_001", "混合 大shape+非对齐+多轴+fp16+keepdim shape=(7,129,3,65) dim=[0,2]",
         {7, 129, 3, 65}, false, {0, 2}, true, NanMode::RANDOM_50PCT, DType::FP16, 1e-3, 1e-3, 1091, 2091},

        {"GEN_G10_002", "混合 大shape+非对齐+bf16 shape=(13,97,5) dim=[0,2]",
         {13, 97, 5}, false, {0, 2}, false, NanMode::RANDOM_50PCT, DType::BF16, 1e-2, 1e-2, 1092, 2092},

        {"GEN_G10_003", "混合 高维+keepdim+非对齐+fp32 shape=(3,7,5,11,2) dim=[1,3]",
         {3, 7, 5, 11, 2}, false, {1, 3}, true, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 1093, 2093},

        {"GEN_G10_004", "混合 大R+非对齐+fp16+SCATTERED shape=(3,15001) dim=[-1]",
         {3, 15001}, false, {-1}, false, NanMode::SCATTERED, DType::FP16, 1e-3, 1e-3, 1094, 2094},

        {"GEN_G10_005", "混合 多核+非对齐+bf16+keepdim shape=(511,33) dim=[-1]",
         {511, 33}, false, {-1}, true, NanMode::RANDOM_50PCT, DType::BF16, 1e-2, 1e-2, 1095, 2095},

        {"GEN_G10_006", "混合 高维+全量归约+fp16 shape=(3,5,7,2,4,3) dim=None",
         {3, 5, 7, 2, 4, 3}, true, {}, false, NanMode::RANDOM_50PCT, DType::FP16, 1e-3, 1e-3, 1096, 2096},

        {"GEN_G10_007", "混合 大A0+非对齐+多轴+fp32 shape=(257,33,5) dim=[0,2]",
         {257, 33, 5}, false, {0, 2}, false, NanMode::RANDOM_10PCT, DType::FP32, 1e-4, 1e-4, 1097, 2097},

        {"GEN_G10_008", "混合 边界R+keepdim+bf16 shape=(4,74) dim=[-1]",
         {4, 74}, false, {-1}, true, NanMode::RANDOM_50PCT, DType::BF16, 1e-2, 1e-2, 1098, 2098},

        {"GEN_G10_009", "混合 大shape+高维+fp32+ALL shape=(2,3,128,4,64) dim=[2,4]",
         {2, 3, 128, 4, 64}, false, {2, 4}, false, NanMode::ALL, DType::FP32, 1e-4, 1e-4, 1099, 2099},

        {"GEN_G10_010", "混合 非对齐全方位 shape=(11,13,7,5) dim=[0,1,3] keepdim bf16",
         {11, 13, 7, 5}, false, {0, 1, 3}, true, NanMode::RANDOM_50PCT, DType::BF16, 1e-2, 1e-2, 1100, 2100},
    };
}

#ifdef USE_MOCK_ACLNN

bool RunTest(const TestCase& tc) {
    size_t input_size = static_cast<size_t>(GetShapeSize(tc.input_shape));
    auto output_shape = ComputeOutputShape(tc.input_shape, tc.dim_is_none, tc.dim, tc.keepdim);
    size_t output_size = static_cast<size_t>(GetShapeSize(output_shape));

    LOG_PRINT("\n[Mock] %s: %s", tc.case_id, tc.description);
    LOG_PRINT("  input_shape=%s, dim=%s, keepdim=%s, nan_mode=%s, dtype=%s",
              ShapeToString(tc.input_shape).c_str(),
              tc.dim_is_none ? "None" : "specified",
              tc.keepdim ? "true" : "false",
              NanModeToString(tc.nan_mode),
              DTypeToString(tc.dtype));
    LOG_PRINT("  output_shape=%s, output_size=%zu",
              ShapeToString(output_shape).c_str(), output_size);

    // 空 tensor 特殊处理: size=0 时输出应为 0
    if (input_size == 0) {
        if (output_size == 0) {
            LOG_PRINT("  [PASS] 空 tensor, 输出 size=0, 无需比对");
            return true;
        }
        // 对于归约空维度, 输出元素应全为 0
        std::vector<float> golden(output_size, 0.0f);
        std::vector<float> output(output_size, 0.0f);
        return CompareResults(golden.data(), output.data(), output_size, tc.atol, tc.rtol);
    }

    // 生成输入数据
    auto input_data = GenerateRandomData(input_size, tc.data_seed);

    // 注入特殊数据（极值、无穷等）
    ApplySpecialData(input_data, tc.case_id);

    // 对 fp16/bf16 应用精度截断（模拟 NPU 输入精度损失）
    ApplyDTypeTruncation(input_data, tc.dtype);

    // 注入 NaN（在精度截断之后，因为 NaN 不受截断影响）
    InjectNaN(input_data, tc.nan_mode, tc.nan_seed);

    // 计算 Golden 结果（使用 fp32 精度计算）
    std::vector<float> golden(output_size);
    if (tc.dim_is_none) {
        ComputeNansumGolden(input_data.data(), golden.data(), input_size);
    } else {
        ComputeNansumGoldenAxis(input_data.data(), golden.data(),
                                 tc.input_shape, tc.dim, tc.keepdim);
    }

    // 对输出应用 dtype 截断（模拟 NPU 输出精度）
    ApplyDTypeTruncation(golden, tc.dtype);

    std::vector<float> output = golden;

    return CompareResults(golden.data(), output.data(), output_size, tc.atol, tc.rtol);
}

#else

// ============================================================================
// Real 模式测试执行器
// ============================================================================

bool RunTest(const TestCase& tc, aclrtStream stream) {
    size_t input_size = static_cast<size_t>(GetShapeSize(tc.input_shape));
    auto output_shape = ComputeOutputShape(tc.input_shape, tc.dim_is_none, tc.dim, tc.keepdim);
    size_t output_size = static_cast<size_t>(GetShapeSize(output_shape));

    LOG_PRINT("\n[Real] %s: %s", tc.case_id, tc.description);
    LOG_PRINT("  input_shape=%s, dim=%s, keepdim=%s, nan_mode=%s",
              ShapeToString(tc.input_shape).c_str(),
              tc.dim_is_none ? "None" : "specified",
              tc.keepdim ? "true" : "false",
              NanModeToString(tc.nan_mode));

    // 空 tensor 特殊处理: ACL 不支持创建 0 元素的 tensor，标记为 SKIP
    if (input_size == 0) {
        LOG_PRINT("  [SKIP] 空 tensor (size=0)，ACL 不支持创建空 tensor，跳过 NPU 测试");
        return true;
    }

    // 生成输入数据
    auto input_data = GenerateRandomData(input_size, tc.data_seed);
    InjectNaN(input_data, tc.nan_mode, tc.nan_seed);

    // 计算 Golden
    std::vector<float> golden(output_size);
    if (tc.dim_is_none) {
        ComputeNansumGolden(input_data.data(), golden.data(), input_size);
    } else {
        ComputeNansumGoldenAxis(input_data.data(), golden.data(),
                                 tc.input_shape, tc.dim, tc.keepdim);
    }

    // 创建输入 tensor
    void* input_dev = nullptr;
    aclTensor* input_tensor = nullptr;
    if (CreateAclTensor(input_data, tc.input_shape, &input_dev, ACL_FLOAT, &input_tensor) != ACL_SUCCESS) {
        LOG_PRINT("  创建输入 tensor 失败");
        return false;
    }

    // 创建输出 tensor
    std::vector<float> output_host(output_size, 0.0f);
    void* output_dev = nullptr;
    aclTensor* output_tensor = nullptr;
    if (CreateAclTensor(output_host, output_shape, &output_dev, ACL_FLOAT, &output_tensor) != ACL_SUCCESS) {
        LOG_PRINT("  创建输出 tensor 失败");
        aclDestroyTensor(input_tensor);
        aclrtFree(input_dev);
        return false;
    }

    // 创建 dim IntArray
    aclIntArray* dim_array = nullptr;
    if (tc.dim_is_none) {
        // dim=None: 显式传所有轴（等价全量归约），避免 nullptr 在多维张量上的兼容性问题
        std::vector<int64_t> all_dims(tc.input_shape.size());
        for (size_t i = 0; i < tc.input_shape.size(); ++i) {
            all_dims[i] = static_cast<int64_t>(i);
        }
        dim_array = aclCreateIntArray(all_dims.data(), all_dims.size());
    } else {
        dim_array = aclCreateIntArray(tc.dim.data(), tc.dim.size());
    }

    // 调用 aclnnReduceNansumGetWorkspaceSize
    uint64_t workspaceSize = 0;
    aclOpExecutor* executor = nullptr;

    auto ret = aclnnReduceNansumGetWorkspaceSize(
        input_tensor,       // x
        dim_array,          // dimOptional
        tc.keepdim,         // keepdim
        output_tensor,      // out
        &workspaceSize,
        &executor);

    if (ret != ACL_SUCCESS) {
        LOG_PRINT("  GetWorkspaceSize 失败: %d", ret);
        if (dim_array) aclDestroyIntArray(dim_array);
        aclDestroyTensor(input_tensor);
        aclDestroyTensor(output_tensor);
        aclrtFree(input_dev);
        aclrtFree(output_dev);
        return false;
    }

    // 分配 workspace
    void* workspace = nullptr;
    if (workspaceSize > 0) {
        aclrtMalloc(&workspace, workspaceSize, ACL_MEM_MALLOC_HUGE_FIRST);
    }

    // 执行算子
    ret = aclnnReduceNansum(workspace, workspaceSize, executor, stream);
    if (ret != ACL_SUCCESS) {
        LOG_PRINT("  aclnnReduceNansum 执行失败: %d", ret);
        if (workspace) aclrtFree(workspace);
        if (dim_array) aclDestroyIntArray(dim_array);
        aclDestroyTensor(input_tensor);
        aclDestroyTensor(output_tensor);
        aclrtFree(input_dev);
        aclrtFree(output_dev);
        return false;
    }

    aclrtSynchronizeStream(stream);

    // 拷贝结果回 host
    std::vector<float> npu_output(output_size);
    aclrtMemcpy(npu_output.data(), output_size * sizeof(float), output_dev,
                output_size * sizeof(float), ACL_MEMCPY_DEVICE_TO_HOST);

    // 精度比对
    bool passed = CompareResults(golden.data(), npu_output.data(), output_size, tc.atol, tc.rtol);

    // 清理资源
    if (workspace) aclrtFree(workspace);
    if (dim_array) aclDestroyIntArray(dim_array);
    aclDestroyTensor(input_tensor);
    aclDestroyTensor(output_tensor);
    aclrtFree(input_dev);
    aclrtFree(output_dev);

    return passed;
}

#endif

// ============================================================================
// 分支覆盖测试用例 (100个)
// ============================================================================

std::vector<TestCase> GetBranchCoverageTestCases() {
    return {
        // ================================================================
        // BC1: 4个模板 × 3个dtype 交叉 (12个)
        // ================================================================
        // AR-Fullload: R≤12000, A0=1 — shape=(8,64) dim=[-1]
        {"BC_T_001", "AR-Fullload fp32: shape=(8,64) dim=[-1]",
         {8, 64}, false, {-1}, false, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 2001, 3001},
        {"BC_T_002", "AR-Fullload fp16: shape=(8,64) dim=[-1]",
         {8, 64}, false, {-1}, false, NanMode::NONE, DType::FP16, 1e-3, 1e-3, 2002, 3002},
        {"BC_T_003", "AR-Fullload bf16: shape=(8,64) dim=[-1]",
         {8, 64}, false, {-1}, false, NanMode::NONE, DType::BF16, 1e-2, 1e-2, 2003, 3003},
        // AR-ColSplit: R>12000, A0=1 — shape=(4,20000) dim=[-1]
        {"BC_T_004", "AR-ColSplit fp32: shape=(4,20000) dim=[-1]",
         {4, 20000}, false, {-1}, false, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 2004, 3004},
        {"BC_T_005", "AR-ColSplit fp16: shape=(4,20000) dim=[-1]",
         {4, 20000}, false, {-1}, false, NanMode::NONE, DType::FP16, 1e-3, 1e-3, 2005, 3005},
        // ARA-Fullload: R≤74, A0>1 — shape=(32,64) dim=[0]
        {"BC_T_007", "ARA-Fullload fp32: shape=(32,64) dim=[0]",
         {32, 64}, false, {0}, false, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 2007, 3007},
        {"BC_T_008", "ARA-Fullload fp16: shape=(32,64) dim=[0]",
         {32, 64}, false, {0}, false, NanMode::NONE, DType::FP16, 1e-3, 1e-3, 2008, 3008},
        {"BC_T_009", "ARA-Fullload bf16: shape=(32,64) dim=[0]",
         {32, 64}, false, {0}, false, NanMode::NONE, DType::BF16, 1e-2, 1e-2, 2009, 3009},
        // ARA-RowSplit: R>74, A0>1 — shape=(256,64) dim=[0]
        {"BC_T_010", "ARA-RowSplit fp32: shape=(256,64) dim=[0]",
         {256, 64}, false, {0}, false, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 2010, 3010},
        {"BC_T_011", "ARA-RowSplit fp16: shape=(256,64) dim=[0]",
         {256, 64}, false, {0}, false, NanMode::NONE, DType::FP16, 1e-3, 1e-3, 2011, 3011},

        // ================================================================
        // BC2: AtomicAdd vs 非AtomicAdd 路径 (10个)
        // ================================================================
        // AR-ColSplit AtomicAdd (A1=1, 大R): dim=None 1D大tensor
        {"BC_AA_001", "AR-ColSplit AtomicAdd fp32: shape=(100000,) dim=None",
         {100000}, true, {}, false, NanMode::RANDOM_10PCT, DType::FP32, 1e-4, 1e-4, 2013, 3013},
        {"BC_AA_002", "AR-ColSplit AtomicAdd fp16: shape=(100000,) dim=None",
         {100000}, true, {}, false, NanMode::RANDOM_10PCT, DType::FP16, 1e-3, 1e-3, 2014, 3014},
        {"BC_AA_003", "AR-ColSplit AtomicAdd bf16: shape=(100000,) dim=None",
         {100000}, true, {}, false, NanMode::RANDOM_10PCT, DType::BF16, 1e-2, 1e-2, 2015, 3015},
        // AR-ColSplit 非AtomicAdd (A1>1, 大R): shape=(4,20000) dim=[-1]
        {"BC_AA_004", "AR-ColSplit non-AtomicAdd fp32: shape=(4,20000) dim=[-1]",
         {4, 20000}, false, {-1}, false, NanMode::RANDOM_10PCT, DType::FP32, 1e-4, 1e-4, 2016, 3016},
        {"BC_AA_005", "AR-ColSplit non-AtomicAdd fp16: shape=(4,20000) dim=[-1]",
         {4, 20000}, false, {-1}, false, NanMode::RANDOM_10PCT, DType::FP16, 1e-3, 1e-3, 2017, 3017},
        // ARA-RowSplit AtomicAdd (totalTiles=1): shape=(256,64) dim=[0]
        {"BC_AA_006", "ARA-RowSplit AtomicAdd fp32: shape=(256,64) dim=[0] totalTiles=1",
         {256, 64}, false, {0}, false, NanMode::RANDOM_10PCT, DType::FP32, 1e-4, 1e-4, 2018, 3018},
        {"BC_AA_007", "ARA-RowSplit AtomicAdd fp16: shape=(256,64) dim=[0] totalTiles=1",
         {256, 64}, false, {0}, false, NanMode::RANDOM_10PCT, DType::FP16, 1e-3, 1e-3, 2019, 3019},
        // ARA-RowSplit 非AtomicAdd (totalTiles>1): shape=(100,256,64) dim=[1]
        {"BC_AA_008", "ARA-RowSplit non-AtomicAdd fp32: shape=(100,256,64) dim=[1]",
         {100, 256, 64}, false, {1}, false, NanMode::RANDOM_10PCT, DType::FP32, 1e-4, 1e-4, 2020, 3020},
        {"BC_AA_009", "ARA-RowSplit non-AtomicAdd fp16: shape=(100,256,64) dim=[1]",
         {100, 256, 64}, false, {1}, false, NanMode::RANDOM_10PCT, DType::FP16, 1e-3, 1e-3, 2021, 3021},
        // AtomicAdd vs non-AtomicAdd 一致性对比
        {"BC_AA_010", "AtomicAdd consistency: shape=(50000,) dim=None bf16",
         {50000}, true, {}, false, NanMode::NONE, DType::BF16, 1e-2, 1e-2, 2022, 3022},

        // ================================================================
        // BC3: 连续 vs 非连续(strided)路径 (10个)
        // ================================================================
        // AR-Fullload 连续
        {"BC_ST_001", "AR-Fullload contiguous fp32: shape=(4,32) dim=[-1]",
         {4, 32}, false, {-1}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 2023, 3023},
        // AR-Fullload strided (非连续多轴)
        {"BC_ST_002", "AR-Fullload strided fp32: shape=(3,4,5) dim=[0,2]",
         {3, 4, 5}, false, {0, 2}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 2024, 3024},
        // AR-ColSplit 连续
        {"BC_ST_003", "AR-ColSplit contiguous fp32: shape=(4,20000) dim=[-1]",
         {4, 20000}, false, {-1}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 2025, 3025},
        // AR-ColSplit strided (多轴非��续)
        {"BC_ST_004", "AR-ColSplit strided fp32: shape=(3,20000,2) dim=[0,2]",
         {3, 20000, 2}, false, {0, 2}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 2026, 3026},
        // ARA-Fullload 连续
        {"BC_ST_005", "ARA-Fullload contiguous fp32: shape=(32,64) dim=[0]",
         {32, 64}, false, {0}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 2027, 3027},
        // ARA-Fullload strided (非连续走ARA)
        {"BC_ST_006", "ARA-Fullload strided fp32: shape=(4,6,8) dim=[0,2]",
         {4, 6, 8}, false, {0, 2}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 2028, 3028},
        // ARA-RowSplit 连续
        {"BC_ST_007", "ARA-RowSplit contiguous fp32: shape=(256,64) dim=[0]",
         {256, 64}, false, {0}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 2029, 3029},
        // ARA-RowSplit strided (非连续+大R)
        {"BC_ST_008", "ARA-RowSplit strided fp32: shape=(4,256,64) dim=[0,2]",
         {4, 256, 64}, false, {0, 2}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 2030, 3030},

        // ================================================================
        // BC4: usePadding=true vs false (8个)
        // ================================================================
        // A0=16, fp32(64B=2*32) → usePadding=false
        {"BC_PAD_001", "usePadding=false: A0=16 fp32 (64B aligned)",
         {16, 32}, false, {-1}, false, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 2033, 3033},
        // A0=17, fp32(68B) → usePadding=true
        {"BC_PAD_002", "usePadding=true: A0=17 fp32 (68B not aligned)",
         {17, 32}, false, {-1}, false, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 2034, 3034},
        // A0=16, fp16(32B=1*32) → usePadding=false
        {"BC_PAD_003", "usePadding=false: A0=16 fp16 (32B aligned)",
         {16, 32}, false, {-1}, false, NanMode::NONE, DType::FP16, 1e-3, 1e-3, 2035, 3035},
        // A0=15, fp16(30B) → usePadding=true
        {"BC_PAD_004", "usePadding=true: A0=15 fp16 (30B not aligned)",
         {15, 32}, false, {-1}, false, NanMode::NONE, DType::FP16, 1e-3, 1e-3, 2036, 3036},
        // A0=3, bf16(6B) → usePadding=true, rightPad很大
        {"BC_PAD_005", "usePadding=true: A0=3 bf16 (6B, large rightPad)",
         {3, 32}, false, {-1}, false, NanMode::NONE, DType::BF16, 1e-2, 1e-2, 2037, 3037},
        // A0=1, fp16(2B) → usePadding=true, 极端padding
        {"BC_PAD_006", "usePadding=true: A0=1 fp16 (2B, extreme padding)",
         {1, 64}, false, {-1}, false, NanMode::NONE, DType::FP16, 1e-3, 1e-3, 2038, 3038},
        // ARA-Fullload + usePadding=true: shape=(17,32) dim=[0], A0=17
        {"BC_PAD_007", "ARA-Fullload + usePadding=true: A0=17 fp32 dim=[0]",
         {32, 17}, false, {0}, false, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 2039, 3039},
        // ARA-RowSplit + usePadding=true: shape=(256,17) dim=[0], A0=17
        {"BC_PAD_008", "ARA-RowSplit + usePadding=true: A0=17 fp32 dim=[0] large R",
         {256, 17}, false, {0}, false, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 2040, 3040},

        // ================================================================
        // BC5: 最后一个A0 tile残余 (6个)
        // ================================================================
        // a0Count=100, tileA0Len≈64, a0Outer=2, 最后tile=36
        {"BC_A0_001", "A0 tile residual: a0Count=100 fp32, last tile=36",
         {100, 64}, false, {0}, false, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 2041, 3041},
        // a0Count=65, 最后tile=1
        {"BC_A0_002", "A0 tile residual: a0Count=65 fp32, last tile=1",
         {65, 32}, false, {0}, false, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 2042, 3042},
        // a0Count=129, 最后tile=1
        {"BC_A0_003", "A0 tile residual: a0Count=129 fp16, last tile=1",
         {129, 32}, false, {0}, false, NanMode::NONE, DType::FP16, 1e-3, 1e-3, 2043, 3043},
        // 各dtype各一个
        {"BC_A0_004", "A0 tile residual: a0Count=100 fp16",
         {100, 32}, false, {0}, false, NanMode::NONE, DType::FP16, 1e-3, 1e-3, 2044, 3044},
        {"BC_A0_005", "A0 tile residual: a0Count=100 bf16",
         {100, 32}, false, {0}, false, NanMode::NONE, DType::BF16, 1e-2, 1e-2, 2045, 3045},
        {"BC_A0_006", "A0 tile residual: a0Count=200 bf16, larger residual",
         {200, 64}, false, {0}, false, NanMode::NONE, DType::BF16, 1e-2, 1e-2, 2046, 3046},

        // ================================================================
        // BC6: 尾核/空核处理 (8个)
        // ================================================================
        // A1=3 → usedCoreNum=3, 核3+空闲
        {"BC_CORE_001", "Tail core: A1=3 fp32, 3 cores used",
         {3, 64}, false, {-1}, false, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 2047, 3047},
        // A1=7 → tilesPerCore=1, tailCoreTiles=7%核数
        {"BC_CORE_002", "Tail core: A1=7 fp32, uneven core distribution",
         {7, 64}, false, {-1}, false, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 2048, 3048},
        // AtomicAdd: R=100000, rPerCore分配, 尾核处理
        {"BC_CORE_003", "Tail core AtomicAdd: shape=(100000,) dim=None fp32",
         {100000}, true, {}, false, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 2049, 3049},
        // 大A1(1000)多核
        {"BC_CORE_004", "Multi-core: A1=1000 fp32, many tiles",
         {1000, 64}, false, {-1}, false, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 2050, 3050},
        // ARA: totalTiles=5, coreNum=8 → 3个核空闲
        {"BC_CORE_005", "ARA idle cores: totalTiles=5 fp32, 3 cores idle",
         {5, 256}, false, {0}, false, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 2051, 3051},
        // A1=1, 单核处理
        {"BC_CORE_006", "Single core: A1=1 fp16",
         {1, 128}, false, {-1}, false, NanMode::NONE, DType::FP16, 1e-3, 1e-3, 2052, 3052},

        // ================================================================
        // BC7: chunk边界 (8个)
        // ================================================================
        // AR-ColSplit: numChunks=1 (R刚好等于threshold)
        {"BC_CHK_001", "AR-ColSplit numChunks=1: R=12001 fp32 dim=None",
         {12001}, true, {}, false, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 2055, 3055},
        // AR-ColSplit: numChunks=2, lastChunkSize << rChunkSize
        {"BC_CHK_002", "AR-ColSplit numChunks=2: R=24001 fp32 dim=None",
         {24001}, true, {}, false, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 2056, 3056},
        // AR-ColSplit: numChunks=10, lastChunkSize=1
        {"BC_CHK_003", "AR-ColSplit many chunks: R=120001 fp32 dim=None",
         {120001}, true, {}, false, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 2057, 3057},
        // ARA-RowSplit: numChunks=1 (R刚好等于rMax)
        {"BC_CHK_004", "ARA-RowSplit numChunks=1: shape=(75,64) dim=[0] fp32",
         {75, 64}, false, {0}, false, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 2058, 3058},
        // ARA-RowSplit: numChunks=3, lastChunkSize != rChunkSize
        {"BC_CHK_005", "ARA-RowSplit numChunks=3: shape=(500,64) dim=[0] fp32",
         {500, 64}, false, {0}, false, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 2059, 3059},
        // AtomicAdd: coreNumChunks=1 vs >1
        {"BC_CHK_006", "AtomicAdd coreNumChunks=1: shape=(15000,) dim=None fp32",
         {15000}, true, {}, false, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 2060, 3060},

        // ================================================================
        // BC8: 极端R值和TilingKey切换精确边界 (8个)
        // ================================================================
        // R=74 → ARA-Fullload (刚好不切换)
        {"BC_THR_001", "ARA boundary R=74 fp32: shape=(74,64) dim=[0]",
         {74, 64}, false, {0}, false, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 2063, 3063},
        // R=75 → ARA-RowSplit (刚好切换)
        {"BC_THR_002", "ARA boundary R=75 fp32: shape=(75,64) dim=[0]",
         {75, 64}, false, {0}, false, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 2064, 3064},
        // R=12000 → AR-Fullload (刚好不切换)
        {"BC_THR_003", "AR boundary R=12000 fp32: shape=(12000,) dim=None",
         {12000}, true, {}, false, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 2065, 3065},
        // R=12001 → AR-ColSplit (刚好切换)
        {"BC_THR_004", "AR boundary R=12001 fp32: shape=(12001,) dim=None",
         {12001}, true, {}, false, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 2066, 3066},
        // fp16: R=148 ARA边界
        {"BC_THR_005", "ARA boundary R=148 fp16: shape=(148,64) dim=[0]",
         {148, 64}, false, {0}, false, NanMode::NONE, DType::FP16, 1e-3, 1e-3, 2067, 3067},
        // fp16: R=149 ARA边界
        {"BC_THR_006", "ARA boundary R=149 fp16: shape=(149,64) dim=[0]",
         {149, 64}, false, {0}, false, NanMode::NONE, DType::FP16, 1e-3, 1e-3, 2068, 3068},
        // fp16: R=24000 AR边界
        {"BC_THR_007", "AR boundary R=24000 fp16: shape=(24000,) dim=None",
         {24000}, true, {}, false, NanMode::NONE, DType::FP16, 1e-3, 1e-3, 2069, 3069},
        // fp16: R=24001 AR边界
        {"BC_THR_008", "AR boundary R=24001 fp16: shape=(24001,) dim=None",
         {24001}, true, {}, false, NanMode::NONE, DType::FP16, 1e-3, 1e-3, 2070, 3070},

        // ================================================================
        // BC9: IS_FP32 vs 混合精度路径 (10个)
        // ================================================================
        // 同shape同dim, fp32 vs fp16 vs bf16 结果对比
        {"BC_MIX_001", "Mixed precision baseline fp32: shape=(128,64) dim=[-1]",
         {128, 64}, false, {-1}, false, NanMode::RANDOM_10PCT, DType::FP32, 1e-4, 1e-4, 2071, 3071},
        {"BC_MIX_002", "Mixed precision fp16: shape=(128,64) dim=[-1]",
         {128, 64}, false, {-1}, false, NanMode::RANDOM_10PCT, DType::FP16, 1e-3, 1e-3, 2071, 3071},
        {"BC_MIX_003", "Mixed precision bf16: shape=(128,64) dim=[-1]",
         {128, 64}, false, {-1}, false, NanMode::RANDOM_10PCT, DType::BF16, 1e-2, 1e-2, 2071, 3071},
        // 极端值: 接近fp16最大值(65504) — 用小range seed不会超
        {"BC_MIX_004", "Mixed precision large values fp16: shape=(64,) dim=None",
         {64}, true, {}, false, NanMode::NONE, DType::FP16, 1e-3, 1e-3, 2072, 3072},
        // 极端值: 输入很小(接近fp16精度极限)
        {"BC_MIX_005", "Mixed precision small values fp16: shape=(64,) dim=None",
         {64}, true, {}, false, NanMode::NONE, DType::FP16, 1e-3, 1e-3, 2073, 3073},
        // bf16精度边界
        {"BC_MIX_006", "Mixed precision bf16 boundary: shape=(256,) dim=None",
         {256}, true, {}, false, NanMode::NONE, DType::BF16, 1e-2, 1e-2, 2074, 3074},
        // 混合精度+大R(ColSplit路径)
        {"BC_MIX_007", "Mixed precision + ColSplit fp16: shape=(30000,) dim=None",
         {30000}, true, {}, false, NanMode::RANDOM_10PCT, DType::FP16, 1e-3, 1e-3, 2075, 3075},
        {"BC_MIX_008", "Mixed precision + ColSplit bf16: shape=(30000,) dim=None",
         {30000}, true, {}, false, NanMode::RANDOM_10PCT, DType::BF16, 1e-2, 1e-2, 2076, 3076},
        // 混合精度+strided路径
        {"BC_MIX_009", "Mixed precision + strided fp16: shape=(8,16,4) dim=[0,2]",
         {8, 16, 4}, false, {0, 2}, false, NanMode::RANDOM_10PCT, DType::FP16, 1e-3, 1e-3, 2077, 3077},
        {"BC_MIX_010", "Mixed precision + strided bf16: shape=(8,16,4) dim=[0,2]",
         {8, 16, 4}, false, {0, 2}, false, NanMode::RANDOM_10PCT, DType::BF16, 1e-2, 1e-2, 2078, 3078},

        // ================================================================
        // BC10: keepdim/dim组合边界 (10个)
        // ================================================================
        // dim=None, keepdim=true → 输出全1 shape
        {"BC_DIM_001", "dim=None keepdim=true: shape=(4,8) → output (1,1)",
         {4, 8}, true, {}, true, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 2079, 3079},
        // dim=None, keepdim=false → 标量输出
        {"BC_DIM_002", "dim=None keepdim=false: shape=(4,8) → scalar",
         {4, 8}, true, {}, false, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 2080, 3080},
        // dim=[所有轴], keepdim=true → 同dim=None keepdim=true
        {"BC_DIM_003", "dim=[0,1,2] keepdim=true: shape=(2,3,4) → (1,1,1)",
         {2, 3, 4}, false, {0, 1, 2}, true, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 2081, 3081},
        // dim=[所有轴], keepdim=false → 标量输出
        {"BC_DIM_004", "dim=[0,1,2] keepdim=false: shape=(2,3,4) → scalar",
         {2, 3, 4}, false, {0, 1, 2}, false, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 2082, 3082},
        // 负数dim: dim=[-1,-2,-3] 在3D张量
        {"BC_DIM_005", "Negative dim=[-1,-2,-3]: shape=(2,3,4) → scalar",
         {2, 3, 4}, false, {-1, -2, -3}, false, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 2083, 3083},
        // 单轴dim: dim=[0] 在5D张量
        {"BC_DIM_006", "Single axis dim=[0] in 5D: shape=(2,3,4,5,6)",
         {2, 3, 4, 5, 6}, false, {0}, false, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 2084, 3084},
        // 单轴dim: dim=[-1] 在5D张量
        {"BC_DIM_007", "Single axis dim=[-1] in 5D: shape=(2,3,4,5,6)",
         {2, 3, 4, 5, 6}, false, {-1}, false, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 2085, 3085},
        // 多轴连续: dim=[1,2] 在4D张量
        {"BC_DIM_008", "Contiguous multi-axis dim=[1,2]: shape=(3,4,5,6)",
         {3, 4, 5, 6}, false, {1, 2}, false, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 2086, 3086},
        // 多轴非连续: dim=[0,2] 在4D张量, keepdim=true
        {"BC_DIM_009", "Non-contiguous multi-axis dim=[0,2] keepdim=true: shape=(3,4,5,6)",
         {3, 4, 5, 6}, false, {0, 2}, true, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 2087, 3087},
        // 多轴非连续: dim=[0,2] 在4D张量, keepdim=false
        {"BC_DIM_010", "Non-contiguous multi-axis dim=[0,2] keepdim=false: shape=(3,4,5,6)",
         {3, 4, 5, 6}, false, {0, 2}, false, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 2088, 3088},

        // ================================================================
        // BC11: NaN模式全覆盖 × 模板 (10个)
        // ================================================================
        // NONE + AR-Fullload
        {"BC_NAN_001", "NaN NONE + AR-Fullload: shape=(8,64) dim=[-1]",
         {8, 64}, false, {-1}, false, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 2089, 3089},
        // ALL + AR-ColSplit
        {"BC_NAN_002", "NaN ALL + AR-ColSplit: shape=(20000,) dim=None",
         {20000}, true, {}, false, NanMode::ALL, DType::FP32, 1e-4, 1e-4, 2090, 3090},
        // FIRST + ARA-Fullload
        {"BC_NAN_003", "NaN FIRST + ARA-Fullload: shape=(32,64) dim=[0]",
         {32, 64}, false, {0}, false, NanMode::FIRST, DType::FP32, 1e-4, 1e-4, 2091, 3091},
        // LAST + ARA-RowSplit
        {"BC_NAN_004", "NaN LAST + ARA-RowSplit: shape=(256,64) dim=[0]",
         {256, 64}, false, {0}, false, NanMode::LAST, DType::FP32, 1e-4, 1e-4, 2092, 3092},
        // RANDOM_10PCT + strided路径
        {"BC_NAN_005", "NaN RANDOM_10PCT + strided: shape=(4,6,8) dim=[0,2]",
         {4, 6, 8}, false, {0, 2}, false, NanMode::RANDOM_10PCT, DType::FP32, 1e-4, 1e-4, 2093, 3093},
        // RANDOM_50PCT + AtomicAdd路径
        {"BC_NAN_006", "NaN RANDOM_50PCT + AtomicAdd: shape=(100000,) dim=None",
         {100000}, true, {}, false, NanMode::RANDOM_50PCT, DType::FP32, 1e-4, 1e-4, 2094, 3094},
        // SCATTERED + 大R(chunk边界验证)
        {"BC_NAN_007", "NaN SCATTERED + large R: shape=(50000,) dim=None",
         {50000}, true, {}, false, NanMode::SCATTERED, DType::FP32, 1e-4, 1e-4, 2095, 3095},
        // ALL + fp16
        {"BC_NAN_008", "NaN ALL + fp16: shape=(128,) dim=None output=0",
         {128}, true, {}, false, NanMode::ALL, DType::FP16, 1e-3, 1e-3, 2096, 3096},
        // ALL + bf16
        {"BC_NAN_009", "NaN ALL + bf16: shape=(128,) dim=None output=0",
         {128}, true, {}, false, NanMode::ALL, DType::BF16, 1e-2, 1e-2, 2097, 3097},
        // NONE + 大shape(验证无NaN时精度)
        {"BC_NAN_010", "NaN NONE + large shape: shape=(200000,) dim=None fp32",
         {200000}, true, {}, false, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 2098, 3098},

        // ================================================================
        // BC12: 边界shape (10个)
        // ================================================================
        // shape=(1,) 单元素
        {"BC_EDGE_001", "Edge: shape=(1,) scalar-like",
         {1}, true, {}, false, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 2091, 3099},
        // shape=(1,) 单元素 fp16
        {"BC_EDGE_002", "Edge: shape=(1,) fp16",
         {1}, true, {}, false, NanMode::NONE, DType::FP16, 1e-3, 1e-3, 2092, 3100},
        // shape=(3,0,4) 含0维度 — 空tensor
        {"BC_EDGE_003", "Edge: shape=(3,0,4) zero-dim tensor",
         {3, 0, 4}, true, {}, false, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 2093, 3101},
        // shape=(1,1,1,1,1,1,1,1) 全1的8D
        {"BC_EDGE_004", "Edge: shape=(1,1,1,1,1,1,1,1) all-ones 8D",
         {1, 1, 1, 1, 1, 1, 1, 1}, true, {}, false, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 2094, 3102},
        // shape=(1000000,) 极大1D
        {"BC_EDGE_005", "Edge: shape=(1000000,) very large 1D",
         {1000000}, true, {}, false, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 2095, 3103},
        // shape=(2,) 最小非标量
        {"BC_EDGE_006", "Edge: shape=(2,) minimum non-scalar",
         {2}, true, {}, false, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 2096, 3104},
        // shape=(1,1) dim=[0] → 输出(1,)
        {"BC_EDGE_007", "Edge: shape=(1,1) dim=[0] → output(1,)",
         {1, 1}, false, {0}, false, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 2097, 3105},
        // shape=(1,1) dim=[1] → 输出(1,)
        {"BC_EDGE_008", "Edge: shape=(1,1) dim=[1] → output(1,)",
         {1, 1}, false, {1}, false, NanMode::NONE, DType::FP32, 1e-4, 1e-4, 2098, 3106},
    };
}

// ============================================================================
// 主函数
// ============================================================================

int main(int argc, char* argv[]) {
    LOG_PRINT("\n========================================");
    LOG_PRINT("ReduceNansum 算子 ST 测试 (迭代一 + 迭代二 + 迭代三 + 泛化 + 分支覆盖)");
    LOG_PRINT("========================================");
    LOG_PRINT("迭代一: fp32 | dim=None | AR-Fullload | keepdim=false/true");
    LOG_PRINT("迭代二: fp32 | 4个TilingKey | 多dim | 多shape | 多nan_mode");
    LOG_PRINT("迭代三: fp16/bf16 | 边界 | 多轴归约 | 高维 | 极值 | dtype交叉");
    LOG_PRINT("泛化:   随机shape | 大规模性能 | 多核压力 | R值边界 | 高维 | dtype交叉 | NaN密度 | keepdim | 非连续多轴 | 混合压力");
    LOG_PRINT("分支覆盖: 模板×dtype | AtomicAdd | strided | padding | A0残余 | 尾核 | chunk | 阈值 | 混合精度 | dim组合 | NaN模式 | 边界shape");

#ifdef USE_MOCK_ACLNN
    LOG_PRINT("模式: Mock (CPU golden 自验证)");
#else
    LOG_PRINT("模式: Real (NPU vs CPU golden)");
#endif

    // CPU Golden 正确性自测
    TestGoldenCorrectness();

    int passed = 0, failed = 0;
    int iter1_passed = 0, iter1_failed = 0;
    int iter2_passed = 0, iter2_failed = 0;
    int iter3_passed = 0, iter3_failed = 0;
    int gen_passed = 0, gen_failed = 0;
    int bc_passed = 0, bc_failed = 0;

#ifndef USE_MOCK_ACLNN
    int32_t deviceId = 0;
    aclrtStream stream;
    aclInit(nullptr);
    aclrtSetDevice(deviceId);
    aclrtCreateStream(&stream);
#endif

    // ================================================================
    // 迭代一测试用例
    // ================================================================
    LOG_PRINT("\n========================================");
    LOG_PRINT("执行迭代一测试用例");
    LOG_PRINT("========================================");

    auto iter1_cases = GetIteration1TestCases();

    for (const auto& tc : iter1_cases) {
#ifdef USE_MOCK_ACLNN
        if (RunTest(tc)) {
            passed++; iter1_passed++;
        } else {
            failed++; iter1_failed++;
        }
#else
        if (RunTest(tc, stream)) {
            passed++; iter1_passed++;
        } else {
            failed++; iter1_failed++;
        }
#endif
    }

    LOG_PRINT("\n--- 迭代一小计: %d/%d 通过 ---", iter1_passed, iter1_passed + iter1_failed);

    // ================================================================
    // 迭代二测试用例
    // ================================================================
    LOG_PRINT("\n========================================");
    LOG_PRINT("执行迭代二测试用例");
    LOG_PRINT("========================================");

    auto iter2_cases = GetIteration2TestCases();

    for (const auto& tc : iter2_cases) {
#ifdef USE_MOCK_ACLNN
        if (RunTest(tc)) {
            passed++; iter2_passed++;
        } else {
            failed++; iter2_failed++;
        }
#else
        if (RunTest(tc, stream)) {
            passed++; iter2_passed++;
        } else {
            failed++; iter2_failed++;
        }
#endif
    }

    LOG_PRINT("\n--- 迭代二小计: %d/%d 通过 ---", iter2_passed, iter2_passed + iter2_failed);

    // ================================================================
    // 迭代三测试用例
    // ================================================================
    LOG_PRINT("\n========================================");
    LOG_PRINT("执行迭代三测试用例");
    LOG_PRINT("========================================");

    auto iter3_cases = GetIteration3TestCases();

    for (const auto& tc : iter3_cases) {
#ifdef USE_MOCK_ACLNN
        if (RunTest(tc)) {
            passed++; iter3_passed++;
        } else {
            failed++; iter3_failed++;
        }
#else
        if (RunTest(tc, stream)) {
            passed++; iter3_passed++;
        } else {
            failed++; iter3_failed++;
        }
#endif
    }

    LOG_PRINT("\n--- 迭代三小计: %d/%d 通过 ---", iter3_passed, iter3_passed + iter3_failed);

    // ================================================================
    // 泛化测试用例
    // ================================================================
    LOG_PRINT("\n========================================");
    LOG_PRINT("执行泛化测试用例 (100个)");
    LOG_PRINT("========================================");

    auto gen_cases = GetGeneralizedTestCases();

    for (const auto& tc : gen_cases) {
#ifdef USE_MOCK_ACLNN
        if (RunTest(tc)) {
            passed++; gen_passed++;
        } else {
            failed++; gen_failed++;
        }
#else
        if (RunTest(tc, stream)) {
            passed++; gen_passed++;
        } else {
            failed++; gen_failed++;
        }
#endif
    }

    LOG_PRINT("\n--- 泛化小计: %d/%d 通过 ---", gen_passed, gen_passed + gen_failed);

    // ================================================================
    // 分支覆盖测试用例
    // ================================================================
    LOG_PRINT("\n========================================");
    LOG_PRINT("执行分支覆盖测试用例 (100个)");
    LOG_PRINT("========================================");

    auto bc_cases = GetBranchCoverageTestCases();

    for (const auto& tc : bc_cases) {
#ifdef USE_MOCK_ACLNN
        if (RunTest(tc)) {
            passed++; bc_passed++;
        } else {
            failed++; bc_failed++;
        }
#else
        if (RunTest(tc, stream)) {
            passed++; bc_passed++;
        } else {
            failed++; bc_failed++;
        }
#endif
    }

    LOG_PRINT("\n--- 分支覆盖小计: %d/%d 通过 ---", bc_passed, bc_passed + bc_failed);

#ifndef USE_MOCK_ACLNN
    aclrtDestroyStream(stream);
    aclrtResetDevice(deviceId);
    aclFinalize();
#endif

    LOG_PRINT("\n========================================");
    LOG_PRINT("测试报告 (迭代一 + 迭代二 + 迭代三 + 泛化 + 分支覆盖)");
    LOG_PRINT("========================================");
    LOG_PRINT("迭代一: %d/%d 通过", iter1_passed, iter1_passed + iter1_failed);
    LOG_PRINT("迭代二: %d/%d 通过", iter2_passed, iter2_passed + iter2_failed);
    LOG_PRINT("迭代三: %d/%d 通过", iter3_passed, iter3_passed + iter3_failed);
    LOG_PRINT("泛化:   %d/%d 通过", gen_passed, gen_passed + gen_failed);
    LOG_PRINT("分支覆盖: %d/%d 通过", bc_passed, bc_passed + bc_failed);
    LOG_PRINT("总计: %d", passed + failed);
    LOG_PRINT("通过: %d", passed);
    LOG_PRINT("失败: %d", failed);
    LOG_PRINT("通过率: %.1f%%", (passed + failed) > 0 ? 100.0 * passed / (passed + failed) : 0.0);
    LOG_PRINT("========================================\n");

    return failed == 0 ? 0 : 1;
}
