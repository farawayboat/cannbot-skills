# ops-direct-invoke 工作流总结文档

## 1. 概述

**ops-direct-invoke** 是一套面向 **Ascend C Kernel 直调算子开发** 的完整 AI 辅助开发工作流。其核心产品名为 **CANNBot**，通过一个主 Agent + 三个 Subagent 协作，覆盖算子从环境检查、设计、开发、审查到性能验收的全生命周期。

适用场景：快速验证自定义算子、原型开发、学习研究（相比算子仓开发模式，周期更短、结构更轻）。

支持的 IDE 工具：OpenCode、Claude Code。

---

## 2. 目录结构

```
ops-direct-invoke/
├── AGENTS.md                          # 主 Agent (CANNBot) 定义
├── init.sh                            # 环境安装脚本
├── quickstart.md                      # 快速入门文档
└── workflows/
    ├── task-prompts.md                # Subagent 调用参数手册（唯一执行手册）
    ├── development-guide.md           # 编码规范、工程配置、审查清单
    ├── references/
    │   ├── review-checklist.md        # Reviewer 审查参考手册
    │   └── review-final-round.md      # 最终轮审查附加检查
    ├── scripts/
    │   ├── init_operator_project.sh   # 算子项目目录初始化脚本
    │   ├── verify_environment.sh      # 环境验证脚本 → 输出 environment.json
    │   └── verify_cmake_config.py     # CMakeLists.txt 合规性验证
    └── templates/
        └── design-template.md         # DESIGN.md 设计文档模板
```

外部依赖（通过 init.sh 从父仓库 `../../` 软链接）：
- `agents/` — 三个 Subagent 定义文件
- `skills/` — 全部可用技能模块
- `asc-devkit/` — API 文档、官方示例（通过 git clone 获取）

---

## 3. Agent 体系

### 3.1 主 Agent：CANNBot

| 属性 | 值 |
|------|-----|
| 定义文件 | `AGENTS.md` |
| 模式 | `primary`（主 Agent） |
| 直接使用的 Skill | `ascendc-docs-search`、`ascendc-precision-debug`、`ascendc-env-check` |

**核心职责**：
- 接收用户算子开发需求
- 按 Step 1→7 调度 Subagent 执行具体工作
- 执行环境检查（Step 1）
- 争议仲裁（Developer vs Reviewer 分歧时裁决）
- 汇报最终结果

**关键约束**：
- **禁止直接参与设计、开发或审查**，即使修复只有一行代码也必须调用 Subagent
- 调用 Subagent 前必须读取 `workflows/task-prompts.md` 中的完整 prompt，禁止自行编写或改写
- 修复循环超过 3 轮必须暂停上报用户

---

### 3.2 Subagent：ascendc-kernel-architect

| 属性 | 值 |
|------|-----|
| 定义文件 | `agents/ascendc-kernel-architect.md` |
| 模式 | `subagent` |
| 使用的 Skill | `ascendc-tiling-design`、`ascendc-npu-arch`、`ascendc-api-best-practices`、`ops-precision-standard`、`ascendc-docs-search` |

**核心职责**：
1. 需求分析 — 理解算子数学公式、输入输出规格
2. 算子设计 — 优先加载 `ascendc-tiling-design` 获取成熟方案，直接复用
3. 补充查询 — 仅对未覆盖的 API/特殊需求补充确认
4. 输出双文件 — `DESIGN.md`（技术设计）+ `PLAN.md`（开发计划）
5. 串讲回应 — 回应 Developer 对设计方案的质疑

**关键约束**：
- 禁止编写实现代码、执行编译
- 所有 API 必须经官方文档验证后才可写入设计方案
- 禁止合并 DESIGN.md 和 PLAN.md 为单文件

---

### 3.3 Subagent：ascendc-kernel-developer

| 属性 | 值 |
|------|-----|
| 定义文件 | `agents/ascendc-kernel-developer.md` |
| 模式 | `subagent` |
| 使用的 Skill | `ascendc-env-check`、`ascendc-api-best-practices`、`ascendc-docs-search`、`ascendc-precision-debug`、`ascendc-op-profiling`、`ascendc-direct-invoke-template`、`ascendc-runtime-debug` |

**核心职责**：
1. 读取设计方案（DESIGN.md）
2. 渐进式开发：模板骨架 → Tiling → Kernel 逻辑（每步编译通过）
3. 功能测试（Level 0~2）
4. 性能采集与优化（NPU 可用时）
5. 结果总结和文档编写
6. 设计串讲模式：以批判者身份审查 Architect 的设计方案

