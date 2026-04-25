# CANNBot Skills 快速入门

5–10 分钟跑通第一个 Ascend C 算子直调任务。

> 项目全貌与 Skills/Agents 清单见 [README.md](README.md)。

---

## 前置条件

开始之前，确认以下环境已就绪：

1. **昇腾 NPU 设备 + CANN 环境** — 运行 `npu-smi info` 能看到设备列表。若识别异常，安装后可让 CANNBot 调用 `ascendc-env-check` Skill 排查。
2. **Claude Code 或 OpenCode（任选其一）** — [Claude Code](https://docs.anthropic.com/claude-code) | [OpenCode](https://opencode.ai)
3. **Git、Bash** — `git --version && bash --version` 均能正常输出。

---

## 快速上手（三步）

### 第一步：安装插件

根据你使用的 CLI 选择对应命令。

**Claude Code 用户：**

```bash
# 1. 首次注册 marketplace（只需执行一次）
/plugin marketplace add https://gitcode.com/cann/skills.git

# 2. 安装 Ascend C 算子直调插件
/plugin install ops-direct-invoke@cannbot
```

**OpenCode 用户：**

```bash
# 项目级安装
opencode plugin cannbot@git+https://gitcode.com/cann/skills.git

# 或全局安装（所有项目可用）
opencode plugin cannbot@git+https://gitcode.com/cann/skills.git -g
```

### 第二步：激活插件

- **Claude Code** — 执行 `/reload-plugins`，或新开一个会话（推荐）。
- **OpenCode** — 重启 `opencode`。

> 如果下一步 Agent 没有按预期调度，多半是插件未激活，请回到这一步检查。

### 第三步：发出你的第一个 prompt

在 CLI 中输入：

```
帮我用 Ascend C 直调实现一个 Add 算子，输入两个 fp16 tensor，shape 为 [1024]。
要求：完整工程目录、能编译、给出 host 侧调用样例。
```

**预期执行流程：**

1. CANNBot 调度 **ascendc-kernel-architect** — 完成需求理解与方案设计。
2. 自动加载 `ascendc-direct-invoke-template`、`ascendc-tiling-design` 等 Skill。
3. **ascendc-kernel-developer** — 生成 Kernel 代码、Host 调用代码与构建脚本。
4. （可选）**ascendc-kernel-reviewer** — 独立构建验证与评分。

---

## 常见问题

**Q: `/plugin` 或 `opencode plugin` 命令未识别**
CLI 版本过旧，请升级到最新版本。

**Q: 安装后 Agent 不响应、Skill 没加载**
插件未激活。Claude Code 执行 `/reload-plugins` 或新开会话；OpenCode 重启即可。

**Q: `npu-smi info` 找不到设备**
让 CANNBot 调用 `ascendc-env-check` Skill 排查，或检查驱动与 CANN 安装。

**Q: 生成代码编译失败或运行报错**
让 CANNBot 调用 `ascendc-runtime-debug`（运行时错误）或 `ascendc-precision-debug`（精度问题）Skill 排查。

---

## 下一步

### 其他场景

| 场景 | 入口 |
|------|------|
| PyPTO 算子开发 | [plugins-official/pypto-op-orchestrator/quickstart.md](plugins-official/pypto-op-orchestrator/quickstart.md) |
| NPU 模型推理优化 | [model/teams/infer-model-optimize-team/quickstart.md](model/teams/infer-model-optimize-team/quickstart.md) |
| Ascend C 直调详细版（脚本安装、目录裁剪等） | [plugins-official/ops-direct-invoke/quickstart.md](plugins-official/ops-direct-invoke/quickstart.md) |

### 深入了解

- 项目架构与 Skills/Agents 全量清单 → [README.md](README.md)
- 变更记录 → [CHANGELOG.md](CHANGELOG.md)

---

## 附录：其他安装方式

不使用 Plugin 时，可选择脚本安装或手动安装。

### 方式一：脚本安装

自动配置 asc-devkit 等工具，推荐首次使用时选择。

```bash
git clone https://gitcode.com/cann/skills.git
cd skills/plugins-official/ops-direct-invoke

bash init.sh project opencode   # OpenCode 用户（默认）
bash init.sh project claude     # Claude Code 用户
```

> PyPTO 和模型推理优化的脚本入口分别在 `plugins-official/pypto-op-orchestrator/` 和 `model/teams/infer-model-optimize-team/`，命令格式相同。

### 方式二：手动安装（仅软链接 Skills/Agents）

```bash
git clone https://gitcode.com/cann/skills.git
cd skills

# OpenCode 用户
mkdir -p .opencode
ln -s ../ops/skills .opencode/skills
ln -s ../ops/agents .opencode/agents

# Claude Code 用户：将 .opencode 替换为 .claude
```

全局安装路径：OpenCode 用 `~/.config/opencode`，Claude Code 用 `~/.claude`。

### 方式三：OpenCode 按 Team 精简安装

在 `.opencode/opencode.json` 中指定 team，只加载所需的 Agents 和 Skills：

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
