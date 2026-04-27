# Archive Protocol — 知识归档协议

> 状态：骨架。完整设计见 `cannbot_doc/知识沉淀与反馈.md` §五。

## 1. 写入目标硬约束

**所有归档默认写本地层 `~/.cannbot/knowledge/local/`，绝不直接写仓库层 `data/`。**

仓库层只接受 `scripts/promote.py` 产生的 PR。详见 `multi-user-workflow.md`。

## 2. 双路径协同

| 路径 | 入口 | 写什么 |
|---|---|---|
| A 路径 | `hooks/on_post_tool_use.sh` 等 hook | 失败现象（候选区 `_pending/`）、过程信号、L3/L4 命中 |
| B 路径 | `scripts/archive.py`（Agent 主动调） | 失败根因、成功模板、反模式新规则、调优经验、few-shot |

## 3. 七步收尾流水（SessionEnd 时由 transcript_harvest.py 执行）

1. 扫 `local/_pending/` 中未被 B 认领的失败
2. 对每条调用 LLM 二次解析 transcript 补根因 + 分类
3. 合并到 `local/failures/{family}/`
4. 解析 transcript 提取过程信号（重试轮数、token、模型版本）
5. 调 feedback.py 写本地 L3/L4
6. 全量脱敏（cwd / 路径 / 账号 / 密钥）
7. Schema 校验 → 失败拒绝

## 4. 强校验：无根因不入库

`failure_record.schema.json` 强制 `root_cause` + `root_cause_category` 必填（Harness §7.3）。

## 5. 双路径冲突处理

| 场景 | 处理 |
|---|---|
| B 写了 A 重复抓到 | 以 B 为准，A 候选标 `superseded_by` 保留作交叉验证 |
| B 没写 A 抓到 | transcript_harvest.py LLM 二次解析转正 |
| A 漏抓 B 写了 | 以 B 为准 |
| 两路都没（崩溃） | 由 `local/_stats/coverage_daily.jsonl` 监控发现 |

## 6. 入口接口（计划）

```python
# scripts/archive.py
archive(
    asset_type="failure",  # | template | anti_pattern | tuning | few_shot
    payload={...},          # 必须通过对应 schema 校验
    source="agent_archivist",
)
```

## 7. 待补

- LLM 二次解析的 prompt 模板
- 脱敏中间件的具体规则集
- A 路径 _pending 与 B 路径主条目的合并算法
