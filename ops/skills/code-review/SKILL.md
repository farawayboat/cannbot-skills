---
name: code-review
description: GitCode 代码审查工具。审查 PR 代码质量、安全性、规范性，并将问题评论提交到代码行。当用户提到 PR 链接、GitCode、review、代码审查、检查代码、看代码、评审代码时使用此 skill。即使未明确说"GitCode"，只要涉及 PR 链接或代码审查请求就触发。适用于 Ascend、算子、Kernel、API、测试代码 等 CANN 仓库的 PR 评审场景。
license: MIT
---

# GitCode 代码审查

审查 GitCode 平台的 PR 并提交 review 意见。

## 工作流程

```
0. 环境预检   → token / git / 网络，缺失立即询问
1. 获取PR信息 → 解析链接，获取详情
2. 获取代码   → 克隆仓库，检出PR分支
3. 展示变更列表 → 仅展示，自动进入下一步
4. 加载规范   → 项目规范 + 通用规范
5. 深度审查   → 结合上下文检查
6. 展示意见   → 表格展示完整评论清单，等待用户最终确认
7. 提交评论   → 逐条提交到 GitCode
```

**交互原则**：除 Step 0 的环境缺失询问、Step 6 的最终提交确认外，中途**不打断用户**——按推荐路径执行，完成后一次性展示成稿。

---

## Step 0: 环境预检

> 详见 [gitcode-foundation/references/env-check.md](../gitcode-foundation/references/env-check.md)

执行时机：用户给出 PR 链接后、解析任何业务字段前，立即执行。

必检项（任一失败立即通过 AskUserQuestion 询问，**一次只问一个**）：

1. **GitCode Token**：用户消息 → 环境变量 `GITCODE_TOKEN` → 都没有则询问
2. **git / curl / python3**：缺失则询问是否继续
3. **代理**：检测到 `http_proxy` / `https_proxy` 时，clone 前临时 unset 并 `-c http.proxy=`
4. **/tmp 可写**：不可写则询问替代路径

预检通过后输出简短报告（见 env-check.md 的「预检报告格式」），无需用户确认，直接进入 Step 1。

---

## Step 1: 获取 PR 信息

从 PR 链接提取信息并获取详情。

> URL 格式识别与解析详见 [gitcode-foundation/references/url-parsing.md](../gitcode-foundation/references/url-parsing.md)

通过 API 获取 PR 详情：
```bash
curl 'https://api.gitcode.com/api/v5/repos/{owner}/{repo}/pulls/{number}?access_token={token}'
```

需要关注的关键字段：`head.ref`（源分支）、`base.ref`（目标分支）、`head.sha`（最新 commit）、`state`（状态）、`mergeable`（是否可合并）。

> 错误处理详见 [gitcode-foundation/references/gitcode-api.md](../gitcode-foundation/references/gitcode-api.md)

---

## Step 2: 获取代码

必须克隆到本地来获取完整的代码上下文——仅通过 API 获取 diff 缺少上下文，容易导致行号错误和误判。

### 获取 PR 代码（必须使用 Git 命令）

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

**禁止**使用 API（`contents/`、`git/blobs/`、`raw.gitcode.com`）获取文件内容。这些方式需要手动 base64 解码、无法获取完整仓库上下文、且行号与 PR 分支版本可能不一致。

> 克隆、分支检出、merge-base 计算等操作的更多细节详见 [git-operations](../git-operations/SKILL.md)

---

## Step 3: 展示变更列表（仅展示，不打断）

完成克隆和检出后，向用户展示文件变更列表，然后**直接进入 Step 4**——不再用 AskUserQuestion 询问"是否继续"。这一步的目的是让用户看到 skill 即将审查哪些文件、规模多大，便于事后核对，但不构成阻塞点。

### 获取变更统计

```bash
git diff --numstat $MERGE_BASE pr_{pr_number}
git diff --name-status $MERGE_BASE pr_{pr_number}
```

