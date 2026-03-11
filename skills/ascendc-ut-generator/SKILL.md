---
name: ascendc-ut-generator
description: Ascend C 算子 UT 生成与覆盖率增强，支持 ops-math/ops-nn/ops-transformer/ops-cv。**主动触发场景**：用户提及"UT"、"单元测试"、"覆盖率"、"测试用例"、"未覆盖代码"、"测试补充"、"提升覆盖率"等关键词时自动触发。当需要生成 UT、补充测试用例、提升覆盖率、分析未覆盖代码时使用。注意：ST 测试不适用。
---

# AscendC 算子 UT 生成器

## 核心理念

UT 生成遵循四步节奏：**理解 → 规划 → 实现 → 验证**。

1. **理解仓库结构** — 每个算子仓的目录布局和编译命令不同，先加载适配器再动手
2. **遵循 TDD 原则** — 异常用例先行，正常用例跟进（原因见下文 TDD 章节）
3. **分层独立测试** — op_host、op_api、op_kernel 各层互不依赖
4. **覆盖率目标** — 关注单算子而非全局覆盖率；UT 生成模式目标 80%+；覆盖率增强模式目标 90%+

## 使用时机

**适用**：算子开发完成后生成 UT、补充测试用例、提升覆盖率、验证算子正确性

**不适用**：算子功能尚未实现、编译错误未解决、环境配置问题

---

## 第一步：模式选择

> **进入主流程前，必须先判断走哪条路径。这是整个技能的核心决策点。**

### 检测方法

```bash
# 检查 tests/ut 目录下是否有测试文件
find <repo>/<category>/<op>/tests/ut -name "*.cpp" 2>/dev/null | head -5
```

### 决策逻辑

```
[UT 存在性检测] tests/ut/ 目录下是否有 .cpp 测试文件？
    │
    ├─ 是 → 【覆盖率增强模式】
    │   │
    │   └─ UT 已存在，跳转到"覆盖率增强流程"
    │       目标：提升现有覆盖率至 90%+
    │
    └─ 否 → 【UT 生成模式】
        │
        └─ UT 不存在，继续"UT 生成流程"
            目标：从零创建 UT，覆盖率 80%+
```

### 模式说明

