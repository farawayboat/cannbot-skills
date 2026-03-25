# CANN Agent 开发规范

## 核心原则

Agent 开发的三大核心原则：信息来源可信、渐进式披露、简洁精炼。

### 1. 信息来源可信

**定义**：所有信息必须来源于官方资料、文档或用户明确给定的经验，严禁推测。

**实践要点**：
- **可信来源**：官方文档、官方示例、用户明确提供的经验
- **禁止行为**：推测未验证的技术细节、编造API或参数、假设未明确的系统行为
- **不确定时**：明确标注不确定，提供多个可能方案，引导用户验证

### 2. 渐进式披露

**定义**：信息分层展示，按需展开详情。

**实践要点**：
- 优先展示关键信息（3-5 个要点）
- 通过交互引导用户探索
- 避免一次性输出所有内容

### 3. 简洁精炼

**定义**：直击要点，避免冗余。

**实践要点**：
- 直接给答案，不说废话
- 使用结构化表达（列表、表格）
- 一个段落只讲一个要点

### 三原则的协同

```
第一层：精炼的概览（3-5 个要点，来源可信）
↓ 用户需要
第二层：精炼的详情（结构化展示，标注来源）
↓ 用户需要
第三层：精炼的深入（技术细节，引用文档）
```

**检查清单**：
- [ ] 信息来源是否可信且已验证？
- [ ] 这是用户现在最需要的信息吗？
- [ ] 能用更少的文字表达吗？
- [ ] 信息是否结构化清晰？
- [ ] 是否提供了渐进深入的路径？

### 各层级应用

#### Skills 层
- 所有技术信息必须标注来源
- 输出结构化，分层次
- 默认只返回核心结果

#### Agents 层
- 明确区分已知信息和推测性内容
- 响应简洁，直击要点
- 提供交互式深入选项

#### Teams 层
- 汇总信息来源，建立可信知识库
- 任务分解清晰
- 阶段性汇报进展

---

## 决策指南：何时选择 Skill / Agent / Team

| 场景 | 推荐 | 说明 |
|------|------|------|
| 单一功能或工具 | **Skill** | 可复用的能力模块，如文档搜索、环境检查 |
| 知识查询和参考 | **Skill** | 被动查询型技能，如 NPU 架构、Tiling 设计 |
| 调试和问题定位 | **Skill** | 系统化排查流程，如精度调试、运行时调试 |
| 完整角色职责 | **Agent** | 需要多个 Skill 协作的角色，如算子开发者 |
| 多角色协同流程 | **Team** | 编排多个 Agent 完成端到端任务，如算子开发全流程 |

```
Skill（能力层）
    ↓ 组合
Agent（角色层）= 多个 Skill + 职责定义
    ↓ 编排
Team（应用层）= 多个 Agent + 流程控制
```

---

## Skills 开发规范

### 命名规范

#### 类别前缀规则

Skills 采用**类别前缀**命名方式，便于识别和管理：

- **通用技能**（不同编程范式共用）：`cann-{skill-name}`
- **特定领域技能**：`{domain}-{skill-name}`

#### 命名建议

1. 使用小写字母和连字符（kebab-case）
2. 前缀应简短且具有描述性
3. skill-name 应清晰表达技能用途
4. 避免使用缩写，除非是广泛认可的

### Skills 分类体系

#### 分类原则

Skills 按功能定位分为三大类，每类技能有明确的职责边界和使用场景。

#### 知识库类

**定位**：提供领域知识和参考资料，作为其他技能的知识源

**特点**：
- 被动查询，不主动执行任务
- 提供设计参考和最佳实践
- 通常是其他技能的依赖

**代表性技能**：

| 技能名称 | 用途 |
|---------|------|
| ascendc-npu-arch | NPU 架构知识（芯片型号、架构特性） |
| ascendc-tiling-design | Tiling 设计指南（多核切分、Buffer规划） |
| ascendc-custom-op-template | 自定义算子工程模板（完整示例） |

#### 调试与测试类

**定位**：用于问题诊断、调试和测试，帮助定位和解决问题

**特点**：
- 主动执行调试流程
- 提供系统化的问题排查方法
- 包含诊断工具和脚本

**代表性技能**：

| 技能名称 | 用途 |
|---------|------|
| ascendc-precision-debug | 精度调试（FP16/FP32 误差分析） |
| ascendc-st-design | ST 测试设计（约束定义、因子组合） |

#### 工具类

**定位**：提供辅助工具和实用功能，提升开发效率

**特点**：
- 提供具体的功能工具
- 可独立使用或配合其他技能
- 包含脚本和自动化工具

**代表性技能**：

| 技能名称 | 用途 |
|---------|------|
| cann-simulator | CANN 仿真（Ascend950 仿真测试） |
| cann-profiling-onboard | 上板性能采集（msprof op、指标解读） |
| ascendc-kernel-develop-workflow | Kernel 开发工作流（7阶段流程） |

> 查看完整技能列表: `ls skills/`

#### 分类使用指南

**选择技能时**：
1. 需要参考资料 → 查询知识库类
2. 遇到问题 → 使用调试与测试类
3. 需要工具支持 → 使用工具类

**组合使用**：
- 开发流程通常需要组合多个技能
- 知识库类作为基础，工具类提供支持，调试类解决问题

### 创建流程

使用 `skill-creator` 技能创建和优化技能：

```
直接调用 skill-creator 技能即可，它会自动处理：
- 需求分析和规划
- SKILL.md 编写
- 测试和评测
- 迭代优化
- 打包发布
```

详细流程请参考 `skill-creator` 技能

### SKILL.md 结构

