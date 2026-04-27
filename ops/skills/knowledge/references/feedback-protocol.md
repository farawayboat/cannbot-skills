# Feedback Protocol — 命中回写协议

> 状态：骨架。完整设计见 `cannbot_doc/知识沉淀与反馈.md` §八。

## 1. 4 级命中粒度

| 级别 | 含义 | 写入时机 | 主路径 | 兜底路径 |
|---|---|---|---|---|
| L1 retrieved | 检索命中候选集 | retrieve.py 返回时 | retrieve.py | — |
| L2 injected | 实际注入 prompt | retrieve.py 裁剪后 | retrieve.py | — |
| L3 referenced | Agent 输出引用 | 单轮结束 | A：Stop hook | B：编排器 |
| L4 effective | 通过 gate | gate 判定后 | A：gate exit_code | B：Evaluator |

## 2. 事件 Schema

见 `schemas/feedback_event.schema.json`。

关键字段：
- `scope`: local / repo
- `source`: 标识 A/B 写入路径
- `level`: 4 级命中 + 3 类负事件 + conflict_triggered

## 3. 写入并发策略

- 单资产单文件：`feedback.jsonl`（templates）
- 多资产单目录：`_feedback/{asset_id}.jsonl`（anti-patterns / tuning / few-shot）
- 追加写、不锁文件；并发用文件名 + 进程 id 后缀分片，每天合并
- A/B 双路径冲突：`source=agent_*` 优先级 > `source=hook_*`
- 仓库层 jsonl 用 git union merge（详见 `.gitattributes`）

## 4. 负反馈通道

| 负事件 | 含义 | 处理 |
|---|---|---|
| `injected_not_referenced` | 注入但 Agent 未采用 | 降权 |
| `referenced_then_failed` | 采用了仍未通过 gate | 进 refine 候选清退 |
| `conflict_triggered` | 同轮触发互斥规则 | 进 refine 待消解清单 |

## 5. 关键指标

| 指标 | 定义 | 阈值 |
|---|---|---|
| 有效命中率（核心） | L4 / L2 | 连续 2 周下降 > 10pp 触发 refine |
| 注入采用率 | L3 / L2 | < 50% |
| 负反馈率 | (injected_not_referenced + referenced_then_failed) / L2 | > 30% 进清退候选 |
| 冲突率 | conflict_triggered / Agent 调用 | > 2% 触发矛盾消解 |
| 采集覆盖率 | (有 B 或仅有 A 的会话) / 总会话 | < 95% 报警 |
| B-A 一致率 | 双路径覆盖样本根因分类一致比例 | < 80% 检查标注 |

每日 reduce 写本地 `_stats/`；promote 时聚合到仓 `_stats/`。

## 6. 反馈批次推仓

命中事件先全部写本地，promote 时按周聚合后批量推到仓 `_feedback/`，避免每次命中一个 PR。

## 7. 入口接口（计划）

```python
# scripts/feedback.py
record(level="effective", asset_id="...", session_id="...", outcome={...})
reduce_daily()    # 本地聚合
batch_to_repo()   # promote 时批量上仓
```
