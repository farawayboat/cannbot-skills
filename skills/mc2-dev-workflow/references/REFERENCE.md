# MC2 算子开发参考文档

> **唯一信息源**：本文档是 MC2 算子开发的唯一参考，所有 stage skill 和 agent 都引用本文档。

## 0. 官方文档引用

> **重要**：详细开发流程、概念解释、API 参考请查阅以下官方文档。

| 文档 | 路径 | 用途 |
|------|------|------|
| **AI Core 算子开发指南** | `docs/zh/develop/aicore_develop_guide.md` | 单算子开发完整流程 |
| **图模式适配指南** | `docs/zh/develop/graph_develop_guide.md` | 图模式交付件 |
| build 参数说明 | `docs/zh/context/build.md` | build.sh 参数详解 |
| 项目目录结构 | `docs/zh/context/dir_structure.md` | 完整目录层级说明 |
| 两段式接口 | `docs/zh/context/两段式接口.md` | aclnn 两段式接口说明 |
| 基本概念 | `docs/zh/context/基本概念.md` | 数据结构、类型、格式等 |
| 环境部署 | `docs/zh/context/quick_install.md` | CANN 环境搭建 |
| 算子调用 | `docs/zh/invocation/op_invocation.md` | 算子调用方式 |

---

## 1. 目录结构

> **参考官方文档**：`docs/zh/develop/aicore_develop_guide.md`「工程创建」章节

### 1.1 AI Core 单算子（aclnn 调用）

> 适用于：只通过 aclnn 接口调用，不需要图模式
> **参考**：`docs/zh/develop/aicore_develop_guide.md`「工程创建」章节

```
mc2/<op_name>/
├── CMakeLists.txt                      # 算子 cmakelist 入口
├── README.md                           # 算子介绍文档
├── docs/
│   └── aclnn<OpClass>.md               # aclnn 接口文档
├── examples/
│   └── test_aclnn_<op_name>.cpp        # aclnn 调用示例
├── op_host/                            # Host 侧实现
│   ├── CMakeLists.txt
│   ├── <op_name>_def.cpp               # 算子信息库（输入输出、数据类型、属性）
│   └── <op_name>_tiling.cpp            # Tiling 实现
├── op_kernel/                          # Device 侧 Kernel 实现
│   ├── <op_name>.h                     # Kernel 类定义
│   ├── <op_name>.cpp                   # Kernel 入口（核函数）
│   ├── <op_name>_tiling_data.h         # TilingData 结构体
│   └── <op_name>_tiling_key.h          # TilingKey 定义
└── tests/
    ├── CMakeLists.txt
    └── ut/
```

### 1.2 Graph 图模式（需要入图）

> 适用于：需要图模式调用，参考 `docs/zh/develop/graph_develop_guide.md`

在单算子基础上，**额外需要**：

```
mc2/<op_name>/
├── op_host/
│   └── <op_name>_infershape.cpp        # Shape 推导（图模式必需）
├── op_graph/                           # 图融合相关实现
│   ├── CMakeLists.txt
│   ├── <op_name>_graph_infer.cpp       # DataType 推导
│   └── <op_name>_proto.h               # 算子原型定义（REG_OP）
└── ...
```
mc2/<op_name>/
├── CMakeLists.txt                      # 算子 cmakelist 入口
├── README.md                           # 算子介绍文档
├── docs/
│   └── aclnn<OpClass>.md               # aclnn 接口文档
├── examples/
│   └── test_aclnn_<op_name>.cpp        # aclnn 调用示例
├── op_host/                            # Host 侧实现
│   ├── CMakeLists.txt
│   ├── <op_name>_def.cpp               # 算子信息库（输入输出、数据类型、属性）
│   ├── <op_name>_infershape.cpp        # Shape 推导（可选）
│   └── <op_name>_tiling.cpp            # Tiling 实现
├── op_kernel/                          # Device 侧 Kernel 实现
│   ├── <op_name>.h                     # Kernel 类定义
│   ├── <op_name>.cpp                   # Kernel 入口（核函数）
│   ├── <op_name>_tiling_data.h         # TilingData 结构体
│   └── <op_name>_tiling_key.h          # TilingKey 定义
└── tests/
    ├── CMakeLists.txt
    └── ut/
        └── op_host/
            └── test_<op_name>_tiling.cpp
