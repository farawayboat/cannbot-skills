# matmul_bf16

## 产品支持情况

| 产品 | 是否支持 |
| :--- | :---: |
| Ascend 950PR / Ascend 950DT | √ |
| Atlas A3 训练系列产品 / Atlas A3 推理系列产品 | × |
| Atlas A2 训练系列产品 / Atlas A2 推理系列产品 | × |
| Atlas 200I/500 A2 推理产品 | × |
| Atlas 推理系列产品 | × |
| Atlas 训练系列产品 | × |

> 本算子基于 Blaze/tensor_api 路径实现，tensor_api 的 Routing 表当前仅对 DAV_3510（Ascend950）提供有效派发。其他架构 Routing 表尚未提供有效特化。

## 功能说明

- 接口功能：完成 bfloat16 矩阵乘法计算（无 bias）。输入矩阵 A 和 B 均为 bfloat16 数据类型，输出矩阵 C 也为 bfloat16。内部使用 fp32 累加保证精度。
- 计算公式：

  $$C = A \times B$$

  其中 A 为左矩阵（shape: M×K 或 B×M×K），B 为右矩阵（shape: K×N 或 B×K×N），C 为输出矩阵（shape: M×N 或 B×M×N）。

- 支持转置属性：
  - transposeA=false（默认）：A 不转置，shape 为 (M, K)
  - transposeB=true（默认）：B 列主序存储，计算逻辑为 C = A × B^T

> **已知限制**：
> - **transposeA=true 不支持**：当前版本仅实现 transposeA=false 路径，传入 true 将返回 `ACLNN_ERR_PARAM_INVALID` 错误。
> - **transposeB=false 不支持（registry-invoke 路径）**：opbuild 无法处理 template/dual SEL，LayoutB 硬编码为 DNExtLayoutPtn (transposeB=true)。如需 transposeB=false，请使用 kernel-direct-invoke (<<<>>>) 路径。
> - **M/N/K < 16 不支持**：Blaze/tensor_api 的 BLOCK_CUBE=16 对齐要求。

## 函数原型

每个算子分为两段式接口，必须先调用 `aclnnMatmulBf16GetWorkspaceSize` 接口获取计算所需 workspace 大小以及包含了算子计算流程的执行器，再调用 `aclnnMatmulBf16` 接口执行计算。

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

## 参数说明

### aclnnMatmulBf16GetWorkspaceSize

| 参数名 | 输入/输出 | 描述 | 数据类型 | 数据格式 | 维度(shape) | 非连续Tensor |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| x1 | 输入 | 左矩阵 A。shape 为 (M, K) 或 (B, M, K)，K 维必须与 x2 的 K 维匹配。M 和 K 建议 16 倍数。 | BFLOAT16 | ND | 2-3 | × |
| x2 | 输入 | 右矩阵 B。shape 为 (K, N) 或 (B, K, N)，K 维必须与 x1 的 K 维匹配。K 和 N 建议 16 倍数。 | BFLOAT16 | ND | 2-3 | × |
| transposeA | 输入 | 是否转置 A 矩阵。默认 false。**当前仅支持 false**。 | bool | - | - | - |
| transposeB | 输入 | 是否转置 B 矩阵。默认 true。**当前仅支持 true**。transB=true 时 B shape 为 (N, K)。 | bool | - | - | - |
| y | 输出 | 输出矩阵 C。2D: (M, N)；3D: (B, M, N)。 | BFLOAT16 | ND | 2-3 | × |
| workspaceSize | 输出 | 返回需要在 Device 侧申请的 workspace 大小。 | - | - | - | - |
| executor | 输出 | 返回 op 执行器，包含了算子计算流程。 | - | - | - | - |

### aclnnMatmulBf16

