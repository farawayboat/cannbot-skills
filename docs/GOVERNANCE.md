# CANNBot Skills 治理规范

本文档定义 CANNBot Skills 生态的治理原则、合入规则与决策流程。

---

## 一、治理原则：成文法 + 判例法

采用 **成文法（Statutory Law）与判例法（Case Law）互补** 的治理模型：

### 1.1 成文法（格式规则，UT 看护）

**适用范围**：Skill / Agent / Team / PR 的基础格式和结构规范。

**执法机制**：以自动化测试（UT + 行为测试）作为唯一合规判断依据，无人为主观裁量空间。

| 成文法规 | 执法方式 | 规则集 |
|---------|---------|--------|
| SKILL.md 前置元数据格式 | `tests/unit/skills/test-structure.sh` | S-STR-01 ~ S-STR-16 |
| SKILL.md 内容质量 | `tests/unit/skills/test-content.sh` | S-CON-01 ~ S-CON-09 |
| AGENT.md 前置元数据格式 | `tests/unit/agents/test-structure.sh` | A-STR-01 ~ A-STR-09 |
| AGENT.md 内容质量 | `tests/unit/agents/test-content.sh` | A-CON-01 ~ A-CON-09 |
| AGENTS.md / Team 结构 | `tests/unit/teams/test-structure.sh` | T-STR-01 ~ T-STR-08 |
| AGENTS.md / Team 内容 | `tests/unit/teams/test-content.sh` | T-CON-01 ~ T-CON-03 |
| Team 版本号 | `tests/unit/teams/test-version.sh` | SemVer + marketplace 一致性 |
| 命名规范 (kebab-case / 域前缀) | 上述结构测试中 | S-STR-02, S-STR-10, S-CON-01 |
| 知识依赖单向性 | `tests/unit/skills/test-content.sh` | S-CON-07（渐进式披露约束） |

**原则**：
- 测试通过则格式合规，测试不通过则禁止合入。
- 成文法修改需同步更新测试规则文件（`tests/lib/rules.yaml`、`tests/lib/skill_validator.py`）及对应的 `test-*.sh`，确保规则与执法一致。
- 新增规则需在 PR 中提供动机说明和覆盖范围分析。

### 1.2 判例法（设计决策，讨论裁决）

**适用范围**：成文法无法覆盖的设计层面问题，需人工判断的场景。

**裁决机制**：
```
提出（Contributor） → 讨论（Committer + Contributor） → 决策（Committer）
                                                        ↓
                                              判例记录于 SIG 会议纪要
                                                        ↓
                                              存在争议 → 发起 SIG 重新讨论
```

**典型适用场景**（非穷尽）：
- Skill 功能边界划分（一个新 Skill 应独立存在还是并入已有 Skill）
- Agent 职责范围设计（某工作应由哪个 Agent 负责）
- Skill 分类归属（知识库类 vs 工具辅助类的边界判断）
- 知识依赖方向设计（哪个 Skill 是真源 Skill）
- 跨域 Skill 的领域归属
- 新域前缀的引入

**判例生命周期**：解决一类没出现过的问题 -> 记录判例 -> 形成基础规则 -> 发生争议时在 SIG 重新讨论。

### 1.3 事实来源原则

