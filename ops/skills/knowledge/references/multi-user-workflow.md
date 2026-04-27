# Multi-User Workflow — 双层存储与 Promote 流程

> 状态：骨架。完整设计见 `cannbot_doc/知识沉淀与反馈.md` §二、§六。

## 1. 为什么需要双层

直接让所有人写仓里 `data/` 会引发：

| 问题 | 表现 |
|---|---|
| PR 风暴 | 每人每天几十条 jsonl 追加 |
| 冲突频发 | 多人并发追加同一文件 |
| 垃圾数据 | 个人调试噪声、未脱敏内容污染共识 |
| 隐私泄漏 | 未发布算子信息直接推全员 |

## 2. 两层定位

| 维度 | 本地层 | 仓库层 |
|---|---|---|
| 物理位置 | `~/.cannbot/knowledge/local/`（`CANNBOT_KNOWLEDGE_LOCAL` 可覆盖） | `ops/skills/knowledge/data/` |
| 谁可见 | 仅本人 | 全团队 |
| 入 git | 否（user global gitignore：`.cannbot/`） | 是 |
| 谁写入 | A 路径 hooks + B 路径 archive.py | 仅 promote.py 产生的 PR |
| 保留期 | 90 天滚动清理 | 由 refine 管理 |
| 隐私级 | 含未脱敏 transcript | 已脱敏 |

**硬约束**：仓库层只接受 promote PR，任何采集路径都不直接写仓。

## 3. Promote 流程六步

```
本地候选 → 1.筛选 → 2.脱敏 → 3.去重/合并检测 → 4.个人审核 → 5.生成 PR + CI 回归 → 6.团队 review
```

### Step 1 候选筛选
- hit_count ≥ N（默认 3）
- last_hit_at < 30d
- 通过 schema 校验
- 非 deprecated

### Step 2 强制脱敏
- cwd / 绝对路径 / 邮箱 / IP 清理
- `*_KEY` / `*_SECRET` 整行剔除
- 公司专有名黑名单
- 脱敏失败 → 拒绝 promote

### Step 3 去重 / 合并
- 与仓里现有条目语义相似度比对
- 相似 → 合并提议
- 矛盾 → 列入冲突清单（不阻断，由 refine 消解）

### Step 4 个人审核
- 终端展示 diff，逐条 keep/skip
- 标注 promoter 身份

### Step 5 生成 PR
- 一次 promote = 一个 PR
- 自动填 commit msg（参考下方模板）
- CI 跑该范式 1-2 个高频算子的小步 A/B 回归
- 失败 → 阻止合入

### Step 6 团队 Code Review
- Owner 审核根因质量
- 反模式新规则需 Kernel Owner / Precision Owner 签字
- merge → `data/_stats/promotions.jsonl` 记账

## 4. 候选评分

`local/_stats/promotion_candidates.jsonl` 每条打分：

| 维度 | 权重 |
|---|---|
| hit_count | 0.30 |
| effectiveness | 0.30 |
| novelty（与仓现有相似度的反向） | 0.20 |
| recency | 0.10 |
| cross_operator | 0.10 |

得分 ≥ 0.6 自动进候选清单。

## 5. PR 模板（自动生成）

```
## Knowledge Promote: {asset_type} × {N}

### Promoter
{username}

### Source
本地观察期 {start_date} ~ {end_date}

### Assets
- {asset_id_1} (hit_count=8, effectiveness=87%)
- {asset_id_2} (hit_count=5, effectiveness=92%)

### Sanitization
✅ cwd / 绝对路径 已脱敏
✅ 凭证行已剔除
✅ 公司黑名单 已过滤

### A/B Regression
- benchmark: softmax (B-06), layer_norm (B-07)
- pass_rate before: 84%
- pass_rate after: 86%
- regression: none

### Review Required
- [ ] Kernel Owner（如含反模式规则）
- [ ] Precision Owner（如含数值类失败/规则）
```

## 6. 冲突治理

| 冲突 | 处理 |
|---|---|
| 同 asset_id 不同人 promote 不同版本 | promote.py 预检 fetch 仓最新，三方 diff 让用户选 |
| 新增 asset 与既有语义重叠 | 相似度 > 阈值 → 提示合并，不强制阻断 |
| 反模式规则互斥 | 进 refine 流程的矛盾消解阶段 |

仓库 `.gitattributes` 配置：

```
data/**/*.jsonl merge=union
data/**/feedback.jsonl merge=union
data/_stats/*.jsonl merge=union
```

## 7. 协作 KPI

| 指标 | 目标 |
|---|---|
| 本地→仓晋升率 | 5%-30% |
| promote 拒收率 | < 30% |
| 个人贡献分布 | 避免单人垄断或长尾 0 贡献 |
| 冲突合并耗时 | 监控团队效率 |

## 8. 待补

- promote.py 命令行接口设计
- 语义相似度具体阈值
- CI 回归基准的最小算子集
