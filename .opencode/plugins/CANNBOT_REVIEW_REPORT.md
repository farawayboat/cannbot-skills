# CANNBot Plugin (cannbot.js) 全面审查报告

**审查对象**: `/mnt/workspace/gitCode/cann/20260426/cann_skills/.opencode/plugins/cannbot.js`  
**仓库结构验证**: 基于 `/mnt/workspace/gitCode/cann/20260426/cann_skills/` 实际目录  
**审查日期**: 2026-04-26

---

## 一、执行摘要

脚本共发现 **8 个高危/中危 Bug、10 个低危/建议项**。核心问题集中在：

1. **`ops/agents` 目录不存在** → 共享 agent 池全部失效，`all` 模式加载 0 个 agent
2. **`package.json` files 白名单遗漏** → `model/`、`ops-lab/` 内容在 npm 安装后不可见
3. **`ops-registry-invoke` 团队缺少必要文件** → 该团队完全无法使用
4. **正则过宽/路径引用错误/冗余克隆** 等多处逻辑缺陷

---

## 二、高危 Bug（High）

### BUG-1：`ops/agents` 目录不存在，共享 agent 池完全失效

| 项目 | 内容 |
|------|------|
| **位置** | 常量定义 L30；`loadAllDeps()` L170-179；`buildAgentConfigs()` L426-438 |
| **现象** | `SHARED_AGENTS_DIR = path.join(REPO_ROOT, 'ops/agents')` 指向一个不存在的目录。`loadAllDeps()` 的 `fs.readdirSync` 永远抛异常并被 catch，返回 `agents: []`。`buildAgentConfigs()` 对 team 目录中找不到的 agent 回退到 `SHARED_AGENTS_DIR`，`parseAgentMd()` 读不到文件返回 `null`，agent 被静默跳过。 |
| **根因** | 仓库实际结构中没有 `ops/agents/` 目录。agents 分布在：<br>• `plugins-official/<team>/agents/`（团队私有）<br>• `model/agents/`（模型域）<br>脚本硬编码了错误的共享 agents 路径。 |
| **影响** | • `team: "all"` 模式加载 **0 个 agent**（违背用户预期）<br>• 任何依赖“共享 agent 回退”的未来团队都会静默丢失 agent |
| **修复建议** | **方案 A（推荐）**：创建 `ops/agents/` 并将跨团队复用的 agent 移入；或修改 `SHARED_AGENTS_DIR` 指向实际存在共享 agent 的目录（如 `model/agents` 若其被认定为共享池）。<br>**方案 B**：`loadAllDeps()` 改为扫描所有团队目录下的 `agents/*.md` 来汇总“全部 agent”。 |

---

### BUG-2：`package.json` `files` 白名单遗漏 `model/` 与 `ops-lab/`

| 项目 | 内容 |
|------|------|
| **位置** | `package.json` L6-11 |
| **现象** | `files` 仅包含 `[".opencode/plugins/cannbot.js", ".claude-plugin/marketplace.json", "ops/skills", "plugins-official"]`。 |
| **根因** | npm 安装时只复制白名单内的文件到缓存目录。`model/`、`ops-lab/` 被整体排除。 |
| **影响** | 即使脚本后续修复为读取 `model/agents` 或 `ops-lab/skills`，这些目录在 npm 安装后的缓存中根本不存在，运行时必然失败。<br>• `model/skills/`（12+ skills）、`model/agents/`（3 agents）、`ops-lab/tilelang/skills/`（5 skills）等对 npm 用户不可见。 |
| **修复建议** | 若 `model/` 和 `ops-lab/` 属于插件应暴露的内容，加入 `files` 白名单：<br>```json
"files": [
  ".opencode/plugins/cannbot.js",
  ".claude-plugin/marketplace.json",
  "ops/skills",
  "plugins-official",
  "model",
  "ops-lab"
]
```<br>若这些域本就不打算通过 opencode plugin 暴露，则应在文档和代码注释中明确说明插件仅覆盖 `ops` + `plugins-official` 域。 |

---

### BUG-3：`ops-registry-invoke` 团队缺少 `plugin.json` 与 `AGENTS.md`，完全无法使用

