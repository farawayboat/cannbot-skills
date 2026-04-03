# 仓库管理简化设计文档

## 1. 背景与目标

### 1.1 现状

当前存在两个仓库：
- **私仓**：`opencann/skills/` — 未开源的 skills、agents、teams
- **开源仓**：`cann/cann_skills/` — 已面向外界开源的内容

### 1.2 目标

简化仓库管理，明确演进边界，实现可控的单向同步（私仓 → 开源仓）。

### 1.3 核心规则

| 规则 | 描述 |
|------|------|
| 规则1 | 已开源的内容在开源仓演进，未开源的内容在私仓演进 |
| 规则2 | 私仓有更新时，手动同步到开源仓 |
| 规则3 | 私仓中已开源但开源仓已删除的内容，在私仓也删除 |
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
| 仅私仓有 | ascendc-kernel-dev-team, ascendc-ops-dev-team, ascendc-review-team |
| 仅开源仓有 | ascendc-kernel-dev-team（开源仓有同名但内容可能不同） |

## 3. 架构设计

### 3.1 目录结构

```
opencann/skills/
├── .opensource-manifest.json      # 全局清单文件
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
  "openSourceRepo": "/mnt/workspace/gitCode/cann/20260402/cann/cann_skills",
  "items": {
    "skills": {
      "ascendc-api-best-practices": { "status": "open", "lastSync": "2026-04-03" },
      "ascendc-code-review": { "status": "open", "lastSync": "2026-04-03" },
      "ascendc-docs-write": { "status": "private" },
      "ascendc-kernel-launch-template": { "status": "private" }
    },
    "agents": {
      "ascendc-ops-architect": { "status": "open", "lastSync": "2026-04-03" },
      "ascendc-kernel-architect": { "status": "private" }
    },
    "teams": {
      "ascendc-kernel-dev-team": { "status": "private" },
      "ascendc-ops-dev-team": { "status": "private" }
    }
  }
}
```

**字段说明**：
- `status`: `open`（已开源）或 `private`（未开源）
- `lastSync`: 最后同步时间（仅 status=open 时存在）

### 3.3 Team 级 sync.sh 设计

每个 team 目录下独立的 `sync.sh`，处理该 team 相关的同步逻辑。

**职责**：
1. 推送该 team 依赖的已开源 skills/agents 的更新到开源仓
2. 拉取该 team 依赖的开源仓 skills/agents（带去重）
3. 检测开源仓有独立修改的冲突项，跳过并报告

**执行流程**：
```
sync.sh
├── 1. 读取 .opensource-manifest.json
├── 2. 解析本 team 的 AGENTS.md 获取依赖的 skills
├── 3. 推送阶段
│   ├── 遍历依赖的已开源 skills/agents
│   ├── 对比私仓 vs 开源仓的文件差异
│   ├── 有差异 → 检查开源仓是否有独立修改
│   │   ├── 无独立修改 → 复制到开源仓，更新 lastSync
│   │   └── 有独立修改 → 跳过，记录到冲突报告
│   └── 输出同步结果摘要
├── 4. 拉取阶段（依赖管理）
│   ├── 检查 .sync-lock 文件（避免重复拉取）
│   ├── 如果已锁定 → 跳过
│   ├── 否则 → 从开源仓 git clone 依赖的 skills/agents
│   └── 创建 .sync-lock 标记
└── 5. 清理阶段
    └── 输出冲突报告（如有）
```

**冲突检测逻辑**：
- 使用 `git diff` 或文件 hash 对比
- 私仓有更新 + 开源仓也有更新 = 冲突 → 跳过并报告
- 仅私仓有更新 = 安全同步

### 3.4 依赖拉取去重机制

**锁文件**：`.sync-lock`（位于 team 目录下）

**格式**：
```json
{
  "lockedAt": "2026-04-03T10:00:00",
  "dependencies": {
    "ascendc-api-best-practices": { "source": "open", "path": ".deps/skills/ascendc-api-best-practices" },
    "ascendc-docs-search": { "source": "open", "path": ".deps/skills/ascendc-docs-search" }
  }
}
```

**去重策略**：
- 多个 team 依赖同一个 skill 时，第一个执行的 team 拉取并创建 `.sync-lock`
- 后续 team 检测到锁文件存在，跳过拉取，直接复用已拉取的内容
- 锁文件记录依赖来源和路径，便于追溯

### 3.5 规则#3 处理：删除已开源但私仓已删除的内容

**注意**：规则#3 描述的是"在私仓删除已经开源的内容"，这意味着：
- 如果开源仓删除了某个已开源的 skill/agent
- 需要在私仓中也删除对应项
- 同时从 `.opensource-manifest.json` 中移除

此操作需要人工确认后执行，sync.sh 只做检测和报告，不自动删除。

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
确认无误后，手动提交开源仓
```

### 4.2 同步结果输出格式

```
=== 同步报告 ===
时间: 2026-04-03 10:00:00
Team: ascendc-kernel-dev-team

[推送] ascendc-api-best-practices: ✅ 已同步 (3 files changed)
[推送] ascendc-docs-search: ✅ 已同步 (1 file changed)
[推送] ascendc-kernel-launch-template: ⏭️ 跳过 (未开源)
[推送] ascendc-precision-debug: ⚠️ 冲突 (开源仓有独立修改)

[拉取] ascendc-api-best-practices: ✅ 已存在 (复用)
[拉取] ascendc-docs-search: ✅ 已拉取

[冲突] 1 项需要手动处理:
  - ascendc-precision-debug: 开源仓有 2 个独立提交
    建议: 手动 merge 或覆盖

=== 同步完成 ===
```

## 5. 错误处理

| 场景 | 处理方式 |
|------|---------|
| 开源仓路径不存在 | 报错退出，提示检查路径配置 |
| 清单文件不存在 | 首次运行时自动生成 |
| 依赖拉取失败 | 记录错误，继续处理其他依赖 |
| 检测到冲突 | 跳过该项，记录到冲突报告 |
| 锁文件存在但依赖已变更 | 重新拉取并更新锁文件 |

## 6. 实施步骤

### Phase 1：初始化
1. 生成 `.opensource-manifest.json`，基于当前两个仓库的实际状态
2. 为每个 team 创建 `sync.sh` 骨架

### Phase 2：脚本实现
1. 实现同步核心逻辑（对比、推送、冲突检测）
2. 实现依赖拉取逻辑（git clone、去重）
3. 实现报告输出

### Phase 3：验证
1. 在测试环境运行 sync.sh
2. 验证同步结果正确性
3. 验证冲突检测准确性
4. 验证依赖拉取去重

### Phase 4：文档
1. 编写 sync.sh 使用说明
2. 更新 README 说明仓库管理流程

## 7. 边界与约束

- **同步方向**：仅支持私仓 → 开源仓，不支持反向
- **命名规则**：严格名称匹配，不支持映射
- **冲突处理**：跳过并报告，不自动合并
- **删除操作**：仅检测和报告，不自动删除
- **手动触发**：所有同步操作由用户手动执行 sync.sh
