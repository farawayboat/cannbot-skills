# CANNBot 算子进化优化快速入门指南

## 概述

CANNBot 算子进化优化模式适用于 **ops-nn/cv/math/transformer 仓中已有算子的性能进化优化**场景。通过世界模型驱动的证据积累，在独立 worktree 中并行生成多个代码变体，自动构建和评估，选择最优优化方案。

### 核心特点

| 特性 | 说明 |
|------|------|
| 世界模型驱动 | 持久化 JSON 决策树，跨轮次积累策略成败证据 |
| Worktree 隔离并行 | 每个变体在独立 git worktree 中构建，避免冲突 |
| Session 级设备绑定 | 整个进化生命周期绑定同一张 NPU 卡，数据可比 |
| 证据驱动选择 | 效用函数替代随机策略，优先探索高价值方向 |
| 自动报告生成 | 进化完成后自动生成 HTML 性能对比报告 |

## 一、环境搭建

### 前置依赖

- **CANN 环境**: 已安装 Ascend 驱动和 CANN Toolkit
- **NPU 设备**: 至少 1 张可用的 NPU 卡
- **ops 仓**: 已克隆 ops-nn/cv/math/transformer 仓库

### 操作步骤

#### 方式一：项目级安装（推荐）

在 ops 仓目录下安装，配置仅对当前项目生效。

```bash
# 1. 克隆 CANN Skills 仓库
git clone https://gitcode.com/cann/cannbot-skills.git

# 2. 进入进化优化 Team 目录
cd cannbot-skills/plugins-official/ops-evo-optimize

# 3. 执行初始化脚本（项目级）
bash init.sh project opencode   # OpenCode 用户（默认）
bash init.sh project claude     # Claude Code 用户
bash init.sh project trae       # Trae 用户
bash init.sh project cursor     # Cursor 用户
```

#### 方式二：全局安装

```bash
# 1. 克隆 CANN Skills 仓库
git clone https://gitcode.com/cann/cannbot-skills.git

# 2. 进入进化优化 Team 目录
cd cannbot-skills/plugins-official/ops-evo-optimize

# 3. 执行初始化脚本（全局）
bash init.sh global opencode    # OpenCode 用户（默认）
bash init.sh global claude      # Claude Code 用户
bash init.sh global trae        # Trae 用户
bash init.sh global cursor      # Cursor 用户
```

### 安装内容

init.sh 脚本会链接以下技能和 Agent：

| 内容 | 来源 | 说明 |
|------|------|------|
| `ops-evaluation` | `ops/` 共享技能 | 算子构建与评估 |
| `ops-profiling` | `ops/` 共享技能 | Profiling 分析 |
| `ops-simulator` | `ops/` 共享技能 | 深度 Profiling（空泡分析） |
| `evolution-knowledge` | `workflows/` | 进化知识库 |
| `evolution-strategies` | `workflows/` | 策略库 |
| `evolution-world-model` | `workflows/` | 世界模型 |
| `evolution-report` | `workflows/` | 报告生成 |
| `ops-evo` Agent | 本插件 | 主进化 Agent |
| `ops-partial` Agent | 本插件 | 子 Agent（改代码+构建+评估） |

### 环境校验

安装完成后，检查 ops 仓根目录是否出现以下配置：

```
ops-nn/  (或 ops-cv/ ops-math/ ops-transformer/)
├── .claude/
│   ├── skills/                    # 技能模块
│   │   ├── ops-evaluation/
│   │   ├── ops-profiling/
│   │   ├── evolution-knowledge/
│   │   ├── evolution-strategies/
│   │   ├── evolution-world-model/
│   │   └── evolution-report/
│   ├── agents/                    # 子代理
│   │   ├── ops-evo.md
│   │   └── ops-partial.md
│   └── CLAUDE.md                  # Team 配置（如使用 Claude）
├── build.sh
└── ...
```

## 二、快速上手

### 启动

在已初始化的 ops 仓目录下执行：

```bash
claude     # Claude Code 用户
opencode   # OpenCode 用户
```

> **Trae 用户**：在 IDE 中直接打开项目即可。
> **Cursor 用户**：在 IDE 中直接打开项目即可。

### 优化示例

在交互界面中输入优化需求：

```
优化 ops-nn 仓中的 ada_layer_norm 算子，目标加速比 1.5x
```

或指定完整参数：

```
请对以下算子进行进化优化：
- 仓路径: /path/to/ops-nn
- 算子路径: norm/ada_layer_norm
- 算子名: ada_layer_norm_custom
- 芯片: ascend910b
- 目标加速比: 1.5x
- 最大轮数: 3
- 每轮并行数: 3
```

### 核心工作流

进化优化采用 6 步骤流程：

```
步骤1: 收集配置 → 步骤2: 环境检测 + 设备绑定
  → 步骤3: 备份代码 + 构建 baseline + 初始化世界模型
  → 步骤4: 执行进化轮次（GATE → SELECT → GENERATE → REFINE → REACT → CHECKPOINT）
  → 步骤5: 最终结果
  → 步骤6: 生成进化报告
```

详见 AGENTS.md 中的完整工作流程。

### 产出物

进化完成后，输出目录结构如下：

