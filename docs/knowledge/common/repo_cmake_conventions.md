# Repo CMakeLists 约定

不同 ops-* 仓库使用不同的 CMakeLists.txt 格式。Implementer 和 Skeleton 生成器必须使用正确的仓库风格。

<!-- @agents: impl,comp,val @topic: cmake @platform: all -->
<!-- @keywords: CMakeLists, 仓库风格, ops-math, ops-nn, ops-transformer, ops-cv, add_all_modules_sources, add_subdirectory, 决策树 -->
## 1. 仓库风格决策树

```
spec.json.repo 是什么？
├── "ops-math"  → 使用 add_all_modules_sources() 宏（见 §2）
├── "ops-nn"    → 使用 add_subdirectory() 动态发现模式（见 §3）
├── "ops-transformer" → 使用 add_subdirectory() 动态发现模式（见 §3）
└── "ops-cv"    → 使用 add_subdirectory() 动态发现模式（见 §3）
```

**核心区别**：
- **ops-math**：在算子级 CMakeLists.txt 中直接调用 `add_all_modules_sources()` 宏，显式声明 OPTYPE/ACLNNTYPE/COMPUTE_UNIT/TILING_DIR
- **ops-nn / ops-transformer / ops-cv**：在算子级 CMakeLists.txt 中用 `add_subdirectory()` 循环遍历子目录（op_host、op_kernel 等），op_host 子目录有自己的 CMakeLists 调用 `add_modules_sources()`

<!-- @keywords: ops-math, add_all_modules_sources, OPTYPE, ACLNNTYPE, COMPUTE_UNIT, TILING_DIR, arch35, pipeline, 双平台, SUPPORT_COMPUTE_UNIT -->
## 2. ops-math 风格（add_all_modules_sources）

### 2.1 算子级 CMakeLists.txt 模板

```cmake
# ops-math/<category>/<op_name>/CMakeLists.txt
set(SUPPORT_COMPUTE_UNIT "ascend950")
set(SUPPORT_TILING_DIR "arch35")

add_all_modules_sources(
    OPTYPE <op_name>
    ACLNNTYPE aclnn
    COMPUTE_UNIT ${SUPPORT_COMPUTE_UNIT}
    TILING_DIR ${SUPPORT_TILING_DIR}
)
```

### 2.2 双平台变体

```cmake
set(SUPPORT_COMPUTE_UNIT "ascend950" "ascend910b")
set(SUPPORT_TILING_DIR "arch35" "pipeline")

add_all_modules_sources(
    OPTYPE <op_name>
    ACLNNTYPE aclnn
    COMPUTE_UNIT ${SUPPORT_COMPUTE_UNIT}
    TILING_DIR ${SUPPORT_TILING_DIR}
)
```

### 2.3 参数说明

| 参数 | 说明 | 约束 |
|------|------|------|
| `OPTYPE` | 算子类型名（PascalCase） | 必须与 `_def.cpp` 中的 `OP_TYPE(Xxx)` 一致 |
| `ACLNNTYPE` | aclnn 接口类型 | 通常为 `aclnn`（自动生成 aclnn 接口）|
| `COMPUTE_UNIT` | 目标平台列表 | 必须与 `_def.cpp` 中 `AddConfig` 列出的平台一致 |
| `TILING_DIR` | Tiling 代码目录映射 | ascend950→`arch35`，ascend910b→`pipeline` |
| `DISABLE_IN_OPP` | 是否禁用 OPP 注册 | 可选，默认不禁用 |
| `DEPENDENCIES` | 依赖的其他算子 | 可选，多算子共享 tiling 时使用 |

### 2.4 TILING_DIR 与平台对应关系

| 平台 | TILING_DIR | Host Tiling 代码位置 | Kernel 代码位置 |
|------|-----------|---------------------|----------------|
| ascend950 | `arch35` | `op_host/arch35/` | `op_kernel/arch35/` |
| ascend910b | `pipeline` | `op_host/pipeline/` | `op_kernel/` (根目录) |

<!-- @keywords: ops-nn, ops-transformer, ops-cv, add_subdirectory, op_host, add_modules_sources, GLOB, CMakeLists子目录, 动态发现 -->
## 3. ops-nn / ops-transformer / ops-cv 风格（add_subdirectory）

### 3.1 算子级 CMakeLists.txt 模板

```cmake
# ops-nn/<category>/<op_name>/CMakeLists.txt
file(GLOB CURRENT_DIRS RELATIVE ${CMAKE_CURRENT_SOURCE_DIR} ${CMAKE_CURRENT_SOURCE_DIR}/*)
if(NOT ENABLE_TEST AND NOT BENCHMARK)
    list(REMOVE_ITEM CURRENT_DIRS tests)
endif()
foreach(SUB_DIR ${CURRENT_DIRS})
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/${SUB_DIR}/CMakeLists.txt")
        add_subdirectory(${SUB_DIR})
    endif()
endforeach()
```