用 `--numstat` 获取每个文件的新增/删除行数，用 `--name-status` 获取变更类型（新增/修改/删除/重命名）。

### 展示格式

将变更信息整理为表格展示给用户：

- **文件数 ≤ 20**：使用表格展示所有文件
- **文件数 > 20**：按目录分组展示完整列表，并标注哪些被识别为核心文件，**默认审查全部**

```
共 X 个文件变更 +XXX -XXX

| 文件 | 状态 | 新增行 | 删除行 |
```

展示完成后直接进入 Step 4。如果用户在看到列表后主动喊停（"先别审某些文件" / "只看 X 目录"），按用户指示调整范围。

---

## Step 4: 加载代码规范（索引优先 + 信号触发 + 并行 Read）

规范文档总量很大（仅 AscendC 反模式清单就 949 行，加上通用 C++ 安全/通用/风格/Python 安全/编译安全约 2000 行）。**整文件 Read 是当前 code-review 慢的主要原因**。本节定义"既不漏规范、又不爆 token"的加载纪律。

### 加载流程（必须按顺序）

```
4.1 信号扫描   → 一遍过 diff，列出触发到的领域 / 关键 token
4.2 索引读取   → 仅读各 doc 的「快速索引 / 速查表 / 阅读指南」段（首部 ~80 行）
4.3 跳读细节   → 仅对索引命中的条目，用 Read offset+limit 读对应行段
4.4 行号查证   → 真正写评论前用 Read 读 PR 分支文件确认行号（已在 Step 5 行号纪律中）
```

**两条硬性纪律**：

- **禁止整文件 Read 规范文档**。任何 `Read("...references/xxx.md")` 不带 `offset`/`limit` 的调用，都是反模式——除非该文件 < 100 行。Python 安全/code-standards/version.md/performance-checklist.md 这种小文件可整文件读；其余必须先索引后跳读。
- **多文件加载必须并行**。一次审查需要 N 份规范时，把 N 个 Read 调用塞进**同一条工具消息**里发出，禁止串行。

### 规范分级与加载方式

按"项目规范 → 通用规范 → 领域规范"三层加载，**每层只在 4.1 扫描结果命中时才加载**：

#### 1. 项目规范（一次审查最多读 1 次）
- 仓库根目录 `.code-review/rules.md`：存在则整文件读，不存在跳过

#### 2. 通用规范（按文件类型 + diff 信号）

| 触发条件 | 文档 | 加载方式 |
|----------|------|----------|
| 任何审查 | [references/code-standards.md](references/code-standards.md)（254 行）| 整文件读 |
| 含 `.cpp/.h/.cc` 文件 | [references/cpp-secure.md](references/cpp-secure.md)（691 行）| 先 `offset=0, limit=66`（快速索引）；再按命中条目跳读 |
| 含 `.cpp/.h/.cc` 文件 | [references/cpp-general.md](references/cpp-general.md)（460 行）| 先 `offset=0, limit=80`（快速索引）；再按命中条目跳读 |
| 含 `.cpp/.h/.cc` 文件 + 风格分歧明显 | [references/cpp-style.md](references/cpp-style.md)（404 行）| 先 `offset=0, limit=80`（快速索引）；纯 NPU kernel 改动可跳过 |
| 含 `.py` 文件 | [references/python-secure.md](references/python-secure.md)（213 行）| 整文件读 |
| Host 侧构建脚本（CMake、链接选项）| [references/compile-secure.md](references/compile-secure.md)（248 行）| 整文件读 |

#### 3. 领域规范（按代码特征识别后委托到专项 skill）

| 代码特征 | 领域 | 委托处理 |
|----------|------|----------|
| `__aicore__`、`__global__`、`GM_ADDR`、`LocalTensor`、`GlobalTensor`、`TPipe`、`DataCopy`、`Matmul`、`AscendC` | AscendC 算子 | [ascendc-code-review](../ascendc-code-review/SKILL.md) |