| 项目 | 内容 |
|------|------|
| **位置** | `plugins-official/ops-registry-invoke/`；`resolveTeam()` L192-216；`loadTeamDeps()` L253-273；`buildBootstrapContent()` L588-679 |
| **现象** | 该团队在 `plugins-official/` 中存在，且 `marketplace.json` 有条目，但目录内仅有 `agents/ascendc-ops-architect.md` 和 `.gitkeep`，**缺少** `.claude-plugin/plugin.json` 和 `AGENTS.md`。 |
| **根因** | 团队目录结构不完整。 |
| **影响** | • `loadTeamDeps()` 读不到 `plugin.json`，返回 `{ agents: [], skills: [] }`（通过 `\|\|` 回退）<br>• `buildBootstrapContent()` 读不到 `AGENTS.md` 返回 `null`<br>• 用户指定 `team: "ops-registry-invoke"` 时，插件无任何 agent、skill、上下文注入，等同于空载 |
| **修复建议** | 补全 `ops-registry-invoke/.claude-plugin/plugin.json` 和 `ops-registry-invoke/AGENTS.md`，或从 `marketplace.json` 中移除该条目。 |

---

## 三、中危 Bug（Medium）

### BUG-4：`CANNBOT_SPEC_RE` 正则过宽，与注释意图不符

| 项目 | 内容 |
|------|------|
| **位置** | L121；`isCannbotEntry()` L122-126 |
| **现象** | `CANNBOT_SPEC_RE = /^cannbot/` 可匹配 `cannbot-helper`、`cannbot-foo` 等任意以 `cannbot` 开头的字符串。 |
| **根因** | 注释说明“begins with `cannbot@`”，但正则未要求 `@`。 |
| **影响** | 低概率误匹配其他插件名，导致非预期的插件激活。 |
| **修复建议** | ```js
const CANNBOT_SPEC_RE = /^cannbot@/;
``` |

---

### BUG-5：`buildBootstrapContent` 为 pypto 团队引用不存在的 `skills/` 目录

| 项目 | 内容 |
|------|------|
| **位置** | L601-614 |
| **现象** | 对 `pypto-op-orchestrator` 构造路径映射时：<br>```js
const skillsDir = path.join(teamDir, 'skills');
```<br>该目录不存在，但 bootstrap 文本注入：<br>`- \`skills/\` → \`${skillsDir}/\`` |
| **根因** | pypto-op-orchestrator 团队目录下没有 `skills/` 子目录。 |
| **影响** | LLM 被注入错误路径信息，可能在后续工具调用中引用不存在的目录。 |
| **修复建议** | 移除 pypto bootstrap 中的 `skills/` 映射，或改为指向该团队实际使用的 skills 目录（即 `ops/skills/` 下的相关 skill）。 |

---

### BUG-6：`loadAllDeps` 仅扫描 `ops/skills`，遗漏 `model/skills` 和 `ops-lab/skills`

| 项目 | 内容 |
|------|------|
| **位置** | L170-187 |
| **现象** | 函数注释声明“Load all agents/skills from the shared pool (no filtering)”，但仅读取 `ops/skills`（且 `ops/agents` 不存在）。 |
| **根因** | 硬编码单一路径，未覆盖仓库中实际存在的其他 skills 域。 |
| **影响** | `team: "all"` 模式下，`model/` 和 `ops-lab/` 下的 skills 不会被加载，与“all”的语义不符。 |
| **修复建议** | 若这些域应被包含，扩展扫描路径：<br>```js
const SKILL_POOLS = [
  path.join(REPO_ROOT, 'ops/skills'),
  path.join(REPO_ROOT, 'model/skills'),
  path.join(REPO_ROOT, 'ops-lab/tilelang/skills'),
  // ...
];
``` |

---

### BUG-7：`shell.env` 中 `devkitReady && pyptoReady` 提前返回逻辑对单仓库团队永远失败

