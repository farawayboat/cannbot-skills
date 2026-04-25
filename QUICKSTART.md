# CANNBot Skills Quickstart

5–10 分钟跑通第一个场景：让 CANNBot 帮你完成一个 Ascend C 算子直调任务。

> 本文只关注「立刻上手」。想了解项目全貌、架构与所有 Skills/Agents 清单，请看 [README.md](README.md)。
> 已经熟悉 Claude Code / OpenCode？可直接跳到 [Step 1](#step-1--安装插件)。

&nbsp;

## ✅ 前置条件

| 项 | 校验命令 / 说明 |
|----|----------------|
| 昇腾 NPU 设备 + CANN 环境 | `npu-smi info` 能看到设备列表 |
| Claude Code 或 OpenCode（任选其一） | Claude Code: <https://docs.anthropic.com/claude-code> · OpenCode: <https://opencode.ai> |
| Git、Bash | `git --version && bash --version` |

如果 NPU 设备识别异常，先在 CLI 里让 CANNBot 调用 `ascendc-env-check` Skill 排查。

&nbsp;

## 🚀 三步上手（主场景：Ascend C 算子直调）

### Step 1 — 安装插件

<table>
<tr><th>Claude Code</th><th>OpenCode</th></tr>
<tr><td>

```bash
# 注册 marketplace（首次）
/plugin marketplace add https://gitcode.com/cann/skills.git

# 安装 Ascend C 算子直调插件
/plugin install ops-direct-invoke@cannbot
```

</td><td>

```bash
# 项目级安装
opencode plugin cannbot@git+https://gitcode.com/cann/skills.git

# 或全局安装（所有项目可用）
opencode plugin cannbot@git+https://gitcode.com/cann/skills.git -g
```

</td></tr>
</table>

### Step 2 — 激活插件

| CLI | 操作 |
|-----|------|
| Claude Code | 执行 `/reload-plugins`，或新开一个会话（推荐，会自然触发 SessionStart 注入 CANNBot 上下文） |
| OpenCode | 重启 `opencode` |

> 如果下一步发 prompt 后 Agent 没有按预期调度，多半是插件未激活。

### Step 3 — 发出你的第一个 prompt

在 CLI 中粘贴下面这条 prompt：

```
帮我用 Ascend C 直调实现一个 Add 算子，输入两个 fp16 tensor，shape 为 [1024]。
要求：完整工程目录、能编译、给出 host 侧调用样例。
```

你应该看到：

1. CANNBot 调度 `ascendc-kernel-architect` 完成需求理解与方案设计
2. 自动加载 `ascendc-direct-invoke-template`、`ascendc-tiling-design` 等 Skill
3. `ascendc-kernel-developer` 生成 Kernel 代码、Host 调用代码与构建脚本
4. （可选）`ascendc-kernel-reviewer` 进行独立构建验证与评分

> 📷 _首次成功运行的截图位置（待补充）_

&nbsp;

## 🧩 常见上手问题

| 现象 | 可能原因 / 解决方式 |
|------|-------------------|
| `/plugin` 或 `opencode plugin` 命令未识别 | CLI 版本过旧，升级到最新版本 |
| 安装后 Agent 不响应、Skill 没加载 | 未激活插件：Claude Code 执行 `/reload-plugins` 或新开会话；OpenCode 重启 |
| `npu-smi info` 找不到设备 | 让 CANNBot 调用 `ascendc-env-check` Skill 排查，或检查驱动与 CANN 安装 |
| 生成代码编译失败、运行报错 | 让 CANNBot 调用 `ascendc-runtime-debug` / `ascendc-precision-debug` Skill 排查 |

&nbsp;

## ➡️ 下一步

**换其他场景：**
- PyPTO 算子开发 → [plugins-official/pypto-op-orchestrator/quickstart.md](plugins-official/pypto-op-orchestrator/quickstart.md)
- NPU 模型推理优化 → [model/teams/infer-model-optimize-team/quickstart.md](model/teams/infer-model-optimize-team/quickstart.md)
- Ascend C 直调详细版（含脚本安装、目录裁剪等高级配置） → [plugins-official/ops-direct-invoke/quickstart.md](plugins-official/ops-direct-invoke/quickstart.md)

**深入了解：**
- 项目架构、Skills/Agents 全量清单 → [README.md](README.md)
- 变更记录 → [CHANGELOG.md](CHANGELOG.md)

&nbsp;

## 📦 附录：其他安装方式

如果不想用 Plugin，也可以脚本或手动安装。

### 脚本安装（自动配置 asc-devkit 等工具）

```bash
git clone https://gitcode.com/cann/skills.git
cd skills/plugins-official/ops-direct-invoke
bash init.sh project opencode   # OpenCode 用户（默认）
bash init.sh project claude     # Claude Code 用户
```

PyPTO 与模型推理优化的脚本入口分别在
`skills/plugins-official/pypto-op-orchestrator/` 和
`skills/model/teams/infer-model-optimize-team/`，命令格式相同。

### 手动安装（仅 Skills/Agents 软链接）

```bash
git clone https://gitcode.com/cann/skills.git
cd skills
# OpenCode 用户
mkdir -p .opencode && ln -s ../ops/skills .opencode/skills && ln -s ../ops/agents .opencode/agents
# Claude 用户：将 .opencode 替换为 .claude
```

全局安装时，OpenCode 用 `~/.config/opencode`，Claude 用 `~/.claude`。

### OpenCode 按 Team 精简安装

编辑 `.opencode/opencode.json`：

```json
{
  "plugin": [["cannbot@git+https://gitcode.com/cann/skills.git", {"team": "ops-direct-invoke"}]]
}
```

| Team | Agents | Skills |
|------|--------|--------|
| `all` | 8 | 25 |
| `ops-direct-invoke`（默认） | 3 | 11 |
| `pypto-op-orchestrator` | 3 | 8 |
