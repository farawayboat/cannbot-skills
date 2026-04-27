---
name: knowledge
description: CANNBot 算子开发知识沉淀与反馈中枢。统一归档失败/模板/反模式/调优经验/few-shot 五类资产，向下游 Agent 检索并注入；采用"双路径采集（Claude Code 原生 hook + Agent 自采）+ 双层存储（个人本地 + 团队仓库）+ promote 闸门"架构。触发场景：(1) 算子开发会话结束需归档 (2) 下游 Agent 需检索领域知识 (3) 知识库定期精炼 (4) 个人本地知识晋升到团队仓库。
---

# Knowledge Skill — 知识沉淀与反馈中枢

> 状态：骨架（v0.3）
>
> 完整设计见配套文档：`cannbot_doc/知识沉淀与反馈.md`

## 一、定位

knowledge Skill 是 CANNBot 的横切层，服务三类工作：

- **写入侧（沉淀）**：归档失败 / 模板 / 反模式 / 调优经验 / few-shot
- **读取侧（反馈）**：检索并注入到下游 Agent 的 Prompt
- **维护侧（熵减）**：定期精炼，防止知识从加速器变减速器

## 二、核心架构（两条正交设计轴）

### 轴 1：双路径采集

| 路径 | 视角 | 数据源 | 长项 |
|---|---|---|---|
| A：原生机制 | 观察者 | Claude Code transcript JSONL + hooks + otel | 零侵入、全覆盖、失败兜底 |
| B：Agent 自采 | 当事人 | Agent 主动调 archive.py | 根因精准、schema 稳定 |

**A 采"过程"，B 采"判断"**——两路融合形成完整图谱。

### 轴 2：双层存储

| 层 | 位置 | 入 git | 用途 |
|---|---|---|---|
| 本地层 | `~/.cannbot/knowledge/local/` | 否 | 个人原始候选、未脱敏数据 |
| 仓库层 | `ops/skills/knowledge/data/` | 是 | 已脱敏、已审核的团队共识 |

**仓库层只接受 `promote.py` 产生的 PR**，任何采集路径都不直接写仓——硬约束。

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

P0 骨架阶段：仅有协议文档与 schema，尚无 `scripts/` 与 `hooks/` 实现，`data/` 为空。

下一步（P1）：实现 `archive.py`、`transcript_harvest.py`、`retrieve.py`、`promote.py`，并配置 Claude Code hooks。

## 六、五类资产一览

| 资产 | 落盘位置（仓库层） | 协议来源 |
|---|---|---|
| 失败记录 | `data/failures/{operator_family}/*.jsonl` | 设计 §16, Harness §7.3 |
| 成功模板 | `data/templates/{paradigm}/{name}/` | 设计 §11 模块2 |
| 反模式规则 | `data/anti-patterns/ascendc.yaml` | Harness §4.1 AP-001~ |
| 调优经验 | `data/tuning/{platform}/*.yaml` | Harness §2.4 |
| few-shot | `data/few-shot/{agent}/{paradigm}/*.json` | 设计 §7 |
