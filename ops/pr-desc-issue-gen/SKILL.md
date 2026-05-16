---
name: pr-desc-issue-gen
description: 根据 GitCode PR 生成规范的标题描述和创建关联 Issue，辅助 CANN 开发流程中的 PR 协作。当用户提供 PR 链接时通过 GitCode API 触发此 skill。支持三种模式：1) 只更新 PR 标题描述（关键词：更新PR / 生成标题 / 生成描述）2) 只创建 Issue 并关联（关键词：创建issue / 生成issue）3) 同时更新 PR 和创建 Issue（关键词：同时 / 都 / 全部）。表述模糊时按变更类型自动推断模式（不弹窗）。
license: MIT
---

# PR 描述与 Issue 生成工具

根据 GitCode 平台的 PR 更新规范的标题、描述，并创建对应的 Issue。

---

## 核心原则

### 内容完整性
- 展示内容与 API 提交内容**完全一致**
- 不简化、不删减模板字段
- 详细列出所有变更和技术细节
- 遇到问题尝试其他方式，绝不通过简化解决

### 交互节奏：「环境预检 + 终局确认 + 可选 Assign」最多三次卡点

整个流程只在三类时刻打断用户：

1. **环境预检（Step 0）**：token / git / 网络 等硬性前置缺失时，必须用 AskUserQuestion 让用户补齐——否则后续 API/git 必然失败。
2. **最终提交确认（Step 7）**：完整的 PR 标题、描述、Issue body 全部生成完毕后，一次性展示给用户，用 **一次** AskUserQuestion 询问是否提交。
3. **Issue 自助 Assign（Step 8，可选）**：仅当模式 B/C 且 Issue 创建成功时，先用 token 调 `GET /api/v5/user` 取当前 login，再弹出**一次** AskUserQuestion 询问是否将新建 Issue 指派给该用户。`/user` 调用失败（401/网络）才跳过；不要求用户额外配置任何环境变量。

中间过程的所有"判断"——模式识别、模板选择、变更列表、内容草稿——**不要**用 AskUserQuestion 打断用户。按下文「自动决策」推荐路径执行，并在文本中告知用户"我做了什么、为什么"。如果用户在看到中间产物后主动喊停，再调整方向。

任何 AskUserQuestion 调用都遵守"一次只问一个"，禁止把多个决策打包到一条调用里。

### 自动决策（用于替代以前的中途询问）

| 决策点 | 旧做法 | 新做法 |
|--------|--------|--------|
| 模式识别 | 模糊时弹窗问 A/B/C | 关键词命中即使用；命中不到则按变更类型推断（见下表），并在文本里说明所选模式与依据 |
| 变更列表 | 弹窗问"是否继续" | 表格展示后**直接进入下一步**；用户主动喊停才停 |
| Issue 模板选择 | 弹窗让用户挑 | 按变更类型推荐**唯一**模板（见下表）；多个候选时也直接选推荐项，并在文本里说明"已选 X 模板，原因：…" |
| 标题/描述/Issue body 草稿 | 弹窗让用户逐个确认 | 全部生成完毕后，在 Step 7 一次性展示并发起**唯一**的提交确认 |

**模式按变更类型推断（无关键词时使用）：**

| 变更特征 | 推断模式 | 备注 |
|----------|----------|------|
| 仅 docs/README/注释 改动 | 模式 A | 只更新 PR 标题描述，无需建 Issue |
| 含代码改动（src/、lib/、kernel/ 等）且 PR 当前未关联 Issue | 模式 C | PR + Issue 双向关联 |
| 含代码改动且 PR 描述里已能识别到 #issue_number | 模式 A | Issue 已存在，仅刷新 PR 文案 |

**Issue 模板按变更类型推荐：**

| 变更特征 | 推荐模板 |
|----------|----------|
| 新增功能 / 新增算子 / 新增接口 | feature-request / requirement |
| Bug 修复 / 异常处理 / 回退 | bug-report |
| 文档变更 | documentation |
| 重构 / 性能优化 | feature-request（无 refactor 模板时退而求其次） |

仓库实际可用的模板与候选不同时，按"实际存在 ∩ 推荐项"取交集；若推荐项不存在，则降级到 `requirement` / `feature-request` / `bug-report` 中第一个存在的。

