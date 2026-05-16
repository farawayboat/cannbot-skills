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

- 路径写**绝对路径**，让 skill 不必猜测源码位置。
- 明确**平台版本**（如 `dav-2201` / `dav-3510`），影响 cmake 配置与目标仓约定对齐。
- 没有 torch / 测试脚本时对应行可删，但"精度对齐"需至少保留一份可跑的原始用例作为参考系。
- 三原则（kernel 零修改 / tiling 数学零修改 / 只改框架胶水）、全量迁移、先确认交付边界等行为已内置在 SKILL.md，prompt 里不必重复。


### ascendc-direct-invoke-to-registry-invoke

 `<<<>>>` kernel 直调转注册算子（算子迁移，不是从零开发）。

```
请使用 ascendc-direct-invoke-to-registry-invoke 技能，完成如下算子迁移：

【任务】将/path/rms_norm.asc <源kernel直掉文件绝对路径> kernel直调工程接入ACLNN/GEIR接口，生成在/path/rms_norm_single_op <迁移后的绝对路径>，目标芯片ascend910b <目标芯片版本，建议和当前运行环境一致，否则无法进行结果验证>

```

**使用建议**：

- 路径写**绝对路径**，让 skill 不必猜测源码位置。

---

## GitCode 协作工具

> **前置条件**：所有 GitCode 协作 skill 都需要 `GITCODE_TOKEN` 环境变量（首次未设会在 Step 0 询问）。
>
> ```bash
> export GITCODE_TOKEN=********************
> ```
>
> 获取方式：登录 GitCode → 右上角头像 → **个人设置** → **访问令牌** → **新建访问令牌** → 勾选 `pull_requests`、`issues` 权限 → 生成并复制。

### pr-desc-issue-gen

根据已有 PR 内容更新规范的 PR 标题/描述，并按需创建关联的 Issue。

**三种使用模式：**

| 模式  | 功能                     | 触发关键词               |
|-------|--------------------------|--------------------------|
| 模式A | 只更新 PR 标题和描述     | "更新标题"、"更新描述"   |
| 模式B | 只创建 Issue 并关联      | "创建issue"、"生成issue" |
| 模式C | 同时更新 PR 和创建 Issue | "同时"、"都"             |

**使用示例：**

模式A：只更新 PR 标题描述

```
/pr-desc-issue-gen https://gitcode.com/cann/ops-math/pull/1668 更新PR标题和描述
```

模式B：只创建 Issue 并关联

```
/pr-desc-issue-gen https://gitcode.com/cann/ops-math/pull/1668 创建issue
```

模式C：同时更新 PR 和创建 Issue

```
/pr-desc-issue-gen https://gitcode.com/cann/ops-math/pull/1668 同时更新PR标题描述和创建issue
```

仅给 PR 链接不带动作描述时，skill 会按变更类型自动推断模式。

### issue-resolve

读取 Issue → **自动判断要不要改代码** → 分两条路径：

- **PR 路径**：克隆 fork → 改代码 → 测试 → 提交 → 上游 PR（覆盖 bug 修复 / 功能增强 / 文档补全等任意代码变更场景）
- **Comment 路径**：只读克隆主仓 → 分析 → 答复评论（覆盖答疑 / 设计澄清 / 用法说明等不需改代码场景）

模式由 Step 1.5 决定，主要看 Issue 内容是否需要改代码；用户消息有"修复 / 提 PR"或"只回复 / 答疑 / 不改代码"会直接锁定。

**使用示例（PR 路径，典型代码变更）：**

```
/issue-resolve
issue_url=https://gitcode.com/cann/ops-math/issues/1511
fork_url=https://gitcode.com/your-name/ops-math.git
```

PR 路径下仅给 Issue 链接时会弹窗询问「自动 fork / 手动粘贴 fork 链接 / 取消」。

**使用示例（Comment 路径，典型答疑）：**

```
/issue-resolve
帮我答复一下 https://gitcode.com/cann/ops-math/issues/456 这个咨询问题
```

Comment 路径全程只读，不 fork、不 commit、不开 PR；只克隆上游主仓做分析后发评论。

**可选参数：**

| 参数 | 说明 |
|------|------|
| `issue_url` | GitCode Issue 链接（必填） |
| `fork_url` | 你 fork 出来的仓库链接（仅 PR 路径需要；缺省时交互询问） |
| `base_branch` | 上游目标分支（仅 PR 路径用），默认 `master` |

**功能特点：**

- 不预设要改代码，先读 Issue 再决定路径；用户也可显式强制 `只回复` / `修复` 锁定模式
- PR 路径：代码 / commit / PR 标题描述统一英文；分支名前缀按 Issue 性质选（`fix/` / `feat/` / `docs/` 等，与 commit type 一致）；PR body 沿用仓库 `.gitcode/PULL_REQUEST_TEMPLATE.zh-CN.md` 原章节结构；PR 创建步骤复用 `gitcode-toolkit` 的「PR 创建工作流」
- Comment 路径：评论语言跟随 Issue 正文主语言；评论必须含 `file:line` 引用 + 关键源码片段，不打嘴炮
- 所有写操作（commit / push / PR / 评论）前逐步弹窗确认；被审查内容先在对话主流以代码块形式打印
- 工作目录置于 `/tmp/issue-resolve_*_{timestamp}`（Comment 路径目录加 `_readonly` 后缀），日志落 `logs/issue-resolve_*.log`
