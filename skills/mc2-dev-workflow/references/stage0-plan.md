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
- 实现偏好待确认（TilingData 设计偏好、Kernel 计算逻辑偏好）

## 框架参考

- 优先参考 `references/skeleton/new_op/` 的目录骨架，先确定产物框架
- 再补充 `plan.md` / `design.md` 的具体内容

## 交接要求

- `mc2-plan` 输出后，应将规划结果整理为 Markdown 文档
- `mc2-dev` 进入开发前，应优先读取该文档
- 若规划过程中已形成明确设计方案，应在 `plan.md` 中单独列出设计章节
- 若用户已经明确 TilingData 设计或 Kernel 计算逻辑偏好，应在 `plan.md` / `design.md` 中单独记录，后续 Stage 3/4 必须优先遵守

## 阶段检查清单

- [ ] 是否完成需求摘要
- [ ] 是否完成模板选择和理由说明
- [ ] 是否明确阶段拆分
- [ ] 是否记录关键约束与风险点
- [ ] 是否记录实现偏好待确认项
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

## 7. 实现偏好待确认

### 7.1 TilingData 设计偏好
- 倾向最小必要字段，还是允许更多预计算字段
- 哪些值希望在 Tiling 阶段提前计算（如每核处理量、每 tile 处理量、尾块大小、总元素数）
- 哪些值希望保留到 Kernel 动态推导（如当前轮 offset、当前 tile offset、当前轮工作范围）
- 是否要求字段命名和字段注释具备高可读性

### 7.2 Kernel 计算逻辑偏好
- 通信与计算是否采用保守按轮推进，还是允许更积极的 overlap
- 是否优先使用 repeat/stride 等能力减少显式循环
- 哪些循环可以保留，哪些循环应尽量消掉
- 是否允许固定规格只参与校验，禁止参与执行逻辑
- 遇到 server type / algConfig / 搬运策略等不明确点时，是否必须停下向用户确认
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

## 4.1 实现偏好
- TilingData 设计偏好
- Kernel 计算逻辑偏好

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
