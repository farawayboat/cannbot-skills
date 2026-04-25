---
name: export-session
description: "导出会话记录并生成算子开发全流程分析报告。触发：当用户输入'生成xxx算子的开发报告'、'生成xxx报告'、'/export-session'时使用。用法: /export-session [-p <oc|cc>] [算子名|session-id] [选项]"
allowed-tools: Bash, Read
---

导出会话记录并按算子粒度生成独立分析报告，包含 Agent/Skill 使用统计和评估分析。

## 平台简写

| 简写 | 平台 | 数据源 |
|------|------|--------|
| **oc** | OpenCode | `~/.local/share/opencode/opencode.db` (SQLite) |
| **cc** | Claude Code | `~/.claude/projects/*.jsonl` (JSONL) |

## 平台自动检测

报告生成时自动检测当前会话环境：
- Claude Code 环境：默认使用 `cc`
- OpenCode 环境：默认使用 `oc`
- 可通过 `-p` 参数强制指定平台

## 内容过滤机制

报告生成时会自动过滤非算子开发相关的内容：

1. **Agent/Skill 相关性检测**: 
   - 排除OpenCode、Claude和本工具自身的 skill 讨论（explore、build、plan、export-session, session-export 等）

2. **Tool 操作路径检测**: 
   - Read/Write/Edit/Glob/Grep 操作目标包含算子代码路径（ops/{算子名}/）
   - Bash 命令包含算子相关操作（compile, build, test, npu-smi 等）

3. **内容关键词检测**: 
   - 消息需包含算子名路径（ops/{算子名}/）或 Ascend C 特有术语
   - 排除 skill/工具开发讨论（包含 skill、脚本、分析报告、统计逻辑等关键词）

4. **传播相关性**: 
   - 相关 user 消息后的 assistant 消息也标记为相关
   - 触发算子开发 Agent/Skill 的 user 消息标记为相关

5. **排除无关内容**: 
   - 排除 skill 开发、脚本调试、export-session 工具相关的讨论
   - 排除通用关键词（如 kernel、NPU、性能、测试）的误匹配

## 功能对比

| 功能 | oc | cc | 说明 |
|------|----|----|------|
| 生成报告 | ✅ | ✅ | 默认行为 |
| --list | ✅ | ✅ | 列出可用 session |
| --dir | ✅ | ✅ | 自定义输出目录 |
| --no-report | ❌ | ✅ | 仅导出会话记录 |
| --compact | ❌ | ✅ | 精简导出 |
| --no-thinking | ❌ | ✅ | 排除 thinking |
| --no-agents | ❌ | ✅ | 排除 subagent |

> **oc 平台导出会话记录**: 使用 OpenCode 的 `/export` 功能（内置命令）

## 输出文件 (默认目录: `./session-exports/`)

| 文件 | 说明 |
|------|------|
| `<算子名>-report.md` | oc/cc 通用分析报告 |
| `<session-id>.md` | cc 会话记录 (JSONL 导出) |

## 报告结构

### 模块一：收集各阶段任务

算子开发一般会有5个阶段，分别为：需求分析&设计、编码、UT、Review、ST，但并不固定。
需要你在各个阶段统计以下内容：
- 交互次数、Input/Output/CacheRead/Total Token、耗时、耗时分析
- 各阶段工作总结：主要工作内容和关键操作概览
- 阶段 Token 占比分析

**阶段定义**：主Session提供的TODO List中不同的步骤为一个阶段，或能够明显区分开的步骤为一个阶段。
**注意**：部分任务可能执行的是单阶段任务，或独立任务，这时候不需要区分阶段，直接以主体流程输出即可。

通用的阶段模板如下：
| 主体流程 | 子阶段 |
|-------|-------|
| **阶段一** | 1.1 开发准备、1.2 需求分析、1.3 方案设计、1.4 测试设计 |
| **阶段二** | 迭代一~三主线开发、穿刺验证、ST开发、汇合验证、修复阶段、精度或者功能调试、性能调优 |
| **阶段三** | 迭代一~三UT开发、UT修复 |
| **阶段四** | 文档与示例、代码检视、开发总结 |
| **......** | ------ |
| **阶段N** | ------ |

