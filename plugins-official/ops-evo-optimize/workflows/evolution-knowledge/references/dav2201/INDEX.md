# DAV_2201 (Membase) 知识库

面向 DAV_2201 Membase 编程模型的进化优化知识库。

## 分类概览

| 目录 | 类型 | 内容 | 快速参考 |
|------|------|------|---------|
| `proven_solutions/` | 方案沉淀 | 历次进化中发现的新技术 | [INDEX.md](proven_solutions/INDEX.md) |

> 算法级优化内容（tiling 原则、attention、reduction、elementwise 融合）已由 `evolution-strategies` 策略卡片和 `ascendc-performance-best-practices` 算子族设计文档覆盖，不再作为本知识库独立查询路径。

## 工作流绑定（谁在什么时候必须/建议读什么）

### 主 Agent（ops-evo）

| 工作流步骤 | 必读文件 | 建议读文件 | 触发条件 |
|-----------|---------|-----------|---------|
| 4.4.S 策略提炼 | `proven_solutions/INDEX.md` | — | open_exploration 成功且提升 ≥ 10% |
| Init（同类算子存在时） | — | `proven_solutions/` 中匹配的方案 | 算子类型与已有方案匹配 |

### 子 Agent（ops-partial）

| 优化模式 | 必读文件 | 建议读文件 |
|---------|---------|-----------|
| strategy_guided | — | `proven_solutions/` 中匹配的方案 |
| open_exploration | — | `proven_solutions/` 中匹配的方案 |
| profiling_driven | — | 父节点 profiling 相关的 `proven_solutions/*.md` |

## 检索优先级链

当知识库不足时，按以下顺序扩展检索：

```
1. {SKILLS_DIR}/ascendc-performance-best-practices/reference/{family}/   (算子族设计)
     ↓ 不足
2. {SKILLS_DIR}/evolution-strategies/references/strategies/              (策略卡片)
     ↓ 不足
3. {SKILLS_DIR}/evolution-knowledge/references/dav2201/proven_solutions/ (历史方案)
     ↓ 不足
4. WebSearch                                                             (外部知识)
```

## 知识质量标准

- 必须包含具体代码示例（非纯文字描述）
- 必须标注硬件约束和适用条件
- 必须包含实测性能影响（优化前后对比）
- 优先收录跨算子验证过的模式
