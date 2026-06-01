---
name: skill-creator
description: 创建或优化 CANNBot Skill 的治理型技能，按领域、算子开发范式和任务场景生成 SKILL.md、references/scripts/assets 结构，并联动 cannbot-skill-reviewer 做入库检查。当用户需要新增 skill、编写算子开发/调试/测试/性能优化 skill、补齐 CANNBot skill 创建流程、或把需求转成可提 PR 的 CANNBot Skill 时使用；关键词：算子、Ascend、NPU、开发、测试、调试、性能、API。
license: CANN-2.0
---

# CANNBot Skill Creator

创建或优化 CANNBot Skills 仓库中的 skill。核心目标是把一个真实需求转成可维护、可审查、可提 PR 的 skill 目录，而不是套用固定模板。

## 核心原则

- 先判断场景，再写模板；不要让所有算子 skill 共用同一套内容结构。
- 以仓库规范和相近 skill 为真源；不要把外部通用 skill 写法直接搬进 CANNBot。
- 保持渐进式披露：`SKILL.md` 写核心流程，细节放到 `references/`，可执行且稳定的重复操作才放 `scripts/`。
- 先设计边界，再填内容；每个 skill 都必须说明适用场景、非适用场景、输入要求、输出标准和失败处理。
- 创建后必须跑门禁；自动门禁 error 是阻塞项，不能用人工评分抵消。

## 工作流程

### Step 1：确认目标和仓库状态

1. 定位 CANNBot Skills 仓库根目录。
2. 执行 `git status --short --branch`，确认当前分支和未提交变更。
3. 从用户需求中抽取：
   - 新 skill 要解决的问题
   - 目标用户和触发语句
   - 所属领域：`ops`、`ops-lab`、`model`、`graph`、`infra` 或 plugin
   - 是否面向算子开发、算子调试、测试生成、性能优化或治理协作
4. 若用户只给出模糊诉求，先根据仓库现有分类做合理假设，并在最终说明中写明。

### Step 2：选择创建 profile

先读取 [profile-matrix.md](references/profile-matrix.md)，确定 skill 类型和放置目录。

如果需求涉及算子、Ascend C、PyPTO、Triton、TileLang、Catlass、UT/ST、Tiling、精度或性能，再读取 [ops-skill-profiles.md](references/ops-skill-profiles.md)，选择对应算子 profile。

每次只选择一个主 profile；多个能力可以组合，但必须有一个主职责。若两个职责都很重，拆成两个 skill 或一个 plugin/Team。

### Step 3：收集真源和相近样例

至少读取以下资料：

```bash
docs/STANDARDS.md
docs/CONTRIBUTING.md
infra/cannbot-skill-reviewer/references/statutory-rules.md
infra/cannbot-skill-reviewer/references/case-law-review.md
```

再按目标领域读取 2-3 个相近 `SKILL.md`。优先选择同目录、同开发范式、近期维护过的样例。

技术事实必须来自以下来源之一：

- 仓库内已有 skill、references、scripts 或模板工程
- CANN 官方文档、仓库规范、测试规则
- 用户明确提供的需求、源码路径、日志或设计材料

来源不明确时，不写成确定事实；改写成待确认项或输入要求。

### Step 4：设计目录结构

使用 [authoring-checklist.md](references/authoring-checklist.md) 检查结构。默认只创建必要文件：

```text
<domain>/<skill-name>/
├── SKILL.md
└── references/
    └── <topic>.md
```

只有在满足以下条件时才增加资源目录：

- `references/`：有场景矩阵、长示例、API 规则、验收标准或案例库需要渐进加载。
- `scripts/`：存在可重复、确定性强、容易写错的检查或生成逻辑，并且能本地验证。
- `assets/`：需要复制到用户产物中的模板、样例工程、静态资源。

不要在 skill 目录内创建 `README.md`、变更日志或说明性杂物。

### Step 5：编写 SKILL.md

`SKILL.md` 必须包含：

1. frontmatter：`name`、`description`、`license: CANN-2.0`。
2. 清晰工作流：每一步说明输入、动作和输出。
3. 边界条件：缺少信息、环境不可用、硬件不可测、范围扩大时如何处理。
4. 检查点：写文件、运行高风险命令、创建远端资源、范围变更前如何确认。
5. 参考资料列表：列出需要按场景读取的 `references/` 文件。

`description` 必须同时包含：

- 做什么：创建、优化、审查前整理、生成某类 skill。
- 何时触发：当用户要求新增 skill、生成算子 skill、补齐开发流程等。
- 关键词：至少包含领域关键词，如 `算子`、`Ascend`、`NPU`、`测试`、`调试`、`性能`。

### Step 6：补充引用资料

引用资料要服务于执行，不写泛泛教程。每个 reference 文件开头写清：

- 何时读取
- 解决什么决策
- 与 `SKILL.md` 的关系

长表格、profile、模板片段、评分细则、范式差异应放在 references 中，不挤进 `SKILL.md`。

### Step 7：验证和迭代

创建或修改完成后，在仓库根目录运行：

```bash
python tests/lib/skill_validator.py validate-skill <path-to-skill>/SKILL.md
python infra/cannbot-skill-reviewer/scripts/review_skill.py <path-to-skill>
```

如果新增或修改了脚本，运行代表性脚本测试。若改动影响多个 skill 或文档入口，再运行：

```bash
bash tests/run-tests.sh --fast
```

修复所有 `error` 后再整理 PR 说明。若无法运行某项验证，最终报告中必须说明原因。

### Step 8：更新仓库入口

满足以下情况时同步更新：

- 新增面向用户直接调用的 skill：更新 `docs/skills-usage.md`。
- 新增或调整贡献流程：更新 `docs/STANDARDS.md` 或 `docs/CONTRIBUTING.md`。
- 任何可提 PR 的新增能力：更新 `CHANGELOG.md`。

不要为了展示而改无关文档。

## 错误处理

- 需求缺失：如果缺少目标用户、触发场景或产物边界，先按最小可用 skill 生成草案，并把缺失信息写入输入要求；不能编造成熟事实。
- 目录冲突：如果目标目录已存在同名 skill，标记为 `blocked`，让用户选择更新已有 skill、改名或拆分，不要覆盖现有内容。
- 事实来源不足：如果技术依据无法追溯到仓库、官方资料或用户材料，降级为待确认项，禁止写成确定能力。
- 环境不可用：如果本地缺少 Python、bash、依赖或 NPU，运行能跑的门禁；无法验证的部分标记为 `dry_run` 或 `partial`。
- 门禁失败：如果 validator 不通过，先修复 `error`；如果 reviewer 结论为 `CONDITIONAL` 或 `REJECT`，按报告补强后 retry 一次。
- 范围扩大：如果创建过程中发现需要新增 plugin、agent、远端 Issue/PR 或跨领域重构，暂停并说明风险，等待用户确认。
- 脚本失败：如果新增脚本测试失败，优先修脚本和说明；无法恢复时回退脚本目录，只保留人工流程。
- 网络或权限失败：如果 GitCode、外部文档或远端 API 不可用，使用本地仓库材料作为 fallback，并在最终报告说明未验证项。

## 输出要求

完成后输出：

- 新增/修改文件列表
- 选用的 profile 和放置目录理由
- 已运行验证命令和结果
- 未验证项或需要用户后续处理的事项

## 参考资料

- [Skill 类型与放置矩阵](references/profile-matrix.md)
- [算子 Skill 差异化 profiles](references/ops-skill-profiles.md)
- [编写与验收检查清单](references/authoring-checklist.md)