一个典型的阶段区分如下：
| 主体流程 | 子阶段 |
|-------|-------|
| **需求分析&设计** | 1.1 开发准备、1.2 需求分析、1.3 方案设计、1.4 测试设计 |
| **编码** | 迭代一~三主线开发、穿刺验证、ST开发、汇合验证、修复阶段、精度或者功能调试、性能调优 |
| **UT** | 迭代一~三UT开发、UT修复 |
| **Review** | 文档与示例、代码检视、开发总结 |
| **ST** | 精度验收、性能验收 |

一个典型的非阶段区分如下：
| 主体流程 | 子阶段 |
|-------|-------|
| **UT** | （1）UT设计、（2）UT开发、（3）UT修复 |


### 模块二：Agent和Skill 使用统计
按阶段统计各 Agent和Skill 的使用情况：
- Agent和Skill 名称及所属阶段
- 调用次数、Token 使用量、平均耗时
- 人工介入次数（调用后触发后续人工提示纠正行为）

Agent和Skill的阶段归属查看方式如下：
- 在TODO List所处的阶段内，执行的Agent或者Skill，那么就记录为与该阶段匹配
- 读取Agent、Skill的名称或者描述，基于描述与某个阶段进行匹配

**注意**： 以下是一些已知的Agent和Skill和阶段的匹配关系，不需要再进行分析。
**Agent 阶段归属**：
| Agent | 所属阶段 |
|-------|---------|
| `ascendc-ops-architect` | 需求分析&设计 |
| `ascendc-ops-developer` | 编码 |
| `ascendc-ops-tester` | ST |
| `ascendc-ops-reviewer` | Review |

**Skill 阶段归属**：
| Skill | 所属阶段 |
|-------|---------|
| `ascendc-npu-arch`, `ascendc-env-check`, `ascendc-tiling-design`, `ascendc-atvoss-design`, `ascendc-st-design` | 需求分析&设计 |
| `ascendc-api-best-practices`, `ascendc-registry-invoke-template`, `ascendc-direct-invoke-template`, `ascendc-runtime-debug`, `ascendc-precision-debug` | 编码 |
| `ascendc-ut-develop` | UT |
| `ascendc-code-review` | Review |
| `ascendc-performance-analysis`, `ops-precision-standard` | ST |
| `ascendc-docs-gen`, `ascendc-docs-search` | 全阶段通用 |

### 模块三：人工介入统计
#### 1、人工介入统计
**注意**： 只做统计不做分析
**人工介入的判定标准**：
分为主动介入和被动介入两种情况
- 主动介入（即Agent要求用户提供更多详细信息的时候）
    - Agent主动要求用户在多个选项中进行选择
    - Agent未查询到具体信息，主动要求用户提供更多的信息或者细节
    - Agent拿不定主意，主动要求用户提供确定的选择
    - 以及更多Agent主动要求用户提供帮助的情况
- 被动介入（即Agent正常运行中，用户主动打断或输入信息的时候）
    - Agent运行期间，用户通过interrupt的形式输入信息
    - Agent运行期间，用户通过"停止"的形式中断运行
    - 以及更多Agent正常运行，用户打断或输入信息的情况

每条人工介入统计包含以下字段：
| 列名 | 取值说明 |
|------|---------|
| 阶段 | 该介入发生时所处的阶段名称（来自**模块一**的阶段划分） |
| 触发Agent或Skill的名称 | 该介入前后触发的 Agent 或 Skill 名称，无则填 `-` |
| 介入内容 | 用户输入的原文摘要（≤80字） |
| 修复耗时 | 从本次介入到下一次用户输入的时间差 |

一个典型的人工介入统计如下：
| 阶段 | 触发Agent或Skill的名称 | 介入内容 | 修复耗时 |
|-------| -------| -------|-------|
| 阶段一 | `ascendc-ops-architect` | 补充该算子tensorflow的实现说明，完成竞品分析 | 1h10m |

#### 2、人工介入分析
**注意**：分析要根据**1、人工介入统计**的结果和**当时的上下文**分析，不要自行发挥。如果写出了超出**1、人工介入统计**中的内容，则会扣分。

- 人工介入分析方式：一般通过介入内容和当时的上下文来揣摩用户的意图，而用户的意图往往是埋怨模型能力不强、当前的输出不符合要求、环境存在问题、编译失败等，而人工介入分析需要正确识别用户意图，并且转化为具体的根因，以及给出优化建议。

每条人工介入分析包含以下字段：
| 列名 | 取值说明 |
|------|---------|
| 阶段 | 该介入发生时所处的阶段名称（来自**模块一**的阶段划分） |
| 触发Agent或Skill的名称 | 该介入前后触发的 Agent 或 Skill 名称，无则填 `-` |
| 介入内容 | 用户输入的原文摘要（≤80字） |
| 修复耗时 | 从本次介入到下一次用户输入的时间差 |