```

### 1.2 Graph 图模式（需要入图）

> 适用于：需要图模式调用，参考 `docs/zh/develop/graph_develop_guide.md`

在单算子基础上，**额外需要**：

```
mc2/<op_name>/
├── op_host/
│   └── <op_name>_infershape.cpp        # Shape 推导（图模式必需）
├── op_graph/                           # 图融合相关实现
│   ├── CMakeLists.txt
│   ├── <op_name>_graph_infer.cpp       # DataType 推导
│   └── <op_name>_proto.h               # 算子原型定义（REG_OP）
└── ...
```

### 1.3 完整模式（aclnn + 图模式）

> 适用于：同时支持 aclnn 和图模式调用

```
mc2/<op_name>/
├── CMakeLists.txt
├── README.md
├── docs/
│   └── aclnn<OpClass>.md
├── examples/
│   └── test_aclnn_<op_name>.cpp
├── op_host/
│   ├── CMakeLists.txt
│   ├── <op_name>_def.cpp
│   ├── <op_name>_infershape.cpp
│   └── <op_name>_tiling.cpp
├── op_graph/                           # 图模式
│   ├── CMakeLists.txt
│   ├── <op_name>_graph_infer.cpp
│   └── <op_name>_proto.h
├── op_kernel/
│   ├── <op_name>.h
│   ├── <op_name>.cpp
│   ├── <op_name>_tiling_data.h
│   ├── <op_name>_tiling_key.h
│   ├── arch32/                         # A2 架构（可选）
│   └── arch35/                         # A3/A5 架构（可选）
└── tests/
    ├── CMakeLists.txt
    └── ut/
```

---

## 2. 命名规范

> **参考官方文档**：`docs/zh/develop/aicore_develop_guide.md`「工程创建」章节

| 类型 | 格式 | 示例 |
|------|------|------|
| 目录名 | snake_case | `my_new_operator` |
| 文件名 | snake_case | `my_new_operator.cpp` |
| 类名 | PascalCase | `MyNewOperator` |
| 宏定义 | UPPER_SNAKE_CASE | `MY_NEW_OPERATOR` |
| 通信域属性 | `group_<domain>` | `group_ep`, `group_tp` |

### ACLNN API 命名
- 头文件：`aclnn_<op_name>.h`
- 实现文件：`aclnn_<op_name>.cpp`
- GetWorkspaceSize：`aclnn<ClassName>GetWorkspaceSize`
- 执行函数：`aclnn<ClassName>`

---

## 3. 交付件清单

> **参考官方文档**：`docs/zh/develop/aicore_develop_guide.md`

### 3.1 算子定义（Stage 1）
| 文件 | 说明 |
|------|------|
| `README.md` | 算子功能说明 |
| `<op_name>_def.cpp` | 算子信息库（输入输出、属性、SOC 配置） |

### 3.2 Tiling 实现（Stage 3）
| 文件 | 位置 | 说明 |
|------|------|------|
| `<op_name>_tiling.cpp` | `op_host/` | Tiling 主逻辑 |
| `<op_name>_tiling_data.h` | `op_kernel/` | TilingData 结构体 |
| `<op_name>_tiling_key.h` | `op_kernel/` | TilingKey 定义 |

### 3.3 Kernel 实现（Stage 4）
| 文件 | 说明 |
|------|------|
| `<op_name>.h` | Kernel 类定义（Init/Process/CopyIn/Compute/CopyOut） |
| `<op_name>.cpp` | 核函数入口（`__global__ __aicore__`） |

### 3.4 aclnn 适配（Stage 2）
| 文件 | 说明 |
|------|------|
| `aclnn_<op_name>.h` | 两段式接口声明 |
| `aclnn_<op_name>.cpp` | 接口实现（参数校验 + 调用） |
| `test_aclnn_<op_name>.cpp` | 调用示例 |

### 3.5 图模式适配（可选）
| 文件 | 说明 |
|------|------|
| `<op_name>_infershape.cpp` | Shape 推导 |
| `<op_name>_graph_infer.cpp` | DataType 推导 |
| `<op_name>_proto.h` | 算子原型（REG_OP） |

---

## 4. Tiling 固化规则（Stage 3）

> **详细实现参考**：`docs/zh/develop/aicore_develop_guide.md`「Tiling实现」章节

### 标准流程
```cpp
static ge::graphStatus <OpClass>TilingFunc(gert::TilingContext* context) {
    // 1. 获取平台信息
    uint64_t ubSize;
    int64_t coreNum;
    OP_CHECK_IF(GetPlatformInfo(context, ubSize, coreNum) != ge::GRAPH_SUCCESS, ...);

    // 2. 获取 shape、属性信息
    auto inputX = context->GetInputShape(0);
    auto inputShapeX = EnsureNotScalar(inputX->GetStorageShape());
    // ...

    // 3. 设置 workspace
    size_t* ws = context->GetWorkspaceSizes(1);
    ws[0] = WS_SYS_SIZE;

    // 4. 设置 TilingData
    <OpClass>TilingData* tiling = context->GetTilingData<<OpClass>TilingData>();
    tiling->field1 = value1;
    tiling->field2 = value2;

    // 5. 设置 BlockDim
    context->SetBlockDim(coreNum);

    // 6. 设置 TilingKey（区分不同实现分支）
    uint64_t tilingKey = GET_TPL_TILING_KEY(...);
    context->SetTilingKey(tilingKey);

    return ge::GRAPH_SUCCESS;
}

