# Differential Testcase Generation Guide

本文档提供一种面向 Ascend C 算子测试用例生成的 differential testcase 参考方法，用于补充少量带 CPU Golden / reference 对比的高价值测试用例。

它不是独立测试系统，也不要求新增固定 runner。实际使用时，应优先沿用当前项目已有的测试工程结构，例如 C++ ST 测试工程中的 `ComputeGolden()`、`TestGoldenCorrectness()`、`GetTestCases()`、`RunTest()` 和 Mock / Real 模式。

## 适用场景

当测试开发中存在以下需求时，可以参考本方法：

- 算子有明确的 CPU Golden、PyTorch 参考实现或手写 reference。
- 需要为关键边界条件补充少量语义验证 case。
- 已有常规 shape / dtype case，但缺少高风险边界 case。
- 需要根据源码、Tiling 分支或算子规格生成更有诊断价值的测试输入。

如果 Golden 与目标算子规格存在已知差异，应以目标算子规格为准，不要强行用 differential case 判定实现错误。

## 场景来源

生成 differential testcase 时，可以从以下来源提取场景：

| 来源 | 关注点 |
|------|--------|
| 算子规格 | 数学公式、输入输出 shape、dtype、参数约束、特殊值语义 |
| ACLNN 接口文档 | 参数顺序、可选参数、属性、输出 shape 推导 |
| DESIGN.md | TilingKey、分支路径、UB 预算、数据流、精度策略 |
| 源码 / Tiling 逻辑 | dtype 分支、axis 分支、broadcast、format、尾块、尾核 |
| 已失败测试 | 最小失败输入、通过/失败边界、疑似风险维度 |

重点不是覆盖所有组合，而是生成少量能说明“为什么这个输入值得测”的 case。

## 高价值 Case 判断

优先保留具备以下特征的 case：

- 能命中明确的算子语义、Tiling 分支、Kernel 分支或边界条件。
- 能覆盖常规用例不容易表达的输入，例如 empty tensor、尾块、尾核、非对齐 shape、特殊值。
- Golden 与目标算子规格应当一致，失败后容易判断是输入、容差、规格还是实现问题。
- 输入规模可控，适合放进测试工程长期回归。

shape 可以作为触发路径或提高难度的因素，但不应只因为 shape 更大就认为 case 更有价值。

## 常见场景

| 场景类型 | 示例 |
|----------|------|
| 基础语义 | 正常输入、典型 shape、默认参数 |
| 数值边界 | 0、负值、极值、小值域、NaN / Inf |
| shape 边界 | 标量、单元素、empty tensor、broadcast |
| 参数边界 | 特殊 axis、可选参数、默认参数、枚举值 |
| dtype 边界 | FP32、FP16、BF16、整数类型或 Cast 路径 |
| CANN 路径边界 | 非对齐 shape、尾块、尾核、format / layout 差异 |

## 输入生成建议

如果使用模型或脚本辅助生成 testcase，建议先生成输入配置，再由测试工程代码显式实现：

- 每次只生成一个明确场景的输入。
- 使用固定 seed，或直接使用显式 values，让失败可以复现。
- 输入应匹配算子 schema、测试设计文档和参数约束。
- 不在输入生成阶段调用目标算子，也不在生成阶段判断 pass / fail。
- 不读写文件、不访问网络、不依赖环境状态。
- 控制输入规模，避免让单个 case 过大或运行过慢。

## 可选记录信息

如果项目已有测试用例格式，优先沿用现有格式。下面这些字段只是记录 differential case 时可以保留的信息，不要求固定为 JSON：

| 信息 | 说明 |
|------|------|
| case 名称 | 便于定位和回归 |
| 测试目标 | 说明该 case 验证哪个语义或边界 |
| 输入描述 | shape、dtype、显式 values，或 seed + 数据分布 |
| Golden 来源 | CPU reference、PyTorch API 或手写 reference |
| 标签 | 如 basic、broadcast、empty、fp16、tail-block |
| 命中路径 | 可选，说明期望覆盖的分支、Tiling 或边界 |

示例：

```text
case: relu_negative_zero_positive
target: 验证负值、零值、正值混合输入下的 ReLU 语义
input: float32 tensor, shape=[10], values=[-1.0, 0.0, 1.0, ...]
golden: CPU reference equivalent to torch.relu
tags: basic, zero, negative
```

## 对比建议

对比时保留最小必要信息即可：

- case id
- 输入 shape / dtype
- Golden 来源
- 目标实现输出
- rtol / atol 或精度标准来源
- 是否通过
- 失败时的最大误差或简短原因

精度标准优先参考算子规格；没有明确要求时，再参考 `/ops-precision-standard`。

## Prompt 参考

### 生成测试场景

```text
请根据以下算子信息，设计少量 differential testcase 场景：
- 算子名称：
- 算子规格或接口文档：
- DESIGN.md 中的 Tiling / Kernel 分支：
- CPU Golden / PyTorch reference 来源（如有）：
- 已知失败输入或边界条件（如有）：

要求：
1. 只生成高价值场景，不追求覆盖所有边界。
2. 每个场景说明 target、golden、tags 和期望命中的边界。
3. 优先覆盖基础语义、关键边界和 CANN 路径边界。
4. 输出结构化列表即可，格式可按项目现有测试文档调整。
```

### 生成输入配置

```text
请为以下 differential testcase 场景生成一组可复现输入：
- 场景：
- 算子参数签名：
- 支持 dtype / shape：
- 测试设计约束：

要求：
1. 包含 shape、dtype、values 或 seed + distribution。
2. 不输出 Python 代码。
3. 不调用目标算子。
4. 只生成一组输入。
5. 格式可按当前测试工程的 TestCase 结构调整。
```
