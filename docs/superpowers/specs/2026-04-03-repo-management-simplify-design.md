# 仓库管理简化设计文档

## 1. 背景与目标

### 1.1 现状

当前存在两个仓库：
- **私仓**：`opencann/skills/` — 未开源的 skills、agents、teams
- **开源仓**：`cann/cann_skills/` — 已面向外界开源的内容

两个仓库均 clone 到本地，sync.sh 通过本地路径进行文件同步。

### 1.2 目标

简化仓库管理，明确演进边界，实现可控的单向同步（私仓 → 开源仓）。

### 1.3 核心规则

| 规则 | 描述 |
|------|------|
| 规则1 | 已开源的内容在开源仓演进，未开源的内容在私仓演进 |
| 规则2 | 私仓有更新时，手动同步到开源仓 |
| 规则3 | 开源仓已删除的已开源项，在私仓中也删除（保持私仓不累积已失效的已开源项） |
| 规则4 | 私仓 teams 依赖开源仓 skills/agents 时，通过脚本自动拉取 |

## 2. 当前状态快照

### 2.1 Skills 对比

| 状态 | 项目 |
|------|------|
| 两边都有（已开源） | ascendc-api-best-practices, ascendc-code-review, ascendc-docs-search, ascendc-env-check, ascendc-npu-arch, ascendc-precision-debug, ascendc-runtime-debug, ascendc-st-design, ascendc-task-focus, ascendc-tiling-design, ascendc-ut-develop |
| 仅私仓有 | ascendc-custom-op-template, ascendc-docs-write, ascendc-kernel-launch-template, ascendc-performance-analysis, ascendc-precision-standard, cann-profiling-onboard, cann-simulator, session-archive |
| 仅开源仓有 | ascendc-custom-op-to-kernel-launch, ascendc-kernel-develop-workflow, ascendc-whitebox-design |

### 2.2 Agents 对比

| 状态 | 项目 |
|------|------|
| 两边都有（已开源） | ascendc-ops-architect, ascendc-ops-reviewer |
| 仅私仓有 | ascendc-kernel-architect, ascendc-kernel-developer, ascendc-kernel-reviewer, ascendc-ops-developer, ascendc-ops-tester |
| 仅开源仓有 | （无） |

### 2.3 Teams 对比

| 状态 | 项目 |
|------|------|
| 两边都有 | ascendc-kernel-dev-team（同名，内容需对比） |
| 仅私仓有 | ascendc-ops-dev-team, ascendc-review-team |
| 仅开源仓有 | （无） |

### 2.4 仅开源仓项目处理策略

对于"仅开源仓有"的项目（如 ascendc-custom-op-to-kernel-launch），策略为：**忽略**。这些是开源仓独立演进的内容，不纳入私仓管理范围。sync.sh 不处理此类项目。

## 3. 架构设计

### 3.1 目录结构

```
opencann/skills/
├── .opensource-manifest.json      # 全局清单文件（合并了锁文件功能）
├── skills/                        # Skills 目录
│   └── <skill-name>/
├── agents/                        # Agents 目录
│   └── <agent-name>/
├── teams/                         # Teams 目录
│   ├── ascendc-kernel-dev-team/
│   │   ├── AGENTS.md
│   │   ├── workflows/
│   │   └── sync.sh                # Team 级同步脚本
│   ├── ascendc-ops-dev-team/
│   │   └── sync.sh
│   └── ascendc-review-team/
│       └── sync.sh
└── docs/
    └── STANDARDS.md
```

### 3.2 清单文件设计

**路径**：`opencann/skills/.opensource-manifest.json`

**格式**：
```json
{
  "version": "1.0",
  "openSourceRepo": "${CANN_OPEN_SOURCE_REPO:-../../cann/cann_skills}",
  "items": {
    "skills": {
      "ascendc-api-best-practices": { "status": "open", "lastSync": "2026-04-03T10:00:00", "lastSyncHash": "abc123", "depPulled": true, "depPulledAt": "2026-04-03T10:00:00" },
      "ascendc-code-review": { "status": "open", "lastSync": "2026-04-03T10:00:00", "lastSyncHash": "def456", "depPulled": true, "depPulledAt": "2026-04-03T10:00:00" },
      "ascendc-docs-write": { "status": "private" },
      "ascendc-kernel-launch-template": { "status": "private" }
    },
    "agents": {
      "ascendc-ops-architect": { "status": "open", "lastSync": "2026-04-03T10:00:00", "lastSyncHash": "ghi789", "depPulled": false },
      "ascendc-kernel-architect": { "status": "private" }
    },
    "teams": {
      "ascendc-kernel-dev-team": { "status": "open", "lastSync": "2026-04-03T10:00:00", "lastSyncHash": "jkl012" },
      "ascendc-ops-dev-team": { "status": "private" }
    }
  }
}
```