**一切规则和判例必须有事实来源**，包括但不限于：
- CANN 官方文档中的明确规定
- [CANN 社区代码仓](https://gitcode.com/cann)中的实际实现
- 用户在生产环境中的实际需求和反馈
- 自动化测试中积累的统计数据

禁止凭空制定规则，禁止以"我认为"替代事实依据。

---

## 二、合入规则

### 2.1 整体准入门槛

**以下情况禁止合入**：

| 禁止项 | 说明 |
|--------|------|
| 单元测试不通过 | 任何 error 级别规则失败 |
| 缺少事实来源 | Skill/Agent 内容无对应的可信来源（官方文档、社区代码、或用户明确提供） |
| 编造 API/参数 | 包含未验证的 API 名称、参数、行为描述 |
| 与已有内容功能重叠但无差异化价值 | 新 Skill 与现有 Skill 解决同一问题且无显著改进 |
| 质量低劣 | 描述模糊、步骤缺失、无法独立完成其声称的任务 |
| 不可测试 | 无法编写行为测试用例验证其效果 |

**以下情况可合入但需标注**：

| 情况 | 要求 |
|------|------|
| 实验性 Skill | 放入 `ops-lab/` 或对应实验目录，在 description 中标注 `[experimental]` |
| 部分功能未完成 | 在 SKILL.md 顶部明确标注限制和 TODO |
| 依赖尚在开发的组件 | 在 description 中声明前置条件 |

### 2.2 Plugins-Official 接纳标准

`plugins-official/` 是面向用户的**正式 Team / 应用插件**，有严格的准入标准：

| 标准 | 要求 |
|------|------|
| **生产价值** | 能产生可量化的较大生产价值，成果能在 CANN 社区中体现（如显著降低开发门槛、明显提升开发效率、解决多个用户反馈的共性问题） |
| **长期承诺** | 有持续演进和维护的明确计划（roadmap），有专职或明确指定的看护人 |
| **看护机制** | 有对应的 Issue 响应 SLA、PR Review 责任人和明确的升级路径 |
| **定位不重叠** | 与已有 official plugin 在应用定位上不重叠，或提供显著的差异化价值 |
| **测试覆盖** | 全部 L1 单元测试 + L2 行为测试通过，代码覆盖率达标 |
| **稳定性** | 已在 `ops-lab/` 或本地环境经历充分的验证周期 |

### 2.3 Plugins-Community 接纳标准

`plugins-community/` 是社区驱动的**非正式插件**，门槛较低：

| 标准 | 要求 |
|------|------|
| **基本质量** | L1 单元测试全部通过 |
| **事实来源** | 内容来自可信来源，无编造 |
| **有使用价值** | 对至少一部分用户有实际帮助（需在 PR 中说明目标用户和使用场景） |
| **非破坏性** | 不影响已有 official plugin 的正常运行 |

> Community plugin 不要求长期维护承诺，但若连续两个版本周期无更新且存在已知问题，将被标记为 `[unmaintained]`。

### 2.4 Community → Official 升级路径

Community plugin 在满足以下条件后可申请升级为 Official：

1. 已在 community 阶段积累**至少 3 个月**的实际使用数据
2. 提供生产价值的**量化佐证**（如用户反馈、使用量统计、效率提升数据）
3. 有明确的**长期维护计划**和**指定看护人**
4. 通过 Committer 评审

---

## 三、角色与职责

### 3.1 Committer

Committer 清单见 [SIG CANNBot 社区页面](https://gitcode.com/cann/community/tree/master/CANN/sigs/cannbot)。

- 负责判例法决策：就 Skill/Agent 设计问题进行讨论和裁决
- 负责 PR 合入审批
- 负责 Official plugin 准入评估
- 负责争议升级到 SIG 之前的一级裁决

### 3.2 Contributor

- 提交 Skill / Agent / Team / Plugin 的提案和实现
- 参与设计讨论，提供使用场景和需求的真实数据
- 对判例决策有异议时，可发起 SIG 重议请求

### 3.3 SIG（Special Interest Group）

> **SIG 信息**：[社区页面](https://gitcode.com/cann/community/tree/master/CANN/sigs/cannbot)（含 Committer 清单等正式信息） | [会议纪要 & 签到](https://etherpad-cann.meeting.osinfra.cn/p/sig-cannbot)

- 受理 Committer 层面无法达成共识的争议
- 讨论并修订治理规范本身
- 判例法规则升级为成文法的决策

---

## 四、提案与评审流程

### 4.1 新增 Skill

```
1. Contributor 在**代码仓讨论区**提交 Issue，包含：
   - 解决的问题和使用场景（附事实来源）
   - **案例佐证**：在讨论区通过真实案例说明该 Skill 解决的痛点（如典型报错场景、用户实际遇到的困难、同类问题的反复出现等）
   - 与已有 Skill 的差异分析
   - 初步的设计思路

2. Committer 审视：
   - 是否与已有 Skill 重叠
   - 分类归属是否合理
   - 知识依赖方向是否正确

3. Contributor 提交 PR，包含：
   - SKILL.md（遵循 SKILL.md 结构规范）
   - references/ 目录（如需）
   - 定制测试用例（如适用，位于 tests/behavior/skills/test-cases/）

4. CI 自动执行：
   - L1 单元测试（S-STR-* / S-CON-*）
   - L2 行为测试（B-*）
   - 增量 CI 仅测试变更组件

5. Committer 审批合入
```

### 4.2 新增 Plugin（Team）

```
1. Contributor 提交 Issue，包含：
   - Plugin 的目标用户和使用场景
   - 申请目标：plugins-official 还是 plugins-community
   - 对于 official 申请，附生产价值佐证和维护计划

2. Committer 审视评估，确定接纳层级

3. Contributor 提交 PR，包含完整的 AGENTS.md / agents/ / hooks/ / init.sh

4. CI 全量测试 + Committer 审批

5. 对于 official 的首次合入，需至少 2 位 Committer 的批准
```

---

## 五、判例记录

判例不单独上库，援引日期和来源即可，细节在 [SIG 会议纪要](https://etherpad-cann.meeting.osinfra.cn/p/sig-cannbot) 中体现。

**引用格式**：在相关 Issue / PR / SKILL.md 中以流水线方式引用，例如：

> *此设计决策依据 2026-04-15 SIG CANNBot 会议纪要第 3 项决议。*

---

## 六、规范修订

| 修订范围 | 流程 |
|---------|------|
| 成文法（测试规则） | PR → CI 通过 → Committer 审批 |
| 判例法变更（推翻已有判例） | 发起 SIG 讨论 → 达成共识 → 更新判例文件 |
| 本治理规范 | PR → 至少 2 位 Committer 审批 |
