# 完整示例

## 模式 C：同时更新 PR 标题描述并创建 Issue

```
用户输入: 请根据PR https://gitcode.com/cann/ops-math/pull/1668 更新标题描述并创建issue

Step 0: 环境预检 → ✅ token / git / curl / /tmp 全部 OK
Step 1: 解析链接 → owner=cann, repo=ops-math, pr_number=1668
Step 2: 模式判定 → 关键词命中"更新标题描述并创建issue" → 模式 C
Step 3: 获取 PR 详情 → 标题: "调整环境安装部分章节内容"
Step 4: 克隆代码 → git clone + git fetch refs/merge-requests
Step 5: 展示变更列表 → 通过 git diff 展示后直接进入下一步（不阻塞）
Step 6: 查找模板 → 自动选用 documentation.yml（变更全部为 docs/）
       生成 PR 新标题、PR 新描述、Issue body
Step 7: 终局确认 → 一次 AskUserQuestion 展示完整内容并询问"是否提交？"
       用户选"全部按此提交"
       创建 Issue #980 → 更新 PR #1668（含双向关联）
Step 8: Issue 自助 Assign → GET /api/v5/user 取 login=alice →
       AskUserQuestion: "是否将 Issue #980 assign 给 @alice？" → 用户选"是" →
       POST Issue 评论 "/assign @alice" → ✅ Issue 已指派

✅ 完成: PR #1668 ←→ Issue #980 双向关联，Issue 已 assign 给 @alice
```
