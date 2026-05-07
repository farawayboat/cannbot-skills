# cannsim-example 技能

快速执行 ACLNN API 测试用例的编译和 cannsim 性能仿真。

## 技能概述

本技能用于在无 NPU 硬件环境下，快速编译和执行 ACLNN API 测试用例的性能仿真。

**核心特性**：
- ✅ 独立编译测试用例（无需编译整个 ops-nn-t 工程）
- ✅ 在 `cannsim` 子目录集中管理所有产物
- ✅ 生成 Chrome Tracing 格式性能报告
- ✅ 提供 CMake 编译模板和快速脚本

## 目录结构

```
cannsim-example/
├── SKILL.md                    # 技能详细文档
├── README.md                   # 本文件
├── templates/
│   └── CMakeLists.txt.template # CMake 编译模板
└── scripts/
    ├── run_cannsim.sh          # 快速执行脚本
    └── install_cann.sh         # CANN 安装脚本
```

## 快速开始

### 1. 创建工作目录

```bash
cd /path/to/operator/examples
mkdir -p cannsim
```

### 2. 复制编译模板

```bash
cp /path/to/cannsim-example/templates/CMakeLists.txt.template \
   cannsim/CMakeLists.txt

# 替换 {OP_NAME} 为实际算子名称
sed -i 's/{OP_NAME}/softmax_v2/g' cannsim/CMakeLists.txt
```

### 3. 编译

```bash
cd cannsim
cmake -B . -S .
make -j
```

### 4. 执行仿真

```bash
cannsim record ./test_aclnn_softmax_v2 \
    -s Ascend950 \
    -o ./cannsim_output \
    --gen-report
```

### 5. 查看报告

```bash
# Chrome 浏览器查看
google-chrome cannsim_output/cannsim_*/report/trace_core0.json
```

## 目录结构说明

执行完成后，examples 目录结构：

```
examples/
├── test_aclnn_xxx.cpp      # 源码（原有）
└── cannsim/                # 工作目录（新建）
    ├── CMakeLists.txt      # 编译配置
    ├── test_aclnn_xxx      # 可执行文件
    ├── .gitignore          # 忽略文件
    └── cannsim_output/     # 仿真输出
        └── cannsim_*/
            └── report/
                └── trace_core0.json
```

## 已验证的算子

- ✅ softmax_v2
- ✅ swi_glu

## 相关技能

- `ops-simulator`: NPU 仿真器通用工具手册
- `ascendc-env-check`: 环境检查技能
- `ops-profiling`: NPU 性能采集与分析

## 参考文档

详细使用说明请查看 [SKILL.md](SKILL.md)
