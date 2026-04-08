# 用户体验改进设计

**范围**：仅 `teams/ascendc-fusion-ops-team/` 内的改动
**日期**：2026-04-08

---

## 问题

1. README 的 Quick Start 埋在最底部（第 300 行），新用户找不到快速上手入口
2. 用户使用引导不到位：不知道系统能做什么、不知道该说什么、缺少示例
3. 新建算子时强制使用官方 ops-* 仓库，用户希望能选择自定义私仓和分支

## 方案总览

在现有文件结构上做针对性改进（方案 A），改动最小，效果明确：

| 改动项 | 涉及文件 |
|--------|---------|
| README 结构重组 | `README.md` |
| 删除冗余 quickstart | `references/quickstart.md`（删除） |
| 仓库选择功能 | `config.yaml` schema、`configure.sh`、`new_operator.md`、`spec-guidelines.md` |
| CLAUDE.md 同步 | 如有必要更新 CLAUDE.md 中的仓库相关描述 |

---

## 设计详情

### 1. README 结构重组

**现有顺序**：

```
一句话介绍 → 目录 → 系统架构 → 工作模式 → Agent角色表 → 新建算子流程
→ 调试流程 → Benchmark → Skill命令 → 平台范式 → 知识资源 → 脚本工具
→ 环境要求 → 快速开始（最底部，第300行）
```

**改后顺序**：

```
一句话介绍 → 快速开始（3步极简版） → 系统能力总览（新增） → 使用示例（新增）
→ 目录 → 系统架构 → ... 其余不变 ... → 环境要求
```

#### 1.1 快速开始（提到最前面，3 步极简版）

紧跟一句话介绍之后，只保留最核心的 3 步：

1. 进入目录并启动 `claude`
2. 说一句话（如"帮我实现一个 leaky_relu 算子"）
3. 系统自动进入 5 阶段流水线

去掉克隆/配置步骤（那些属于环境搭建，在"环境要求"段落有详细指引）。

#### 1.2 系统能力总览（新增段落）

用简洁表格列出系统支持的工作模式 + 触发示例：

| 模式 | 你可以说 | 系统会做什么 |
|------|---------|-------------|
| 新建算子 | "帮我实现 XXX 算子" | 5 阶段全自动流水线 |
| 调试修复 | "编译报错：xxx" | 调度专项调试 Agent |
| 分析咨询 | "该用什么 tiling 策略？" | 查询知识库回答 |
| 修改算子 | "帮 XXX 加 bf16 支持" | 读取现有代码，增量修改 |
| 仿真/调优 | "/cannsim xxx" "/perf-tuning xxx" | 执行仿真或性能分析 |

#### 1.3 使用示例（新增段落，吸收 quickstart.md 内容）

**"我该说什么"引导**：

```
你只需要用自然语言描述需求，系统会自动引导你补充缺失信息。

最简输入：  "帮我实现一个 leaky_relu 算子"
完整输入：  提供算子名 + 平台 + dtype + 公式 + 约束（可跳过需求确认，直接进入设计）
```

**4 个场景示例**：

| 场景 | 示例输入 |
|------|---------|
| 新建简单算子 | `帮我在 ascend950 上实现一个 mish 算子，支持 fp16/fp32` |
| 新建融合算子 | 完整模板示例（搬自 quickstart.md 的 rmsnorm_dynamic_mx_quant） |
| 调试修复 | `leaky_relu 编译报错：error: no matching function for call to 'DoTiling'` |
| 分析咨询 | `ascend950 regbase 范式下，Gather 算子该用什么 tiling 策略？` |

每个示例只展示用户输入 + 一句话说明系统行为。

**完整输入模板**（从 quickstart.md 搬入，作为"进阶：一次性提供完整需求"）：

保留现有的标准模板格式和融合算子示例。

#### 1.4 FAQ（吸收 quickstart.md 的 FAQ + 新增 2 条）

从 quickstart.md 吸收：
- 如何选择 kernel_mode？
- 910b 和 950 有什么区别？
- 编译时找不到 build.sh？
- 精度测试一直失败？

