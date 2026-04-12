// 注意事项见 SKILL.md Step 2。Tiling 结构体和 ComputeTiling 仅为示例占位，
// 替换为源工程的实际定义和计算逻辑，或 #include "xxx_tiling.h"。

#include <cstdint>
#include "acl/acl.h"                        // 必须在 torch 之前 include
#include <torch/extension.h>
#include "torch_npu/csrc/core/npu/NPUStream.h"

// ---- 命名常量（示例占位，替换为源工程实际值或 include xxx_tiling.h）----
constexpr int64_t ELEM_BYTES = 4;           // FP32 = 4 bytes，按实际 dtype 修改

// ---- Tiling 结构体（示例占位，替换为源工程实际定义）----
struct XxxTilingData {
    int64_t dim0;
    int32_t coreNum;
    int64_t blockNum;
};

// ---- extern 声明 kernel 入口（不 include .asc！）----
// <<<>>> 直调语法的 kernel 编译后生成 C 符号
// 从 xxx_kernel.asc 中找到核函数签名，去掉 __global__ __vector__，加 extern "C"
// 注意：_kernel 后缀区分 kernel 入口和 _host 后缀的 C++ 函数，避免重名
extern "C" void xxx_kernel(uint32_t blockDim, void *l2Ctrl, aclrtStream stream,
                            uint8_t *x1, uint8_t *x2, uint8_t *y, uint8_t *tiling);

// ---- Host 侧 Tiling 计算（示例占位，替换为源工程的实际逻辑）----
// 从原 .asc 的 main() 中提取 tiling 计算代码，改写到此处
static XxxTilingData ComputeTiling(int64_t dim0, int64_t availableCoreNum)
{
    XxxTilingData tiling;
    tiling.dim0 = dim0;
    tiling.coreNum = 1;
    tiling.blockNum = 1;
    return tiling;
}

// ---- 算子实现 ----
// _host 后缀区分 C++ host 函数和 _kernel 后缀的 kernel 入口
namespace ascend_kernel {

at::Tensor xxx_host(const at::Tensor& x1, const at::Tensor& x2)
{
    // 1. 参数校验（根据算子语义调整）
    TORCH_CHECK(x1.scalar_type() == at::kFloat, "only FP32 supported");
    TORCH_CHECK(x1.scalar_type() == x2.scalar_type(), "x1 and x2 must have the same dtype");
    TORCH_CHECK(x1.is_privateuseone(), "x1 must be on NPU");   // C++ API，不是 is_npu()
    TORCH_CHECK(x2.is_privateuseone(), "x2 must be on NPU");

    // 2. 分配输出
    at::Tensor y = at::empty_like(x1);

    int64_t totalElements = x1.numel();
    TORCH_CHECK(totalElements > 0, "input tensors must not be empty");

    // 3. 获取框架 stream（torch_npu 已初始化设备，无需手动 aclrtSetDevice）
    auto aclStream = c10_npu::getCurrentNPUStream().stream(false);

    // 4. 查询可用核数 & 计算 Tiling
    int32_t deviceId = -1;
    aclrtGetDevice(&deviceId);
    int64_t availableCoreNum = 0;
    auto ret = aclrtGetDeviceInfo(deviceId, ACL_DEV_ATTR_VECTOR_CORE_NUM, &availableCoreNum);
    TORCH_CHECK(ret == ACL_SUCCESS && availableCoreNum > 0, "failed to get NPU core count");

    XxxTilingData tiling = ComputeTiling(totalElements, availableCoreNum);
    uint32_t blockNum = static_cast<uint32_t>(tiling.blockNum);

    // 5. Tiling 数据搬到 device
    at::Tensor tilingTensor = at::empty(
        {static_cast<int64_t>(sizeof(XxxTilingData))},
        x1.options().dtype(at::kByte));
    aclrtMemcpy(tilingTensor.mutable_data_ptr(), sizeof(XxxTilingData),
        &tiling, sizeof(XxxTilingData), ACL_MEMCPY_HOST_TO_DEVICE);

    // 6. 调用 kernel（blockDim = 实际使用的 block 数；l2Ctrl 传 nullptr）
    xxx_kernel(blockNum, nullptr, aclStream,
        reinterpret_cast<uint8_t*>(x1.mutable_data_ptr()),
        reinterpret_cast<uint8_t*>(x2.mutable_data_ptr()),
        reinterpret_cast<uint8_t*>(y.mutable_data_ptr()),
        reinterpret_cast<uint8_t*>(tilingTensor.mutable_data_ptr()));

    return y;
}

} // namespace ascend_kernel
