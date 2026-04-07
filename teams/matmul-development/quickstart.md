# CANNBot MatMul 算子开发快速入门指南

## 概述

CANNBot MatMul 算子开发模式适用于**矩阵乘法算子的开发与优化**，利用 Ascend C Tensor API 和 Cube 单元实现高性能矩阵计算，支持分块策略、多核并行等优化技术。

### MatMul 算子的特殊性

| 特性 | 说明 |
|------|------|
| **硬件加速** | 利用 NPU 的 Cube 单元进行矩阵乘法加速 |
| **分块策略** | 需要设计合理的分块（L0A/L0B/L0C）以充分利用硬件资源 |
| **API 复杂度** | 涉及 MatMul、LoadData、StoreData 等 Tensor API |
| **性能优化** | 需要考虑 Double Buffer、流水线并行等优化策略 |

## 一、环境搭建

### 操作步骤

#### 方式一：项目级安装（推荐）

在项目目录下安装，配置仅对当前项目生效。

```bash
# 1. 克隆 CANN Skills 仓库
git clone https://gitcode.com/cann/skills.git

# 2. 进入 MatMul 开发目录
cd skills/teams/matmul-development

# 3. 执行初始化脚本（项目级）
bash init.sh project opencode   # OpenCode 用户（默认）
bash init.sh project claude     # Claude Code 用户
```

#### 方式二：全局安装

在用户目录下安装，配置全局生效。

```bash
# 1. 克隆 CANN Skills 仓库
git clone https://gitcode.com/cann/skills.git

# 2. 进入 MatMul 开发目录
cd skills/teams/matmul-development

# 3. 执行初始化脚本（全局）
bash init.sh global opencode    # OpenCode 用户（默认）
bash init.sh global claude      # Claude Code 用户
```

### 安装内容

init.sh 脚本会完成以下操作：

| 内容 | OpenCode 项目级 | OpenCode 全局 | Claude 项目级 | Claude 全局 |
|------|----------------|---------------|---------------|-------------|
| Skills 技能模块 | `.opencode/skills/` | `~/.config/opencode/skills/` | `.claude/skills/` | `~/.claude/skills/` |
| AGENTS.md | `.opencode/AGENTS.md` | `~/.config/opencode/AGENTS.md` | `.claude/CLAUDE.md` | `~/.claude/CLAUDE.md` |

### 环境校验

执行完上述步骤后，检查目录结构是否符合以下规范：

**项目级安装**：
```
skills/teams/matmul-development/
├── .opencode/
│   ├── skills/           # 技能模块
│   │   ├── ascendc-tensor-api-knowledge/
│   │   ├── matmul-debug/
│   │   ├── kernel-project-manager/
│   │   └── ...
│   ├── agents/           # 子代理
│   │   └── matmul-kernel-development/
│   ├── AGENTS.md         # Agent 配置
│   └── opencode.json     # opencode 配置
├── init.sh               # 初始化脚本
└── quickstart.md         # 本文档
```

## 二、快速上手

### 启动

在初始化完成的目录下执行：

```bash
opencode
```

### 开发算子示例

在交互界面中输入 MatMul 算子开发需求，会自动加载相关技能并指导开发：

```
帮我开发一个 matmul 算子，支持 [M,K]x[K,N] 矩阵乘法，数据类型 float16/float32
```

更详细的需求示例：

```
帮我开发一个高性能 matmul 算子：
- 输入形状：[1024, 1024] x [1024, 1024]
- 数据类型：float16
- 性能目标：充分利用 Cube 单元，使用 Double Buffer 优化
```

### 核心开发流程

MatMul 算子开发的关键步骤：

```
需求分析 → 分块设计 → API 选择 → Kernel 开发 → 精度验证 → 性能优化
```

1. **需求分析**：确定矩阵维度、数据类型、性能目标
2. **分块设计**：设计 L0A/L0B/L0C 分块策略
3. **API 选择**：查询 ascendc-tensor-api-knowledge 获取 MatMul API 用法
4. **Kernel 开发**：编写 Kernel 代码，实现矩阵乘法逻辑
5. **精度验证**：对比 NPU 和 CPU 结果，确保精度正确
6. **性能优化**：使用 Double Buffer、流水线等技术优化性能