| 项目 | 内容 |
|------|------|
| **位置** | L929-931 |
| **现象** | ```js
if (devkitReady && pyptoReady) return;
``` |
| **根因** | 对 `ops-direct-invoke` 团队：`pyptoDir` 不存在 → `pyptoReady = false`，即使 `devkitReady = true` 也无法提前返回。<br>对 `pypto-op-orchestrator` 团队：`devkitDir` 不存在 → `devkitReady = false`，即使 `pyptoReady = true` 也无法提前返回。 |
| **影响** | 每次 shell 调用都需执行后续的正则匹配、潜在克隆等待逻辑，造成不必要的开销。若 clone promise 处于失败冷却期，还会重复触发 warn 日志。 |
| **修复建议** | 按团队类型只检查相关仓库：<br>```js
if (isPyptoTeam ? pyptoReady : devkitReady) return;
``` |

---

### BUG-8：`buildAgentConfigs` 共享 agent 回退路径静默失败

| 项目 | 内容 |
|------|------|
| **位置** | L426-438 |
| **现象** | 当 `teamDir/agents/<name>.md` 不存在时，回退到 `SHARED_AGENTS_DIR/<name>.md`。由于 `SHARED_AGENTS_DIR` 不存在，`parseAgentMd` 读文件失败并 warn，该 agent 未被注册。 |
| **根因** | 同 BUG-1，共享目录缺失。 |
| **影响** | 任何试图引用共享 agent 的团队（当前暂无，但架构支持）会静默丢失 agent。 |
| **修复建议** | 修复 `SHARED_AGENTS_DIR` 指向实际目录，或在回退前检查目录存在性并给出更明确的错误。 |

---

## 四、低危 Bug / 建议项（Low）

### LOW-1：所有团队的 `skills/` 子目录均不存在，`resolveSkillPaths` 的 team-local 搜索是死代码

| 项目 | 内容 |
|------|------|
| **位置** | `resolveSkillPaths()` L692-705 |
| **现象** | 代码优先搜索 `teamDir/skills/<name>/SKILL.md`，再回退到 `SHARED_SKILLS_DIR`。但 `plugins-official` 下所有团队均无 `skills/` 目录。 |
| **影响** | 代码冗余，每次 skill 解析都进行一次无用的 `fs.existsSync` 调用。 |
| **修复建议** | 若短期内无团队会添加本地 skills，可移除 team-local 搜索逻辑以简化代码；或保留但加注释说明当前无实际命中。 |

---

### LOW-2：`ops-lab` 和 `model` 团队不可达，`TEAMS_DIR` 仅含 `plugins-official`

| 项目 | 内容 |
|------|------|
| **位置** | L29 |
| **现象** | `TEAMS_DIR = path.join(REPO_ROOT, 'plugins-official')`。<br>`ops-lab/tilelang/teams/tilelang-op-orchestrator/` 和 `model/teams/infer-model-optimize-team/` 不在此路径下。 |
| **影响** | 这些团队无法被 `resolveTeam()` 发现，即使通过 `team` 参数显式指定也会报“not found”。 |
| **修复建议** | 若这些团队应被插件支持，扩展 `TEAMS_DIR` 为数组并遍历搜索；否则在文档中明确插件仅支持 `plugins-official` 内的团队。 |

---

### LOW-3：`wantsDevkit` 正则无法匹配 bare `asc-devkit/`（无后续字符）

| 项目 | 内容 |
|------|------|
| **位置** | L939 |
| **现象** | `/\$ASC_DEVKIT_DIR\b|\basc[-_]?devkit\/[A-Za-z0-9_.-]/i` 要求斜杠后至少一个字符。 |
| **影响** | 命令如 `ls asc-devkit/` 不会触发 clone 等待；但 `ls $ASC_DEVKIT_DIR/` 仍可通过 env 变量部分匹配。 |
| **修复建议** | ```js
/\$ASC_DEVKIT_DIR\b|\basc[-_]?devkit\//i
``` |

---

### LOW-4：冗余的外部仓库克隆（asc-devkit / pypto）

