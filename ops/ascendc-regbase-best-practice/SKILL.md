---
name: ascendc-regbase-best-practice
description: 当任务已经进入 Ascend C RegBase 分支，或用户明确提到 regbase 设计、regbase 开发、regbase 融合算子开发，并且需要面向 ascend950 的 RegBase API 指引、实现模式、常见陷阱、开发经验或融合算子参考时使用。
---

# Ascend C RegBase 开发

该 skill 是面向 `regbase` 分支的共享知识包。它不负责独立决定是否进入 RegBase 路由；路由仍由团队工作流判断。它的职责是在任务已经进入 RegBase 范围后，为 API 约束、实现模式、常见陷阱、工程经验和参考实现选择提供可靠的阅读路径。

`reference-ops` 子树是轻量参考资产。算子名称或基础类型匹配只表示“值得查看的候选参考”，不能证明目标任务可以直接复用、融合或复制该实现。是否复用必须重新做 RegBase 专项设计判断。

## 何时使用

满足以下任一条件时使用该 skill：

- 任务已经确认是 `ascend950 / regbase` 工作。
- 用户明确要求 RegBase 设计、开发、审查或调试指引。
- agent 需要 RegBase 专属 API 约束，而不是默认的通用算子开发假设。
- 编码或修复前需要 RegBase 实现模式、陷阱或开发经验。
- 编码前需要选择至少一个现有 RegBase 算子实现进行阅读。

不要把该 skill 当成默认算子开发路径的通用替代品。如果任务尚未进入 RegBase 分支，应先遵循团队工作流；只有 RegBase 分支确实在范围内时再加载该 skill。

## 阅读顺序

1. 先读 `references/index.md`，确定全局入口。
2. 需要端到端开发主线时读 `references/knowledge/regbase_development_guide.md`。
3. 需要在 API、patterns、pitfalls、dev-experience 之间选择时读 `references/knowledge/index.md`。
4. 进入 `api/`、`patterns/`、`pitfalls/` 或 `dev-experience/` 后，先读该目录的 `index.md`，再打开叶子文档。
5. 针对一个子问题，最多展开 5 篇叶子文档；仍不够时拆分问题，而不是一次加载整个子树。
6. 只有需要选择现有 RegBase 实现进行编码前阅读时，才读 `references/reference-ops/open_source_operator_table.md`。

## 资产地图

- `references/index.md`：agent 检索和路由的顶层地图。
- `references/knowledge/regbase_development_guide.md`：端到端开发 RegBase 算子的实践主线。
- `references/knowledge/api/`：RegBase API 参考、白名单、同步说明以及 API 相邻最佳实践。
- `references/knowledge/patterns/`：RegBase 算子结构、tiling、reduction、broadcast、kernel 数据流、buffer 划分和同步模式。
- `references/knowledge/pitfalls/`：常见陷阱、症状到原因映射、API 误用、精度失败和 RegBase / MemBase 混淆点。
- `references/knowledge/dev-experience/`：工程经验、路由选择、构建习惯、案例笔记、性能实践和高信号实现建议。
- `references/reference-ops/open_source_operator_table.md`：轻量开源算子表，包含算子名、基础类型和代码路径，用于选择参考实现。

## 约束

- 该 skill 是 RegBase 专项补充，不接管团队级工作流路由。
- 优先使用索引化阅读路径；一个 index 能定位分支时，不要加载整个目录。
- 在 `api/`、`patterns/`、`pitfalls/` 和 `dev-experience/` 内，必须先用目录 `index.md` 做路由表。
- 一个子问题最多读 5 篇叶子文档，然后关闭问题或继续拆分。
- 编写新 RegBase 算子前，必须通过 `open_source_operator_table.md` 找到并阅读至少一个现有 RegBase 算子实现。
- 不要把 `open_source_operator_table.md` 中的候选项当作可直接复用的证据。该表只帮助选择真实代码来读。
- 平台判断必须显式说明。如果某条经验来自兼容路径而不是主路径 `ascend950 / regbase`，需要说清楚。