新增：
- "可以用自己的私有仓库吗？" → 指向仓库选择功能说明
- "第一次用，最少需要准备什么？" → CANN + 至少一个 ops 仓库或自定义仓库

#### 1.5 删除 quickstart.md

删除 `references/quickstart.md`，其有价值内容已全部吸收到 README。更新 README 中目录树对 quickstart.md 的引用。

---

### 2. 仓库选择功能

#### 2.1 交互流程（new_operator.md Step 1.1 新增问题）

在确认平台和 kernel_mode 之后，新增：

```
目标代码仓库：
  A) 官方仓库（自动根据算子类别选择 ops-math/nn/cv/transformer）【默认】
  B) 自定义仓库（使用已配置的自定义仓库）
  C) 克隆新仓库（输入 git URL + 分支，现场 clone 到 workspace）
```

各选项行为：

| 选项 | 行为 |
|------|------|
| A（默认） | 与现在一致，category → repo 自动映射 |
| B | 从 config.yaml 的 `custom_repos` 读取已配置仓库，列出供用户选择 |
| C | 询问 git URL + 分支名 → `git clone -b <branch> <url>` 到 workspace_root → 自动追加到 config.yaml 的 `custom_repos` |

#### 2.2 config.yaml 变更

新增 `custom_repos` 字段：

```yaml
# 现有字段不变
repos:
  ops_math: ops-math
  ops_nn: ops-nn
  ops_cv: ops-cv
  ops_transformer: ops-transformer

# 新增：用户自定义仓库
custom_repos:
  my_ops:
    path: my-private-ops        # 相对于 workspace_root
    url: https://gitcode.com/user/my-ops.git  # 可选，记录来源
    branch: dev                  # 可选，记录分支
```

#### 2.3 configure.sh 变更

在现有流程末尾新增一步，询问是否配置自定义仓库（可跳过）：

```
是否配置自定义算子仓库？(直接回车跳过)
仓库名称: my_ops
仓库路径 (相对于 workspace_root): my-private-ops
Git URL (可选): https://...
分支 (可选): dev
```

支持循环添加多个，输入空名称结束。

#### 2.4 config.example.yaml 变更

添加 `custom_repos` 的注释示例，保持为空（注释说明用法）。

#### 2.5 spec.json 变更

`repo` 字段从枚举 4 选 1 扩展为支持 `custom_repos` 中的 key 值。

#### 2.6 spec-guidelines.md 变更

更新 `repo` 字段说明，注明支持自定义仓库。

#### 2.7 约束

自定义仓库唯一要求：必须是一个有效的 git 仓库。算子目录结构由 `generate_skeleton.py` 在开发过程中自动创建。编译时如果仓库没有 `build.sh`，编译阶段再提示用户。

---

## 不做的事

- 不改根目录 README.md
- 不改其他 team 的文件
- 不加截图、视频链接
- 不重构现有工作流逻辑（仅在 Step 1.1 新增一个问题）
- 不改 validate_op.py（自定义仓库的验证逻辑在后续按需迭代）

## 涉及文件清单

| 操作 | 文件 |
|------|------|
| 重写 | `teams/ascendc-fusion-ops-team/README.md` |
| 删除 | `teams/ascendc-fusion-ops-team/references/quickstart.md` |
| 修改 | `teams/ascendc-fusion-ops-team/references/workflows/new_operator.md`（Step 1.1 新增仓库选择） |
| 修改 | `teams/ascendc-fusion-ops-team/references/guidelines/spec-guidelines.md`（repo 字段扩展） |
| 修改 | `teams/ascendc-fusion-ops-team/references/setup/configure.sh`（新增自定义仓库配置） |
| 修改 | `teams/ascendc-fusion-ops-team/references/setup/config.example.yaml`（新增 custom_repos 示例） |
| 可能修改 | `teams/ascendc-fusion-ops-team/CLAUDE.md`（如仓库相关描述需同步更新） |
