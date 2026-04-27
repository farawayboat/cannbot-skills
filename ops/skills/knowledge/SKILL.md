---
name: knowledge
description: CANNBot 算子开发知识沉淀与反馈中枢。统一归档失败/模板/反模式/调优经验/few-shot 五类资产，向下游 Agent 检索并注入；采用"双路径采集（Claude Code 原生 hook + Agent 自采）+ 双层存储（个人本地 + 团队仓库）+ promote 闸门"架构。触发场景：(1) 算子开发会话结束需归档 (2) 下游 Agent 需检索领域知识 (3) 知识库定期精炼 (4) 个人本地知识晋升到团队仓库。
---

# Knowledge Skill — 知识沉淀与反馈中枢

> 状态：骨架（v0.3）

## 一、定位

knowledge Skill 是 CANNBot 的横切层，服务三类工作：

- **写入侧（沉淀）**：归档失败 / 模板 / 反模式 / 调优经验 / few-shot
- **读取侧（反馈）**：检索并注入到下游 Agent 的 Prompt
- **维护侧（熵减）**：定期精炼，防止知识从加速器变减速器

## 二、核心架构（三条正交设计轴）

### 轴 1：双路径采集

| 路径 | 视角 | 数据源 | 长项 |
|---|---|---|---|
| A：原生机制 | 观察者 | 工具 transcript + hooks + otel | 零侵入、全覆盖、失败兜底 |
| B：Agent 自采 | 当事人 | Agent 主动调 archive.py | 根因精准、schema 稳定、跨工具可移植 |

**A 采"过程"，B 采"判断"**——两路融合形成完整图谱。

### 轴 2：双层存储

| 层 | 位置 | 入 git | 用途 |
|---|---|---|---|
| 本地层 | `~/.cannbot/knowledge/local/` | 否 | 个人原始候选、未脱敏数据 |
| 仓库层 | `ops/skills/knowledge/data/` | 是 | 已脱敏、已审核的团队共识 |

**仓库层只接受 `promote.py` 产生的 PR**，任何采集路径都不直接写仓——硬约束。

### 轴 3：双工具兼容（路线图，骨架阶段未实现）

| 工具 | 配置文件 | Transcript | Tier |
|---|---|---|---|
| Claude Code | `.claude/settings.json` + `CLAUDE.md` | `~/.claude/projects/<encoded-cwd>/<session>.jsonl` | Tier 1（首发实现） |
| OpenCode (sst/opencode) | `opencode.json` + `AGENTS.md`（也读 CLAUDE.md） | `~/.local/share/opencode/storage/session/<id>/` | Tier 1/2（P1 引入 adapter） |

**兼容策略**（实现细节留待 P1 PR）：
- 引入 `adapters/{tool}/`，业务逻辑（archive / retrieve / feedback / refine / promote）工具无关
- 新增 `schemas/unified_event.schema.json`（UES）作为 hook 与业务层之间的契约
- `event_ingest.py` 作为所有 hook 的共同入口，按 `tool_origin` 路由
- 能力分级承诺：不追求 100% 等价，KPI 容忍 Tier 2/3 字段缺失（如 OpenCode 早期可能拿不到精细 token 统计）

P0 骨架阶段先用 Claude Code 单工具验证；P1 引入 OpenCode adapter 时配套真机测试。

## 三、协议入口

| 协议 | 文档 | 何时读 |
|---|---|---|
| 归档 | `references/archive-protocol.md` | 写入侧（A+B 协同） |
| 检索 | `references/retrieve-protocol.md` | 读取侧（双层叠加） |
| 反馈 | `references/feedback-protocol.md` | L1-L4 命中回写 |
| 熵减 | `references/refine-protocol.md` | 定期精炼六阶段 |
| 多人协作 | `references/multi-user-workflow.md` | 本地 → 仓 promote 流程 |
| 原生集成 | `references/native-integration.md` | 与 Claude Code/OpenCode 对接 |

## 四、Schema 入口

5 类资产 JSON Schema 见 `schemas/`：
- `failure_record.schema.json`
- `template_metadata.schema.json`
- `anti_pattern.schema.json`
- `tuning_experience.schema.json`
- `feedback_event.schema.json`

## 五、当前阶段

P0 骨架阶段：仅有协议文档与 schema，尚无 `scripts/`、`hooks/`、`adapters/` 实现，`data/` 为空。

下一步（P1）：
- 实现 `archive.py`、`transcript_harvest.py`、`retrieve.py`、`promote.py`、`event_ingest.py`
- 引入 `schemas/unified_event.schema.json`（UES）
- 引入 `adapters/claude_code/`（含 transcript_reader 与 4 个 hook）
- 引入 `adapters/opencode/`（含 transcript_reader 与对应 hook）
- 在两个工具上跑跨工具一致性测试

## 六、五类资产一览

| 资产 | 落盘位置（仓库层） | 协议来源 |
|---|---|---|
| 失败记录 | `data/failures/{operator_family}/*.jsonl` | 设计 §16, Harness §7.3 |
| 成功模板 | `data/templates/{paradigm}/{name}/` | 设计 §11 模块2 |
| 反模式规则 | `data/anti-patterns/ascendc.yaml` | Harness §4.1 AP-001~ |
| 调优经验 | `data/tuning/{platform}/*.yaml` | Harness §2.4 |
| few-shot | `data/few-shot/{agent}/{paradigm}/*.json` | 设计 §7 |
