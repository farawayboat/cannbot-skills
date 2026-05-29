# AddCustom 算子

## 算子功能

逐元素加法（element-wise addition），支持 numpy 广播语义。对两个输入张量 `input1` 和 `input2` 中对应位置的元素执行加法运算，输出与广播后 shape 一致的张量。

**数学公式**：`output = input1 + input2`

**参考实现**：PyTorch `torch.add`

## 支持芯片

| 芯片 | SoC 版本 | 架构 |
|------|---------|------|
| Ascend 910B | ascend910b / ascend910_93 | DAV_2201 (arch22) |

## 支持数据类型

| 输入1 dtype | 输入2 dtype | 输出 dtype |
|------------|------------|-----------|
| float16    | float16    | float16   |
| bfloat16   | bfloat16   | bfloat16  |
| float32    | float32    | float32   |

> 两输入 dtype 必须一致，输出 dtype 与输入相同。

## 输入输出规格

### 输入

| 参数 | 类型 | dtype | shape | 说明 |
|------|------|-------|-------|------|
| input1 | const aclTensor\* | float16 / bfloat16 / float32 | 0-8 维，ND 布局 | 第一个输入张量 |
| input2 | const aclTensor\* | float16 / bfloat16 / float32 | 0-8 维，ND 布局 | 第二个输入张量 |

### 输出

| 参数 | 类型 | dtype | shape | 说明 |
|------|------|-------|-------|------|
| output | aclTensor\* | 与 input1 相同 | 广播后 shape，0-8 维 | 逐元素加法结果 |

### shape 规则

遵循 numpy 广播规则：
- 从最后一个维度开始对齐
- 维度为 1 的轴广播到目标大小
- 维度不相等且非 1 时报错 `shape_mismatch`

### 边界情况

| 场景 | 行为 |
|------|------|
| shape 完全相同（无广播） | 逐元素直接相加 |
| 广播：标量 + tensor | 标量广播到整个 tensor |
| 广播：[1, N] + [M, N] | 轴 0 广播 |
| 空 Tensor (shape 含 0) | 返回空 Tensor |
| rank=0 标量输入 | 标量加法 |
| 广播不合法 | 报错 `shape_mismatch` |

## 精度标准

| dtype | rtol | atol | 标准来源 |
|-------|------|------|---------|
| float16 | 1e-3 | 1e-3 | ops-precision-standard |
| bfloat16 | 1e-2 | 1e-2 | ops-precision-standard |
| float32 | 1e-4 | 1e-4 | ops-precision-standard |

## 调用方式

ACLNN 两段式接口调用：

```cpp
// 第一段：获取 workspace 大小
aclnnAddCustomGetWorkspaceSize(input1, input2, output, &workspaceSize, &executor);

// 分配 workspace
aclrtMalloc(&workspaceAddr, workspaceSize, ACL_MEM_MALLOC_HUGE_FIRST);

// 第二段：执行计算
aclnnAddCustom(workspaceAddr, workspaceSize, executor, stream);
```

## 快速示例

详细调用示例参见 [examples/test_aclnn_add_custom.cpp](examples/test_aclnn_add_custom.cpp)。

```cpp
#include "acl/acl.h"
#include "aclnn_add_custom.h"

// 准备数据
std::vector<int64_t> shape = {8};
auto input1 = aclCreateTensor(shape.data(), 1, ACL_FLOAT16, ...);
auto input2 = aclCreateTensor(shape.data(), 1, ACL_FLOAT16, ...);
auto output = aclCreateTensor(shape.data(), 1, ACL_FLOAT16, ...);

// 两段式调用
uint64_t workspaceSize;
aclOpExecutor* executor;
aclnnAddCustomGetWorkspaceSize(input1, input2, output, &workspaceSize, &executor);
void* workspaceAddr;
aclrtMalloc(&workspaceAddr, workspaceSize, ACL_MEM_MALLOC_HUGE_FIRST);
aclnnAddCustom(workspaceAddr, workspaceSize, executor, stream);
aclrtSynchronizeStream(stream);
```

## 目录结构

```
add_custom/
├── README.md                        # 算子说明文档（本文件）
├── CMakeLists.txt                   # 算子构建配置
├── build.sh                         # 构建脚本
├── examples/                        # 调用示例
│   ├── test_aclnn_add_custom.cpp    # ACLNN 调用示例
│   ├── CMakeLists.txt               # 示例构建配置
│   └── run.sh                       # 示例运行脚本
├── op_host/                         # Host 侧实现
│   ├── add_custom_def.cpp           # 算子原型注册
│   ├── add_custom_infershape.cpp    # Shape 推导
│   └── arch22/                      # Ascend910B (DAV_2201)
│       ├── add_custom_tiling.cpp    # Tiling 实现
│       └── add_custom_tiling.h      # Tiling 数据结构定义
├── op_kernel/                       # Kernel 侧实现
│   ├── add_custom_arch22.cpp        # Kernel 入口
│   └── arch22/
│       ├── add_custom.h             # Kernel 实现
│       ├── add_custom_tiling_key.h  # TilingKey 定义
│       └── add_custom_tiling_data.h # TilingData 定义
├── op_api/                          # ACLNN 接口层
│   ├── aclnn_add_custom.h/cpp       # ACLNN L2 接口
│   └── add_custom.h/cpp             # ACLNN L0 接口
├── op_graph/                        # 图模式适配
│   ├── add_custom_proto.h
│   └── add_custom_graph_infer.cpp
├── tests/                           # 测试代码
│   ├── ut/                          # 单元测试
│   └── st/                          # 系统测试
└── docs/                            # 文档
    ├── REQUIREMENTS.md              # 需求分析
    ├── DESIGN.md                    # 详细设计
    ├── aclnnAddCustom.md            # ACLNN 接口文档
    └── spec.yaml                    # L0 数学契约
```

## 编译与运行

### 环境要求

- CANN 9.0.0+
- CMake 3.16+
- G++ 支持 C++17

### 编译算子

```bash
# 编译指定 SoC
bash build.sh --soc=ascend910b -j8
```

编译产物位于 `build_out/` 目录。

### 调用示例

```bash
# 运行示例（需要 NPU）
bash build.sh --soc=ascend910b -e
```

或手动运行：

```bash
cd examples
bash run.sh
```

### 运行测试

```bash
# 运行 UT
bash build.sh -u

# 运行 ST（需要 NPU）
bash build.sh -s

# Mock 模式运行 ST（无需 NPU）
cd tests/st && bash run.sh --mock
```
