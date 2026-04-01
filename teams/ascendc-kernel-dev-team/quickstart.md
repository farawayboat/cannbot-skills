# CANNBot 算子直调开发快速入门指南

## 概述

CANNBot 算子直调开发模式适用于**快速验证自定义算子**场景，通过 Ascend C API 直接开发和验证算子 Kernel，无需构建完整的 aclnn 接口层，适合原型开发、算子验证、学习研究等场景。

### 与算子仓开发的区别

| 对比维度 | 算子直调（本模式） | 算子仓开发 |
|---------|------------------|-----------|
| 适用场景 | 快速验证、原型开发、学习研究 | 生产级算子、算子仓贡献 |
| 开发内容 | Kernel + Tiling + Host 验证代码 | 完整 aclnn 接口 + Kernel + 测试用例 |
| 目录结构 | 独立工程目录 | 算子仓标准目录结构 |
| 验证方式 | Host 端直接调用 Kernel | aclnn API 调用 |
| 开发周期 | 短（小时级） | 长（天级） |

## 一、环境搭建

### 前置条件

- 本地已安装 Ascend Toolkit（建议版本 ≥ 8.0.RC3，当前测试版本：CANN 8.5.0）
- 已配置 NPU 设备（支持 910B/910B3/910_93 等 Ascend 芯片）
- 已安装 opencode CLI 工具

> **版本验证命令**：
> ```bash
> # 查看 NPU-SMI 版本
> npu-smi info
>
> # 查看 CANN 安装路径
> cat ~/Ascend/ascend_cann_install.info
>
> # 查看 opencode 版本
> opencode --version
> ```

### opencode 更新操作步骤（可选）

> 如需更新 opencode 到最新版本，可参考以下操作步骤

```bash
# 1. 更新 opencode 到最新版本
npm update -g opencode

# 2. 清除 npm 缓存（可选，如遇更新问题）
npm cache clean --force

# 3. 验证 opencode 版本
opencode --version
```

### 操作步骤

#### 方式一：项目级安装（推荐）

在项目目录下安装，配置仅对当前项目生效。

```bash
# 1. 克隆 CANNBot 仓库
git clone https://gitcode.com/opencann/skills.git

# 2. 进入算子直调示例目录
cd skills/teams/ascendc-kernel-dev-team

# 3. 执行初始化脚本（项目级）
bash init.sh project
```

#### 方式二：用户级安装

在用户目录下安装，配置对所有项目生效。

```bash
# 1. 克隆 CANNBot 仓库
git clone https://gitcode.com/opencann/skills.git

# 2. 进入算子直调示例目录
cd skills/teams/ascendc-kernel-dev-team

# 3. 执行初始化脚本（用户级）
bash init.sh global
```

### 安装内容

init.sh 脚本会完成以下操作：

| 内容 | 项目级路径 | 用户级路径 |
|------|-----------|-----------|
| Skills 技能模块 | `.opencode/skills/` | `~/.config/opencode/skills/` |
| Agents 子代理 | `.opencode/agents/` | `~/.config/opencode/agents/` |
| AGENTS.md | `.opencode/AGENTS.md` | `~/.config/opencode/AGENTS.md` |
| opencode.json | `.opencode/opencode.json` | `~/.config/opencode/opencode.json` |

### 环境校验

执行完上述步骤后，检查目录结构是否符合以下规范：

**项目级安装**：
```
skills/teams/ascendc-kernel-dev-team/
├── .opencode/
│   ├── skills/           # 技能模块
│   │   ├── ascendc-docs-search/
│   │   ├── ascendc-api-best-practices/
│   │   └── ...
│   ├── agents/           # 子代理
│   ├── AGENTS.md         # Agent 配置
│   └── opencode.json     # opencode 配置
├── workflows/            # 工作流文档和工具
│   ├── scripts/          # 环境检查、CMake 验证脚本
│   ├── templates/        # 设计文档、CMake 模板
│   ├── task-prompts.md   # Subagent 调用参数
│   └── development-guide.md  # 开发指南
├── init.sh               # 初始化脚本
└── quickstart.md         # 本文档
```

