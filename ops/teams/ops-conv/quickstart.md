# CANNBot 卷积算子开发快速入门（ops-conv）

## 概述

`ops-conv` 团队专注于 **Ascend C 卷积系列算子**（Conv2D / Conv3D / Conv3dBackpropInput / Conv3dBackpropFilter / Conv3DTranspose 等）的 Kernel 直调开发与 **Tiling UT** 测试用例新增。

与 `ops-direct-invoke` 的差异：

| 对比维度 | ops-direct-invoke | ops-conv |
|---------|------------------|----------|
| 适用场景 | 通用算子直调开发 | 卷积算子专用（含 Tiling UT 场景） |
| workflows 模板 | 依赖 `workflows/task-prompts.md` 等 | 无，Subagent 按自身 prompt 执行 |
| asc-devkit 库 | 自动拉取官方 `asc-devkit` | 不依赖 |
| 平台脚本 | 仅 `init.sh` | `init.sh` + `init.ps1`（Windows 原生） |

## 一、环境搭建

### Windows（PowerShell 原生）

```powershell
git clone https://gitcode.com/cann/skills.git
cd skills\ops\teams\ops-conv
.\init.ps1 project claude       # 项目级，Claude Code
.\init.ps1 project opencode     # 项目级，OpenCode
.\init.ps1 global claude        # 全局级
```

> **提示**：Windows 版脚本采用**直接拷贝**方式（不创建 symlink / junction），无需管理员权限或开发者模式。更新 skills 后需要重新运行 `init.ps1`。

### Linux / macOS / Git Bash（bash 脚本）

```bash
git clone https://gitcode.com/cann/skills.git
cd skills/ops/teams/ops-conv
bash init.sh project claude     # 项目级，Claude Code
bash init.sh project opencode   # 项目级，OpenCode
bash init.sh global claude      # 全局级
```

### 验证安装

```bash
# Claude Code
claude plugin list    # 或 ls .claude/agents/  .claude/skills/

# OpenCode
opencode agent list   # 或 ls .opencode/agents/  .opencode/skills/
```

看到以下 agents 说明安装成功：
- `ascendc-kernel-architect`
- `ascendc-kernel-developer`
- `ascendc-kernel-reviewer`

以及 skill `ascendc-conv3d-tiling-ut`（卷积专用）。

## 二、快速上手

### 启动

```bash
claude     # 或 opencode
```

### 卷积算子开发示例

```
帮我开发一个 Conv2D 算子，输入 shape [1, 64, 224, 224]，权重 [128, 64, 3, 3]，
stride=1, padding=1，支持 float16 数据类型
```

### Conv3d Tiling UT 新增示例

```
为 Conv3dBackpropInputV2 新增一组 padding=VALID、stride=[2,2,2]、
dilation=[1,1,1] 的 Tiling UT 用例
```

触发关键词（自动加载 `ascendc-conv3d-tiling-ut` skill）：
- `Conv3d UT` / `卷积反传测试` / `转置卷积测试`
- `padding 测试` / `stride 测试` / `dilation 测试`
- `backprop_input` / `backprop_filter` / `conv3d_transpose`

### 核心工作流（轻量版）

```
Step 1: 需求接收  → 识别卷积算子类型和 API 约束
Step 2: 设计      → Architect 输出 DESIGN.md + PLAN.md
Step 3: 开发      → Developer 产出代码 + 编译测试
Step 4: 审查      → Reviewer 输出 REVIEW.md
Step 5: 修复循环  → FAIL 时回到 Developer（最多 3 轮）
Step 6: 完成汇报
```

## 三、可用技能

| Skill | 用途 |
|-------|------|
| **`ascendc-conv3d-tiling-ut`** | **卷积专用**：Conv3d 系列 Tiling UT 用例新增指南 |
| `ascendc-api-best-practices` | AscendC API 最佳实践 |
| `ascendc-tiling-design` | Tiling 多核切分、UB 切分、Buffer 规划 |
| `ascendc-npu-arch` | NPU 架构知识 |
| `ascendc-precision-debug` | 精度调试 |
| `ascendc-runtime-debug` | 运行时调试 |
| `ascendc-env-check` | 环境检查 |
| `ascendc-docs-search` | 文档资源索引 |
| `ascendc-direct-invoke-template` | 直调工程模板 |
| `ascendc-code-review` | 代码审查 |
| `ops-precision-standard` | 精度标准 |
| `ops-profiling` | 性能采集 |

## 四、常见问题

### Q: 为什么 ops-conv 不带 asc-devkit？

卷积场景下，大部分 API 文档与示例都已在各 skill 的 `references/` 中内置；如果需要完整 asc-devkit，可以手动克隆到任意位置：

```bash
git clone https://gitcode.com/cann/asc-devkit.git
```

### Q: Windows 安装后修改了源 skill，目标目录没更新？

Windows 版 `init.ps1` 采用**直接拷贝**而非 symlink。如果修改了 `ops/skills/` 或 team-local skills，需要**重新运行 init.ps1** 让拷贝同步。Linux/macOS 下的 `init.sh` 使用 symlink，无此问题。

### Q: 如何查看帮助？

```bash
bash init.sh --help
# 或
.\init.ps1 -Help
```

### Q: 项目级和全局安装如何选择？

- **项目级**：推荐。配置只影响当前项目目录
- **全局**：所有目录下启动 claude/opencode 都会加载

### Q: 如何更新 ops-conv？

```bash
cd skills && git pull
cd ops/teams/ops-conv && bash init.sh  # 或 .\init.ps1
```

---

## 总结

1. `ops-conv` 聚焦卷积算子开发与 Conv3d Tiling UT 场景
2. 不依赖 `workflows/` 模板和 `asc-devkit` 库，更轻量
3. 同时支持 Windows（`init.ps1`）和 Linux/macOS（`init.sh`）
4. 复用 `ascendc-kernel-architect/developer/reviewer` 三件套 agents
