# 算子计算流建模知识库

本知识库提供各算子的计算流建模知识，包括建模方法文档（`reference/<op_id>/`）和生成器脚本（`scripts/<op_id>/`）。由 `ascendc-perf-modeling-expert` 在理论建模阶段直接加载使用。

## 支持的算子

| `op_id` | 建模方式 | 建模文档 | 生成器脚本 |
|---------|---------|---------|-----------|
| `matmul_mxfp4` | 方式一（确定性 Tiling 思路驱动） | [reference/matmul_mxfp4/modeling_reference.md](reference/matmul_mxfp4/modeling_reference.md) | [scripts/matmul_mxfp4/tiling_gen.py](scripts/matmul_mxfp4/tiling_gen.py) |

各算子对 Shape 的粒度要求见对应 `modeling_reference.md` §1。

其他算子在补齐 `reference/<op_id>/modeling_reference.md` 前，一律返回 **该算子建模暂未支持**。

## 建模方式说明

### 方式一：确定性 Tiling 思路驱动

提供一个确定性的 Tiling 思路，用其生成具体用例的计算流程和流程中的 TilingData 字段。建模文档需包含**五要素**：

1. 该算子的输入、输出信息
2. 该算子的计算方式（kernel 侧计算流程），至少一种主路径
3. TilingData 字段与计算流程的绑定关系
4. 根据算子信息产出一种 TilingData，并说明各字段含义
5. 评价两套 tiling/计算流程是否相似；相似时区分数值调整与字段差异；不相似时说明流程设计原因

### 方式二：优化目标 + 探索框架驱动

提供一个优化目标、一个优化框架、一些探索限制，让模型自动推导出具体用例的计算流程和流程中的 TilingData 字段。建模文档需包含：

1. **优化目标**：明确算子性能优化要达成的目标
2. **优化路径**：描述从当前状态到优化目标的探索路径
3. **探索限制**：硬件资源、buffer 容量、对齐约束等探索边界
4. **探索流程结束后必须输出该 case 的 kernel 计算流程和流程中的 TilingData 数据**
5. **评价用户 Tiling 与生成的 TilingData 的区别**：对比两者差异并说明原因

## 知识资产

每个算子子目录下的资产：

| 资产 | 路径 | 说明 |
|------|------|------|
| 建模文档 | `reference/<op_id>/modeling_reference.md` | 建模五要素权威入口 |
| 计算流详解 | `reference/<op_id>/matmul_fp4_tiling_flow.md`（以 matmul_mxfp4 为例） | 计算流程与 Tiling 字段的详细推导 |
| 生成器脚本 | `scripts/<op_id>/tiling_gen.py` | 输入 Shape 参数，输出 TilingData |

## 扩展新算子

1. 创建 `reference/<op_id>/` 目录，编写 `modeling_reference.md`
2. 放入生成器脚本到 `scripts/<op_id>/`（如有）
3. 更新本文档的支持算子表

## 依赖

- 已支持算子：按 `modeling_reference.md` 中说明（如 `matmul_mxfp4` 仅需 Python 3 运行 `scripts/matmul_mxfp4/tiling_gen.py`，无需编译）。
