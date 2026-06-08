# aclnnMatmulBf16

## 产品支持情况

| 产品 | 是否支持 |
| :----------------------------------------- | :------:|
| <term>Ascend 950PR/Ascend 950DT</term> | √ |
| <term>Atlas A3 训练系列产品/Atlas A3 推理系列产品</term> | × |
| <term>Atlas A2 训练系列产品/Atlas A2 推理系列产品</term> | × |
| <term>Atlas 200I/500 A2 推理产品</term> | × |
| <term>Atlas 推理系列产品</term> | × |
| <term>Atlas 训练系列产品</term> | × |

> **说明**：本算子基于 Blaze/tensor_api 路径实现，tensor_api 的 Routing 表当前仅对 DAV_3510（Ascend950）提供有效派发。其他架构（DAV_2201 等）的 Routing 表尚未提供有效特化，会落到 `*Ignore` 空实现。因此当前仅支持 Ascend 950PR/Ascend 950DT 产品。

## 功能说明

- 接口功能：完成 bfloat16 矩阵乘法计算（无 bias）。输入矩阵 A 和 B 均为 bfloat16 数据类型，输出矩阵 C 也为 bfloat16。内部使用 fp32 累加保证精度。
- 计算公式：

  $$C = A \times B$$

  其中 A 为左矩阵（shape: M×K 或 B×M×K），B 为右矩阵（shape: K×N 或 B×K×N），C 为输出矩阵（shape: M×N 或 B×M×N）。

  支持转置属性：
  - transA=false（默认）：A 不转置，shape 为 (M, K)
  - transB=true（默认）：B 列主序存储，shape 为 (N, K)（即 transB=true 对应 DN 列主序），计算逻辑为 C = A × B^T

  > **⚠️ 已知限制**：
  > - **transA=true 不支持**：当前版本仅实现 transA=false 路径，传入 transA=true 将返回 ACLNN_ERR_PARAM_INVALID 错误。
  > - **transB=false 不支持（registry-invoke 路径）**：opbuild (Bisheng v220) 在 DAV_3510 无法处理 template kernel 或 dual SEL 机制，因此 LayoutB 硬编码为 DNExtLayoutPtn (transB=true)。传入 transB=false 将返回 ACLNN_ERR_PARAM_INVALID 错误。如需 transB=false，请使用 kernel-direct-invoke (<<<>>> 穿刺) 路径。

## 函数原型

每个算子分为两段式接口，必须先调用"aclnnMatmulBf16GetWorkspaceSize"接口获取计算所需 workspace 大小以及包含了算子计算流程的执行器，再调用"aclnnMatmulBf16"接口执行计算。

```cpp
aclnnStatus aclnnMatmulBf16GetWorkspaceSize(
  const aclTensor  *x1,
  const aclTensor  *x2,
  bool             transposeA,
  bool             transposeB,
  const aclTensor  *y,
  uint64_t         *workspaceSize,
  aclOpExecutor    **executor)
```

```cpp
aclnnStatus aclnnMatmulBf16(
  void           *workspace,
  uint64_t        workspaceSize,
  aclOpExecutor  *executor,
  aclrtStream     stream)
```

## aclnnMatmulBf16GetWorkspaceSize