| 项目 | 内容 |
|------|------|
| **位置** | `ensureAscDevkit()` L546-569；`ensurePyptoRepo()` L576-582；`buildBootstrapContent()` L601-634 |
| **现象** | `ops-direct-invoke/asc-devkit/` 和 `pypto-op-orchestrator/pypto/` 已作为完整 git 仓库随源码打包（含 `.git/`）。npm 安装后它们已在缓存中可用。但脚本仍将其克隆到 `~/.cache/cannbot/<team>/`，并在 bootstrap 中引用克隆路径。 |
| **根因** | 设计上希望克隆操作不污染 npm 缓存，但忽略了 npm `files` 白名单已经将完整仓库带入缓存的事实。 |
| **影响** | 额外磁盘占用、网络请求、首次启动延迟。 |
| **修复建议** | 优先使用 bundled 副本：检查 `path.join(teamDir, 'asc-devkit')` / `path.join(teamDir, 'pypto')` 是否为可用 clone，若是则直接使用，跳过网络克隆。 |

---

### LOW-5：`parseFrontmatter` 将空值 key 强制转为 `{}`

| 项目 | 内容 |
|------|------|
| **位置** | L339-341 |
| **现象** | ```js
for (const key of Object.keys(data)) {
  if (data[key] === undefined) data[key] = {};
}
``` |
| **根因** | 任何留空的 YAML 标量（如 `hidden:`）被替换为空对象。 |
| **影响** | `coerceBool({})` 返回 `undefined`，行为上无差异，但语义不直观。 |
| **修复建议** | 空值保留为 `null` 或 `''`，由调用方决定语义。 |

---

### LOW-6：`safeUnlinkStaleSymlink` 在 Windows 上可能有路径分隔符不匹配问题

| 项目 | 内容 |
|------|------|
| **位置** | L161 |
| **现象** | `target.startsWith(allowedPrefix + path.sep)` 使用运行时 `path.sep`。Windows 上 symlink target 可能使用 `/`。 |
| **影响** | 极低概率下 legacy symlink 清理失败。 |
| **修复建议** | 比较前统一 normalize：`path.normalize(target).startsWith(path.normalize(allowedPrefix) + path.sep)` |

---

### LOW-7：`resolveTeam` 错误提示遗漏 `ops-registry-invoke`

| 项目 | 内容 |
|------|------|
| **位置** | L206-212 |
| **现象** | 可用团队列表过滤条件是 `fs.existsSync(path.join(TEAMS_DIR, d, 'AGENTS.md'))`。`ops-registry-invoke` 无 `AGENTS.md`，被排除。 |
| **影响** | 用户输入错误团队名时，提示的可用列表中不显示 `ops-registry-invoke`，但它确实是一个可（尝试）指定的团队。 |
| **修复建议** | 过滤条件改为目录存在性，或给 `ops-registry-invoke` 补 `AGENTS.md`。 |

---

### LOW-8：`CANNBOT_REPO_PENDING` 变量在双仓库pending时语义模糊

| 项目 | 内容 |
|------|------|
| **位置** | L952-953 |
| **现象** | `const which = stillWantsDevkit ? 'asc-devkit' : 'pypto';` 当两者同时 pending 时只报告前者。 |
| **影响** | 边缘情况，通常不会触发（不同团队只使用一种仓库）。 |
| **修复建议** | 低优先级，可忽略或改为逗号分隔字符串。 |

---

### LOW-9：`loadTeamDeps` 未校验 `manifest.dependencies` 类型

| 项目 | 内容 |
|------|------|
| **位置** | L260-266 |
| **现象** | `for (const dep of manifest.dependencies)` 假设其为数组。若为字符串/对象则抛出。 |
| **影响** | 手误编辑 `plugin.json` 会导致插件崩溃。 |
| **修复建议** | 增加 `Array.isArray(manifest.dependencies)` 守卫。 |

---

### LOW-10：`config` hook 中 agent 不覆盖已有定义

| 项目 | 内容 |
|------|------|
| **位置** | L869-873 |
| **现象** | ```js
if (!config.agent[name]) {
  config.agent[name] = agentCfg;
}
``` |
| **根因** | 若用户已在 `opencode.json` 中定义同名 agent，插件版本不会覆盖。 |
| **影响** | 可能是 feature（用户自定义优先），也可能是 bug（插件更新后 agent 配置不生效）。需在文档中明确策略。 |
| **修复建议** | 若意图是插件优先，删除 `if (!config.agent[name])` 守卫；若意图是用户优先，加注释说明。 |

---

## 五、架构与运行时行为分析

### 5.1 npm 缓存目录中的路径解析

当用户执行 `opencode plugin install cannbot@git+...` 时：