**关键约束**：
- 必须基于 `/ascendc-direct-invoke-template` 模板创建工程，禁止从零编写
- 禁止写死硬件参数
- 禁止猜测 API 用法，必须查阅文档

---

### 3.4 Subagent：ascendc-kernel-reviewer

| 属性 | 值 |
|------|-----|
| 定义文件 | `agents/ascendc-kernel-reviewer.md` |
| 模式 | `subagent` |
| 使用的 Skill | `ascendc-docs-search`、`ascendc-op-profiling`、`ops-precision-standard`、`ascendc-api-best-practices`、`ascendc-code-review` |

**核心职责**：
1. 独立构建验证（不信任 Developer 自报结果）
2. 代码质量评估（7 维度、100 分制）
3. PipeBarrier 逐项依赖分析
4. 独立精度测试
5. 最终轮交付件检查 + 代码清洁检查
6. 输出 `REVIEW.md`（含 PASS / FAIL / PASS WITH NOTES 判定）

**评分维度**（100 分制）：

| 维度 | 分值 | 内容 |
|------|------|------|
| 编译验证 | 10 | 独立编译成功、无警告 |
| 架构合规 | 15 | TPipe/TQue 模式、入口属性、定义顺序、内存配对、数据流 |
| 编码规范 | 15 | 矢量 API、API 约束、数据对齐、命名规范 |
| 性能优化 | 20 | 动态硬件参数、多核并行、流水线/双缓冲、同步策略、计算效率 |
| 测试覆盖 | 15 | 测试数据生成、验证脚本、Level 0 覆盖、精度标准 |
| 精度验证 | 10 | FP32/FP16/BF16 全用例 PASS |
| 文档 | 15 | README.md、数学公式、编译指南、API 映射、已知限制 |

**审查结论**：
- **PASS**：总分 ≥ 80 且无必须修复项
- **PASS WITH NOTES**：总分 70-79 且无必须修复项
- **FAIL**：总分 < 70 或存在必须修复项

---

## 4. 工作流程（Step 1→7）

```
Step 1: 环境检查（CANNBot 直接执行）
    ├── 运行 init_operator_project.sh 初始化项目目录
    ├── 运行 verify_environment.sh 验证环境
    └── 读取 environment.json 判断是否通过
        ├── all_passed == false → 停止，告知用户
        └── all_passed == true → 继续
            │
            ▼
Step 2: 设计（调用 Architect Subagent）
    ├── Architect 输出 DESIGN.md + PLAN.md
    └── 门禁：两个文件都存在才可继续
            │
            ▼
Step 2.5: 设计串讲（Architect ↔ Developer 质量关卡）
    ├── 2.5a: Developer（串讲模式）审查设计 → 输出 WALKTHROUGH.md
    ├── 2.5c: Architect（串讲回应模式）回应质疑 → 更新 WALKTHROUGH.md
    └── 2.5d: CANNBot 仲裁遗留分歧（如有）
            │  严格 1 轮，不做多轮往返
            ▼
Step 3: 开发（调用 Developer Subagent）
    ├── 基于模板渐进式开发（骨架 → Tiling → Kernel → 测试）
    ├── 若发现 design_issue → 回退 Step 2
    └── 完成判定：代码存在 + 编译通过
            │
            ▼
Step 4: 审查（调用 Reviewer Subagent）
    ├── 独立编译、7 维度评分、精度测试
    └── 输出 REVIEW.md
        ├── PASS / PASS WITH NOTES → 跳到 Step 6
        └── FAIL → 进入 Step 5
            │
            ▼
Step 5: 修复循环（最多 3 轮）
    ├── 5a: Developer 修复
    ├── 5b: Reviewer 复审
    │   ├── PASS → Step 6
    │   └── FAIL + 轮次 ≥ 3 → 暂停，上报用户
            │
            ▼
Step 6: 性能验收
    ├── NPU 不可用 → 跳过，标注原因
    └── NPU 可用 → Developer 采集性能数据
            │
            ▼
Step 7: 完成汇报
    ├── 最终判定（PASS / PASS WITH NOTES）
    ├── 总分
    ├── 代码路径
    ├── 性能概要
    └── 关键问题列表
```

---

## 5. Skill 清单与用途

下表列出工作流中所有涉及的 Skill 及其使用者：

