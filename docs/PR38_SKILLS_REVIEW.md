# PR_38 新增 Skills 修订版审查报告

> 对比基线：master 分支当前状态（已含 `ascendc-docs-gen` / `ascendc-registry-invoke-template` / `teams/ops-registry-invoke` / `agents/ascendc-ops-developer` / `agents/ascendc-ops-tester`）
>
> 审查日期：2026-04-10
> 审查范围：pr_38 分支相对 master 新增的 13 个 skill（commit 6ef5996，共 ~12000 行）

---

## 一、结论摘要

pr_38 新增 13 个 skill，合计 ~12000 行。与 master 实际状态对比后：

| 分类 | 数量 | Skills |
|------|------|--------|
| ❌ **拒收（与 master 重复）** | 5 | operator-dev, operator-project-init, operator-doc-gen, operator-precision-debug, operator-code-review |
| ⚠️ **修改后接纳（去重/合并/改名）** | 6 | operator-design, operator-testcase-gen, operator-code-gen, operator-compile-debug, operator-performance-eval, cann-operator-env-config |
| ✅ **接纳（真正增量）** | 2 | operator-precision-eval, operator-performance-optim |

**核心问题**：pr_38 在构建一条"ascend-kernel + PyTorch 自定义算子"平行流水线，而 master 已合入"ops-registry-invoke / ACLNN"完整流水线。两者在**编排层和模板层高度重叠**，需要先做架构决策再决定合入策略。

---

## 二、架构层冲突（必须先决策）

| 维度 | pr_38 方案 | master 现状 | 冲突性质 |
|------|-----------|------------|---------|
| 工程形态 | `ascend-kernel/csrc/ops/<op>/`（PyTorch 自定义算子 whl） | `ops/<op>/` add_example（op_api + op_host + op_kernel + op_graph + tests） | **两条并行链路**（direct-invoke vs registry-invoke） |
| 端到端编排 | `ascendc-operator-dev`（7 phase 串行 skill） | `teams/ops-registry-invoke/AGENTS.md`（4 phase + 迭代模型 + CP1-CP5） | **概念重复，master 更成熟** |
| Subagent 设计 | 无（全部塞进 skill） | `ascendc-ops-developer` / `ascendc-ops-tester` / `ascendc-ops-architect` / `ascendc-ops-reviewer` | **master 用 agent 分工，pr_38 用顺序 skill 链** |
| 工程初始化 | `ascendc-operator-project-init` + `templates/ascend-kernel/` | `ascendc-registry-invoke-template` + add_example（多架构 arch22/arch35，L0/L2 API） | **两套模板，面向不同链路** |
| 文档生成 | `ascendc-operator-doc-gen`（源码反向提取 → README.md） | `ascendc-docs-gen`（5 类模板：REQUIREMENTS / DESIGN / PLAN / aclnnOp / README） | **master 是总览型，pr_38 是 API 文档子集** |
| 命名风格 | `ascendc-operator-{name}`（引入新中缀） | `ascendc-{name}` / `ops-{name}`（STANDARDS.md 规范） | **pr_38 违反命名规范** |

**决策点**：pr_38 的"PyTorch direct invoke"链路是否保留？

- 保留 → 应镜像 registry-invoke 的组织方式，建立 `teams/ops-direct-invoke/` 对称分支，命名也对称（`ascendc-direct-invoke-template` ↔ `ascendc-registry-invoke-template`）
- 不保留 → pr_38 大部分 skill 应该拒收，只挑出增量价值合入

从 git status 看 tmp 目录已经出现 `teams/ops-direct-invoke/` 和 `teams/ops-registry-invoke/`，**倾向于双链路共存**，因此必须做命名和模板对称化改造。

---

## 三、13 个 Skill 逐项修订结论

### 3.1 ❌ 拒收清单（5 个）

#### ❌ `ascendc-operator-dev`（477 行）