### 信息必须来源于代码
- **所有技术信息必须从代码中直接获取**，禁止基于经验推断或假设
- 使能方式、支持框架、数据类型、硬件平台等信息必须能在代码中找到明确依据（如配置文件、注册代码、宏定义等）
- 如果代码中没有明确说明某种使能方式或特性，则不应在 Issue/PR 描述中提及

### 禁止创建测试内容
- **严禁**创建测试 Issue、测试 PR 评论或任何调试用途的内容到目标仓库
- 遇到 API 调用问题时，应通过代码逻辑调试（如切换参数格式、检查编码等），绝不能通过向目标仓库发送测试请求来排查

### 双向关联
- 创建 Issue 后必须更新 PR 描述添加关联
- PR 和 Issue 相互引用

---

## 模式识别

| 关键词 | 模式 | 执行内容 |
|--------|------|----------|
| "更新标题"、"更新描述"、"更新PR"、"只生成PR" | **A** | 只更新 PR 标题和描述 |
| "创建issue"、"生成issue"、"关联issue"、"只生成Issue" | **B** | 只创建 Issue 并关联 PR |
| "同时"、"都"、"标题描述和issue"、"全部" | **C** | 同时执行 A 和 B |
| 无明确指定 | **自动推断** | 按「核心原则 · 自动决策」中的变更类型推断表选择 |

**模式识别示例：**
```
"根据PR更新标题和描述" → 模式A
"根据PR创建Issue"     → 模式B
"更新PR同时创建Issue"  → 模式C
"根据PR处理一下"       → 自动推断（含代码改动且未关联 Issue → 模式 C；仅文档 → 模式 A）
```

无关键词命中时直接按推断结果执行，**不弹窗**，但在文本里说明：
"未识别到明确模式关键词，根据 diff 推断为模式 X，依据：……"。

---

## 工作流程

### Step 0：环境预检（必经）

> 详见 [gitcode-toolkit/references/env-check.md](../gitcode-toolkit/references/env-check.md)

- 拿到 PR 链接后立即执行
- token / git / curl / python3 / 代理 / /tmp 任一项缺失，**立即** AskUserQuestion 询问（一次只问一个）
- 全部通过则输出预检报告并直接进入 Step 1

### 通用步骤（所有模式，Step 0 之后）

1. **解析链接**：提取 owner、repo、pr_number
2. **判定模式**：按「模式识别」表，关键词优先；无关键词时按变更类型自动推断（**无 AskUserQuestion**）
3. **获取 PR 详情**：调用 API 获取标题、描述、分支信息
4. **克隆代码**：获取完整上下文（与 code-review skill 一致）
5. **展示变更列表**：通过 git diff 展示文件修改列表，**直接进入下一步**（不再问"是否继续"）
6. **查找模板**：获取仓库的 PR 模板和 Issue 模板，按「模式识别 · 自动决策」直接选定 Issue 模板，并在文本里说明所选模板与原因

### Step 7：最终提交确认（流程中**唯一**的提交确认）

完成所有内容生成（标题、描述、Issue body）后，统一展示：

```
即将执行（模式 X）：
  PR #N
    旧标题 → 新标题
    旧描述 → 新描述（diff 摘要或全文）
  Issue（如果模式为 B/C）
    模板：xxx.yml（自动选择，原因：…）
    标题：…
    body：…
```

然后调用 **唯一一次** AskUserQuestion，**一次只问一个问题**：

```
问题: 以上内容是否提交到 GitCode？
选项:
  - 全部按此提交 (Recommended)
  - 取消，保留本地草稿
  - 仅提交其中一部分（请说明）
```

不要拆成"先确认标题、再确认描述、再确认 Issue"——把所有内容塞进同一展示里，一次性确认。

### Step 8：Issue 自助 Assign（可选，仅模式 B/C 且 Issue 创建成功时）

**触发前提**：本次实际创建了新 Issue（模式 B 或 C，且 Step 7 用户确认提交并 API 返回成功）。如果模式为 A、或用户在 Step 7 取消、或 Issue 创建失败，**直接跳过整个 Step 8**。

**执行**：

1. 用 token 调 `GET /api/v5/user` 获取当前认证用户的 login：

```bash
curl -sS "https://api.gitcode.com/api/v5/user?access_token=${GITCODE_TOKEN}" \
  | python3 -c "import json,sys; print(json.load(sys.stdin).get('login',''))"
```

