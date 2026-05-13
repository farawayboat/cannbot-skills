# Ascend C RegBase 知识索引

这是 `ascendc-regbase-best-practice` 的全局检索入口，按任务阶段、知识类型、平台上下文和常见问题组织，帮助 agent 快速进入正确分支。

`reference-ops` 是条件资产。只有任务已经需要检查至少一个现有 RegBase 实现时，才把它作为入口；不要把它当成默认阅读入口。

## 路由规则

- 先选择一个主入口：`knowledge/regbase_development_guide`、`knowledge/index` 或 `reference-ops/open_source_operator_table`。
- 如果进入 `api/`、`patterns/`、`pitfalls/` 或 `dev-experience/`，先读该目录的 `index.md`，再读叶子文档。
- 针对一个子问题，最多展开 5 篇叶子文档；仍不够时拆分子问题或切换分支。

## 按任务阶段

- 分支入口和范围判断：[[knowledge/regbase_development_guide]]、[[knowledge/index]]、[[knowledge/dev-experience/index]]
- 设计和串讲：[[knowledge/index]]、[[knowledge/patterns/index]]
- 实现：[[knowledge/api/index]]、[[knowledge/patterns/index]]
- 审查：[[knowledge/pitfalls/index]]、[[knowledge/dev-experience/index]]
- 修复和调试：[[knowledge/pitfalls/index]]、[[knowledge/dev-experience/index]]
- 参考实现选择：[[reference-ops/open_source_operator_table]]

## 按知识类型

- 实用开发主线：[[knowledge/regbase_development_guide]]
- 核心知识中心：[[knowledge/index]]
- API 约束和签名：[[knowledge/api/index]]
- RegBase 实现模式：[[knowledge/patterns/index]]
- 陷阱和精度风险：[[knowledge/pitfalls/index]]
- 工作流与执行经验：[[knowledge/dev-experience/index]]
- 参考实现选择：[[reference-ops/open_source_operator_table]]

## 按平台上下文

- `ascend950 / regbase` 主路径：[[knowledge/api/index]]、[[knowledge/patterns/index]]、[[knowledge/dev-experience/index]]
- `ascend910b / membase` 兼容上下文：[[knowledge/index]]、[[knowledge/pitfalls/index]]
- 既有代码参考上下文：[[reference-ops/open_source_operator_table]]

## 常见问题

- 如何端到端开发一个 RegBase 算子？[[knowledge/regbase_development_guide]]
- RegBase 中哪些 API 可以作为起点？[[knowledge/api/index]]
- RegBase kernel 或 VF / Reg-MicroAPI 链应该如何组织？[[knowledge/patterns/index]]
- 精度和数值稳定问题通常来自哪里？[[knowledge/pitfalls/index]]
- 哪些现有 RegBase 算子值得作为真实参考实现检查？[[reference-ops/open_source_operator_table]]
- 编码或修复前应该参考哪些工程经验？[[knowledge/dev-experience/index]]

## 相关文档

- [[knowledge/regbase_development_guide]]
- [[knowledge/index]]
- [[reference-ops/open_source_operator_table]]