**字段说明**：
- `status`: `open`（已开源）或 `private`（未开源）
- `lastSync`: 最后同步时间（ISO 8601 格式，仅 status=open 时存在）
- `lastSyncHash`: 同步时私仓内容的目录 hash（用于冲突检测）
- `depPulled`: 是否已从开源仓拉取到 `.deps/`（用于依赖去重，仅 status=open 时存在）
- `depPulledAt`: 依赖拉取时间（ISO 8601 格式，仅 depPulled=true 时存在）

**路径配置**：
- `openSourceRepo` 支持环境变量 `CANN_OPEN_SOURCE_REPO` 覆盖
- 默认值为相对路径 `../../cann/cann_skills`（相对于私仓根目录）
- 脚本启动时解析为绝对路径

### 3.3 推送机制

**前提**：两个仓库均 clone 到本地。

**推送方式**：
1. sync.sh 通过 `rsync` 将私仓文件复制到开源仓对应目录
2. 在开源仓目录执行 `git add` + `git commit`（提交信息：`sync: update <item-name> from private repo`）
3. **不执行 `git push`** — 由用户审查后手动 push，避免意外推送

**推送流程**：
```
sync.sh 推送阶段
├── 1. 解析 openSourceRepo 为绝对路径
├── 2. 验证开源仓目录存在
├── 3. 对每个 status=open 的 item：
│   ├── a. 计算私仓当前目录 hash（find + md5sum）
│   ├── b. 对比 lastSyncHash
│   ├── c. hash 相同 → 跳过（无变更）
│   ├── d. hash 不同 → 进入冲突检测
│   │   ├── 计算开源仓当前目录 hash
│   │   ├── 开源仓 hash == lastSyncHash → 无独立修改，安全同步
│   │   └── 开源仓 hash != lastSyncHash → 有独立修改，标记冲突
│   └── e. 安全同步：rsync + git commit，更新 lastSyncHash
└── 4. 输出同步结果
```

### 3.4 Team 级 sync.sh 设计

每个 team 目录下独立的 `sync.sh`，处理该 team 相关的同步逻辑。

**职责**：
1. 推送该 team 依赖的已开源 skills/agents/teams 的更新到开源仓
2. 拉取该 team 依赖的开源仓 skills/agents（通过 manifest depPulled 字段去重）
3. 检测规则#3：开源仓已删除的已开源项，报告待删除列表
4. 输出同步结果和冲突报告

**执行流程**：
```
sync.sh
├── 1. 读取 .opensource-manifest.json，解析 openSourceRepo
├── 2. 解析本 team 的 AGENTS.md 获取依赖的 skills
├── 3. 推送阶段（规则#2）
│   ├── 遍历依赖的 status=open 的 skills/agents
│   ├── 对比 hash 判断是否有更新
│   ├── 有更新 → 检查开源仓是否有独立修改
│   │   ├── 无独立修改 → rsync + git commit，更新 lastSyncHash
│   │   └── 有独立修改 → 跳过，记录到冲突报告
│   └── 输出推送结果摘要
├── 4. 拉取阶段（规则#4）
│   ├── 读取 manifest 中对应 item 的 depPulled 字段
│   ├── 对每个依赖的开源 skill/agent：
│   │   ├── depPulled=true → 跳过（已拉取）
│   │   ├── 本地已存在 → 跳过
│   │   └── 否则 → 从开源仓复制，更新 depPulled 和 depPulledAt
│   └── 输出拉取结果
├── 5. 删除检测阶段（规则#3）
│   ├── 遍历所有 status=open 的 items
│   ├── 检查开源仓中是否仍存在
│   └── 已删除 → 报告待删除列表（不自动删除）
└── 6. 输出最终报告
```

**幂等性保证**：
- 基于 hash 对比，无变更时跳过，多次运行结果一致
- 拉取阶段检查本地是否存在，避免重复复制
- 推送阶段仅 hash 不同时才执行 rsync

### 3.5 依赖拉取去重机制

**去重字段**：manifest 中每个 item 的 `depPulled` 和 `depPulledAt` 字段

**去重策略**：
- 所有 team 的 sync.sh 共享同一 manifest
- 第一个执行的 team 拉取依赖并设置 depPulled=true、depPulledAt=当前时间
- 后续 team 检测到 depPulled=true，跳过拉取
- 拉取方式：从开源仓目录 `cp -r` 到私仓的 `.deps/` 目录（非 git clone，避免嵌套 git 问题）

**依赖存放路径**：`opencann/skills/.deps/<type>/<name>/`

**`.gitignore` 配置**：`.deps/` 目录必须加入 `.gitignore`，防止将开源仓代码意外提交到私仓：
```
# 依赖拉取目录（从开源仓复制，不纳入版本管理）
.deps/
```

### 3.6 规则#3 处理：删除检测

**方向**：开源仓删除 → 检测 → 报告 → 人工确认后私仓删除

**检测逻辑**：
- 遍历 manifest 中所有 `status=open` 的 items
- 检查开源仓对应目录是否仍存在
- 不存在 → 加入待删除报告