> 用 `/user` 而不是要求用户额外配置环境变量，是因为 token 已经唯一标识了认证主体——再问一遍 username 是冗余且容易拼错的（GitCode login ≠ 昵称、≠ git config user.name）。

2. 若 `/user` 返回非空 login，发起**唯一一次** AskUserQuestion（一次只问一个）：

```
问题: Issue #{new_issue_number} 已创建。是否将其 assign 给 @{login}（当前 token 对应的用户）？
        将通过在 Issue 下评论 "/assign @{login}" 实现。
选项:
  - 是，assign 给我 (Recommended)
  - 否，保持未指派
```

3. 若 `/user` 调用失败（401/403/网络异常），跳过询问，输出一行说明：「无法通过 token 解析当前用户（HTTP X），跳过 Issue 自助 assign」。**不要**降级到追问用户手填 username——若 token 都不能访问 `/user`，后续评论 API 多半也会失败。

4. 用户选"是"则调用 Issue Comment API 提交评论：

```bash
# Body 仅一行：/assign @{login}
curl -X POST \
  -H "Content-Type: application/json" \
  -d "{\"body\": \"/assign @${login}\"}" \
  "https://api.gitcode.com/api/v5/repos/{owner}/{repo}/issues/{issue_number}/comments?access_token=${GITCODE_TOKEN}"
```

> 推荐用 Python `urllib` 构造请求，以避免 shell 转义和编码问题（参考「API 调用 · 创建 Issue」一节的注意事项）。

提交完成后向用户输出一行确认（成功 / 失败 + 原因），不再追加任何询问。

**反模式**：
- ❌ 没有创建新 Issue（模式 A、或用户在 Step 7 取消）就询问 assign
- ❌ 凭 git config user.name 或 PR 作者推断当前用户——这俩字段经常和 GitCode login 不一致
- ❌ 把 Step 8 的询问和 Step 7 的提交确认合并成一条 AskUserQuestion
- ❌ `/user` 失败时改成 AskUserQuestion 追问 username——根因是 token 权限/网络，问用户也救不回来

### 模式 A：更新 PR 标题描述

1. 分析代码变更 → 根据变更文件和 diff 理解改动
2. 生成新 PR 标题 → 基于代码变更重新生成，不直接使用原标题
3. 生成新 PR 描述 → 基于代码变更和仓库 PR 模板生成
4. → 进入 Step 7 最终确认 → 调用 API 更新 PR

### 模式 B：创建 Issue 并关联

1. 自动选定 Issue 模板（按「模式识别 · 自动决策」），文本里说明所选项
2. 生成 Issue 内容 → 使用模板填充
3. → 进入 Step 7 最终确认 → 创建 Issue → 更新 PR 描述添加 Issue 链接 → 进入 Step 8（Issue 自助 Assign）

### 模式 C：同时执行

1. 自动选定 Issue 模板
2. 分析代码变更
3. 生成新 PR 标题、新 PR 描述、Issue body
4. → 进入 Step 7 最终确认 → 创建 Issue → 更新 PR（标题、描述、关联 Issue）→ 进入 Step 8（Issue 自助 Assign）

---

## 实现细节

### 解析 PR 链接

> URL 格式识别与解析详见 [gitcode-toolkit/references/url-parsing.md](../gitcode-toolkit/references/url-parsing.md)

### 获取 PR 详情

> PR API 详见 [gitcode-toolkit/references/gitcode-api.md](../gitcode-toolkit/references/gitcode-api.md)

**关键字段**：`title`, `body`, `head.ref`, `base.ref`, `user.login`, `state`

### 展示变更列表（仅展示）

完成克隆和检出后，通过 git diff 展示完整的变更列表，**展示后直接进入下一步**——不再调用 AskUserQuestion。展示的目的是让用户事后能核对范围；提交前的最终确认在 Step 7 一次性完成。

```bash
# 获取变更统计
git diff --numstat $MERGE_BASE pr_{pr_number}
git diff --name-status $MERGE_BASE pr_{pr_number}
```

格式如下：

