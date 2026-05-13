# Issues API

> 本文件由 SKILL.md 在用户任务涉及 Issue 时按需加载。
>
> **状态：占位骨架**。端点细节待从官方文档补全：https://docs.gitcode.com/docs/apis/
>
> 通用部分（Base URL、Token、`headers` 构造、错误码、分页）见 SKILL.md，下面的示例假定 `headers` 已构造完成。

---

## Issue 专属参数

<!-- TODO: 补全 Issue 特有参数，参考官方文档 -->

| 参数 | 说明 |
|------|------|
| `number` | <!-- TODO: Issue 编号字段名（可能是 number / iid / id，以官方为准） --> |
| `state` | <!-- TODO: 状态枚举值（open / closed / 等） --> |

---

## API 一览

### 1. 获取仓库 Issue 列表

<!-- TODO: 补全端点、查询参数、返回字段、示例调用
形如：
```
GET /api/v5/repos/:owner/:repo/issues
```
-->

### 2. 获取单个 Issue

<!-- TODO -->

### 3. 创建 Issue

<!-- TODO: 必填字段（title 等） / 可选字段（body / labels / assignees / milestone） -->

### 4. 更新 Issue

<!-- TODO: 包括修改 title/body、变更 state（关闭 / 重开）、调整 labels / assignees -->

### 5. Issue 评论

<!-- TODO: 拆为子项
- 5.1 获取评论列表
- 5.2 创建评论
- 5.3 编辑评论
- 5.4 删除评论

注意确认 GitCode 平台 Issue 评论是否复用 PR 评论的同一套 endpoint，还是独立路径。
-->

---

## 标准工作流程

<!-- TODO: 列举常见任务流，例如：
- 流程 I-A：汇总未关闭 issue（列表 → 过滤 state=open → 按 label 分组）
- 流程 I-B：批量打标签（列表 → 逐个 update labels）
- 流程 I-C：Issue 自动回复 / 关闭机器人
-->

---

## 注意事项

<!-- TODO:
- 是否与 PR 共享 ID 空间？（GitCode 后端有此约定时会影响 number 解析）
- 评论是否同样区分 inline / discussion / 普通三类？
- 状态机：是否支持 reopen，draft，等等
-->