**输出格式**：
```
[删除检测] 以下项目已在开源仓删除，建议在私仓同步删除:
  - ascendc-xxx (skill)
  - ascendc-yyy (agent)

建议操作: rm -rf skills/ascendc-xxx && 从 manifest 中移除
```

**不自动删除**，仅报告。用户确认后手动执行。

## 4. 交互设计

### 4.1 用户工作流

```
开发者在私仓修改了某个 skill
        ↓
进入对应 team 目录
        ↓
运行 ./sync.sh
        ↓
查看同步结果摘要
        ↓
如有冲突 → 查看冲突报告，手动处理
        ↓
如有删除检测 → 确认后手动删除
        ↓
进入开源仓目录，检查 git 状态，确认无误后 git push
```

### 4.2 同步结果输出格式

```
=== 同步报告 ===
时间: 2026-04-03T10:00:00
Team: ascendc-kernel-dev-team

[推送] ascendc-api-best-practices: ✅ 已同步 (3 files changed, committed)
[推送] ascendc-docs-search: ⏭️ 无变更
[推送] ascendc-precision-debug: ⚠️ 冲突 (开源仓有独立修改，跳过)

[拉取] ascendc-api-best-practices: ⏭️ 已存在 (复用)
[拉取] ascendc-docs-search: ✅ 已拉取 (.deps/skills/ascendc-docs-search)

[删除检测] 无

[冲突] 1 项需要手动处理:
  - ascendc-precision-debug: 开源仓 hash 与 lastSyncHash 不一致
    开源仓最后修改: 2026-04-02
    建议: 手动 merge 或使用 --force 覆盖

=== 同步完成 ===
推送: 1 成功, 1 跳过, 1 冲突
拉取: 0 成功, 1 复用
删除: 0 待处理
```

## 5. 冲突检测

### 5.1 检测原理

基于 `lastSyncHash` 三方对比：

| 私仓 hash | 开源仓 hash | lastSyncHash | 判定 |
|-----------|------------|-------------|------|
| = lastSyncHash | = lastSyncHash | - | 无变更，跳过 |
| ≠ lastSyncHash | = lastSyncHash | - | 仅私仓有更新，安全同步 |
| ≠ lastSyncHash | ≠ lastSyncHash | - | 双方都有更新，冲突 |

### 5.2 Hash 计算

```bash
# 对目录内容计算 hash（排除 .git）
find <dir> -type f ! -path '*/.git/*' | sort | xargs md5sum | md5sum
```

## 6. 错误处理

| 场景 | 处理方式 |
|------|---------|
| 开源仓路径不存在 | 报错退出，提示设置 CANN_OPEN_SOURCE_REPO 环境变量 |
| 清单文件不存在 | 报错退出，提示先运行初始化脚本生成 |
| 依赖拉取失败 | 记录错误，继续处理其他依赖 |
| 检测到冲突 | 跳过该项，记录到冲突报告 |
| rsync 失败 | 记录错误，回退已复制文件，继续处理其他项 |
| git commit 失败 | 记录错误，保留已复制文件，提示手动处理 |

## 7. 清单文件维护

### 7.1 自动发现

提供 `init-manifest.sh` 脚本，自动扫描私仓和开源仓，生成/更新 manifest：
- 扫描私仓所有 skills/agents/teams
- 对比开源仓同名项
- 生成 `.opensource-manifest.json`
- status=open 的 item：depPulled=false（需首次拉取）
- status=private 的 item：不包含 depPulled 字段

### 7.2 手动维护

开发者新增 skill/agent/team 后，手动在 manifest 中添加条目：
```json
"new-skill-name": { "status": "private" }
```

开源时更新 status 为 `open` 并添加 `lastSync` 和 `lastSyncHash`。

## 8. 实施步骤

### Phase 1：初始化
1. 创建 `init-manifest.sh`，生成 `.opensource-manifest.json`
2. 基于当前两个仓库的实际状态填充 manifest

### Phase 2：脚本实现
1. 实现 sync.sh 核心逻辑（hash 对比、rsync 推送、冲突检测）
2. 实现依赖拉取逻辑（manifest depPulled 去重、.deps 目录管理）
3. 实现删除检测逻辑
4. 实现报告输出

### Phase 3：验证
1. 在测试环境运行 sync.sh
2. 验证同步结果正确性
3. 验证冲突检测准确性
4. 验证依赖拉取去重
5. 验证幂等性（多次运行结果一致）

### Phase 4：文档
1. 编写 sync.sh 使用说明
2. 编写 init-manifest.sh 使用说明
3. 更新 README 说明仓库管理流程

## 9. 边界与约束

- **同步方向**：仅支持私仓 → 开源仓，不支持反向
- **命名规则**：严格名称匹配，不支持映射
- **冲突处理**：跳过并报告，不自动合并；支持 `--force` 参数强制覆盖
- **删除操作**：仅检测和报告，不自动删除
- **手动触发**：所有同步操作由用户手动执行 sync.sh
- **推送范围**：仅 git commit，不 git push，由用户审查后手动推送
- **仅开源仓项目**：忽略，不纳入私仓管理
