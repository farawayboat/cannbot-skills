# Ascend C Kernel 直调 CMakeLists.txt 配置指南

## 标准模板（Kernel 直调）

```cmake
cmake_minimum_required(VERSION 3.16)

find_package(ASC REQUIRED)

project(<operator_name> LANGUAGES ASC CXX)

add_executable(<operator_name>
    <operator_name>.asc
)

target_link_libraries(<operator_name> PRIVATE
    tiling_api
    register
    platform
    unified_dlog
    dl
    m
    graph_base
)

target_compile_options(<operator_name> PRIVATE
    $<$<COMPILE_LANGUAGE:ASC>:--npu-arch=dav-2201>
)
```

## 关键配置说明

### 1. 语言声明

**必须声明 `LANGUAGES ASC CXX`**：
```cmake
project(<operator_name> LANGUAGES ASC CXX)
```

**错误示例**：
```cmake
# ❌ 错误：缺少 ASC 语言声明
project(<operator_name> LANGUAGES CXX)
```

**后果**：CMake 无法确定链接语言，报错：
```
CMake Error: Cannot determine link language for target "xxx".
CMake Error: CMake can not determine linker language for target: xxx
```

### 2. NPU 架构配置

**不同平台的 `--npu-arch` 参数**：

| 平台 | npu-arch 参数 | 说明 |
|------|--------------|------|
| Atlas A2 训练/推理 | `dav-2201` | A2 服务器 |
| Atlas A3 训练/推理 | `dav-3101` | A3 服务器（暂未正式发布） |
| Ascend 950PR/950DT | `dav-c2201` | 950 服务器 |

**配置方式**：
```cmake
target_compile_options(<operator_name> PRIVATE
    $<$<COMPILE_LANGUAGE:ASC>:--npu-arch=dav-2201>
)
```

### 3. 必需链接库

**Kernel 直调场景必需的链接库**：
```cmake
target_link_libraries(<operator_name> PRIVATE
    tiling_api      # Tiling API 支持
    register        # 寄存器操作
    platform        # 平台相关
    unified_dlog    # 日志
    dl              # 动态链接
    m               # 数学库
    graph_base      # 图基础
)
```

### 4. 多文件编译

**如果 kernel 实现拆分到多个 .asc 文件**：
```cmake
add_executable(<operator_name>
    <operator_name>.asc
    <operator_name>_kernel.asc
    <operator_name>_tiling.asc
)
```

### 5. 包含头文件

**如果在 .asc 文件中 include 自定义头文件**：
```cmake
target_include_directories(<operator_name> PRIVATE
    ${CMAKE_CURRENT_SOURCE_DIR}
)
```

## 完整示例

### 单文件 Kernel

```cmake
cmake_minimum_required(VERSION 3.16)

find_package(ASC REQUIRED)

project(softmax_custom LANGUAGES ASC CXX)

add_executable(softmax_custom
    softmax_custom.asc
)

target_link_libraries(softmax_custom PRIVATE
    tiling_api
    register
    platform
    unified_dlog
    dl
    m
    graph_base
)

target_compile_options(softmax_custom PRIVATE
    $<$<COMPILE_LANGUAGE:ASC>:--npu-arch=dav-2201>
)
```

### 多文件 Kernel

```cmake
cmake_minimum_required(VERSION 3.16)

find_package(ASC REQUIRED)

project(add_custom LANGUAGES ASC CXX)

add_executable(add_custom
    add_custom.asc
    add_custom_kernel.asc
)

target_include_directories(add_custom PRIVATE
    ${CMAKE_CURRENT_SOURCE_DIR}
)

target_link_libraries(add_custom PRIVATE
    tiling_api
    register
    platform
    unified_dlog
    dl
    m
    graph_base
)

target_compile_options(add_custom PRIVATE
    $<$<COMPILE_LANGUAGE:ASC>:--npu-arch=dav-2201>
)
```

## 常见错误

### 错误1：缺少 ASC 语言声明

**错误信息**：
```
CMake Error: Cannot determine link language for target "xxx".
CMake Error: CMake can not determine linker language for target: xxx
```

**原因**：`project()` 中未声明 `LANGUAGES ASC`

**解决方案**：
```cmake
# ✅ 正确
project(softmax_custom LANGUAGES ASC CXX)

# ❌ 错误
project(softmax_custom LANGUAGES CXX)
```

### 错误2：npu-arch 配置错误

**错误信息**：
```
error: unknown target architecture 'xxx'
```

**原因**：`--npu-arch` 参数与实际硬件不匹配

**解决方案**：根据实际硬件平台选择正确的 `--npu-arch` 参数（参见上文表格）

### 错误3：缺少必需链接库

**错误信息**：
```
undefined reference to `AscendC::xxx'
```

**原因**：未链接必需的库

**解决方案**：确保链接所有必需库：
```cmake
target_link_libraries(<operator_name> PRIVATE
    tiling_api
    register
    platform
    unified_dlog
    dl
    m
    graph_base
)
```

### 错误4：头文件找不到

**错误信息**：
```
fatal error: xxx.h: No such file or directory
```

**原因**：未正确配置包含路径

**解决方案**：
```cmake
target_include_directories(<operator_name> PRIVATE
    ${CMAKE_CURRENT_SOURCE_DIR}
)
```

## 构建流程

### 标准构建命令

```bash
# 1. 创建构建目录
mkdir build && cd build

# 2. 配置 CMake
cmake ..

# 3. 编译
make

# 4. 运行
./<operator_name>
```

### 清理构建

```bash
cd build
rm -rf *
cmake ..
make
```

## 与官方示例的对应关系

本模板基于官方示例总结：
- `asc-devkit/examples/00_introduction/01_add/basic_api_memory_allocator_add/CMakeLists.txt`
- `asc-devkit/examples/03_libraries/02_activation/softmax/CMakeLists.txt`

**官方示例特点**：
- 使用 `find_package(ASC REQUIRED)` 自动查找 CANN
- 支持 `LANGUAGES ASC CXX` 双语言编译
- 自动配置 bisheng 编译器和 ld.lld 链接器
- 统一的链接库配置

## 环境要求

- **CMake 版本**：≥ 3.16
- **CANN 版本**：≥ 8.5.0（推荐 9.0.0）
- **编译器**：bisheng（CANN 自带）
- **链接器**：ld.lld（CANN 自带）
- **环境变量**：`ASCEND_HOME_PATH` 必须设置

## 参考文档

- [environment-setup.md](environment-setup.md) - 环境配置详细说明
- [workflow.md](workflow.md) - 完整开发工作流