| Skill 名称 | 用途 | 使用者 |
|------------|------|--------|
| `ascendc-tiling-design` | Tiling 设计方法论（场景路由、API 映射、Buffer 规划） | Architect |
| `ascendc-npu-arch` | NPU 架构知识（芯片特性查询） | Architect |
| `ascendc-api-best-practices` | API 使用最佳实践 | Architect、Developer、Reviewer |
| `ascendc-docs-search` | 文档资源索引（搜索 API 文档和示例） | CANNBot、Architect、Developer、Reviewer |
| `ascendc-precision-debug` | 精度调试（输出全 0、随机错误、Cast 错误等） | CANNBot、Developer |
| `ascendc-env-check` | 环境检查（NPU 设备查询） | CANNBot、Developer |
| `ascendc-direct-invoke-template` | Kernel 直调工程模板（CMakeLists.txt、.asc 骨架） | Developer |
| `ascendc-runtime-debug` | 运行时调试（aclnn 错误、超时） | Developer |
| `ascendc-op-profiling` / `ops-profiling` | 性能采集（msprof op 采集、CSV 解读、达标判定） | Developer、Reviewer |
| `ops-precision-standard` | 精度验证标准（atol/rtol 标准） | Architect、Reviewer |
| `ascendc-code-review` | 代码审查辅助 | Reviewer |

---

## 6. 文件产出物

一次完整算子开发流程产出以下文件（以算子名 `{op}` 为例）：

```
ops/{op}/
├── {op}.asc                    # Kernel 源码（.asc 扩展名）
├── CMakeLists.txt              # 编译配置
├── gen_golden.py               # Golden 数据生成脚本
├── run.sh                      # 运行脚本
├── README.md                   # 算子文档
├── build/                      # 构建目录
└── docs/
    ├── environment.json        # 环境检查结果（Step 1 生成）
    ├── DESIGN.md               # 技术设计文档（Architect 输出）
    ├── PLAN.md                 # 开发计划（Developer 持续更新）
    ├── WALKTHROUGH.md          # 设计串讲记录（Step 2.5 产出）
    ├── REVIEW.md               # 审查报告（Reviewer 输出）
    └── perf/
        └── round_NNN/          # 性能采集数据（每轮一个目录）
            └── summary.txt
```

---

## 7. 辅助脚本

| 脚本 | 路径 | 用途 |
|------|------|------|
| `init_operator_project.sh` | `workflows/scripts/` | 创建 `ops/{op}/` 目录结构（docs/、build/、test/、README.md） |
| `verify_environment.sh` | `workflows/scripts/` | 检查 CANN、bisheng 编译器、头文件、库、asc-devkit、NPU 可用性，输出 `environment.json` |
| `verify_cmake_config.py` | `workflows/scripts/` | 验证 CMakeLists.txt 是否满足 ASC 工程规范（find_package、LANGUAGES、链接库等） |

---

## 8. 安装与启动

```bash
# 克隆仓库
git clone https://gitcode.com/cann/skills.git
cd skills/teams/ops-direct-invoke

# 项目级安装（OpenCode）
bash init.sh project opencode

# 启动
opencode

# 示例 prompt
帮我开发一个 abs 算子，支持 float16 数据类型，shape 主要是 [1,128]、[4,2048]、[32,4096]
```

`init.sh` 主要操作：
1. 从父仓库软链接 skills/ 和 agents/（按白名单过滤 `ascendc-kernel-*`）
2. 链接 AGENTS.md（OpenCode）或 CLAUDE.md（Claude）
3. 链接 workflows/ 目录
4. 克隆/更新 `asc-devkit`（API 文档和示例）
5. 生成 `cannbot-manifest.json`（安装清单）
6. 执行健康检查

---

## 9. 争议仲裁机制

当 Developer 与 Reviewer 对审查结果有分歧时，由 CANNBot 直接仲裁：

1. 读取 REVIEW.md 中的争议内容
2. 查阅官方文档和示例
3. 做出裁决，写入 `REVIEW.md ## 仲裁记录`

**裁决优先级**（从高到低）：
1. 官方文档和示例
2. 精度问题参考 `/ascendc-precision-debug`
3. 性能争议参考 `/ops-profiling`（独立采集数据为准）
4. 实际可行性

---

## 10. 设计亮点

1. **职责严格隔离**：CANNBot 只调度不动手，Architect 只设计不编码，Developer 只编码不审查，Reviewer 只审查不修改
2. **设计前移（Shift-Left）**：Step 2.5 串讲机制让 Developer 在编码前发现设计缺陷，降低返工成本
3. **独立验证**：Reviewer 独立编译、独立精度测试、独立性能采集，不信任 Developer 自报数据
4. **幻觉防控**：所有 API 必须经官方文档验证，禁止猜测或假设 API 存在
5. **收敛保障**：修复循环最多 3 轮，串讲严格 1 轮，避免无限迭代
6. **Prompt 标准化**：CANNBot 禁止自编 prompt，必须从 `task-prompts.md` 读取标准模板