| 模式 | 触发条件 | 目标 | 流程 |
|------|----------|------|------|
| **覆盖率增强模式** | tests/ut/ 下存在 .cpp 文件 | 覆盖率 90%+ | 跳转到 [覆盖率增强流程](#覆盖率增强流程) |
| **UT 生成模式** | tests/ut/ 下不存在 .cpp 文件 | 覆盖率 80%+ | 继续 [前置要求](#前置要求) → [UT 生成决策树](#ut-生成决策树) |

---

## 前置要求

跳过前置步骤会导致 UT 目录结构或编译命令选错，返工成本高。进入 UT 生成前完成以下三步：

### 1. 确认算子仓和算子信息

| 信息项 | 来源 | 示例 |
|------|------|------|
| 算子仓 | 路径判断 | ops-math, ops-nn, ops-transformer, ops-cv |
| 算子名称 | 设计文档/目录 | abs, add, mul, softmax |
| SoC版本 | 设计文档 | ascend910b, ascend910_93, ascend950 |
| 支持的dtype | 设计文档 | FLOAT16, FLOAT, INT32 |

### 2. 加载仓库适配器

不同仓库的目录结构、编译命令和 SoC 版本存在差异，先查阅对应适配器可以避免路径错误和编译失败：

- ops-math → [references/repo-adapters/ops-math.md](references/repo-adapters/ops-math.md)
- ops-nn → [references/repo-adapters/ops-nn.md](references/repo-adapters/ops-nn.md)
- ops-transformer → [references/repo-adapters/ops-transformer.md](references/repo-adapters/ops-transformer.md)
- ops-cv → [references/repo-adapters/ops-cv.md](references/repo-adapters/ops-cv.md)

### 3. 检查算子源码结构

```bash
ls -la <repo>/<category>/<op>/
ls -la <repo>/<category>/<op>/tests/ut/
```

---

## 覆盖率增强流程

**适用场景**：算子 UT 代码已存在，需要提升覆盖率。

**完整流程**（Phase CE-0 至 CE-5）详见 [coverage-enhancement-workflow.md](references/coverage-enhancement/coverage-enhancement-workflow.md)

### 核心步骤概览

| Phase | 任务 | 输出 |
|-------|------|------|
| CE-0 | 收集算子基本信息 | 框架、算子名、输出路径 |
| CE-1 | 获取初始覆盖率 | 覆盖率基线报告 |
| CE-2 | 分析与实现测例 | 新增测试用例 |
| CE-3 | 持续迭代优化 | 覆盖率提升报告 |
| CE-4 | 生成最终报告 | 可覆盖/无法覆盖代码清单 |
| CE-5 | 输出进入条件清单 | 参数配置指南 |

### 子智能体调用

- **基线覆盖率**：[baseline-coverage-agent.md](references/coverage-enhancement/baseline-coverage-agent.md)
- **测试实现**：[test-implementation-agent.md](references/coverage-enhancement/test-implementation-agent.md)

## UT 生成决策树

**适用场景**：UT 代码不存在，需要从零创建。

```
[前置检查] 算子仓已确认？适配器已加载？源码结构已检查？
    │
    └─ 否 → 先完成前置步骤
    └─ 是 → 继续
        │
        ├─ [P0 最高优先] op_host UT
        │   └─ 检查 op_host/ 目录 → 存在则编写（检测CompileInfo → RED→GREEN）
        │
        ├─ [P1 按需] op_api UT
        │   └─ 检查 op_api/ 目录 → 存在则编写（RED→GREEN）
        │
        ├─ [P2 按需] op_kernel UT
        │   └─ 检查 op_kernel/ 或 op_kernel_aicpu/ → 存在则编写（RED→GREEN）
        │
        ├─ [P3 按需] op_graph / graph_plugin UT
        │   └─ 部分算子存在（详见仓库适配器）→ 存在则编写
        │
        └─ [验证] 编译 → 单算子行覆盖率 + 函数覆盖率 ≥ 80% → 生成报告
                    │
                    └─ 覆盖率 < 80% → 跳转到"覆盖率增强流程"
```

> **详细步骤** 参见各层详细指南 | **故障排除** 参见 [troubleshooting.md](references/guides/troubleshooting.md)

---

## TDD 顺序：异常优先

异常用例先于正常用例编写，原因是：异常路径能快速暴露接口参数校验缺陷，发现问题的成本远低于在正常用例中调试；同时异常分支往往是覆盖率的薄弱点，优先覆盖有助于达成 80% 目标。

> **RED → GREEN → REFACTOR → VERIFY**

```
RED: 先写异常用例
  - nullptr → ACLNN_ERR_PARAM_NULLPTR
  - 无效dtype → ACLNN_ERR_PARAM_INVALID
  - shape不匹配 → ACLNN_ERR_PARAM_INVALID
  - 超过8维 → ACLNN_ERR_PARAM_INVALID
  ↓
GREEN: 写正常用例（在异常用例之后）
  - 每个支持的dtype/format组合
  - 基本功能验证
  ↓
REFACTOR: 优化测试代码
  - 提取公共Setup/Teardown
  - 改进断言可读性
  ↓
VERIFY: 验证覆盖率
  - 编译通过
  - 单算子行覆盖率 + 函数覆盖率 >= 80%
```

**避免以下做法**（会导致覆盖率虚高或问题遗漏）：
- 跳过异常用例直接写正常用例 — 异常分支得不到覆盖
- 注释掉断言跳过测试 — 覆盖率数字好看但实际未验证
- 测试之间互相依赖 — 单个失败会级联影响其他用例

> **op_kernel 层特殊说明**：AICPU 类型 Kernel 的异常场景有限，以正常计算验证为主；AscendC Kernel 仍应先覆盖边界输入再验证计算正确性。

---

## UT层级说明

### 层级优先级

| 层级 | 优先级 | 创建规则 | 说明 |
|------|--------|----------|------|
| **op_host** | P0（优先创建）| 算子源码存在 op_host/ 目录则创建 | AICPU类型算子可能没有 op_host/ |
| **op_api** | P1（按需）| 存在op_api/则创建 | 根据源码结构决定 |
| **op_kernel** | P2（按需）| 存在 op_kernel/ 或 op_kernel_aicpu/ 则创建 | 二者互斥 |
| **op_graph** | P3（按需）| 存在 op_graph/ 或 graph_plugin/ 则创建 | 见 ops-cv、ops-nn 适配器 |

### 层级内容

| 层级 | 测试内容 | 框架 | 详细指南 |
|------|----------|------|----------|
| op_api | 参数校验、异常拦截 | TensorDesc + OP_API_UT | [op-api-ut-guide.md](references/ut-guides/op-api-ut-guide.md) |
| op_host | Tiling策略、Shape/Dtype推导 | TilingContextPara + ExecuteTestCase | [op-host-ut-guide.md](references/ut-guides/op-host-ut-guide.md) |
| op_kernel | Kernel计算逻辑 | GmAlloc + ICPU_RUN_KF | [op-kernel-ut-guide.md](references/ut-guides/op-kernel-ut-guide.md) |
| op_graph | Graph 构图逻辑 | 见仓库适配器 | 按需参考 ops-cv/ops-nn 适配器 |

### 目录结构

```
<repo>/<category>/<op>/tests/ut/
├── op_api/                    # [P1] 按需创建
│   ├── CMakeLists.txt
│   └── test_aclnn_<op>.cpp
├── op_host/                   # [P0] 优先创建
│   ├── CMakeLists.txt
│   ├── test_<op>_tiling.cpp
│   ├── test_<op>_infershape.cpp
│   └── arch35/                # 芯片架构目录（如需要）
├── op_kernel/                 # [P2] AscendC Kernel（按需）
│   ├── CMakeLists.txt
│   └── test_<op>.cpp
├── op_kernel_aicpu/           # [P2] AICPU Kernel（与 op_kernel 互斥）
│   ├── CMakeLists.txt
│   └── test_<op>.cpp
└── op_graph/                  # [P3] Graph 层（按需，部分仓库支持）
    ├── CMakeLists.txt
    └── test_<op>.cpp
```

`op_kernel/` 和 `op_kernel_aicpu/` 互斥，同一算子只会存在其中一种。

---

## 边界用例

以下场景是覆盖率缺口的高发区域，每个适用层级都应包含对应测试：

| 类型 | 测试内容 | 示例 |
|------|----------|------|
| **空输入** | nullptr、空指针 | `x = nullptr` |
| **空Tensor** | 零元素tensor | `shape = {0}` |
| **无效类型** | 不支持的dtype | 期望FLOAT时传入INT8 |
| **边界值** | 维度极限 | 0维、8维tensor |
| **错误路径** | shape不匹配 | `(2,3) + (4,5)` |
| **非连续内存** | 非连续布局 | stride != shape计算值 |

---

## Agent 使用指南

### UT生成计数规则

```
尝试次数 = 0
每层编译失败 → 查阅troubleshooting → 尝试修复 → 尝试次数+1
当 尝试次数 >= 3 或 troubleshooting无法解决 → 报告问题
```

### 覆盖率验证规则

编译产物的覆盖率可能是全局的（包含多个算子），需要先判断类型再决定是否提取：

```
1. 编译后先判断覆盖率类型：
   - 查看覆盖率报告中的文件路径
   - 如果包含多个算子路径 → 全局覆盖率，需提取
   - 如果仅包含当前算子路径 → 单算子覆盖率，可直接使用

2. 全局覆盖率处理（如需要）：
   - 使用 lcov --extract 提取单算子覆盖率
   - 详见 [coverage-extraction-guide.md](references/coverage-enhancement/coverage-extraction-guide.md)

3. 验证标准：行覆盖率 >= 80% 且函数覆盖率 >= 80%（分支覆盖率 >= 80% 推荐但非必须）
```

### 为什么覆盖率增强使用子智能体

算子UT未覆盖分析和迭代需要很大的上下文空间。主智能体直接参与子智能体工作会影响对迭代的判断。因此，通过 `Task` 工具调用 `general-purpose` 子智能体，而非直接执行。

**重要规则**：
- 使用 `Task` 工具调用 `general-purpose` 子智能体
- **禁止**直接执行子智能体所分配的工作
- **禁止**跳过子智能体直接运行编译或分析命令

```
正确：Task(子智能体任务描述)
错误：直接运行编译命令或分析覆盖率
```

### UT生成总结要求

每步完成后形成总结，便于复盘和后续维护：

- 生成的UT文件路径
- 各层支持情况
- 覆盖率结果
- 遇到的问题及解决方案

总结模板：[ut-summary-template.md](references/guides/ut-summary-template.md)

---

## 快速命令参考

| 功能 | 命令 |
|------|------|
| 查看覆盖率 | `lcov --summary coverage.info` |
| 查找未覆盖行 | `lcov --list coverage.info \| grep ":0"` |
| 查找场景检测 | `grep -rn "IsCapable\|IsSupported" op_host/` |
| 查找条件分支 | `grep -rn "if.*return" op_host/` |
| 检测UT存在 | `find tests/ut -name "*.cpp" \| head -5` |

---

## 检查清单

> 完整版检查清单见 [ut-checklist.md](references/guides/ut-checklist.md)，以下为精简版核心项。

**前置阶段**：
- [ ] 已确认算子仓类型
- [ ] 已加载仓库适配器
- [ ] 已检查源码目录结构
- [ ] 已确认SoC/dtype/format

**覆盖率增强模式**（UT 已存在）：
- [ ] 已收集算子基本信息
- [ ] 已获取初始覆盖率基线
- [ ] 已分析未覆盖代码
- [ ] 已迭代实现测试用例
- [ ] 覆盖率达到 90%+
- [ ] 已生成最终报告

**UT 生成模式**（UT 不存在）：

**op_host 层**（P0，优先）：
- [ ] 已检测 CompileInfo 类型（不同类型使用不同命名空间，检测方法见 [compileinfo-detection.md](references/guides/compileinfo-detection.md)）
- [ ] **已配置 NodeAttrs**（InferShape/Tiling 测试必须包含算子属性，否则返回 GRAPH_FAILED）
- [ ] **已配置 NodeInputTd**（Tiling 测试必须包含 dtype/format 配置）
- [ ] 失败场景最先编写
- [ ] **编译通过**

**op_api 层**（P1，按需）：
- [ ] 异常用例最先编写
- [ ] 正常用例覆盖所有dtype
- [ ] **编译通过**

**op_kernel 层**（P2，按需）：
- [ ] 确认Kernel类型（AscendC vs AICPU）
- [ ] 边界输入先行（AscendC）或正常计算验证（AICPU）
- [ ] **编译通过**

**op_graph / graph_plugin 层**（P3，按需）：
- [ ] 确认是否存在 op_graph/ 或 graph_plugin/ 目录
- [ ] **编译通过**

**验证阶段**：
- [ ] 判断覆盖率类型（全局 vs 单算子）
- [ ] 如为全局覆盖率，使用 lcov --extract 提取单算子覆盖率
- [ ] 行覆盖率 >= 80% 且函数覆盖率 >= 80%
- [ ] 如覆盖率不达标，跳转到"覆盖率增强流程"
- [ ] 生成最终报告

---

## 参考资料

### 编译参考
- [common-build-commands.md](references/build/common-build-commands.md) - 通用编译命令参考

### 仓库适配器
- [ut-directory-patterns.md](references/repo-adapters/ut-directory-patterns.md) - UT目录结构通用模式
- [ops-math.md](references/repo-adapters/ops-math.md) - ops-math仓库配置
- [ops-nn.md](references/repo-adapters/ops-nn.md) - ops-nn仓库配置
- [ops-transformer.md](references/repo-adapters/ops-transformer.md) - ops-transformer仓库配置
- [ops-cv.md](references/repo-adapters/ops-cv.md) - ops-cv仓库配置

### UT详细指南
- [op-api-ut-guide.md](references/ut-guides/op-api-ut-guide.md) - op_api UT详细指南
- [op-host-ut-guide.md](references/ut-guides/op-host-ut-guide.md) - op_host UT详细指南（Tiling + InferShape）
- [op-kernel-ut-guide.md](references/ut-guides/op-kernel-ut-guide.md) - op_kernel UT详细指南

### 指南与检查清单
- [compileinfo-detection.md](references/guides/compileinfo-detection.md) - CompileInfo类型检测
- [troubleshooting.md](references/guides/troubleshooting.md) - 故障排除指南
- [ut-checklist.md](references/guides/ut-checklist.md) - UT生成完整检查清单
- [ut-summary-template.md](references/guides/ut-summary-template.md) - UT生成总结模板

### 覆盖率增强
- [coverage-extraction-guide.md](references/coverage-enhancement/coverage-extraction-guide.md) - 覆盖率提取指南
- [coverage-enhancement-workflow.md](references/coverage-enhancement/coverage-enhancement-workflow.md) - 覆盖率增强完整流程
- [baseline-coverage-agent.md](references/coverage-enhancement/baseline-coverage-agent.md) - 基线覆盖率获取智能体
- [test-implementation-agent.md](references/coverage-enhancement/test-implementation-agent.md) - 测试用例实现智能体

---

**版本**: 1.0 | **最后更新**: 2026-03-11