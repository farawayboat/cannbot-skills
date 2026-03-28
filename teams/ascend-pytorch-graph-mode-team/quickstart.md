# ascend-pytorch-graph-mode-team 快速安装说明

## 目标

本说明用于在 `teams/ascend-pytorch-graph-mode-team` 目录下初始化 opencode 结构，以便在本地或用户目录中启用该团队技能。

## 前提条件

- Linux/MacOS 终端（支持 Bash）
- git 已安装
- python3 + pip3 可用
- 建议已安装 `torch_npu` / `torchair`（可选，本脚本不自动安装）

## 安装步骤

1. 克隆仓库并进入路径（如尚未完成）：

```bash
git clone <your-repo-url>
cd cann_skills/teams/ascend-pytorch-graph-mode-team
```

2. 执行安装脚本：

```bash
bash init.sh project
```

3. 使用用户空间安装（可选）：

```bash
bash init.sh user
```

4. 验证安装成果：

```bash
# project 模式
ls -R .opencode
cat .opencode/AGENTS.md
cat .opencode/opencode.json

# user 模式
ls -R ~/.config/opencode
cat ~/.config/opencode/AGENTS.md
cat ~/.config/opencode/opencode.json
```

5. 通过 opencode CLI 验证（如果可用）：

```bash
opencode status
opencode list
```

## 解读

- `project` 模式：生成 `.opencode` 目录，适合当前项目使用。
- `user` 模式：生成 `~/.config/opencode` 目录，适合用户全局使用。

## 扩展

- 检查依赖：

```bash
bash init.sh --check-deps
```

- 预演（不改动文件）

```bash
bash init.sh project --dry-run
```

## 常见问题

- `Error: source AGENTS.md not found`：请确保当前路径含 `AGENTS.md`。
- 权限错误：请检查目标目录写权限，必要时使用 `sudo`（但通常不推荐）。

---

本安装脚本不自动拉取其他仓库（例如 `asc-devkit`），如需这些内容请按团队规范另行获取。