- **参数说明**

  <table style="table-layout: fixed; width: 1500px"><colgroup>
  <col style="width: 180px">
  <col style="width: 120px">
  <col style="width: 300px">
  <col style="width: 350px">
  <col style="width: 250px">
  <col style="width: 100px">
  <col style="width: 100px">
  <col style="width: 100px">
  </colgroup>
  <thead>
    <tr>
      <th>参数名</th>
      <th>输入/输出</th>
      <th>描述</th>
      <th>使用说明</th>
      <th>数据类型</th>
      <th>数据格式</th>
      <th>维度(shape)</th>
      <th>非连续Tensor</th>
    </tr></thead>
  <tbody>
    <tr>
      <td>x1（aclTensor*）</td>
      <td>输入</td>
      <td>表示左矩阵A，对应公式中A。</td>
      <td><ul><li>不支持空Tensor。</li><li>数据类型必须为BFLOAT16。</li><li>shape为(M, K)或(B, M, K)，K维度必须与x2的K维度匹配。</li><li>3D输入时batch维必须与x2的batch维相等（不支持广播）。</li><li>M和K维度建议为16的倍数以获得最佳性能。</li></ul></td>
      <td>BFLOAT16</td>
      <td>ND</td>
      <td>2-3</td>
      <td>×</td>
    </tr>
    <tr>
      <td>x2（aclTensor*）</td>
      <td>输入</td>
      <td>表示右矩阵B，对应公式中B。</td>
      <td><ul><li>不支持空Tensor。</li><li>数据类型必须为BFLOAT16。</li><li>shape为(K, N)或(B, K, N)，K维度必须与x1的K维度匹配。</li><li>3D输入时batch维必须与x1的batch维相等（不支持广播）。</li><li>K和N维度建议为16的倍数以获得最佳性能。</li></ul></td>
      <td>BFLOAT16</td>
      <td>ND</td>
      <td>2-3</td>
      <td>×</td>
    </tr>
    <tr>
      <td>transposeA（bool）</td>
      <td>输入</td>
      <td>是否转置A矩阵。</td>
      <td><ul><li>默认值：false。</li><li>**当前仅支持 transposeA=false**，传入 true 将报错。</li></ul></td>
      <td>bool</td>
      <td>-</td>
      <td>-</td>
      <td>-</td>
    </tr>
    <tr>
      <td>transposeB（bool）</td>
      <td>输入</td>
      <td>是否转置B矩阵。</td>
      <td><ul><li>默认值：true。</li><li>**当前仅支持 transposeB=true**（DNExt列主序），传入 false 将报错。</li><li>transB=true 时B的shape为(N, K)，计算 C = A × B^T。</li></ul></td>
      <td>bool</td>
      <td>-</td>
      <td>-</td>
      <td>-</td>
    </tr>
    <tr>
      <td>y（aclTensor*）</td>
      <td>输出</td>
      <td>表示输出矩阵C，对应公式中C。</td>
      <td><ul><li>不支持空Tensor。</li><li>数据类型必须为BFLOAT16。</li><li>2D输入: shape为(M, N)；3D输入: shape为(B, M, N)，由x1和x2的shape推导得出。</li></ul></td>
      <td>BFLOAT16</td>
      <td>ND</td>
      <td>2-3</td>
      <td>×</td>
    </tr>
    <tr>
      <td>workspaceSize（uint64_t*）</td>
      <td>输出</td>
      <td>返回需要在Device侧申请的workspace大小。</td>
      <td>-</td>
      <td>-</td>
      <td>-</td>
      <td>-</td>
      <td>-</td>
    </tr>
    <tr>
      <td>executor（aclOpExecutor**）</td>
      <td>输出</td>
      <td>返回op执行器，包含了算子计算流程。</td>
      <td>-</td>
      <td>-</td>
      <td>-</td>
      <td>-</td>
      <td>-</td>
    </tr>
  </tbody></table>

- **返回值**

  aclnnStatus：返回状态码，具体参见[aclnn返回码](../../../docs/context/aclnn返回码.md)。

  第一段接口完成入参校验，出现以下场景时报错：

  <table style="table-layout: fixed; width: 1000px"><colgroup>
  <col style="width: 300px">
  <col style="width: 150px">
  <col style="width: 550px">
  </colgroup>
  <thead>
    <tr>
      <th>返回值</th>
      <th>错误码</th>
      <th>描述</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td>ACLNN_ERR_PARAM_NULLPTR</td>
      <td>161001</td>
      <td>x1、x2、y存在空指针。</td>
    </tr>
    <tr>
      <td rowspan="6">ACLNN_ERR_PARAM_INVALID</td>
      <td rowspan="6">161002</td>
      <td>x1或x2的数据类型不是BFLOAT16。</td>
    </tr>
    <tr>
      <td>y的数据类型不是BFLOAT16。</td>
    </tr>
    <tr>
      <td>x1或x2的shape维度不在支持的范围之内（仅支持2D和3D）。</td>
    </tr>
    <tr>
      <td>x1和x2的K维度不匹配。</td>
    </tr>
    <tr>
      <td>transposeA=true（当前不支持transA=true）。</td>
    </tr>
    <tr>
      <td>transposeB=false（registry-invoke路径不支持transB=false，仅支持DNExt列主序）。</td>
    </tr>
  </tbody></table>

## aclnnMatmulBf16

- **参数说明**

  <table style="table-layout: fixed; width: 1000px"><colgroup>
  <col style="width: 180px">
  <col style="width: 120px">
  <col style="width: 700px">
  </colgroup>
  <thead>
    <tr><th>参数名</th><th>输入/输出</th><th>描述</th></tr>
  </thead>
  <tbody>
    <tr><td>workspace</td><td>输入</td><td>在Device侧申请的workspace内存地址。</td></tr>
    <tr><td>workspaceSize</td><td>输入</td><td>在Device侧申请的workspace大小，由第一段接口aclnnMatmulBf16GetWorkspaceSize获取。</td></tr>
    <tr><td>executor</td><td>输入</td><td>op执行器，包含了算子计算流程。</td></tr>
    <tr><td>stream</td><td>输入</td><td>指定执行任务的Stream。</td></tr>
  </tbody></table>