### 3.2 op_host 子目录的 CMakeLists.txt

ops-nn 和 ops-transformer 的实际编译注册在 `op_host/CMakeLists.txt` 中：

```cmake
# ops-nn/<category>/<op_name>/op_host/CMakeLists.txt
add_modules_sources(
    OPTYPE <OpName>
    ACLNNTYPE aclnn
    COMPUTE_UNIT "ascend950"
    TILING_DIR "arch35"
)
```

### 3.3 关键区别

| 特性 | ops-math | ops-nn / ops-transformer / ops-cv |
|------|---------|-----------------------------------|
| CMakeLists 位置 | 算子根目录 | 算子根目录 + op_host 子目录 |
| 编译注册函数 | `add_all_modules_sources()` | 根目录用 `add_subdirectory()` 循环，op_host 用 `add_modules_sources()` |
| 函数类型 | MACRO | ops-nn: FUNCTION，ops-transformer: MACRO |
| 额外参数 | 无 | ops-nn 支持 `DIR`、`ACLNN_EXTRA_VERSION` |
| op_host 是否有独立 CMakeLists | 通常没有 | 是，必须有 |

<!-- @keywords: 常见错误, 错误用法, OPTYPE大小写, COMPUTE_UNIT缺失, CMakeLists被覆盖, generate_skeleton, 风格混用 -->
## 4. 常见错误

### 4.1 ops-nn 中误用 ops-math 风格

```cmake
# ❌ 错误：在 ops-nn 算子根目录使用 add_all_modules_sources
add_all_modules_sources(
    OPTYPE MyOp
    ACLNNTYPE aclnn
    COMPUTE_UNIT "ascend950"
)

# ✅ 正确：ops-nn 根目录用 add_subdirectory 循环
file(GLOB CURRENT_DIRS RELATIVE ${CMAKE_CURRENT_SOURCE_DIR} ${CMAKE_CURRENT_SOURCE_DIR}/*)
# ... (见 §3.1 模板)
```

### 4.2 ops-math 中缺少 COMPUTE_UNIT

```cmake
# ❌ 错误：遗漏 COMPUTE_UNIT 导致不编译
add_all_modules_sources(
    OPTYPE MyOp
    ACLNNTYPE aclnn
)

# ✅ 正确：必须显式列出目标平台
set(SUPPORT_COMPUTE_UNIT "ascend950")
add_all_modules_sources(
    OPTYPE MyOp
    ACLNNTYPE aclnn
    COMPUTE_UNIT ${SUPPORT_COMPUTE_UNIT}
    TILING_DIR "arch35"
)
```

### 4.3 OPTYPE 大小写不匹配

```cmake
# _def.cpp 中的声明
OP_TYPE(BiasAddGrad)

# ❌ 错误：CMakeLists 中用了不同的大小写
add_all_modules_sources(OPTYPE bias_add_grad ...)  # snake_case 不匹配

# ✅ 正确：必须与 _def.cpp 中 OP_TYPE() 一致
add_all_modules_sources(OPTYPE BiasAddGrad ...)
```

### 4.4 Skeleton 生成的 CMakeLists 被覆盖

**这是最常见的编译失败根因之一。**

Skeleton 生成器 (`generate_skeleton.py`) 已经根据 spec.json 中的 repo 类型生成了正确格式的 CMakeLists.txt。Implementer **不应该修改或覆盖**它。

如果 Implementer 发现 CMakeLists 有问题（如 dtype 列表不全），应该：
1. 修改 `_def.cpp` 和 `_binary.json` 来补全
2. **不要**重写 CMakeLists.txt 的基本结构

<!-- @keywords: 速查表, 添加平台, 添加OPTYPE, aclnn_exclude, DEPENDENCIES, 操作指南 -->
## 5. 速查表

| 我要做什么？ | ops-math | ops-nn/transformer/cv |
|-------------|---------|----------------------|
| 添加新平台支持 | 在 `SUPPORT_COMPUTE_UNIT` 列表中添加 | 在 `op_host/CMakeLists.txt` 的 `COMPUTE_UNIT` 中添加 |
| 添加新 OPTYPE | 在 `OPTYPE` 列表中添加 | 在 `op_host/CMakeLists.txt` 的 `OPTYPE` 中添加 |
| 禁用 aclnn 自动生成 | 使用 `ACLNNTYPE aclnn_exclude` | 使用 `ACLNNTYPE aclnn_exclude` |
| 添加算子依赖 | 使用 `DEPENDENCIES dep_op` | 使用 `DEPENDENCIES dep_op` |
