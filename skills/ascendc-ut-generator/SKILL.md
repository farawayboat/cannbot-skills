---
name: ascendc-ut-generator
description: AscendC算子UT生成器，支持多算子仓（ops-math/ops-nn/ops-transformer/ops-cv）。**在算子开发过程中必须使用此技能**：(1) ascendc-operator-developer 进入 Phase 1-3 开发阶段时 **自动启用** 进行 UT 用例开发 (2) 生成或补充 UT 测试用例 (3) 提升测试覆盖率至 80% 以上 (4) 用户提到"UT"、"单元测试"、"测试覆盖率"、"异常用例"、"op_api测试"、"op_host测试"、"op_kernel测试"时。**注意**：ST测试用例开发由 ascendc-operator-test-engineer 负责，不使用此技能。
---

# AscendC 算子 UT 生成器

> **标记说明**：⭐ 标记必须执行的关键步骤，跳过会导致 UT 生成失败或编译错误

## 核心理念

**UT生成 = 理解 + 规划 + 实现 + 验证**

1. **理解仓库结构**：每个算子仓有不同的目录结构和编译命令
2. **遵循TDD原则**：先写失败测试，再写通过测试
3. **分层独立测试**：op_host、op_api、op_kernel 三层独立
4. **追求80%覆盖率**：单算子覆盖率，非全局覆盖率

## 使用时机

**适用**：算子开发完成需要UT、补充测试用例、提升覆盖率、验证算子正确性

**不适用**：算子功能未实现、编译错误未解决、环境配置问题

---

## 前置要求

> 进入UT生成前**必须**完成以下三步

### 1. 确认算子仓和算子信息

| 信息项 | 来源 | 示例 |
|------|------|------|
| 算子仓 | 路径判断 | ops-math, ops-nn, ops-transformer, ops-cv |
| 算子名称 | 设计文档/目录 | abs, add, mul, softmax |
| SoC版本 | 设计文档 | ascend910b, ascend910_93, ascend950 |
| 支持的dtype | 设计文档 | FLOAT16, FLOAT, INT32 |

### 2. 加载仓库适配器 ⭐

> **必须先查阅适配器再编写UT** - 不同仓库的目录结构、编译命令、SoC版本有差异

**适配器配置**：
- ops-math → [references/repo-adapters/ops-math.md](references/repo-adapters/ops-math.md)
- ops-nn → [references/repo-adapters/ops-nn.md](references/repo-adapters/ops-nn.md)
- ops-transformer → [references/repo-adapters/ops-transformer.md](references/repo-adapters/ops-transformer.md)
- ops-cv → [references/repo-adapters/ops-cv.md](references/repo-adapters/ops-cv.md)

### 3. 检查算子源码结构

```bash
# 确认算子源码目录结构
ls -la <repo>/<category>/<op>/

# 确认UT目录是否存在
ls -la <repo>/<category>/<op>/tests/ut/
```

---

## 快速决策树

```
[前置检查] 已确认算子仓？已加载适配器？已检查源码结构？
    │
    └─ 否 → 先完成前置步骤
    └─ 是 → 继续
        │
        ├─ [P0 最高优先] op_host UT ⭐
        │   └─ 检查 op_host/ 目录 → 存在则编写（检测CompileInfo → RED→GREEN）
        │
        ├─ [P1 按需] op_api UT
        │   └─ 检查 op_api/ 目录 → 存在则编写（RED→GREEN）
        │
        ├─ [P2 按需] op_kernel UT
        │   └─ 检查 op_kernel/ 或 op_kernel_aicpu/ → 存在则编写
        │
        └─ [验证] 编译 → 单算子覆盖率 ≥ 80% → 生成报告
```

> **详细步骤** 参见各层详细指南 | **故障排除** 参见 [troubleshooting.md](references/troubleshooting.md)

---

## TDD 强制顺序

> **RED → GREEN → REFACTOR → VERIFY**

```
RED: 写异常用例（必须第一个写）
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
  - 单算子覆盖率 >= 80%
```

**禁止**：
- 先写正常用例再写异常用例
- 注释掉断言跳过测试
- 测试互相依赖

---

## UT层级说明

### 层级优先级

| 层级 | 优先级 | 创建规则 | 说明 |
|------|--------|----------|------|
| **op_host** | P0（优先创建）| 算子源码存在op_host/目录则必须创建 | AICPU类型算子可能没有op_host/目录 |
| **op_api** | P1（按需）| 存在op_api/则创建 | 根据源码结构决定 |
| **op_kernel** | P2（按需）| 存在op_kernel/则创建 | 特殊框架可能跳过 |

### 层级内容