```
📋 PR #{pr_number} 文件变更列表

仓库: {owner}/{repo}
分支: {head_ref} → {base_ref}
变更统计: {changed_files} 个文件, +{additions} -{deletions}

┌──────────────────────────────────────────────────────────────┐
│ 状态 │ 文件名                              │   +  │   -  │
├──────────────────────────────────────────────────────────────┤
│  A   │ src/auth/login.py                  │  150 │   0  │
│  M   │ src/models/user.py                 │   30 │   5  │
│  D   │ src/utils/old_helper.py            │    0 │  80  │
│  R   │ src/config.ts → src/config.new.ts  │   10 │   2  │
└──────────────────────────────────────────────────────────────┘

状态说明: A=新增, M=修改, D=删除, R=重命名
```

**展示要求**：
1. 列出**所有**变更文件，不遗漏
2. 显示每个文件的增删行数
3. 使用表格格式，对齐整齐
4. 包含汇总统计信息

如果用户在看到变更列表后主动喊停（"先别处理某些文件" / "范围不对"），按用户指示调整。

### 克隆代码获取上下文

必须克隆到本地来获取完整的代码上下文。

```bash
# 1. 克隆上游仓库
git clone --depth=500 https://gitcode.com/{owner}/{repo}.git /tmp/review_{owner}_{repo}_{timestamp}
cd /tmp/review_{owner}_{repo}_{timestamp}

# 2. 获取 PR 分支（主方案：通过 merge-requests 引用，无需访问 fork 仓库）
git fetch origin +refs/merge-requests/{pr_number}/head:pr_{pr_number}

# 3. 如果上述失败（权限/网络问题），从 fork remote 获取（降级方案）
git remote add fork https://gitcode.com/{fork_user}/{fork_repo}.git
git fetch fork {head_ref}:pr_{pr_number}
```

> 克隆、分支检出、merge-base 计算等操作详见 [gitcode-toolkit](../gitcode-toolkit/SKILL.md)

### 查找仓库模板

**PR 模板位置**（按优先级）：
1. `.github/PULL_REQUEST_TEMPLATE.md`
2. `.gitcode/PULL_REQUEST_TEMPLATE.zh-CN.md`

**Issue 模板目录**（按优先级）：
1. `.gitcode/ISSUE_TEMPLATE/` — **GitCode 仓库主要使用此目录**
2. `.github/ISSUE_TEMPLATE/`

**搜索命令**（必须对每个目录**独立检查**，禁止用 `&&` 链式连接）：

```bash
# PR 模板：逐个检查，任一存在即使用
ls .github/PULL_REQUEST_TEMPLATE.md 2>/dev/null
ls .gitcode/PULL_REQUEST_TEMPLATE.zh-CN.md 2>/dev/null

# Issue 模板：逐个检查，收集所有存在的目录中的模板
ls .gitcode/ISSUE_TEMPLATE/ 2>/dev/null
ls .github/ISSUE_TEMPLATE/ 2>/dev/null
```

> **常见错误**：使用 `ls .github/ISSUE_TEMPLATE/ && ls .gitcode/ISSUE_TEMPLATE/` 时，若 `.github/ISSUE_TEMPLATE/` 不存在，`&&` 短路会导致 `.gitcode/ISSUE_TEMPLATE/` 永远不会被检查。

**API 备选方案**（本地克隆失败时使用）：

```bash
# 通过 API 获取 Issue 模板目录内容
curl -s -H "PRIVATE-TOKEN: $TOKEN" \
  "https://api.gitcode.com/api/v5/repos/{owner}/{repo}/contents/.gitcode/ISSUE_TEMPLATE?access_token=$TOKEN"
```

**模板选择逻辑**：
1. **独立检查**每个模板目录，收集所有可用模板
2. 按「核心原则 · 自动决策」中的"Issue 模板按变更类型推荐"表自动选定唯一模板，**不弹窗**
3. 在文本里告知用户："已识别可用模板：[…]，自动选用 X，原因：…"
4. 推荐项不在仓库中时，按 `requirement` → `feature-request` → `bug-report` 顺序降级到第一个存在的

---

## 内容生成规范

### PR 标题格式（约定式提交）

**重要**：PR 标题必须基于代码变更内容**重新生成**，不要直接使用原标题。通过分析变更文件、diff内容、提交信息来总结改动，然后按约定式提交格式生成新标题。

原标题仅作为参考，帮助理解改动意图，但最终标题应基于实际代码变更重新提炼。

| 类型 | 前缀 | 示例 |
|------|------|------|
| 新功能 | `feat: ` | `feat: 添加用户登录功能` |
| Bug修复 | `fix: ` | `fix: 修复登录验证逻辑` |
| 文档 | `docs: ` | `docs: 更新安装文档` |
| 重构 | `refactor: ` | `refactor: 重构用户模块` |
| 测试 | `test: ` | `test: 添加登录单元测试` |

