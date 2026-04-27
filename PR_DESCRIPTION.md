## 描述

本次 PR 主要修复 OpenCode plugin (`cannbot.js`) 安装后无法发现 agent 和 skill 的问题，同时补齐了 `init.sh` 在 global 模式下的路径断裂缺陷，确保 plugin 安装和脚本安装两条路径都能正常工作。

### 核心改动

#### 1. 修复 OpenCode plugin 安装后找不到 agent/skill（P0）
- `cannbot.js`：`buildAgentConfigs` / `resolveSkillPaths` 增加 `teamDir` 参数，优先搜索 team 目录，回退共享池，适配 cd5b220 重构后的自包含架构
- `cannbot.js`：新增 `loadMarketplaceSkillMap()`，从 `marketplace.json` 解析 skills-plugin-name → skill 列表的映射，team 的 `plugin.json` 只需保留 `dependencies` 引用即可，无需重复声明 `skills`
- `package.json`：`files` 白名单补充 `.claude-plugin/marketplace.json`，修复 npm 安装后缓存目录缺失该文件导致 skill 解析为空的问题
- `package.json`：删除已清空的 `ops/agents`，避免 npm pack 产生误导

#### 2. 修复 P1 级逻辑缺陷
- `CANNBOT_SPEC_RE`：从 `/^cannbot/` 收紧为 `/^cannbot@/`，防止误匹配其他 plugin
- `buildBootstrapContent`：移除 pypto 团队引用不存在的 `skills/` 目录路径映射
- `shell.env`：提前返回逻辑从 `devkitReady && pyptoReady` 修复为 `isPyptoTeam ? pyptoReady : devkitReady`，避免单仓库团队永远走冗余等待逻辑
- `loadAllDeps`：改为扫描所有 team 目录收集 agents，修复 `team: "all"` 模式加载 0 个 agent 的问题
- `buildAgentConfigs`：all 模式下增加扫描所有 team 目录的回退逻辑

#### 3. 修复 init.sh global 模式路径断裂
- `init.sh`（ops-direct-invoke & pypto）：global 模式下不再 symlink `AGENTS.md/CLAUDE.md`，而是生成绝对路径副本，替换 `workflows/`、`asc-devkit/`、`pypto/` 等所有相对路径
- `init.sh`：删除交互确认提示，支持 CI/自动化场景无人值守安装
- `verify_environment.sh`：`detect_asc_devkit()` 增加 `readlink -f` 解析 symlink，并添加 `~/.config/opencode/asc-devkit` 和 `~/.claude/asc-devkit` 回退检测
- `init_operator_project.sh` / `verify_environment.sh`：global 模式下输出绝对路径提示，避免 `No such file or directory`

#### 4. 防御性改进
- `shell.env`：赋值前加 `output.env = output.env || {}` 防御
- `experimental.chat.messages.transform`：`output.messages.length` 改为 `output.messages?.length`
- `loadTeamDeps`：`dependencies` 字段加 `Array.isArray` 类型守卫
- 头部注释：修正为与实际 `plugin.json` 结构一致

#### 5. 清理
- 删除 `.opencode/plugins/CANNBOT_REVIEW_REPORT.md` 临时文件
- 删除 `ops-registry-invoke` 临时创建的 `plugin.json` 和 `AGENTS.md`，从 `marketplace.json` 下架该待开发团队

## 关联的Issue
<!-- 无 -->

## 测试
- `opencode plugin cannbot@git+https://gitcode.com/cann/skills.git` 安装后，agent 和 skill 可被正常发现
- `init.sh global opencode` / `init.sh global claude` 两种 global 模式安装验证
- `team: "all"` 模式验证所有 agent 和 skill 被加载
- 各 team 的 `verify_environment.sh` 在 global 模式下可正确检测 asc-devkit

## 文档更新
- `.opencode/INSTALL.md` 链接已同步为公仓 `cann/skills`
- 各 `quickstart.md` 中的 clone 命令已同步为公仓链接

## 类型标签
- [x] 🐛 Bug 修复
- [x] ♻️ 代码重构
- [x] 🧹 代码清理
- [x] 🔧 配置变更
