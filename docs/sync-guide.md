# 双仓同步管理脚本 (sync.sh) 使用指南

## 1. 简介

`scripts/sync.sh` 是一个用于管理 **开发仓 (opencann)** 和 **开源仓 (cann)** 双向同步的自动化工具。

### 解决痛点
*   **避免泄露**：自动过滤私有文件（如脚本、内部文档、测试数据），确保开源仓纯净。
*   **保持一致**：确保开源仓是开发仓的严格子集（排除私有内容后）。
*   **简化流程**：通过 `rsync` 和 `git worktree` 机制，无需手动处理复杂的 Git Rebase 或 Merge。

---

## 2. 核心架构

该脚本采用 **"单仓库、多 Worktree、rsync 过滤"** 的设计模式：

1.  **单仓库中心**：所有操作在开发仓内进行。
2.  **Git Remote**：
    *   `origin` -> `https://gitcode.com/yanhf/skills.git` (开发仓)
    *   `cann` -> `https://gitcode.com/yanhf/cann_skills.git` (开源仓)
3.  **临时 Worktree**：脚本会在 `.sync-worktree` 目录下动态创建临时工作区，基于 `cann/main` 的最新状态。
4.  **Rsync 过滤**：利用 `rsync` 的 `--exclude` 机制，在文件层级进行精确同步，并在 `push` 时使用 `--delete` 清理开源仓的冗余文件。

---

## 3. 环境准备

### 3.1 依赖工具
*   `bash` (4.0+)
*   `git` (2.5+ 支持 worktree)
*   `rsync` (用于文件同步和差异比对)

### 3.2 初始化配置
首次使用前，必须初始化 Remote 并确认排除清单存在：

```bash
./scripts/sync.sh init
```

该命令会执行：
1.  添加 `cann` 远程仓库地址。
2.  检查 `scripts/sync-exclude.list` 是否存在。

---

## 4. 配置说明：排除清单

文件路径：`scripts/sync-exclude.list`

此文件定义了**绝不**同步到开源仓的文件或目录。格式为每行一个路径（相对于仓库根目录）。

**示例内容：**
```text
# 内部脚本
scripts/

# 内部文档
docs/internal-principles.md

# 敏感配置
.env
OAT.xml
```

**注意**：
*   以 `/` 结尾表示整个目录被排除。
*   任何匹配的模式在 `push` 时都会被自动跳过，在 `verify` 时都会被检查是否误传。

---

## 5. 命令详解

| 命令 | 描述 | 详细说明 |
| :--- | :--- | :--- |
| `init` | 初始化 | 配置 Git Remote (`cann`)，检查排除清单。 |
| `status` | 查看状态 | 对比开发仓和开源仓差异，显示待推送和待拉取的文件数量。 |
| `diff` | 查看差异 | 显示具体的文件变更列表（双向对比）。 |
| `push` | **发布到开源仓** | 将当前开发仓内容过滤后推送到 `cann/main`。 |
| `pull` | **拉取社区贡献** | 将 `cann/main` 的社区合入内容同步回开发仓。 |
| `verify` | **验证防泄露** | 检查开源仓中是否包含任何排除清单中的文件。 |
| `check` | CI 检查 | 轻量级检查，有未同步变更时输出 `dirty:N` 并返回错误码（用于 CI 流水线）。 |

### 5.1 push (发布)
```bash
./scripts/sync.sh push
```
**流程**：
1.  获取 `cann` 最新状态。
2.  创建基于 `cann/main` 的临时 Worktree。
3.  **rsync**：将开发仓文件同步至 Worktree（自动排除私有文件，并**删除**开源仓中不再存在的文件）。
4.  提交变更（自动附带来源 Commit Hash）。
5.  推送到远程 `cann/main`。
6.  清理 Worktree。

### 5.2 pull (拉取)
```bash
./scripts/sync.sh pull
```
**流程**：
1.  获取 `cann` 最新状态。
2.  创建基于 `cann/main` 的临时 Worktree。
3.  **rsync**：将 Worktree 文件同步至开发仓（**不删除**开发仓文件，保留本地私有文件和未提交工作）。
4.  显示 Git 状态，**不自动提交**，由用户确认后再 Commit。

### 5.3 verify (验证)
```bash
./scripts/sync.sh verify
```
此命令不修改任何文件，仅通过 `git ls-tree` 检查远程开源仓是否包含了 `sync-exclude.list` 中定义的敏感路径。如果发现泄露，脚本将以非零状态码退出并报错。

---

## 6. 典型工作流

### 场景 1：日常开发后发布
```bash
# 1. 在开发仓完成开发并提交
git add -A && git commit -m "feat: 新增某某功能"

# 2. 发布到开源仓
./scripts/sync.sh push

# 3. 验证发布结果（可选，推荐）
./scripts/sync.sh verify
```

### 场景 2：同步社区贡献
```bash
# 1. 查看是否有社区更新
./scripts/sync.sh status

# 2. 拉取社区代码
./scripts/sync.sh pull

# 3. 检查变更并解决冲突（如有）
git diff

# 4. 确认无误后提交
git add -A && git commit -m "sync: 同步社区贡献"
```

### 场景 3：CI 自动化检查
```bash
# 在 CI Pipeline 中运行
./scripts/sync.sh check
# 如果输出 "clean"，说明开源仓已最新；如果 "dirty:N"，说明需要发布
```

---

## 7. 安全机制与注意事项

1.  **隔离性**：脚本使用 `git worktree` 操作，**绝不会**影响你当前开发仓的分支状态或未提交的修改。
2.  **防误删**：
    *   `pull` 操作默认不使用 `--delete`，确保你的私有文件不会被同步来的代码覆盖或删除。
    *   `push` 操作虽然使用 `--delete`，但它是基于 `exclude list` 之后的删除，即：私有文件在 rsync 阶段就被“保护”起来，不会被当作“多余文件”从目标 Worktree 中删除。
3.  **冲突处理**：
    *   如果 `push` 失败（通常是因为开源仓有新的 Commit），脚本会提示你执行 `pull` 先合并变更。
    *   `pull` 后产生的冲突需要你在开发仓中手动解决。

## 8. 常见问题 (FAQ)

**Q: push 失败，提示 "non-fast-forward"？**
A: 这意味着开源仓有新代码（通常是社区 PR 合入）。请先执行 `./scripts/sync.sh pull`，解决可能存在的冲突并提交，然后再 `push`。

**Q: verify 报错说有文件泄露？**
A: 检查报错的文件路径是否应该被排除。如果是私有文件，请将其加入 `scripts/sync-exclude.list`，修复后重新 `push`。如果是误报，请从排除清单中移除。

**Q: 可以在分支上使用吗？**
A: `push` 和 `pull` 操作的是远程的 `main` 分支。脚本会在临时目录处理，不会影响你本地当前所在的分支。
