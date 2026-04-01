# AddRmsNorm 迭代执行计划

## 迭代一穿刺列表

> 单 dtype = fp16，验证全载/分载两个 TilingKey

| 任务类型 | TilingKey | Dtype | NEED_CHUNK | 测试 Shape | 说明 |
|---------|-----------|-------|------------|-----------|------|
| 主线 | D_T_X=fp16, NEED_CHUNK=0 | float16 | 0（全载） | [2, 128, 256] | 基础全载路径，小 hidden_size |
| 穿刺1 | D_T_X=fp16, NEED_CHUNK=1 | float16 | 1（分载） | [1, 4, 16384] | 大 hidden_size 分载路径 |

**主线开发内容**：
- op_host: add_rms_norm_def.cpp（算子定义，仅注册 ascend910b）
- op_host/arch32: add_rms_norm_tiling.cpp（Tiling 实现，含全载/分载判定）
- op_kernel/arch32: add_rms_norm_tiling_data.h, add_rms_norm_tiling_key.h
- op_kernel: add_rms_norm_arch32.cpp（Kernel 入口模板）
- op_kernel/arch32: add_rms_norm.h（全载模式 Kernel 实现，fp16 路径含 Cast）
- CMakeLists.txt

**穿刺1 验证目标**：分载模式（NEED_CHUNK=1）在大 hidden_size 下能正确完成双趟计算

**并行要求**：主线 + 穿刺1 必须同一次响应发起

## 迭代二整合目标

整合迭代一全载 + 分载两个 TilingKey 到主线代码，确保统一的模板分发逻辑。

**整合验证 Shape 集合（fp16）**：

| Shape | NEED_CHUNK | 说明 |
|-------|------------|------|
| [1, 1, 128] | 0 | 最小有效 shape |
| [2, 128, 256] | 0 | 基础全载 |
| [4, 512, 1024] | 0 | 中等全载 |
| [1, 1, 8192] | 0 | 全载边界附近 |
| [1, 4, 16384] | 1 | 分载 |
| [2, 32, 32768] | 1 | 大分载 |

## 迭代二穿刺列表

> 验证迭代三新增 dtype

| 任务类型 | 验证目标 | Dtype | Shape | 说明 |
|---------|---------|-------|-------|------|
| 穿刺1 | bf16 dtype 支持 | bfloat16 | [2, 128, 256] | 验证 bf16 Cast 路径 |
| 穿刺2 | fp32 dtype 支持 | float32 | [2, 128, 256] | 验证无 Cast 路径 |

## 迭代三全覆盖目标

> 整合迭代二穿刺结果 -> 全功能覆盖

| 覆盖维度 | 内容 | 说明 |
|---------|------|------|
| 全 dtype | float16, bfloat16, float32 | 三种数据类型均通过精度验证 |
| 边界 case | hidden_size=1, hidden_size=全载阈值附近, totalRows=1, 大 batch | 边界值测试 |
| 空 tensor | 元素数为 0 | 直接返回，不崩溃 |
| 2D 输入 | shape=[N, hidden_size] | 验证非 3D 输入场景 |
| 多核均衡 | totalRows < coreNum, totalRows 远大于 coreNum | 验证多核切分逻辑 |

**完整 dtype x shape 测试矩阵**：

| Shape | fp16 | bf16 | fp32 |
|-------|------|------|------|
| [1, 1, 128] | Y | Y | Y |
| [2, 128, 256] | Y | Y | Y |
| [4, 512, 1024] | Y | Y | Y |
| [1, 1, 8192] | Y | Y | Y |
| [1, 4, 16384] | Y | Y | Y |
| [128, 256] (2D) | Y | Y | Y |
| [1, 1, 1] | Y | - | - |

## 穿刺结果判定

| 状态 | 处理 |
|------|------|
| 通过 | 复用穿刺代码，整合到主线 |
| 部分通过 | 分析差异点，参考穿刺逻辑修正后整合 |
| 失败 | 分析根因，在下一迭代重新实现，必要时调整设计方案 |

**穿刺通过标准**：
- 编译通过（Kernel 二进制生成）
- NPU 上运行不崩溃
- 精度达标（fp16: atol=0.001, rtol=0.001; fp32: atol=0.0001, rtol=0.0001; bf16: atol=0.001, rtol=0.001）
