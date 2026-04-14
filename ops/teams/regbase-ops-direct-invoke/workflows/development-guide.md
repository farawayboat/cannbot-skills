# Regbase Ops Direct Invoke Development Guide

## 目标

- 默认平台是 `ascend950 / regbase`
- 保留 `ascend910b / membase`
- 支持参考算子驱动的融合开发
- 优先使用本 team 的知识与参考资产

## 执行阶段

1. 任务分类
2. 平台与 kernel_mode 确认
3. team-owned knowledge 加载
4. 若存在参考算子，执行参考实现抽取与融合边界分析
5. 调用共享 architect / developer / reviewer
6. 结论与知识回流

## 任务分类

- 普通直调任务直接进入知识加载与实现流程
- 参考算子驱动任务先读 [reference-ops catalog](./references/reference-ops/catalog.md)
- 融合选择规则读 [fusion-selection](./references/reference-ops/fusion-selection.md)

## 平台与角色

- 共享 architect: `ops/agents/ascendc-kernel-architect.md`
- 共享 developer: `ops/agents/ascendc-kernel-developer.md`
- 共享 reviewer: `ops/agents/ascendc-kernel-reviewer.md`
- 基础审查读 [review-checklist](./references/review/review-checklist.md)
- 融合任务额外读 [fusion-review-checklist](./references/review/fusion-review-checklist.md)

## 约束

- 输出仍是 direct-invoke 单工程
- 不回退到完整算子包
- 不默认支持 DAG 路径
- 不引用旧 `teams/`、`agents/`、`scripts/` 顶层路径
