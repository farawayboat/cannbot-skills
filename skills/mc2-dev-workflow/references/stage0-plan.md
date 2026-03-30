# Stage 0：规划说明

Stage 0 的目标是形成可交接、可追踪的规划结果，并为 Stage 1~5 提供统一输入。

## 建议产物

- `mc2/<op_name>/docs/plan.md`：阶段规划主文档
- `mc2/<op_name>/docs/design.md`：如需要，可补充更详细的方案设计

## 规划内容

- 算子功能描述
- 输入/输出规格
- 属性定义
- 模板选择理由
- 命名结果
- 阶段拆分说明
- 关键约束与风险点

## 框架参考

- 优先参考 `references/skeleton/new_op/` 的目录骨架，先确定产物框架
- 再补充 `plan.md` / `design.md` 的具体内容

## 交接要求

- `mc2-plan` 输出后，应将规划结果整理为 Markdown 文档
- `mc2-dev` 进入开发前，应优先读取该文档
- 若规划过程中已形成明确设计方案，应在 `plan.md` 中单独列出设计章节

## 阶段检查清单

- [ ] 是否完成需求摘要
- [ ] 是否完成模板选择和理由说明
- [ ] 是否明确阶段拆分
- [ ] 是否记录关键约束与风险点
- [ ] 是否输出 `plan.md`
- [ ] 如方案复杂，是否补充 `design.md`

## 标准模板

### `plan.md`

```markdown
# <OpName> 规划文档

## 1. 基本信息
- 算子名称：<op_name>
- 算子类名：<OpClass>
- 目标场景：<scene>

## 2. 需求摘要
- 功能描述：<feature>
- 输入规格：<input_desc>
- 输出规格：<output_desc>
- 属性定义：<attrs_desc>

## 3. 模板选择
- 参考模板：<template_op>
- 选择理由：<reason>

## 4. 方案概述
- 总体思路：<overview>
- 关键约束：<constraints>
- 风险点：<risks>

## 5. 阶段拆分
- Stage 1：<content>
- Stage 2：<content>
- Stage 3：<content>
- Stage 4：<content>
- Stage 5：<content>

## 6. 待确认事项
- <item 1>
- <item 2>
```

### `design.md`

```markdown
# <OpName> 设计文档

## 1. 设计目标
- <goal>

## 2. 接口设计
- 输入输出定义
- 属性与默认值
- 调用方式

## 3. Tiling 方案
- 多核切分
- UB 切分
- Buffer 规划
- 分支设计

## 4. Kernel 方案
- 计算流程
- 数据搬运
- 精度与同步策略

## 5. 验证策略
- 编译验证
- 运行验证
- 关键检查项
```

## 推荐目录

```text
mc2/<op_name>/
├── docs/
│   ├── plan.md
│   ├── design.md
│   └── aclnn<OpClass>.md
└── ...
```