**处理策略**：code-review 只做通用语言/安全规范检查。当识别到 AscendC 算子代码时，对该类文件**改用 [ascendc-code-review](../ascendc-code-review/SKILL.md) skill 进行专项检视**（其内部按假设检验方法系统化覆盖数据流、同步、API 用法、性能、编译、TOPK 等维度）；必要时再用 [ascendc-api-best-practices](../ascendc-api-best-practices/SKILL.md) 与 [ascendc-docs-search](../ascendc-docs-search/SKILL.md) 查阅 API 行为语义。

**重要**：领域规范与通用规范**同时执行**——委托 ascendc-code-review 完成领域检查后，code-review 本身仍需对同一文件完成 C++/Python 通用规范检查（§2 表中的条目），不可因有专项 skill 就跳过通用检视。

### 加载量预算（用于自检）

正常 PR（变更 < 20 个文件、单一领域）：

| 项 | 行数 |
|----|------|
| 通用规范索引 | ~250（code-standards 254 + cpp-secure/general index 各 ~70）|
| 语言专项（cpp-secure/general 命中条目跳读）| 100–300 |
| AscendC 领域（委托 ascendc-code-review）| 由该 skill 自行管理 |
| **合计（本 skill 侧）** | **350–550 行** |

如果发现单次审查的规范 Read 总行数 > 2000，回查是否漏掉 offset/limit、是否串行 Read、或把应委托到 ascendc-code-review 的 AscendC 专项检视在本 skill 内重复展开。

### 基本语言检查重点

根据文件类型选择检查重点（详见 code-standards.md 的语言特定检查章节）：

| 文件类型 | 重点检查项 |
|----------|------------|
| `.py` | PEP 8、类型注解、异常处理 |
| `.c/.cpp/.h` | 内存安全、缓冲区溢出、RAII |
| `.cmake` | 变量作用域、依赖版本 |
| 配置文件 | 格式正确性、敏感信息 |

---

## Step 5: 深度分析审查

这是最核心的步骤。对每个变更文件，需要深入理解代码上下文，然后逐维度检查每一处修改。

### 分文件审查流程

对每个变更文件，按以下步骤执行：

```
对每个变更文件:
│
├── 1. 获取该文件的 diff
│   └── git diff $MERGE_BASE pr_{pr_number} -- {file_path}
│   └── 仔细阅读每一处变更（包括上下文行），理解修改意图
│
├── 2. 读取完整文件（使用 Read 工具，不是只看 diff）
│   └── Read 工具路径: /tmp/review_{owner}_{repo}_{timestamp}/{file_path}
│
├── 3. 定位修改范围
│   └── 确定修改涉及的函数/类/模块，理解其职责边界
│
├── 4. 检查调用关系
│   └── 查找谁调用了修改的代码（上游影响）
│   └── 查找修改的代码调用了谁（下游依赖）
│
├── 5. 逐维度检查
│   └── 正确性 → 安全性 → 性能 → 可维护性 → 一致性
│
└── 6. 记录问题
    └── 精确行号 + 问题描述
    └── 使用 Read 工具或 cat -n 验证行号
```

不能跳过任何文件或变更段。只看文件列表就跳过某些文件，或只看 diff 不读完整文件上下文，都会导致审查质量下降。

### 审查维度

| 维度 | 检查要点 |
|------|----------|
| **正确性** | 逻辑是否正确、边界条件是否处理、空值/异常是否处理 |
| **安全性** | 输入验证、注入风险、敏感信息泄露、权限检查 |
| **性能** | 循环效率、N+1 查询、资源使用、内存泄漏、不必要的数据复制 |
| **可维护性** | 命名清晰、函数长度、职责单一、代码重复、注释恰当 |
| **一致性** | 风格统一、遵循项目规范、命名约定一致、错误处理模式一致 |

### API / 行为语义查阅

审查中如果 Step 4 加载的通用规范文档未覆盖某个 AscendC API 约束或行为语义（参数类型限制、返回值语义、架构支持矩阵等），按成本递增查阅：

