---
name: ascendc-testcase-generation
description: Ascend C 算子测试用例生成技能。用于根据算子规格、源码边界、Tiling/Kernel 分支、Golden/reference 和测试通过情况生成高价值测试用例；支持 differential testcase generation 与动态 case 难度生成。适用于需要生成、补充或迭代测试用例的 AscendC 算子开发流程。
---

# Ascend C 测试用例生成

本技能沉淀面向 Ascend C 算子的测试用例生成方法，重点解决两类问题：

1. 如何根据算子规格、源码边界、Tiling/Kernel 分支和 Golden/reference 生成高价值 differential testcase。
2. 如何在实现和修复循环中，根据 passed / failed 情况动态上升、下降或插值生成下一批 case。

本技能不绑定某一种调用方式。Kernel 直调、注册调用 ST 测试工程、UT/白盒补测都可以按需引用其中的方法。

## 使用场景

| 场景 | 推荐参考 |
|------|----------|
| 需要生成带 CPU Golden / reference 对比的测试 case | `references/differential-testcase-generation.md` |
| 需要根据失败边界动态补充 case | `references/dynamic-case-difficulty.md` |
| 基础 case 通过但边界 case 失败 | `references/dynamic-case-difficulty.md` |
| 需要根据源码、Tiling 分支或已失败输入生成更有诊断价值的 case | `references/differential-testcase-generation.md` |

## 使用原则

- 优先生成少量高信息量 case，不追求一次覆盖所有组合。
- case 难度应来自算子语义和实现风险，数据规模只是其中一个因素。
- 生成输入时优先保持可复现：固定 seed，或使用显式 values。
- 如果已有测试工程格式，优先沿用现有格式，不强制新增 JSON schema。
- 不直接执行未经审查的模型生成代码，不引入额外 runner 或任务队列。

## 参考文件

- **[differential-testcase-generation.md](references/differential-testcase-generation.md)** - 基于算子规格、源码边界和 Golden/reference 生成高价值 differential testcase。
- **[dynamic-case-difficulty.md](references/dynamic-case-difficulty.md)** - 基于 passed / failed 情况动态生成不同难度层的测试用例。
