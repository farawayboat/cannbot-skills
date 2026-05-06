# CANNBot Skills 使用样例

本文档汇总各 Skill 的典型使用样例。每个 Skill 给一段可直接复制、按需替换占位符的 prompt。

---

## Ascend C 算子开发

### ascendc-registry-invoke-to-direct-invoke

注册算子转 `<<<>>>` kernel 直调（算子迁移，不是从零开发）。

```
请使用 ascendc-registry-invoke-to-direct-invoke 技能，完成如下算子迁移：

【任务】将 rms_norm 算子从注册算子工程迁移到当前代码仓的 `<<<>>>` kernel 直调形式。

【源码路径】
- 算子原型与 tiling（host 侧）：<源工程 op_host 绝对路径>
- kernel 入口函数（device 侧）：<源工程 op_kernel 绝对路径>
- torch 接口定义（可选）：<torch_adapter 绝对路径>
- 原始测试脚本（用于精度对齐）：<test 脚本绝对路径>

【目标】
- 目标代码仓：当前工作目录
- 目标平台版本：dav-2201
- 交付标准：kernel + tiling + host 独立可编译运行，精度与原始测试脚本对齐
```

**使用建议**：

- 路径写**绝对路径**，skill 不必猜测源码位置。
- 明确**平台版本**（如 `dav-2201` / `dav-3510`），影响 cmake 配置与目标仓约定对齐。
- 没有 torch / 测试脚本时对应行可删，但"精度对齐"需至少保留一份可跑的原始用例作为参考系。
- 三原则（kernel 零修改 / tiling 数学零修改 / 只改框架胶水）、全量迁移、先确认交付边界等行为已内置在 SKILL.md，prompt 里不必重复。

---

## GitCode 协作

> **前置条件**：需配置 `GITCODE_TOKEN`（GitCode → 个人设置 → 访问令牌 → 勾选 `pull_requests`、`issues`）。
>
> ```bash
> export GITCODE_TOKEN=********************
> ```
>
> `gitcode-foundation` 为内部参考型 skill（Git / GitCode API / URL 解析 / Token / 日志规范等共享文档），由下列面向用户的 skill 自动引用，无需直接调用。

### ascendc-code-review（PR 模式）

对 GitCode PR 进行代码检视，并将意见逐条提交到评论行。原 `code-review` skill 已合并至 `ascendc-code-review`，PR 工作流参见 [references/pr/pr-workflow.md](../ops/skills/ascendc-code-review/references/pr/pr-workflow.md)。

```
请使用 ascendc-code-review 技能，对下列 PR 进行检视：

【PR 链接】https://gitcode.com/cann/ops-math/pull/1198
【重点关注】正确性 / 安全性 / 性能 / 可维护性
```

也可用简写触发：

```
/ascendc-code-review https://gitcode.com/cann/ops-math/pull/1198 检视代码
```

**使用建议**：

- PR 链接支持 `pull/{n}` 与 `merge_requests/{n}` 两种形式，skill 内部自动识别。
- 通用 C++ / Python / CMake 规范走 `references/pr/` 下的 PR 视角全集；变更涉及 AscendC 算子代码（`__aicore__` / `GM_ADDR` / `LocalTensor` 等特征）时，复用本 skill 顶层 `references/` 的 Kernel 侧规则做领域专项检视，二者并行不冲突。
- 评论展示阶段会通过 AskUserQuestion 请求最终确认，确认前不会提交任何评论；如需仅本地生成不提交，选择"取消提交（仅保留本地日志）"。

### pr-desc-issue-gen

根据 PR 内容生成规范的标题/描述，并按需创建关联 Issue。支持三种模式，由关键词触发：

| 模式 | 功能 | 触发关键词 |
|------|------|------------|
| A | 只更新 PR 标题和描述 | "更新PR"、"生成标题"、"生成描述" |
| B | 只创建 Issue 并与 PR 双向关联 | "创建issue"、"生成issue" |
| C | 同时更新 PR 并创建关联 Issue | "同时"、"都"、"全部" |

```
# 模式 A：只更新 PR 标题和描述
/pr-desc-issue-gen https://gitcode.com/cann/ops-math/pull/1668 更新PR标题和描述

# 模式 B：只创建 Issue 并关联
/pr-desc-issue-gen https://gitcode.com/cann/ops-math/pull/1668 创建issue

# 模式 C：同时更新 PR 和创建 Issue
/pr-desc-issue-gen https://gitcode.com/cann/ops-math/pull/1668 同时更新PR标题描述和创建issue
```

**使用建议**：

- 不写关键词时 skill 会根据变更类型自动推断模式（不再弹窗），确定性需求请显式带模式关键词。
- 生成的 Issue body 会按目标仓库的 issue 模板填充（`documentation.yml` / `bug.yml` 等），skill 会在 Step 6 展示成稿并在 Step 7 一次性确认。
- 变更全部落在 `docs/` 下时会自动选用文档模板，避免误用 bug 模板。
