# SamplePermute 迭代执行计划

## 迭代一穿刺列表

> 单 dtype = fp32，验证全载/分载两个 TilingKey；穿刺 bf16 全载

| 任务类型 | TilingKey | Dtype | NEED_CHUNK | 测试 Shape | 说明 |
|---------|-----------|-------|------------|-----------|------|
| 主线 | D_T_X=fp32, NEED_CHUNK=0 | float32 | 0（全载） | [64, 32] | 基础全载路径，小 m 小 n |
| 穿刺1 | D_T_X=fp32, NEED_CHUNK=1 | float32 | 1（分载） | [16384, 4] | 大 m 分块验证 |
| 穿刺2 | D_T_X=bf16, NEED_CHUNK=0 | bfloat16 | 0（全载） | [64, 32] | bf16 支持验证 |

**主线开发内容**：
- op_host: sample_permute_def.cpp（算子定义，仅注册 ascend910b）
- op_host: sample_permute_infershape.cpp（Shape 推导 [m,n] -> [n,m], dtype -> uint8）
- op_host/arch32: sample_permute_tiling.cpp（Tiling 实现，含全载/分载判定）
- op_kernel/arch32: sample_permute_tiling_data.h, sample_permute_tiling_key.h
- op_kernel: sample_permute_arch32.cpp（Kernel 入口模板）
- op_kernel/arch32: sample_permute.h（全载模式 Kernel 实现，fp32 路径）
- CMakeLists.txt

**穿刺1 验证目标**：分载模式（NEED_CHUNK=1）在大 m 下能正确分 chunk 完成计算

**穿刺2 验证目标**：bf16 输入路径，验证 Cast bf16->fp32 + Elementwise + Cast fp32->uint8

**并行要求**：主线 + 穿刺1 + 穿刺2 必须同一次响应发起

## 迭代二整合目标

整合迭代一全载 + 分载 + bf16 穿刺结果到主线代码，确保统一的模板分发逻辑。

**整合验证 Shape 集合**：

| Shape | Dtype | NEED_CHUNK | 说明 |
|-------|-------|------------|------|
| [64, 32] | fp32 | 0 | 基础全载 |
| [64, 32] | bf16 | 0 | bf16 全载 |
| [256, 128] | fp32 | 0 | 中等全载 |
| [16384, 4] | fp32 | 1 | 大 m 分载 |
| [16384, 4] | bf16 | 1 | bf16 分载 |

## 迭代二穿刺列表

> 验证边界 case

| 任务类型 | 验证目标 | Dtype | Shape | 说明 |
|---------|---------|-------|-------|------|
| 穿刺1 | 最小 shape | fp32 | [1, 1] | 单元素边界 |
| 穿刺2 | 单行输出 | fp32 | [1, 4096] | n=1 退化为 copy + elementwise |
| 穿刺3 | 单列输出 | fp32 | [4096, 1] | m 大 n=1 |

## 迭代三全覆盖目标

> 整合迭代二穿刺结果 -> 全功能覆盖

| 覆盖维度 | 内容 | 说明 |
|---------|------|------|
| 全 dtype | float32, bfloat16 | 两种输入数据类型均通过精度验证 |
| 边界 case | m=1, n=1, [1,1], m=全载阈值附近 | 边界值测试 |
| 空 tensor | 元素数为 0 | 直接返回，不崩溃 |
| 多核均衡 | n < coreNum, n 远大于 coreNum | 验证多核切分逻辑 |
| 大 shape | [32768, 256], [256, 32768] | 压力测试 |

**完整 dtype x shape 测试矩阵**：

| Shape | fp32 | bf16 |
|-------|------|------|
| [1, 1] | Y | Y |
| [64, 32] | Y | Y |
| [256, 128] | Y | Y |
| [1, 4096] | Y | Y |
| [4096, 1] | Y | Y |
| [16384, 4] | Y | Y |
| [32768, 256] | Y | Y |
| [256, 32768] | Y | Y |

## 穿刺结果判定

| 状态 | 处理 |
|------|------|
| 通过 | 复用穿刺代码，整合到主线 |
| 部分通过 | 分析差异点，参考穿刺逻辑修正后整合 |
| 失败 | 分析根因，在下一迭代重新实现，必要时调整设计方案 |

**穿刺通过标准**：
- 编译通过（Kernel 二进制生成）
- NPU 上运行不崩溃
- 精度达标（uint8 输出：绝对误差 <= 1）
