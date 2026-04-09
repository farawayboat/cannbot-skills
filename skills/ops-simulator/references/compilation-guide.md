# 编译配置详解

## 项目结构

标准算子仿真项目结构：

```
project_root/
├── add_custom.cpp               # kernel 侧算子实现
├── main.cpp                     # 算子调用程序
├── CMakeLists.txt               # 主 CMake 配置
└── cmake/
    └── npu_lib.cmake            # kernel 编译配置
```

---

## CMakeLists.txt 配置

### 基础模板

```cmake
cmake_minimum_required(VERSION 3.16)
project(Ascend_c)

# 设置目标芯片型号
set(SOC_VERSION "Ascend950" CACHE STRING "system on chip type")

# 设置 CANN 安装路径
set(ASCEND_CANN_PACKAGE_PATH $ENV{ASCEND_HOME_PATH}
    CACHE STRING "ASCEND CANN package installation directory"
)

# 设置构建类型
if(NOT CMAKE_BUILD_TYPE)
    set(CMAKE_BUILD_TYPE "Debug" CACHE STRING "Build type Release/Debug (default Debug)" FORCE)
endif()

# 收集 kernel 源文件
file(GLOB KERNEL_FILES ${CMAKE_CURRENT_SOURCE_DIR}/*.cpp)

# 包含 kernel 编译配置
include(cmake/npu_lib.cmake)

# 添加主程序
add_executable(ascendc_kernels_bbit ${CMAKE_CURRENT_SOURCE_DIR}/main.cpp)

# 编译选项
target_compile_options(ascendc_kernels_bbit PRIVATE
    -O2
    -std=c++17
    -D_GLIBCXX_USE_CXX11_ABI=0
    -Wall
    -Werror
)

# 链接库
target_link_libraries(ascendc_kernels_bbit PRIVATE
    host_intf_pub
    ascendc_kernels_npu
)
```

### 关键配置说明

| 配置项 | 说明 | 示例值 |
|--------|------|--------|
| `SOC_VERSION` | 目标芯片型号 | `Ascend950` |
| `ASCEND_CANN_PACKAGE_PATH` | CANN 安装路径 | `$ENV{ASCEND_HOME_PATH}` |
| `CMAKE_BUILD_TYPE` | 构建类型 | `Debug` / `Release` |

---

## npu_lib.cmake 配置

### 标准模板

```cmake
# 查找 ascendc_kernel_cmake 目录
if(EXISTS ${ASCEND_CANN_PACKAGE_PATH}/compiler/tikcpp/ascendc_kernel_cmake)
    set(ASCENDC_CMAKE_DIR ${ASCEND_CANN_PACKAGE_PATH}/compiler/tikcpp/ascendc_kernel_cmake)
elseif(EXISTS ${ASCEND_CANN_PACKAGE_PATH}/tools/tikcpp/ascendc_kernel_cmake)
    set(ASCENDC_CMAKE_DIR ${ASCEND_CANN_PACKAGE_PATH}/tools/tikcpp/ascendc_kernel_cmake)
else()
    message(FATAL_ERROR "ascendc_kernel_cmake does not exist, please check whether the cann package is installed")
endif()

# 包含 Ascend C 编译配置
include(${ASCENDC_CMAKE_DIR}/ascendc.cmake)

# 编译 kernel 库
ascendc_library(ascendc_kernels_${RUN_MODE} SHARED ${KERNEL_FILES})
```

### RUN_MODE 说明

`RUN_MODE` 变量由 `ascendc.cmake` 自动设置：

| RUN_MODE | 说明 |
|----------|------|
| `npu` | NPU 运行模式 |
| `cpu` | CPU 仿真模式 |

---

## 编译命令

### 标准编译流程

```bash
# 创建构建目录
mkdir -p build && cd build

# 配置项目
cmake ..

# 编译
make -j$(nproc)
```

### 编译输出

编译完成后，在 `build/` 目录生成：

```
build/
├── ascendc_kernels_bbit        # 可执行文件
└── lib/
    └── libascendc_kernels_npu.so   # kernel 动态库
```

### 设置库路径

```bash
export LD_LIBRARY_PATH=$(pwd)/lib:$LD_LIBRARY_PATH
```

---

## 常见编译问题

### 问题 1：找不到 CANN

**错误信息**：
```
CMake Error: Could not find ASCEND_CANN_PACKAGE_PATH
```

**解决方法**：
```bash
# 检查环境变量
echo $ASCEND_HOME_PATH

# 设置环境变量
export ASCEND_HOME_PATH=/path/to/cann
# 或在 cmake 命令中指定
cmake .. -DASCEND_CANN_PACKAGE_PATH=/path/to/cann
```

### 问题 2：链接错误

**错误信息**：
```
undefined reference to `ascendc_kernels_npu'
```

**解决方法**：
- 检查 `npu_lib.cmake` 是否正确包含
- 确保 `KERNEL_FILES` 变量正确设置
