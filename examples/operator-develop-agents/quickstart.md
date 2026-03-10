# AscendC-Agent 算子仓开发指南
## 概述
本文档针对 AscendC-Agent 的**算子开发场景**（区别于直调工程），提供算子仓开发全流程指导，包括环境搭建、算子开发实操、核心指令使用等内容。

## 一、环境搭建（算子开发专属）
### 前置条件
- 本地已安装 Ascend Toolkit（建议版本 ≥ 8.0.RC3，当前测试版本：CANN 9.0.0）
- 已配置 NPU 设备（支持 910B/910B3/910_93 等 Ascend 芯片）
- 已配置 Git 环境、可正常拉取代码

> **版本验证命令**：
> ```bash
> # 查看 NPU-SMI 版本
> npu-smi info
>
> # 查看 CANN 安装路径
> cat ~/Ascend/ascend_cann_install.info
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
1. **克隆 AscendC-Agent 主分支代码**
   ```bash
   git clone https://gitcode.com/cann-dev/ascendc-agent.git -b master
   ```

2. **进入算子开发代理目录并初始化环境**
   ```bash
   cd ascendc-agent/examples/operator-develop-agents && bash init.sh
   ```
   > 说明：`init.sh` 会自动配置算子开发所需的依赖、环境变量及交互模板，是算子开发的核心初始化步骤。

3. **克隆算子仓（以 ops-math 为例）**
   ```bash
   git clone https://gitcode.com/cann/ops-math.git
   ```

### 环境校验
执行完上述步骤后，检查目录结构是否符合以下规范（确保算子仓挂载成功）：
```
ascendc-agent/
└── examples/
    └── operator-develop-agents/  # 算子开发核心目录
        ├── init.sh               # 环境初始化脚本
        ├── opencode              # 算子开发交互指令
        └── ops-math/             # 克隆后的算子仓（开发目录）
```

## 二、算子仓开发流程
### 核心入口：opencode 指令
在 `operator-develop-agents` 目录下执行 `opencode` 指令，即可启动算子开发交互流程，支持自定义算子生成、代码优化、问题排查等能力。

### 实操示例：生成 SoftmaxV3 算子
#### 步骤 1：进入算子开发目录
```bash
cd ascendc-agent/examples/operator-develop-agents
```

#### 步骤 2：启动算子开发交互
```bash
opencode
```

#### 步骤 3：输入算子开发提示词
在交互界面中输入以下提示词，即可在 `ops-math` 目录下生成符合规范的 SoftmaxV3 算子：
```
基于 AscendC 框架，在当前 ops-math 目录下开发 SoftmaxV3 算子，要求：
1. 适配 Ascend 910B 芯片架构；
2. 支持 float16/float32 数据类型；
3. 包含完整的算子实现、单元测试用例、性能优化注解；
4. 代码目录结构、编码规范与 ops-math 仓现有算子保持一致。
```

#### 步骤 4：验证生成结果
检查 `ops-math` 目录下是否生成 SoftmaxV3 相关文件，核心文件清单：
```
ops-math/math/
└── softmax_v3/
    ├── CMakeLists.txt              # 编译配置文件
    ├── README.md                   # 算子使用说明
    ├── docs/                       # 设计文档目录
    │   ├── requirement_analysis.md # 需求分析文档
    │   ├── detailed_design.md      # 详细设计文档
    │   ├── test_design.md          # 测试设计文档
    │   └── dev_log.md              # 开发日志
    ├── op_api/                     # ACLNN 接口层
    │   ├── softmax_v3.h
    │   └── softmax_v3.cpp
    ├── op_host/                    # Host 代码层
    │   ├── softmax_v3_def.cpp      # 算子定义
    │   └── arch35/                 # 芯片架构适配
    ├── op_kernel/                  # Kernel 实现层
    │   ├── softmax_v3.h
    │   ├── softmax_v3_apt.cpp      # 算子核心实现
    │   └── arch35/                 # 芯片架构适配
    │       ├── softmax_v3_tiling_data.h
    │       └── softmax_v3_tiling_key.h
    └── tests/                      # 测试目录
        ├── ut/                     # 单元测试
        │   ├── op_host/
        │   └── op_kernel/
        └── st/                     # 系统测试
            └── aclnnSoftmaxV3/
```
---

### 总结
1. 算子开发环境搭建核心三步：克隆主分支代码 → 执行 init.sh → 克隆算子仓；
2. `opencode` 是算子开发的核心交互指令，需在指定目录执行；
3. SoftmaxV3 算子的提示词模板可直接复用，替换算子名称即可适配其他算子开发。