1. npm 按 `package.json` `files` 白名单将文件复制到 `~/.cache/opencode/packages/cannbot-<hash>/`
2. `__dirname` → `<cache>/.opencode/plugins/`
3. `REPO_ROOT` → `<cache>/`
4. 因此：
   - `TEAMS_DIR` → `<cache>/plugins-official/` ✅ 存在
   - `SHARED_SKILLS_DIR` → `<cache>/ops/skills/` ✅ 存在
   - `SHARED_AGENTS_DIR` → `<cache>/ops/agents/` ❌ **不存在**
   - `.claude-plugin/marketplace.json` → `<cache>/.claude-plugin/marketplace.json` ✅ 存在

**结论**：路径解析在缓存目录中的行为与源码目录一致，但 `ops/agents` 缺失问题被原样带入缓存。

### 5.2 `isPluginDeclared` 防护机制

该函数检查 `directory/.opencode/opencode.json` 和 `~/.config/opencode/opencode.json` 中是否有 `cannbot@...` 声明。这是必要的，因为 OpenCode 会从任意 git 根目录自动发现 `.opencode/plugins/*.js`。但 `CANNBOT_SPEC_RE` 过宽（BUG-4）削弱了防护精度。

### 5.3 `all` 模式行为

```js
const deps = isAllTeams ? loadAllDeps() : ...
```

当前 `all` 模式实际加载：
- **Agents**: `[]`（因 `ops/agents` 不存在）
- **Skills**: `ops/skills` 下的全部 skill（约 30 个）

`model/skills/`（约 12 个）和 `ops-lab/tilelang/skills/`（5 个）未加载。

---

## 六、修复优先级建议

| 优先级 | Bug ID | 说明 |
|--------|--------|------|
| P0 | BUG-1 | 创建 `ops/agents/` 或修正共享 agent 路径 |
| P0 | BUG-3 | 补全 `ops-registry-invoke` 的 `plugin.json` + `AGENTS.md`，或下架该团队 |
| P1 | BUG-2 | 决定 `model/`、`ops-lab/` 是否纳入 plugin 范围，并更新 `files` 白名单 |
| P1 | BUG-4 | 收紧 `CANNBOT_SPEC_RE` |
| P1 | BUG-5 | 修正 pypto bootstrap 中的 `skills/` 路径 |
| P1 | BUG-7 | 修复 `shell.env` 提前返回逻辑 |
| P2 | BUG-6 | 扩展 `loadAllDeps` 扫描范围（若需要） |
| P2 | LOW-1 | 清理 `resolveSkillPaths` 死代码 |
| P2 | LOW-4 | 优先使用 bundled 副本，减少冗余克隆 |
| P3 | 其余 LOW | 按迭代计划逐步修复 |

---

## 七、验证脚本（供回归测试）

以下命令可用于快速验证关键路径：

```bash
# 1. 验证共享 agents 目录存在性
test -d /mnt/workspace/gitCode/cann/20260426/cann_skills/ops/agents && echo "OK" || echo "FAIL: ops/agents 不存在"

# 2. 验证所有团队的 plugin.json
cd /mnt/workspace/gitCode/cann/20260426/cann_skills/plugins-official
for d in */; do
  test -f "${d}.claude-plugin/plugin.json" && echo "OK: $d" || echo "FAIL: $d 缺少 plugin.json"
done

# 3. 验证所有团队的 AGENTS.md
cd /mnt/workspace/gitCode/cann/20260426/cann_skills/plugins-official
for d in */; do
  test -f "${d}AGENTS.md" && echo "OK: $d" || echo "FAIL: $d 缺少 AGENTS.md"
done

# 4. 验证 pypto 团队是否有 skills 目录
test -d /mnt/workspace/gitCode/cann/20260426/cann_skills/plugins-official/pypto-op-orchestrator/skills && echo "OK" || echo "FAIL: pypto-op-orchestrator/skills 不存在"

# 5. 验证 marketplace.json 可被解析
node -e "JSON.parse(require('fs').readFileSync('/mnt/workspace/gitCode/cann/20260426/cann_skills/.claude-plugin/marketplace.json'))" && echo "OK" || echo "FAIL"
```

---

*报告结束。*