> 根因分类和优化建议由脚本根据上下文自动推断，不做硬编码枚举。

一个典型的人工介入分析如下：
| 阶段 | 介入原因 | 根因分类 | 优化建议 |
|-------|-------| -------|-------|
| 阶段一 | 方案中缺少竞品分析 | 技能缺陷 | xxx skill中需要补充竞品分析章节 |



下面给出典型场景实例，例如：
- 场景：
用户在发现模型输出不符合意图时，进行被动介入，并且输入"你应该在ops-sample仓里搜索Add算子作为参考"，这时候就能明白用户认为当前Agent的输出存在问题，并通过interrupt的形式给出输入信息。
人工介入分析结果：

| 阶段 | 介入原因 | 根因分类 | 优化建议 |
|-------|-------| -------|-------|
| 阶段二 | 编译失败 | 资料断点 | 建议补充资料 |


### 模块四：总结

- 开发效率：总耗时、总 Token、人工介入占比
- 关键发现：主要介入原因、Token 消耗最大阶段
- 改进建议：结合 Agent和Skill 评估给出具体建议

## 用法

| 命令 | 说明 |
|------|------|
| `/export-session -p oc` | oc: 生成当前会话报告 |
| `/export-session -p cc` | cc: 导出当前会话 + 生成报告 |
| `/export-session -p oc <算子名>` | 按算子名搜索关联 session, 生成报告 |
| `/export-session -p cc <算子名>` | 同上 + 导出会话记录 |
| `/export-session -p oc <算子名1>,<算子名2>` | 多算子批量生成报告 |
| `/export-session -p oc <session-id>` | 指定 session 生成报告 |
| `/export-session -p oc --list` | 列出所有可用 session |
| `/export-session -p cc --list` | 同上 |
| `/export-session -p cc --no-report` | 仅导出会话记录, 不生成报告 |
| `/export-session -p cc --compact` | 精简导出 (省略 tool 参数) |
| `/export-session -p cc --no-thinking` | 排除 thinking blocks |
| `/export-session -p cc --no-agents` | 排除 subagent 内容 |
| `/export-session -p oc --dir /path` | 自定义输出目录 |
| `/export-session -p cc --dir /path` | 同上 |

## Session ID 格式

| 平台 | 格式 | 示例 |
|------|------|------|
| oc | `ses_xxxx` | `ses_28e066f58ffeLJPxT5blvy7AqQ` |
| cc | UUID | `xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx` |

## 参数识别规则

- `ses_xxxx` 或 UUID 格式 → 识别为 session-id
- `snake_case` 格式 → 识别为算子名, 自动搜索相关 session
- 多个算子名用逗号分隔 → 分别生成各自报告

## 实现脚本

```bash
# ── 定位脚本目录 ──
SKILL_DIR=""
for candidate in \
    "$(pwd)/.opencode/skills/export-session/scripts" \
    "$(pwd)/.claude/skills/export-session/scripts" \
    "$(find "$(pwd)" -path "*/export-session/scripts" -type d 2>/dev/null | head -1)"; do
    if [ -n "$candidate" ] && [ -f "$candidate/session-report-unified.py" ]; then
        SKILL_DIR="$candidate"; break
    fi
done
if [ -z "$SKILL_DIR" ]; then
    echo "[error] 找不到 export-session 脚本目录" >&2; exit 1
fi

# ── 解析参数 ──
ARGS="$ARGUMENTS"

# 展开逗号分隔的算子名
EXPANDED_ARGS=""
for arg in $ARGS; do
    if echo "$arg" | grep -qE '^[a-z][a-z0-9_]{2,}(,[a-z][a-z0-9_]{2,})+$'; then
        EXPANDED_ARGS="$EXPANDED_ARGS $(echo "$arg" | tr ',' ' ')"
    else
        EXPANDED_ARGS="$EXPANDED_ARGS $arg"
    fi
done
ARGS=$(echo "$EXPANDED_ARGS" | xargs)

# 生成报告
python3 "$SKILL_DIR/session-report-unified.py" $ARGS --cwd "$(pwd)"
```

## 安装

将 `export-session/` 目录复制到目标项目的 `.opencode/skills/` 或 `.claude/skills/` 下即可使用。