| 层级 | 测试内容 | 框架 | 详细指南 |
|------|----------|------|----------|
| op_api | 参数校验、异常拦截 | TensorDesc + OP_API_UT | [op-api-ut-guide.md](references/ut-guides/op-api-ut-guide.md) |
| op_host | Tiling策略、Shape/Dtype推导 | TilingContextPara + ExecuteTestCase | [op-host-ut-guide.md](references/ut-guides/op-host-ut-guide.md) |
| op_kernel | Kernel计算逻辑 | GmAlloc + ICPU_RUN_KF | [op-kernel-ut-guide.md](references/ut-guides/op-kernel-ut-guide.md) |

### 目录结构

```
<repo>/<category>/<op>/tests/ut/
├── op_api/                    # [P1] 如支持则创建
│   ├── CMakeLists.txt
│   └── test_aclnn_<op>.cpp
├── op_host/                   # [P0] 通常必须有
│   ├── CMakeLists.txt
│   ├── test_<op>_tiling.cpp
│   ├── test_<op>_infershape.cpp
│   └── arch35/                # 芯片架构目录（如需要）
├── op_kernel/                 # [P2] AscendC Kernel（如支持）
│   ├── CMakeLists.txt
│   └── test_<op>.cpp
└── op_kernel_aicpu/           # [P2] AICPU Kernel（如支持）
    ├── CMakeLists.txt
    └── test_<op>.cpp
```

> **注意**：`op_kernel/` 和 `op_kernel_aicpu/` 是互斥的，不会同时存在

---

## 边界用例（必须测试）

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

```
1. 编译后先判断覆盖率类型：
   - 查看覆盖率报告中的文件路径
   - 如果包含多个算子路径 → 全局覆盖率，需提取
   - 如果仅包含当前算子路径 → 单算子覆盖率，可直接使用

2. 全局覆盖率处理（如需要）：
   - 使用 lcov --extract 提取单算子覆盖率
   - 详见 coverage-guide.md

3. 验证标准：行覆盖率 >= 80% 才算通过
```

### UT生成总结要求

每步成功后**必须**形成总结：

- 生成的UT文件路径
- 各层支持情况
- 覆盖率结果
- 遇到的问题及解决方案

总结模板：[references/ut-summary-template.md](references/ut-summary-template.md)

---

## 检查清单

**前置阶段**：
- [ ] 已确认算子仓类型
- [ ] 已加载仓库适配器 ⭐
- [ ] 已检查源码目录结构
- [ ] 已确认SoC/dtype/format

**op_api 层**（如支持）：
- [ ] **异常用例最先编写** ⭐
- [ ] 正常用例覆盖所有dtype
- [ ] **编译通过**

**op_host 层**（如支持）：
- [ ] **已检测CompileInfo类型** ⭐
- [ ] **使用正确的命名空间** ⭐
- [ ] 失败场景最先编写
- [ ] **编译通过**

**op_kernel 层**（如支持）：
- [ ] 确认Kernel类型（AscendC vs AICPU）
- [ ] **编译通过**

**验证阶段**：
- [ ] 判断覆盖率类型（全局 vs 单算子） ⭐
- [ ] 如为全局覆盖率，使用 lcov --extract 提取单算子覆盖率
- [ ] 行覆盖率 >= 80%
- [ ] 生成最终报告

---

## 参考资料

### 通用参考
- [common-build-commands.md](references/common-build-commands.md) - 通用编译命令参考
- [coverage-guide.md](references/coverage-guide.md) - 覆盖率统计指南

### 仓库适配器
- [ops-math.md](references/repo-adapters/ops-math.md) - ops-math仓库配置
- [ops-nn.md](references/repo-adapters/ops-nn.md) - ops-nn仓库配置
- [ops-transformer.md](references/repo-adapters/ops-transformer.md) - ops-transformer仓库配置
- [ops-cv.md](references/repo-adapters/ops-cv.md) - ops-cv仓库配置

### UT详细指南
- [op-api-ut-guide.md](references/ut-guides/op-api-ut-guide.md) - op_api UT详细指南
- [op-host-ut-guide.md](references/ut-guides/op-host-ut-guide.md) - op_host UT详细指南（Tiling + InferShape）
- [op-kernel-ut-guide.md](references/ut-guides/op-kernel-ut-guide.md) - op_kernel UT详细指南

### 专项指南
- [compileinfo-detection.md](references/compileinfo-detection.md) - CompileInfo类型检测
- [troubleshooting.md](references/troubleshooting.md) - 故障排除指南
- [ut-templates.md](references/ut-templates.md) - UT代码模板
- [ut-summary-template.md](references/ut-summary-template.md) - UT生成总结模板