- **重复对象**：master `teams/ops-registry-invoke/AGENTS.md`（576 行）
- **理由**：master 方案更成熟——4 phase + CP1-CP5 确认点 + 迭代模型（骨架/整合/全量）+ A1-Main/A1-P/A2/B 并行轨道；pr_38 只是 7 phase 串行 skill 链，缺少迭代、并行和检查点设计
- **违反原则**：项目 `AGENTS.md` 要求"编排逻辑应在 team 层而非 skill 层"
- **处置**：整体删除；若需保留 direct-invoke 链路，重构为 `teams/ops-direct-invoke/AGENTS.md`，复用 registry-invoke 的 phase / 迭代 / 并行轨模型

#### ❌ `ascendc-operator-project-init`（214 行 + templates/ascend-kernel/）

- **重复对象**：master `skills/ascendc-registry-invoke-template`
- **理由**：master 模板已含完整 `add_example/`（op_api/op_host/op_kernel/op_graph/tests/ut+st），支持 arch22/arch35 多架构、L0/L2 API；pr_38 的 `templates/ascend-kernel/` 是一套**没有多架构、没有 op_graph** 的子集，只服务 PyTorch 自定义算子
- **处置**：
  - 方案 A：直接删除（若不保留 direct-invoke 链路）
  - 方案 B：改名为 `ascendc-direct-invoke-template`，与 `ascendc-registry-invoke-template` 对称，明确"不覆盖 registry 链路"

#### ❌ `ascendc-operator-doc-gen`（348 行）

- **重复对象**：master `skills/ascendc-docs-gen`
- **理由**：master 已含 5 类文档模板（REQUIREMENTS / DESIGN / PLAN / aclnnOp / README），覆盖更全；pr_38 只做 README.md（API 文档），是 `ascendc-docs-gen` 的子集
- **处置**：删除 skill 本体；"从源码反向提取生成 API 文档"的能力作为补丁合入 master `ascendc-docs-gen/references/operator-readme-template.md`

#### ❌ `ascendc-operator-precision-debug`（215 行）

- **重复对象**：master `skills/ascendc-precision-debug`（9 references）
- **理由**：名称几乎相同（只差 `-operator-`），五阶段方法论思路一致（误差分析→代码审查→实验隔离→插桩定位→修复验证）
- **增量价值**：`examples/{fp16-no-upcast, gm-offset-error, ...}` 案例库是 master 没有的
- **处置**：删除 skill 本体；案例作为 examples/ 补丁合入 master `ascendc-precision-debug/examples/`

#### ❌ `ascendc-operator-code-review`（130 行）

- **重复对象**：master `skills/ascendc-code-review`
- **理由**：两者都用"假设检验 + 红线 + TopN"方法论；master references 覆盖 C++SecureCoding/CodeStyle/API/Performance/Precision
- **增量价值**：pr_38 的 7 references（numeric/memory/resource/input/concurrency/operator-interface/abi）按风险类别切分，角度有新意
- **处置**：删除 skill 本体；7 references 作为风险分类补丁合入 master `ascendc-code-review/references/`

---

### 3.2 ⚠️ 修改后接纳清单（6 个）

#### ⚠️ `ascendc-operator-design`（258 行）

- **重复部分**：`templates/design-template.md` 与 master `ascendc-docs-gen/references/detailed-design-template.md` 重叠
- **增量价值**：`references/general-tiling-principles.md` + `elementwise-tiling.md` + `reduction-tiling.md`（master `ascendc-tiling-design` 只有 8 类算子分类与 4 要素，没有具体 tiling 实现策略）
- **处置**：
  1. 删除 `templates/design-template.md`，复用 `ascendc-docs-gen` 的模板
  2. 将 3 份 tiling references 合并进 master `skills/ascendc-tiling-design/references/`
  3. Skill 本体删除

#### ⚠️ `ascendc-operator-testcase-gen`（181 行）