### 产出物示例

MatMul 开发模式下，CANNBot 会在 `matmul/` 目录下生成以下文件：

```
matmul/matmul_custom/
├── CMakeLists.txt           # 编译配置
├── build.sh                 # 编译脚本
├── run.sh                   # 运行脚本
├── op_kernel/
│   └── matmul_custom.cpp    # Kernel 实现（包含 MatMul API 调用）
├── op_host/
│   ├── matmul_tiling.h      # Tiling 数据结构（分块参数）
│   └── matmul_custom.cpp    # Host 端代码
└── gen_data.py              # 测试数据生成脚本
```

## 三、可用技能

| Skill | 用途 | 触发时机 |
|-------|------|---------|
| `ascendc-tensor-api-knowledge` | Tensor API 知识库 | **调用 MatMul API 前**，查询 API 用法和参数 |
| `matmul-debug` | MatMul 专用调试 | 精度或性能问题诊断 |
| `kernel-project-manager` | 工程管理 | 项目结构管理、编译配置 |

### 技能使用示例

**查询 MatMul API**：
```
/ascendc-tensor-api-knowledge
查询 Ascend C 的 MatMul API 使用方法，包括参数说明和示例代码
```

**调试精度问题**：
```
/matmul-debug
我的 matmul 算子精度有问题，NPU 和 CPU 结果差异较大，如何排查？
```

**工程管理**：
```
/kernel-project-manager
帮我创建一个标准的 matmul 算子工程目录结构
```

## 四、开发资源

### MatMul 相关资源

| 资源类型 | 路径 | 说明 |
|---------|------|------|
| Tensor API 文档 | `asc-devkit/docs/api/context/` | MatMul、LoadData、StoreData 等 API |
| MatMul 示例 | `asc-devkit/examples/` | 矩阵乘法示例代码 |
| 分块策略指南 | ascendc-tensor-api-knowledge | Cube 单元利用、分块设计最佳实践 |
| 性能优化技巧 | matmul-debug | Double Buffer、流水线并行等优化方法 |

### 关键 API 参考

| API | 用途 | 关键参数 |
|-----|------|---------|
| `MatMul` | 矩阵乘法计算 | leftMatrix, rightMatrix, result, m, n, k |
| `LoadData` | 加载数据到 L0A/L0B | dst, src, tiling, stride |
| `StoreData` | 从 L0C 存储结果 | dst, src, tiling, stride |

## 五、常见问题

### Q: 如何查看帮助信息？

```bash
bash init.sh --help
```

### Q: 项目级和全局安装如何选择？

- **项目级**：适合多项目开发，每个项目可以有不同配置
- **全局**：适合单一项目，全局生效

### Q: 如何更新技能模块？

重新执行 init.sh 即可，脚本会自动覆盖旧版本。

### Q: MatMul 算子开发的核心难点是什么？

| 难点 | 解决方案 |
|------|---------|
| 分块策略设计 | 使用 ascendc-tensor-api-knowledge 查询最佳实践 |
| Cube 单元利用 | 确保数据布局符合 Cube 单元要求 |
| Double Buffer 优化 | 参考高性能模板，实现流水线并行 |
| 精度问题排查 | 使用 matmul-debug 进行精度对比分析 |

### Q: 如何选择合适的分块大小？

分块大小需要考虑：
- **L0A/L0B/L0C Buffer 大小**：确保分块数据能放入对应 Buffer
- **Cube 单元利用率**：分块太小会降低 Cube 利用率
- **多核负载均衡**：分块大小应能被核数整除

建议从 ascendc-tensor-api-knowledge 中查询针对特定芯片型号的推荐分块参数。

---

## 总结

1. MatMul 算子开发专注于矩阵乘法，利用 Cube 单元实现高性能
2. 环境搭建核心两步：克隆仓库 → 执行 init.sh
3. `opencode` 是核心交互指令
4. 三个核心技能：tensor API 知识库、matmul 调试、工程管理
5. 开发流程：需求 → 分块设计 → API 调用 → 精度验证 → 性能优化
6. 关键点：合理设计分块策略，充分利用 Cube 单元