1. **先查 [ascendc-api-best-practices](../ascendc-api-best-practices/SKILL.md)**：该 skill 的 references/ 目录整理了按主题划分的 API 速查（arithmetic / buffer / datacopy / pipeline / precision / reduce / repeat-limits / restrictions 等），先在此定位。
2. **再调用 [ascendc-docs-search](../ascendc-docs-search/SKILL.md)**：当 best-practices 未覆盖时，用该 skill 检索 CANN 官方 PDF / 在线文档。

禁止凭记忆或推测判断 AscendC API 语义。优先使用英文关键词搜索（如 `DataCopy` 而非 `数据搬运`），API 名称在官方文档中以英文出现。

### 审查充分性检查

完成所有文件审查后，需要检查审查是否足够充分。详细规则见 [references/review-sufficiency.md](references/review-sufficiency.md)。

简要说明：
- **业务代码**（非测试文件）：评论数需 ≥ `ceil(业务代码新增行数 / 100) × 2`
- **测试代码**：同样严格审查，但不强制要求最低评论数
- 如果业务代码评论数不足，需要重新审查，关注命名、可读性、边界条件、DRY、注释、类型安全、并发安全等细节

### 行号获取与验证

GitCode API 的 `position` 参数是**PR 分支版本文件中的绝对行号（1-based）**，不是 diff 相对行号，不是 diff hunk 索引。已在两个 PR（19 个测试用例）中验证，包括多 hunk、diff 外行、多种文件类型等场景均正确。

**行号获取必须严格遵循以下流程，不可跳过任何步骤：**

```
1. 克隆仓库（--depth=500）
   └── git clone --depth=500 https://gitcode.com/{owner}/{repo}.git /tmp/review_{owner}_{repo}_{timestamp}

2. 获取 PR 分支
   └── 主方案：git fetch origin +refs/merge-requests/{pr_number}/head:pr_{pr_number}
   └── 降级方案（仅当主方案失败时）：git remote add fork ... && git fetch fork {head_ref}:pr_{pr_number}

3. 检出 PR 分支
   └── git checkout pr_{pr_number}
   └── 此时工作目录中的文件就是 PR 分支版本

4. 计算 merge-base（用于获取 diff）
   └── git fetch origin {base_ref}:base_branch
   └── MERGE_BASE=$(git merge-base base_branch pr_{pr_number})

5. 用 Read 工具读取本地完整文件获取行号
   └── Read: /tmp/review_{owner}_{repo}_{timestamp}/{file_path}
   └── Read 工具输出的行号就是 position 值，直接使用

6. 可选用 cat -n 或 git show 辅助验证
   └── cat -n /tmp/review_{owner}_{repo}_{timestamp}/{file_path}
   └── git show pr_{number}:{file_path} | cat -n
```

**关键原则：**
- 行号来源于 **Read 工具读取本地 PR 分支文件**的输出，这是唯一可靠的行号来源
- 不可从 diff 输出中推算行号，不可使用 diff hunk 中的相对索引
- 不可使用 base 分支版本的文件行号
- 记录行号前必须确认：已读取本地完整文件、行号与文件内容匹配、该行代码与问题描述一致

---

## Step 6: 展示审查意见

展示格式和规范详见 [references/review-templates.md](references/review-templates.md)。

### 展示表格格式

必须严格使用以下列结构展示审查意见，不可省略任何列：

| 序号 | 严重程度 | 文件 | 行号 | 代码片段 | 评论内容（提交内容） |

- **代码片段**列：展示问题相关的 1-3 行关键代码，用反引号包裹。从审查时读取的完整文件或 diff 中提取，帮助读者快速定位问题上下文。如果问题涉及多行逻辑，展示最能体现问题的关键行。
- **文件**和**行号**分为独立列，不要合并为"文件:行"的形式。

### 关键原则