### PR 描述格式

**重要**：PR 描述**必须优先使用仓库的 PR 模板**，不同仓库模板格式可能不同。

**流程**：
1. 先获取仓库的 PR 模板（`.github/PULL_REQUEST_TEMPLATE.md` 或 `.gitcode/PULL_REQUEST_TEMPLATE.zh-CN.md`）
2. 如果仓库有模板，使用仓库模板填充内容
3. 如果仓库没有模板，使用以下默认格式：

```markdown
## 描述
[详细描述改动的原因和所采取的方法]

### 改动原因
[描述为什么要做这个改动]

### 改动方法
[描述具体的实现方式]

## 测试
[描述进行了哪些测试]

## 类型标签
- [ ] Bug修复
- [ ] 新特性
- [ ] 文档更新

## 关联的Issue
- #{issue_number}
```

### Issue 模板格式

**Feature Request**：
```markdown
#### 一、背景信息
[新需求的功能是什么，解决了什么问题]

#### 二、价值/作用
[该需求的价值，应用场景等]

#### 三、设计方案
[设计的总体思路]

关联 PR：https://gitcode.com/{owner}/{repo}/pull/{pr_number}
```

**Bug Report**：
```markdown
#### 一、问题描述
[描述产生了什么问题]

#### 二、重现步骤
[如何重现该缺陷]

#### 三、预期结果
[描述预期的行为]

关联 PR：https://gitcode.com/{owner}/{repo}/pull/{pr_number}
```

---

## API 调用

> PR/Issue API 详见 [gitcode-toolkit/references/gitcode-api.md](../gitcode-toolkit/references/gitcode-api.md)

### 更新 PR

使用 PATCH 更新 PR 标题和描述。

### 创建 Issue

使用 POST 创建 Issue。

> **GitCode API 参数格式注意事项**：
> - `labels` 参数为**字符串**（如 `"requirement"`），**不是数组**（不是 `["requirement"]`）。传入数组会导致 `400 BAD_REQUEST`。
> - `assignees` 参数同样为**字符串**，不是数组。
> - 推荐使用 Python `urllib` 构造请求而非 curl `@file`，避免中文字符编码问题导致解析失败。
> - 调试 API 参数问题时，在本地构造 JSON 并验证格式正确性，**禁止向目标仓库发送测试请求**。

### 更新 PR 关联 Issue

在 PR 描述的"关联的Issue"部分添加 Issue 链接。

### Issue 评论（用于 Step 8 自助 Assign）

**当前用户 login**：通过 `GET /api/v5/user?access_token=$GITCODE_TOKEN` 取，response 里的 `login` 字段就是 `@username` 中的 username。

**评论 Endpoint**：`POST /api/v5/repos/{owner}/{repo}/issues/{issue_number}/comments`

**Body**：

```json
{"body": "/assign @<login>"}
```

平台识别到 `/assign @login` 指令后会自动将 Issue 指派给该用户。注意：

- `body` 必须**严格**为 `/assign @<login>`，不要附加多余文字、emoji、换行——附加内容会破坏指令解析
- `<login>` 用 token 调 `/api/v5/user` 获取，**不**要求用户配置环境变量、**不**用 git config 推断、**不**用 PR 作者代替（与当前 token 持有者经常不一致）
- 推荐用 Python `urllib` 发请求，避免中文/特殊字符在 shell 中转义出错

---

## Token 配置

> Token 在 Step 0 环境预检中获取并验证，详见 [gitcode-toolkit/references/env-check.md](../gitcode-toolkit/references/env-check.md) 与 [gitcode-toolkit/references/token-config.md](../gitcode-toolkit/references/token-config.md)

---

## 错误处理

> 详见 [gitcode-toolkit/references/gitcode-api.md](../gitcode-toolkit/references/gitcode-api.md)

---

## 完整示例

```
用户输入: 请根据PR https://gitcode.com/cann/ops-math/pull/1668 更新标题描述并创建issue

Step 0: 环境预检 → ✅ token / git / curl / 代理 / /tmp 全部 OK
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

---

## 参考文档

详细 API 文档：[gitcode-toolkit/references/gitcode-api.md](../gitcode-toolkit/references/gitcode-api.md)