- **重复对象**：master `agents/ascendc-ops-tester` 承担"测试设计"职责，但无独立产物文档规范
- **增量价值**：`<op>-test-cases.md` 统一产物规范（TEST_SHAPES / GENERAL_SHAPES / BOUNDARY_VALUES / 算子标杆），明确被下游 precision-eval / performance-eval 读取
- **处置**：
  1. 改名为 `ascendc-ut-testcase-design`（符合 `ascendc-{name}` 命名规范）
  2. 纳入 `teams/ops-registry-invoke/` 和 `teams/ops-direct-invoke/` 流程，作为 `ascendc-ops-tester` agent 的标准产物规范
  3. 明确上下游数据流合约

#### ⚠️ `ascendc-operator-code-gen`（239 行）

- **冲突点**：代码生成应由 `ascendc-ops-developer` agent 承担（master 已有），skill 化限制灵活度
- **增量价值**：`references/GUIDE.md` 场景化加载策略 + `templates/elementwise_op_host.cpp` + `templates/row_op_kernel.cpp`
- **处置**：
  1. 删除 skill 本体（编排部分）
  2. 模板与 references 迁入 `ascendc-registry-invoke-template` 或独立为纯知识库 skill `ascendc-code-generation-references`
  3. 让 `ascendc-ops-developer` agent 按需读取

#### ⚠️ `ascendc-operator-compile-debug`（247 行）

- **重复对象**：master 已有 `ascendc-runtime-debug`（职责边界不清）
- **增量价值**：build → install → test 三循环 + 错误决策树
- **处置**：
  1. 作为新章节合并进 master `skills/ascendc-runtime-debug/SKILL.md`
  2. 删除独立 skill，避免用户选型困惑

#### ⚠️ `ascendc-operator-performance-eval`（343 行）

- **重复对象**：master 已有 `ops-profiling`（msprof + 8 CSV 指标）
- **增量价值**：固定 warmup=5 / active=5 + 强制双路径对比报告 + JSONL 用例 + 小算子拼接标杆 + `torch_npu.profiler` 采集流程
- **处置**：
  - 方案 A（推荐）：作为 `ops-profiling` 的扩展章节"torch_npu.profiler 对比评估"，统一性能 skill
  - 方案 B：保留独立 skill 但改名 `ascendc-torch-npu-profiler-eval`，明确与 `ops-profiling` 的职责分工
  - **严禁**两个性能 skill 并存不划边界

#### ⚠️ `cann-operator-env-config`（177 行）

- **重复对象**：master 无对应 skill
- **价值判定**：中等——多数内容可从官网获得，渐进式披露原则下必要性不高
- **处置**：
  1. 改名为 `cann-env-config`（去掉 `operator` 前缀，与算子开发无关）
  2. 内容精简为"触发条件 + 检测脚本 + 故障排查索引"，不抄录安装手册
  3. 纳入 `teams/ops-*-invoke/` 的前置环境章节

---

### 3.3 ✅ 接纳清单（2 个）

#### ✅ `ascendc-operator-precision-eval`（364 行）

- **master 现状**：`ops-precision-standard` 只给阈值表，无"≥30 例全覆盖 + 报告生成 + 与 testcase-gen 联动"的闭环
- **独特价值**：
  - 内嵌精度阈值（fp16=2⁻¹⁰ / bf16=2⁻⁷ / fp32=2⁻¹³）
  - 5 精度指标（MaxAbsErr / MeanAbsErr / MaxRelErr / MeanRelErr / CosineSim）
  - 与 `<op>-test-cases.md` 联动的完整工作流
  - 测试脚本 + 报告生成器 + Markdown 报告三件套
- **处置**：改名为 `ascendc-precision-eval`（去掉 `-operator-`），直接合入

#### ✅ `ascendc-operator-performance-optim`（444 行）

- **master 现状**：完全没有系统性性能优化方法论（`ops-profiling` 只做采集，`ascendc-api-best-practices` 只讲 API 级优化）
- **独特价值**：6 phase 性能优化闭环（基线 → 热点定位 → 假设 → 实验 → 回归 → 沉淀）
- **处置**：改名为 `ascendc-performance-optim`，直接合入

---

## 四、落地操作清单

### 4.1 PR 拆分方案

当前 pr_38 一次性动了 13 个 skill + 3 个 teams 目录，**必须拆分**才能 review 和合入：