- **返回值**

  aclnnStatus：返回状态码，具体参见[aclnn返回码](../../../docs/context/aclnn返回码.md)。

## 约束说明

- 确定性说明：aclnnMatmulBf16默认确定性实现。
- <term>Ascend 950PR/Ascend 950DT</term>：
  - 输入x1、x2和输出y的数据类型必须均为BFLOAT16。
  - x1的shape最后一维（K）必须等于x2的shape倒数第二维（K）。
  - M、N、K维度必须≥16（Blaze/tensor_api的BLOCK_CUBE=16对齐要求）。
  - M、N维度建议为16的倍数以获得最佳性能（尾块自动处理非对齐情况）。
  - 支持2D GEMM（x1: [M, K], x2: [K, N] → y: [M, N]）和3D BMM（x1: [B, M, K], x2: [B, K, N] → y: [B, M, N]）。
  - 3D BMM的batch维度不支持广播，x1和x2的batch维必须相等。
  - 不支持空Tensor、0元素Tensor。
  - 不支持非连续Tensor（Blaze/tensor_api要求GM地址连续）。
  - 不支持4:2稀疏（DAV_3510无此能力）。
  - 内部累加使用fp32类型，最终输出cast回bf16。
  - **transposeA=true 不支持**：当前版本仅实现 transA=false 路径。
  - **transposeB=false 不支持（registry-invoke路径）**：opbuild无法处理template/dual SEL，LayoutB硬编码为DNExtLayoutPtn (transB=true)。如需transB=false，请使用kernel-direct-invoke路径。

## 调用示例

示例代码如下，仅供参考，具体编译和执行过程请参考 `examples/run.sh` 或[编译与运行样例](../../../docs/context/编译与运行样例.md)。

### 2D GEMM 示例

