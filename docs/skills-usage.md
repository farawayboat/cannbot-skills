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


### ascendc-direct-invoke-to-registry-invoke

 `<<<>>>` kernel 直调转注册算子（算子迁移，不是从零开发）。

```
请使用 ascendc-direct-invoke-to-registry-invoke 技能，完成如下算子迁移：

【任务】将/path/rms_norm.asc <源kernel直掉文件绝对路径> kernel直调工程接入ACLNN/GEIR接口，生成在/path/rms_norm_single_op <迁移后的绝对路径>，目标芯片ascend910b <目标芯片版本，建议和当前运行环境一致，否则无法进行结果验证>

```

**使用建议**：

- 路径写**绝对路径**，skill 不必猜测源码位置。

---

## GitCode 协作工具

### gitcode-toolkit

从 fork 仓库向上游 `cann` 组织仓库创建 PR。skill 会自动识别 remote、抓取上游 PR 模板、按 commit 内容填充字段，并在写入前给你确认。

```
请使用 gitcode-toolkit 技能，为当前分支创建一个发往上游的 PR：

【源 fork】当前 git 配置（自动从 remote 识别）
【上游仓库】cann/<上游仓库名>（默认 master 分支）
【PR 标题】<可选，默认从最后一个 commit subject 推断；建议形如 "fix: ..." / "feat: ...">
【关联 Issue】<可选，#编号 或 Issue 链接；commit message 已写 "Fixes #N" 时可省略>
【补充说明】<可选，给"测试"/"文档更新"章节的人工补充信息>
```

**使用建议**：

- 先把 commit 推到 fork 的 origin（或让 skill 在 Step 5 帮你推），否则上游创建 PR 会返回 `head not found`。
- Token 通过环境变量 `GITCODE_TOKEN` 提供最稳；没设也会在 Step 0 询问。
- 上游仓库无模板时会用内置默认模板（描述 / 关联的Issue / 测试 / 文档更新 / 类型标签），不必额外指定。
- 想跳过模板填充直接发简单描述，可以在 prompt 里加 `--no-template`。
- 该 skill 同时是 `pr-desc-issue-gen` / `issue-resolve` 的共享基础参考（GitCode API、Token、URL 解析、日志规范、Git 操作），由其他 skill 引用其 `references/`，不需要你单独触发。

### pr-desc-issue-gen

根据已有 PR 链接生成规范的 PR 标题/描述，并按需创建关联 Issue。支持三种模式（更新 PR / 仅建 Issue / 同时）。

```
请使用 pr-desc-issue-gen 技能，处理以下 PR：

【PR 链接】https://gitcode.com/cann/<repo>/merge_requests/<n>
【模式】<三选一：更新PR / 创建Issue / 同时；表述模糊可省略，由 skill 按变更类型推断>
【附加要求】<可选，例如"关联 #1234"、"标题用 perf 前缀"、"中文描述要点：xxx">
```

**使用建议**：

- 仅给 PR 链接也可触发，skill 会自动按变更类型推断模式；想强约束就明确写"只更新 PR/只建 Issue/两件都做"。
- 标题、描述、Issue 正文在写入前都会回显并让你确认（一次只问一个）。
- Token 同样走 `GITCODE_TOKEN` 优先级；首次跑会做 Step 0 环境预检。
- 想保留原标题只改描述，prompt 里写一句"标题不要动"即可。

### issue-resolve

把一条 Issue 链接跑到归宿：要么"上游 PR 已创建"（bug 修复 / 功能增强 / 文档补全等任何代码变更场景），要么"答复评论已发布"（答疑 / 设计澄清 / 用法说明等不需改代码的场景）。skill 会先看 Issue 内容判断走哪条路径，再向你确认。

```
请使用 issue-resolve 技能，端到端处置以下 Issue：

【Issue 链接】https://gitcode.com/cann/<repo>/issues/<n>
【fork 仓库】https://gitcode.com/<你的用户名>/<repo>   # 走 PR 路径必填；只回评论时可省略
【倾向】<可选，三选一：自动判断 / 强制 PR 路径 / 只回评论；不写默认自动判断>
【base 分支】<可选，默认 master>
```

**使用建议**：

- 不带任何倾向时，skill 看 Issue 内容是否需要改代码再决定路径；想直接答疑就写"只回复 / 不改代码"。
- 走 PR 路径时，代码改动 / commit / PR 标题描述全部用英文，且坚持最小改动；分支名前缀按 Issue 性质选（bug → `fix/`、新特性 → `feat/`、文档 → `docs/` 等）。走 Comment 路径时语言跟随 Issue 正文。
- 所有写操作（commit、push、PR、评论）都会在执行前用 AskUserQuestion 单独确认，可放心跑。
- fork 不存在时 skill 会询问是否自动 fork；提前 fork 好可以省一次询问。
- PR 路径的 PR 创建会复用 `gitcode-toolkit` 的工作流（沿用仓库模板），不需要单独触发其它 skill。