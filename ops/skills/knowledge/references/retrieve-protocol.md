# Retrieve Protocol — 知识检索与注入协议

> 状态：骨架。完整设计见 `cannbot_doc/知识沉淀与反馈.md` §七。

## 1. P0 vs P1/P2 通路

| 通路 | 实现方式 | 内容 |
|---|---|---|
| P0 核心 | 项目 `CLAUDE.md` 用 `@import` 挂载 | 必注入资产（对齐、UB 预算、数值稳定性等反模式） |
| P1 类别 | `scripts/retrieve.py` 动态检索 | 按 paradigm 选择性注入 |
| P2 参考 | `scripts/retrieve.py` 按需检索 | 模板匹配度 > 阈值时才注入 |

P0 走 Claude Code 原生 CLAUDE.md @import，**取代自建 P0 注入器**。

## 2. 双层叠加读取

retrieve.py 同时读：
- 仓库层 `ops/skills/knowledge/data/`（团队共识）
- 本地层 `~/.cannbot/knowledge/local/`（个人未 promote）

**优先级**：
- 同 `asset_id` 仓库层有 → 以仓库为准（避免本地实验性版本污染）
- 仓库层没有 → 取本地层，注入时带 `[LOCAL DRAFT]` 前缀
- 本地条目额外降权（防单人偏见）

## 3. 五步检索

1. 多路并行检索：templates / anti-patterns（P0 已注入仅取补充） / tuning / few-shot / failures
2. 过期过滤：platform_version 不支持 / deprecated / >90d 未命中（降权）
3. 分级筛选：P1 / P2 按相关度
4. 上下文预算控制：合计 < 25% Agent 上下文窗口
5. 注入并写 L1/L2 反馈事件

## 4. 入口接口（计划）

```python
# scripts/retrieve.py
retrieve(
    operator_name="softmax",
    paradigm="reduction_composite",
    platform="Ascend910B",
    complexity="complex",
    agent_role="developer",
    budget_tokens=2000,
)
# 返回：分级注入包 + 写入 L1/L2 事件
```

## 5. 反馈联动

每次检索写 L1 retrieved；裁剪后写 L2 injected。详见 `feedback-protocol.md`。

## 6. 待补

- 相似度算法（embedding 还是规则）
- 模板匹配度阈值
- P1/P2 的具体相关度评分公式
