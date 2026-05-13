# 知识索引

该子树是 RegBase 开发的顶层知识地图。它把 agent 路由到四个主要知识分支，并保留少量跨阶段稳定入口，覆盖设计、实现、修复和参考实现选择。

## 使用方式

- 当你需要从 RegBase 任务快速找到正确知识分支时，先读这里。
- 选定主分支后，先读该目录的 `index.md`，再打开叶子文档。
- 针对一个子问题，在选定目录内最多展开 5 篇叶子文档；如果仍不够，拆分子问题或切换分支。

## 分支选择表

| 需求 | 先读 | 然后 |
|---|---|---|
| 端到端 RegBase 开发主线 | [RegBase 开发指南](./regbase_development_guide.md) | 随实现深入继续读链接文档 |
| API 约束、VF 边界、同步或运行时护栏 | [API 索引](./api/index.md) | 按 `purpose`、`read_when` 和 `keywords` 选择叶子文档 |
| Kernel 结构、tiling、reduction、broadcast 或分层同步模式 | [模式索引](./patterns/index.md) | 选最小模式集关闭当前设计问题 |
| 失败模式、精度风险、错分支症状或修复循环 | [陷阱索引](./pitfalls/index.md) | 从症状或失败机制进入对应陷阱文档 |
| 工程判断、路由选择、构建习惯或参考阅读建议 | [开发经验索引](./dev-experience/index.md) | 选择符合当前执行阶段的问题卡片 |
| 编码前需要至少一个现有 RegBase 实现 | [开源算子表](../reference-ops/open_source_operator_table.md) | 选中后直接检查真实源码 |

## 相关文档

- [[../index]]
- [[regbase_development_guide]]
- [[api/index]]
- [[patterns/index]]
- [[pitfalls/index]]
- [[dev-experience/index]]
- [[../reference-ops/open_source_operator_table]]