## 二、快速上手

### 启动 CANNBot

在初始化完成的目录下执行：

```bash
opencode
```

### 开发算子示例

在交互界面中输入算子开发需求，CANNBot 会自动加载工作流技能并指导开发：

```
帮我开发一个 AddCustom 算子，要求：
1. 适配 Ascend 910B 芯片架构
2. 支持 float16/float32 数据类型
3. 使用双缓冲优化
4. 生成可直接编译运行的验证代码
```

### 核心工作流

CANNBot 采用强制工作流，确保算子开发质量：

```
阶段0：环境检查 → 阶段1：需求与设计 → 阶段2：Kernel开发 → 阶段3：验证与优化
```

每个阶段完成后才能进入下一阶段，详见 AGENTS.md。

### 产出物示例

算子直调模式下，CANNBot 会在 `ops/{operator_name}/` 目录下生成以下文件：

```
ops/add_custom/
├── CMakeLists.txt           # 编译配置
├── build.sh                 # 编译脚本
├── run.sh                   # 运行脚本
├── op_kernel/
│   └── add_custom.cpp       # Kernel 实现
├── op_host/
│   ├── add_custom_tiling.h  # Tiling 数据结构
│   └── add_custom.cpp       # Host 端代码
└── gen_data.py              # 测试数据生成脚本
```

## 三、可用技能

| Skill | 用途 | 触发时机 |
|-------|------|---------|
| `ascendc-docs-search` | 文档资源索引 | 查找 API 文档和示例 |
| `ascendc-api-best-practices` | API 使用最佳实践 | 调用任何 AscendC API 前 |
| `ascendc-tiling-design` | Tiling 设计 | 多核切分、UB切分、Buffer规划 |
| `ascendc-npu-arch` | NPU 架构知识 | 查询芯片特性 |
| `ascendc-precision-debug` | 精度调试 | 算子精度问题 |
| `ascendc-runtime-debug` | 运行时调试 | aclnn 错误、超时 |
| `ascendc-env-check` | 环境检查 | NPU 设备查询 |

## 四、开发资源

| 资源类型 | 路径 | 说明 |
|---------|------|------|
| API 文档 | `asc-devkit/docs/api/context/` | 约 1022 个 API 文档 |
| 高性能模板 | `asc-devkit/examples/00_introduction/01_add/basic_api_memory_allocator_add/` | 双缓冲+流水线 |
| 各类示例 | `asc-devkit/examples/00_introduction/` | 加法、减法、多输入等 |
| 调试示例 | `asc-devkit/examples/01_utilities/00_printf/printf.asc` | printf 调试方法 |

## 五、常见问题

### Q: 如何查看帮助信息？

```bash
bash init.sh --help
```

### Q: 项目级和用户级安装如何选择？

- **项目级**：适合多项目开发，每个项目可以有不同配置
- **用户级**：适合单一项目，全局生效

### Q: 如何更新技能模块？

重新执行 init.sh 即可，脚本会自动覆盖旧版本。

### Q: 算子直调模式和算子仓模式如何选择？

| 场景 | 推荐模式 |
|------|---------|
| 快速验证算法思路 | 算子直调 |
| 学习 Ascend C 编程 | 算子直调 |
| 原型开发和概念验证 | 算子直调 |
| 生产级算子开发 | 算子仓开发 |
| 向算子仓贡献代码 | 算子仓开发 |
| 需要完整测试用例 | 算子仓开发 |

---

## 总结

1. 算子直调模式适合快速验证和学习，开发周期短
2. 环境搭建核心两步：克隆仓库 → 执行 init.sh
3. `opencode` 是核心交互指令
4. 所有算子开发任务会自动加载工作流技能，按阶段执行
5. 产出物可直接编译运行，快速验证算子功能