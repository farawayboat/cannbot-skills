# blaze_matmul_example

基于 Blaze/tensor_api 的矩阵乘法自定义算子工程模板。

## 产品支持情况

| 产品 | 是否支持 |
| :--- | :---: |
| Ascend 950PR / Ascend 950DT | √ |
| Atlas A3 训练系列产品 / Atlas A3 推理系列产品 | × |
| Atlas A2 训练系列产品 / Atlas A2 推理系列产品 | × |

## 功能说明

矩阵乘法计算（无 bias）。支持 BF16/FP16 多种数据类型，内部使用 fp32 累加保证精度。

计算公式：

$$C = A \times B$$

支持转置属性：
- transposeA=false（默认）：A 不转置，shape 为 (M, K)
- transposeB=true（默认）：B 列主序存储，计算逻辑为 C = A × B^T

## 函数原型

每个算子分为两段式接口，必须先调用 `aclnnBlazeMatmulExampleGetWorkspaceSize` 接口获取计算所需 workspace 大小以及包含了算子计算流程的执行器，再调用 `aclnnBlazeMatmulExample` 接口执行计算。

```cpp
aclnnStatus aclnnBlazeMatmulExampleGetWorkspaceSize(
  const aclTensor  *x1,
  const aclTensor  *x2,
  bool             transposeA,
  bool             transposeB,
  const aclTensor  *y,
  uint64_t         *workspaceSize,
  aclOpExecutor    **executor)
```

```cpp
aclnnStatus aclnnBlazeMatmulExample(
  void           *workspace,
  uint64_t        workspaceSize,
  aclOpExecutor  *executor,
  aclrtStream     stream)
```

## 约束说明

- M/N/K >= 16（BLOCK_CUBE=16 对齐要求）
- transposeA=true 当前不支持
- transposeB=false 在 registry-invoke 不支持（opbuild 无法处理 template/dual SEL）
- 3D BMM 的 batch 维不支持广播

## 编译与运行

```bash
bash build.sh --soc=ascend950
```