| 参数名 | 输入/输出 | 描述 |
| :--- | :--- | :--- |
| workspace | 输入 | 在 Device 侧申请的 workspace 内存地址。 |
| workspaceSize | 输入 | 在 Device 侧申请的 workspace 大小，由第一段接口获取。 |
| executor | 输入 | op 执行器，包含了算子计算流程。 |
| stream | 输入 | 指定执行任务的 Stream。 |

### 返回值

aclnnStatus：返回状态码。

第一段接口完成入参校验，出现以下场景时报错：

| 返回值 | 错误码 | 描述 |
| :--- | :--- | :--- |
| ACLNN_ERR_PARAM_NULLPTR | 161001 | x1、x2、y 存在空指针。 |
| ACLNN_ERR_PARAM_INVALID | 161002 | x1 或 x2 的数据类型不是 BFLOAT16。 |
| ACLNN_ERR_PARAM_INVALID | 161002 | y 的数据类型不是 BFLOAT16。 |
| ACLNN_ERR_PARAM_INVALID | 161002 | x1 或 x2 的 shape 维度不在支持范围（仅 2D 和 3D）。 |
| ACLNN_ERR_PARAM_INVALID | 161002 | x1 和 x2 的 K 维度不匹配。 |
| ACLNN_ERR_PARAM_INVALID | 161002 | transposeA=true（当前不支持）。 |
| ACLNN_ERR_PARAM_INVALID | 161002 | transposeB=false（registry-invoke 路径不支持）。 |

## 约束说明

- 确定性说明：aclnnMatmulBf16 默认确定性实现。
- Ascend 950PR / Ascend 950DT：
  - 输入 x1、x2 和输出 y 的数据类型必须均为 BFLOAT16。
  - x1 的 shape 最后一维（K）必须等于 x2 的 shape 倒数第二维（K）。
  - M、N、K 维度必须 ≥ 16（BLOCK_CUBE=16 对齐要求）。
  - M、N 维度建议为 16 的倍数以获得最佳性能。
  - 支持 2D GEMM 和 3D BMM。
  - 3D BMM 的 batch 维不支持广播，x1 和 x2 的 batch 维必须相等。
  - 不支持空 Tensor、0 元素 Tensor、非连续 Tensor、4:2 稀疏。
  - 内部累加使用 fp32 类型，最终输出 cast 回 bf16。
  - transposeA=true 不支持。
  - transposeB=false 不支持（registry-invoke 路径）。

## 调用示例

### ACLNN 调用示例

参见 `examples/test_aclnn_matmul_bf16.cpp`。

```cpp
// 1. aclInit / aclrtSetDevice / aclrtCreateStream
// 2. 构造 aclTensor: x1(M,K) BF16, x2(K,N) BF16, y(M,N) BF16
// 3. aclnnMatmulBf16GetWorkspaceSize(x1, x2, false, true, y, &wsSize, &executor)
// 4. aclrtMalloc(&workspace, wsSize) if wsSize > 0
// 5. aclnnMatmulBf16(workspace, wsSize, executor, stream)
// 6. aclrtSynchronizeStream(stream)
// 7. 拷贝结果到 host 验证
```

### GE IR 调用示例

参见 `examples/test_geir_matmul_bf16.cpp`。

```cpp
// 1. GEInitialize / Session 创建
// 2. 构造 MatmulBf16 IR 算子: REG_OP(MatmulBf16).ATTR(transpose_a, false).ATTR(transpose_b, true)
// 3. AddGraph / RunGraph
// 4. 验证输出
```

## 编译与运行

参见 `examples/run.sh`，前置条件：

1. 算子包已编译并安装：`bash build.sh --soc=ascend950 && ./build/custom_opp_ubuntu_aarch64.run`
2. NPU 设备可用（Ascend950PR/Ascend950DT）
3. CANN 环境已配置：`source /home/y00949561/Ascend/cann/set_env.sh`

```bash
# ACLNN 调用示例
bash examples/run.sh --eager

# GE IR 调用示例
bash examples/run.sh --graph
```