```Cpp
#include <iostream>
#include <vector>
#include "acl/acl.h"
#include "aclnn_matmul_bf16.h"

#define CHECK_RET(cond, return_expr) \
    do {                             \
        if (!(cond)) {               \
            return_expr;             \
        }                            \
    } while (0)

int64_t GetShapeSize(const std::vector<int64_t>& shape)
{
    int64_t shapeSize = 1;
    for (auto i : shape) { shapeSize *= i; }
    return shapeSize;
}

static uint16_t FloatToBf16(float f)
{
    uint32_t bits;
    memcpy(&bits, &f, sizeof(float));
    return static_cast<uint16_t>(bits >> 16);
}

static float Bf16ToFloat(uint16_t bf16)
{
    uint32_t bits = static_cast<uint32_t>(bf16) << 16;
    float f;
    memcpy(&f, &bits, sizeof(float));
    return f;
}

template <typename T>
int CreateAclTensor(
    const std::vector<T>& hostData, const std::vector<int64_t>& shape,
    void** deviceAddr, aclDataType dataType, aclTensor** tensor)
{
    auto size = GetShapeSize(shape) * sizeof(T);
    auto ret = aclrtMalloc(deviceAddr, size, ACL_MEM_MALLOC_HUGE_FIRST);
    CHECK_RET(ret == ACL_SUCCESS, return ret);
    ret = aclrtMemcpy(*deviceAddr, size, hostData.data(), size, ACL_MEMCPY_HOST_TO_DEVICE);
    CHECK_RET(ret == ACL_SUCCESS, return ret);

    std::vector<int64_t> strides(shape.size(), 1);
    for (int64_t i = shape.size() - 2; i >= 0; i--) {
        strides[i] = shape[i + 1] * strides[i + 1];
    }
    *tensor = aclCreateTensor(
        shape.data(), shape.size(), dataType, strides.data(), 0,
        aclFormat::ACL_FORMAT_ND, shape.data(), shape.size(), *deviceAddr);
    return 0;
}

int main()
{
    // 1. 初始化 ACL
    int32_t deviceId = 0;
    aclrtStream stream;
    aclInit(nullptr);
    aclrtSetDevice(deviceId);
    aclrtCreateStream(&stream);

    // 2. 构造输入输出 aclTensor (BF16, ND)
    //    2D GEMM: A(M,K) × B(K,N) → C(M,N)
    //    transB=true 时 B 的列主序语义由 L2 层自动处理
    const int64_t M = 64, K = 64, N = 64;
    std::vector<int64_t> x1Shape = {M, K};
    std::vector<int64_t> x2Shape = {K, N};
    std::vector<int64_t> yShape  = {M, N};

    int64_t x1Size = GetShapeSize(x1Shape);
    int64_t x2Size = GetShapeSize(x2Shape);
    int64_t ySize  = GetShapeSize(yShape);

    // 生成 host 侧 BF16 数据（uint16_t 存储 bfloat16）
    std::vector<uint16_t> x1HostData(x1Size, FloatToBf16(1.0f));
    std::vector<uint16_t> x2HostData(x2Size, FloatToBf16(1.0f));
    std::vector<uint16_t> yHostData(ySize, 0);

    aclTensor* x1 = nullptr;
    void* x1DeviceAddr = nullptr;
    CreateAclTensor(x1HostData, x1Shape, &x1DeviceAddr, ACL_BF16, &x1);

    aclTensor* x2 = nullptr;
    void* x2DeviceAddr = nullptr;
    CreateAclTensor(x2HostData, x2Shape, &x2DeviceAddr, ACL_BF16, &x2);

    aclTensor* y = nullptr;
    void* yDeviceAddr = nullptr;
    CreateAclTensor(yHostData, yShape, &yDeviceAddr, ACL_BF16, &y);

    // 3. 第一段接口: 获取 workspace 大小
    bool transposeA = false;  // 仅支持 false
    bool transposeB = true;   // 仅支持 true (registry-invoke)
    uint64_t workspaceSize = 0;
    aclOpExecutor* executor = nullptr;
    aclnnStatus ret = aclnnMatmulBf16GetWorkspaceSize(
        x1, x2, transposeA, transposeB, y, &workspaceSize, &executor);
    CHECK_RET(ret == ACL_SUCCESS, printf("GetWorkspaceSize failed: %d\n", ret); return ret);

    // 4. 申请 workspace
    void* workspaceAddr = nullptr;
    if (workspaceSize > 0) {
        aclrtMalloc(&workspaceAddr, workspaceSize, ACL_MEM_MALLOC_HUGE_FIRST);
    }

    // 5. 第二段接口: 执行计算
    ret = aclnnMatmulBf16(workspaceAddr, workspaceSize, executor, stream);
    CHECK_RET(ret == ACL_SUCCESS, printf("aclnnMatmulBf16 failed: %d\n", ret); return ret);

    // 6. 同步等待并拷贝结果到 host
    aclrtSynchronizeStream(stream);
    std::vector<uint16_t> resultData(ySize, 0);
    aclrtMemcpy(resultData.data(), ySize * sizeof(uint16_t),
        yDeviceAddr, ySize * sizeof(uint16_t), ACL_MEMCPY_DEVICE_TO_HOST);

    // 验证: A=1.0, B=1.0 → C[i,j] = K * 1.0 = 64.0
    float expected = static_cast<float>(K);
    printf("C[0] = %f (expected %f)\n", Bf16ToFloat(resultData[0]), expected);

    // 7. 释放资源
    aclDestroyTensor(x1);
    aclDestroyTensor(x2);
    aclDestroyTensor(y);
    aclrtFree(x1DeviceAddr);
    aclrtFree(x2DeviceAddr);
    aclrtFree(yDeviceAddr);
    if (workspaceSize > 0) { aclrtFree(workspaceAddr); }
    aclrtDestroyStream(stream);
    aclrtResetDevice(deviceId);
    aclFinalize();
    return 0;
}
```

### 3D BMM (Batch MatMul) 示例

```Cpp
// 3D BMM: A(B,M,K) × B(B,K,N) → C(B,M,N)
// 仅需将 shape 从 2D 扩展为 3D，其余调用流程完全一致

const int64_t B = 4, M = 64, K = 128, N = 32;
std::vector<int64_t> x1Shape = {B, M, K};
std::vector<int64_t> x2Shape = {B, K, N};
std::vector<int64_t> yShape  = {B, M, N};

// x1/x2/y 的 aclTensor 创建、GetWorkspaceSize、aclnnMatmulBf16 调用
// 与 2D GEMM 示例完全一致，仅 shape 参数不同
// 注意: batch 维不支持广播，x1 和 x2 的 B 维必须相等
```

完整示例代码参见:
- ACLNN 调用: `examples/test_aclnn_matmul_bf16.cpp`
- GE IR 调用: `examples/test_geir_matmul_bf16.cpp`
- 编译运行脚本: `examples/run.sh` (支持 `--eager` 和 `--graph` 两种模式)