1. **只针对实际问题评论**，不编造问题凑数。业务代码评论数需满足充分性检查要求——如果代码质量确实好找不到足够问题，如实说明审查过程和原因即可。
2. **评论质量优先**：每条评论必须具体、有价值，能帮助作者改进。
3. **纯文本风格**：评论不使用 markdown 语法（不加粗、不用标题、不用列表），只有引用代码时用反引号。语气自然，像同事间交流，不要有模板痕迹。
4. **语句通顺**：评论必须是通顺自然的中文，避免直译腔和语法问题。
5. **展示与提交完全一致**：表格中「评论内容」列 = 最终提交的 body 字段，逐字一致。用户确认后提交时不做任何修改。
6. **禁止的评论内容**：不写"代码审查通过"、不写汇总表格、不写"✅ 修改正确"等正面确认——代码没问题就不评论。

### 严重程度

- 🔴 **高**：安全问题、数据丢失风险、严重 bug
- 🟡 **中**：潜在 bug、性能问题、代码质量问题
- 🟢 **低**：风格问题、建议优化、文档缺失

### 用户最终确认（提交前**唯一**的确认点）

这是整个流程中**唯一**需要 AskUserQuestion 阻塞用户的环节。展示完整评论清单后，必须调用 AskUserQuestion，**一次只问一个问题**：

```
问题: 以上 N 条评论是否提交到 PR #{pr_number}？
选项:
  - 全部提交 (Recommended)
  - 取消提交（仅保留本地日志）
  - 修改后再提交（请说明改哪几条）
```

如果评论数不足（未达到充分性下限），先在文本中说明审查过程和原因，再用上面这个问题让用户决定是按现状提交、回炉再审、还是取消。**不要把"是否回炉"和"是否提交"两个决策拆成两次问**——把回炉作为"修改后再提交"的一种触发即可。

---

## Step 7: 提交评论

API 详细文档见 [gitcode-foundation/references/gitcode-api.md](../gitcode-foundation/references/gitcode-api.md)。

提交内容必须与 Step 6 表格中「评论内容」列完全一致，按严重程度排序（高 → 中 → 低），逐条提交并验证每条成功。

遇到 422（行号无效）、404（文件路径错误）、409（冲突）等错误时，重新获取正确信息后重试。

---

## 日志记录要求

> 日志命名与基础规范详见 [gitcode-foundation/references/logging-conventions.md](../gitcode-foundation/references/logging-conventions.md)

日志中记录的检视意见必须与展示表格、提交到 GitCode 的评论逐字一致、条数完全对应，包括行号、文件路径、严重程度、评论内容。

### 记录格式

```
检视意见清单（共 N 条）:
────────────────────────────────────────
[1/N] 🔴高 | filename:line
评论内容: {与提交内容完全一致}
────────────────────────────────────────
```

### 提交结果记录

```
提交结果:
────────────────────────────────────────
[1/N] ✅ 成功 (note_id: xxx)
[2/N] ❌ 失败 (HTTP 422: 行号无效)
────────────────────────────────────────
成功: X 条 / 失败: Y 条
```

---

## Token 配置

> Token 在 Step 0 环境预检中获取并验证，详见 [gitcode-foundation/references/env-check.md](../gitcode-foundation/references/env-check.md) 与 [gitcode-foundation/references/token-config.md](../gitcode-foundation/references/token-config.md)

---

## 审查完成检查清单

**Step 0 后**：环境预检通过（token / git / curl / 代理 / /tmp 均 ✅），已向用户输出预检报告

**提交前**（Step 6 用户确认前）：已克隆代码并使用 merge-base 获取准确变更 → 已向用户展示变更列表（Step 3 不再阻塞确认）→ 已阅读每个文件的完整 diff 和完整文件 → 行号已通过本地文件验证 → 充分性检查通过 → 评论只针对真实问题 → 已展示完整评论清单并通过 AskUserQuestion 获得用户最终确认

**提交后**：日志中检视意见条数与表格、提交数一致 → 每条评论内容逐字记录 → 每条提交结果已逐条记录