```
output/{op_name}_ops-evo_{timestamp}/
├── shared/
│   ├── original/              # 原始代码备份
│   └── call_spec.json         # 测试用例规格
├── baseline/                  # baseline 构建产物
├── baseline_evaluation.json   # baseline 性能评估
├── world_model.json           # 世界模型决策树
├── round_1/                   # 第1轮变体
│   ├── parallel_0/
│   │   ├── modified_files/    # 修改后的代码
│   │   └── evaluation_results.json
│   ├── parallel_1/
│   └── parallel_2/
├── round_2/                   # 第2轮变体
│   └── ...
├── worktrees/                 # git worktree（已清理）
└── evolution-report_*.html    # 进化报告
```

## 三、配置参数

| 参数 | 必填 | 默认值 | 说明 |
|------|------|--------|------|
| REPO_ROOT | 是 | - | ops 仓根目录绝对路径 |
| 算子路径 | 是 | - | 仓内算子相对路径（如 `norm/ada_layer_norm`） |
| 算子名 | 是 | - | custom_op_name（带 `_custom` 后缀） |
| SOC | 是 | - | 目标芯片（如 `ascend910b`） |
| 目标加速比 | 是 | - | 相对于 baseline 的目标提升倍数 |
| max_rounds | 否 | 2 | 最大进化轮数 |
| parallel_num | 否 | 3 | 每轮并行候选数 |
| target_shapes | 否 | - | 目标 shape 列表（multi-shape 模式） |
| generalization_shapes | 否 | - | 泛化保护 shape 列表 |
| 设备ID | 否 | 0 | NPU 设备 ID |

### Multi-Shape 模式

提供 `target_shapes` 时进入 multi-shape 模式：

- 每个 target shape 必须独立达成 `target_speedup` 才算"目标达成"
- 支持 `P-ShapeSpec-01` 策略：为不同 shape 创建 specialized variant，避免互相干扰
- `generalization_shapes` 用于验证优化不会打坏其他 shape 的性能

## 四、可用技能和 Agent

### Skills（技能模块）

| Skill | 用途 | 触发时机 |
|-------|------|---------|
| `ops-evaluation` | 算子构建、评估、worktree 管理 | 步骤3/4/5 |
| `ops-profiling` | CSV 级 Profiling 分析 | 步骤4 REFINE |
| `ops-simulator` | 深度 Profiling（空泡分析） | 步骤4 条件触发 |
| `npu-arch` | 查询芯片硬件规格 | 步骤3 初始化 |
| `evolution-knowledge` | AscendC 优化知识库 | 全阶段 |
| `evolution-strategies` | 优化策略库 | 步骤3/4 SELECT |
| `evolution-world-model` | 决策树、状态管理 | 全阶段 |
| `evolution-report` | 报告生成 | 步骤6 |

### Agents

| Agent | 用途 | 角色 |
|-------|------|------|
| `ops-evo` | 主进化 Agent | 编排：参数收集、世界模型调度、报告生成 |
| `ops-partial` | 子 Agent | 执行：代码修改、构建、评估 |

## 五、常见问题

### Q: 如何查看帮助信息？

```bash
bash init.sh --help
```

### Q: 项目级和全局安装如何选择？

- **项目级**：推荐，每个 ops 仓独立配置，互不干扰
- **全局**：适合只维护一个 ops 仓的场景

### Q: 如何更新技能模块？

重新执行 `init.sh` 即可，脚本会自动覆盖旧版本符号链接。

### Q: 进化过程中可以中断吗？

可以。本插件配置了 hooks：
- `loop-stop.sh`：Stop 事件时校验 state.json 与产物一致性
- `loop-subagent-stop.sh`：Subagent 停止时记录状态

下次启动时会自动读取 `state.json` 从断点续上。

### Q: 为什么评估阶段是串行的？

虽然代码修改和构建可以并行（worktree 隔离），但评估需要占用 NPU 卡执行算子。通过 `--eval-lock` 机制确保多轮进化评估串行排队，避免 NPU 资源冲突。

### Q: 进化报告包含哪些内容？

- baseline vs 最佳变体的性能对比（speedup、绝对耗时、吞吐）
- 世界模型决策树最优路径可视化
- 各轮次成败统计与候选变体散点图
- 测试用例参数和最优策略分析
- 资源消耗统计（耗时、Token 用量）

### Q: 如何应用最佳变体的修改到仓中？

```bash
cp -r "$EVO_DIR/round_{r}/parallel_{p}/modified_files"/* {OP_PATH}/
```

> 注意：先校验 OP_PATH 非空且存在，modified_files 目录非空。

### Q: 遇到 "所有卡已被其他进化 session 占用" 怎么办？

1. 检查 `$DEVICE_POOL_DIR/session_*_lease.json` 中的 PID 是否存活
2. 若 PID 已死亡，执行 `release-session` 清理残留租约
3. 重新 `acquire-session`

---

## 总结

1. 算子进化优化通过世界模型驱动，在 worktree 中并行探索多个优化方向
2. 环境搭建核心两步：克隆仓库 → 执行 init.sh（推荐项目级安装）
3. `claude` / `opencode` 是核心交互指令
4. 6 步骤工作流确保从 baseline 构建到报告生成的完整闭环
5. 支持 multi-shape 模式，避免优化对特定 shape 的过拟合