| PR | 内容 | 规模 | 优先级 |
|----|------|------|--------|
| **PR-A** | `ascendc-precision-eval`（增量，直接改名合入） | 小 | 高 |
| **PR-B** | `ascendc-performance-optim`（增量，直接改名合入） | 小 | 高 |
| **PR-C** | tiling references 合并进 `ascendc-tiling-design` | 中 | 高 |
| **PR-D** | `ascendc-precision-debug` examples 补丁 + `ascendc-code-review` references 补丁 | 小 | 中 |
| **PR-E** | `teams/ops-direct-invoke/AGENTS.md` + `ascendc-direct-invoke-template`（若保留该链路） | 大 | 待决策 |
| **PR-F** | `ascendc-ut-testcase-design` 改名并纳入 team 流程 | 中 | 中 |
| **PR-G** | `ascendc-runtime-debug` 补充编译/安装/测试章节 | 小 | 中 |
| **PR-H** | `ops-profiling` 补充 torch_npu.profiler 章节 | 中 | 中 |
| **PR-I** | `cann-env-config` 改名 + 精简 | 小 | 低 |

### 4.2 显式删除清单（拆分完成后）

彻底删除，不合入任何目录：

- `skills/ascendc-operator-dev/`（被 teams/ops-registry-invoke 覆盖）
- `skills/ascendc-operator-doc-gen/`（被 ascendc-docs-gen 覆盖）
- `skills/ascendc-operator-code-review/`（合入 master 后删除）
- `skills/ascendc-operator-precision-debug/`（合入 master 后删除）
- `skills/ascendc-operator-project-init/`（若不保留 direct-invoke 链路则删除）
- `skills/ascendc-operator-code-gen/`（编排部分删除，references 迁移）
- `skills/ascendc-operator-compile-debug/`（合入 ascendc-runtime-debug 后删除）

### 4.3 命名对齐清单

全部移除 `ascendc-operator-` 中缀，改为 `ascendc-` 或 `ops-`：

| 原名 | 新名 |
|------|------|
| ascendc-operator-precision-eval | ascendc-precision-eval |
| ascendc-operator-performance-optim | ascendc-performance-optim |
| ascendc-operator-testcase-gen | ascendc-ut-testcase-design |
| ascendc-operator-performance-eval | ascendc-torch-npu-profiler-eval（若保留） |
| cann-operator-env-config | cann-env-config |
| ascendc-operator-project-init | ascendc-direct-invoke-template（若保留） |

---

## 五、给 pr_38 作者的建议

1. **先做架构决策**：确认"PyTorch direct invoke 链路"是否作为独立 team 保留。这决定了一半 skill 的存废。
2. **尊重 master 既有资产**：pr_38 的很多设计（编排 skill、doc-gen skill、project-init skill）实际上是在 master 有更成熟方案的情况下重复造轮子。合入前应先通读 master 的 `teams/ops-registry-invoke/AGENTS.md` 和 `skills/ascendc-docs-gen/`。
3. **遵守命名规范**：`{domain}-{name}` 是 `docs/STANDARDS.md` 的硬约束，`ascendc-operator-` 这套新前缀不符合规范。
4. **编排层纪律**：`AGENTS.md` 明确"渐进式披露、简洁精炼"，编排逻辑应放 team 层，不要在 skill 层做 7-phase 顺序串联。
5. **增量价值优先合入**：`precision-eval` / `performance-optim` / tiling references 这三块是真金白银，应作为独立小 PR 优先合入，不要被"重复编排"部分拖累。

---

## 六、一句话总结

> **pr_38 以"顺序 skill 链 + PyTorch 自定义算子"为中心构建的编排体系，在 master 已合入 `teams/ops-registry-invoke` + `ascendc-docs-gen` + `ascendc-registry-invoke-template` 的前提下，约 60% 内容与 master 重复或被更成熟的资产覆盖；真正值得接纳的只有精度评估、性能优化方法论、tiling references 三块增量，其他应走"合并补丁 / 重命名 / 迁移到 team 层"的路径，而不是原样合入。**