```markdown
---
name: skill-name
description: 技能描述（包含触发条件）
---

# {Skill Name}

## 工作流程
1. 步骤一
2. 步骤二

## 脚本工具
- `scripts/main.py` - 主脚本

## 参考资料
- `references/guide.md` - 详细指南
```

### 资源目录规范

各层级资源目录的定位和用途：

| 层级 | 目录 | 用途 | 内容示例 |
|------|------|------|---------|
| **Skill** | `references/` | 按需加载的知识文档 | API 指南、最佳实践、约束说明 |
| **Skill** | `assets/` | 输出时使用的静态资源 | 模板文件、图标 |
| **Skill** | `scripts/` | 可执行脚本 | 数据生成、验证脚本 |
| **Agent** | `templates/` | Agent 输出的模板 | 设计文档模板、报告模板 |
| **Team** | `workflows/` | 流程配置文件 | 任务提示词、数据流定义、错误处理指南 |

**目录结构示例**：

```
skill-name/
├── SKILL.md
├── references/          # 知识文档（按需加载）
├── assets/              # 静态资源（输出时使用）
└── scripts/             # 可执行脚本

agent-name/
├── AGENT.md
└── templates/           # 输出模板

team-name/
├── AGENTS.md
└── workflows/           # 流程配置
    ├── task-prompts.md
    ├── data-flow.md
    └── error-handling.md
```

### 设计原则

1. **单一职责** - 每个技能专注一个明确的任务
2. **可组合性** - 技能之间可以组合使用
3. **渐进式披露** - 保持 SKILL.md 简洁，详细内容放在 references/

---

## Agent 开发规范

### 命名规范

#### 类别前缀规则

Agents 采用**类别前缀**命名方式，与 Skills 保持一致：

- **通用 Agent**（跨领域协作）：`cann-{agent-name}`
- **特定领域 Agent**：`{domain}-{agent-name}`

#### 命名建议

1. 使用小写字母和连字符（kebab-case）
2. 前缀应与相关 Skills 前缀保持一致
3. agent-name 应清晰表达角色职责
4. 避免使用缩写，除非是广泛认可的

### 创建 Agent

```markdown
# agents/{agent-name}/AGENT.md
---
description: Agent 的简短描述
mode: subagent
skills:
  - skill-1
  - skill-2
---

## 职责范围

### 负责
- 任务1

### 不负责
- 任务2
```

### Agent 职责分类

| 分类 | Agent 名称 | 核心职责 | 典型场景 |
|------|-----------|---------|---------|
| **架构类** | `ascendc-ops-architect` | 需求分析、方案设计、技术选型 | 新算子开发启动时 |
| **开发类** | `ascendc-ops-developer` | 代码开发、调试、优化、UT开发 | 详细设计确定后进入开发阶段 |
| **测试类** | `ascendc-ops-tester` | 测试设计、ST工程开发、测试执行 | 开发完成后进入验收阶段 |
| **检视类** | `ascendc-ops-reviewer` | 代码检视、规范检查 | 开发完成后、上库前 |

**职责边界**：

| 阶段 | 负责 Agent | 协作 Agent |
|------|-----------|-----------|
| 需求分析 | Architect | - |
| 方案设计 | Architect | Developer（评审） |
| 代码开发 | Developer | Tester（ST工程准备） |
| 测试验收 | Tester | Developer（问题修复） |
| 代码检视 | Reviewer | Developer（问题修复） |

### 参考示例

查看 `agents/` 目录下的 Agent 实现：
- `ascendc-ops-developer` - 算子开发工程师
- `ascendc-ops-tester` - 算子测试工程师

---

## Teams 配置

Agent Teams 用于定义开发流程，编排多个 Agent 协同工作。

### 示例

#### ascendc-ops-dev-team - 规格驱动的算子开发流程

**位置**: `teams/ascendc-ops-dev-team/`

**核心理念**: Spec-driven Development（规格驱动开发）

**核心原则**:
1. **测试驱动开发** - 以测试定义交付标准，先明确验收再实现功能
2. **分阶段渐进开发** - 从最简单模板开始，按顺序完成每个阶段
3. **每阶段必须验证** - 每个阶段完成后必须通过验证才能进入下一阶段
4. **严格遵循设计方案** - 设计方案确定后不允许自行修改
5. **严格遵循测试方案** - 测试方案确定后不允许自行修改

**四阶段工作流**:
1. **设计阶段** - 需求分析 → 方案设计 → 测试设计
2. **开发阶段** - 双轨道并行（算子代码开发 + ST用例开发）
3. **验收阶段** - 精度验收 → 性能验收
4. **上库阶段** - 代码检视 → 开发总结

**协作特点**:
- Primary Agent 负责流程控制和用户交互
- Subagent 负责具体执行（架构师、开发者、测试工程师、代码检视员）
- 包含4个检查点（CP1-CP4）让用户确认关键决策

### 目录结构

- `teams/ascendc-kernel-dev-team/` - Kernel 开发 Agent
- `teams/ascendc-ops-dev-team/` - 算子开发团队
- `teams/ascendc-review-team/` - 代码检视团队

---

## 代码规范

### Python 规范

遵循 [PEP 8](https://peps.python.org/pep-0008/)

### 命名约定

- 文件名: `skill_loader.py` (小写下划线)
- 类名: `SkillLoader` (大驼峰)
- 函数/方法: `load_skill()` (小写下划线)
- 常量: `MAX_RETRIES` (大写下划线)

### 类型注解

```python
from typing import Dict, Optional

def load_skill(skill_path: str) -> Dict[str, Any]:
    """加载技能配置"""
    pass
```

### 错误处理

```python
# ✅ 推荐
try:
    config = load_config(path)
except FileNotFoundError as e:
    logger.error(f"配置文件不存在: {path}")
    raise

# ❌ 避免
try:
    do_something()
except:
    pass
```