// 注册
IMPL_OP_OPTILING(<OpClass>).Tiling(<OpClass>TilingFunc).TilingParse<CompileInfo>(TilingParse);
```

---

## 5. 分阶段输入模板

### Stage 1 输入
| 字段 | 必填 | 示例 |
|------|------|------|
| `op_name` | 是 | `my_new_operator` |
| `OpClass` | 是 | `MyNewOperator` |
| `input_desc` | 是 | `x1: [batch, hidden] float32` |
| `output_desc` | 是 | `y: [batch, hidden] float32` |
| `attrs_desc` | 否 | `scale: float` |
| `need_graph` | 否 | `false`（是否需要图模式，保留 op_graph 目录） |
| `need_arch_split` | 否 | `false`（是否需要架构特定实现，保留 arch32/arch35 目录） |

### Stage 2 输入
| 字段 | 必填 | 示例 |
|------|------|------|
| `op_name` | 是 | `my_new_operator` |
| `OpClass` | 是 | `MyNewOperator` |
| `input_params` | 是 | `const aclTensor* x1, const aclTensor* x2` |
| `output_params` | 是 | `aclTensor* y` |

### Stage 3 输入
| 字段 | 必填 | 示例 |
|------|------|------|
| `op_name` | 是 | `my_new_operator` |
| `OpClass` | 是 | `MyNewOperator` |
| `tilingdata_fields` | 是 | `["totalLength", "tileNum"]` |
| `tilingkey_values` | 是 | `["ELEMENTWISE_TPL_SCH_MODE_0"]` |

### Stage 4 输入
| 字段 | 必填 | 示例 |
|------|------|------|
| `op_name` | 是 | `my_new_operator` |
| `OpClass` | 是 | `MyNewOperator` |
| `algorithm_desc` | 是 | `y = x1 + x2` |
| `dtype_support` | 是 | `float32, int32` |

---

## 6. 构建命令

> **详细参数说明**：`docs/zh/context/build.md`

```bash
# 环境准备（根据实际安装路径调整）
source ${ASCEND_HOME_PATH}/bin/setenv.bash
# 或
source /usr/local/Ascend/ascend-toolkit/latest/bin/setenv.bash

# 创建算子目录（官方推荐）
bash build.sh --genop=<op_class>/<op_name>

# 编译完整包
bash build.sh --pkg --soc=<soc_version> --ops=<op_name> -j8

# 仅编译 op_host
bash build.sh --ophost --soc=<soc_version> --ops=<op_name> -j8

# 运行示例
bash build.sh --run_example <op_name> eager cust --vendor_name=custom

# 运行 UT
bash build.sh -u
```

---

## 7. 自查清单

### 目录结构
- [ ] 符合官方规范（参考 `docs/zh/context/dir_structure.md`）
- [ ] 所有必需文件已创建

### 算子定义
- [ ] `<op_name>_def.cpp`：输入输出定义完整
- [ ] `<op_name>_def.cpp`：SOC 配置正确

### Tiling
- [ ] `<op_name>_tiling.cpp`：标准流程完整
- [ ] `<op_name>_tiling_data.h`：结构体定义正确
- [ ] `<op_name>_tiling_key.h`：TilingKey 定义正确

### Kernel
- [ ] `<op_name>.h`：Init/Process/CopyIn/Compute/CopyOut 完整
- [ ] `<op_name>.cpp`：核函数入口正确

### 图模式（如适用）
- [ ] `<op_name>_infershape.cpp`：Shape 推导正确
- [ ] `<op_name>_graph_infer.cpp`：DataType 推导正确
- [ ] `<op_name>_proto.h`：算子原型定义正确

---

## 8. PR 准备

### PR 描述必须包含
- [ ] 变更说明（算子功能、输入输出）
- [ ] 变更文件清单
- [ ] 设备验证命令（供 reviewer 使用）

### 设备验证命令
```bash
# 构建
bash build.sh --pkg --soc=ascend910b --ops=<op_name> -j16

# 运行示例
bash build.sh --run_example <op_name> eager cust --vendor_name=custom

# 运行 UT
bash build.sh -u
```
