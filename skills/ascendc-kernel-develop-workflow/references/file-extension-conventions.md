# 文件扩展名约定

## Kernel 直调 vs 算子仓

| 开发模式 | 主入口文件 | 头文件 | 构建系统 | 适用场景 |
|---------|-----------|--------|---------|---------|
| **Kernel 直调** | `.asc` | `.h` | CMake + find_package(ASC) | 快速验证、原型开发、教学示例 |
| **算子仓（ops-*）** | `.cpp` | `.h` | CMake + 适配器 | 生产环境、框架集成、算子库 |

## Kernel 直调规范

### 必需文件

```
{operator}/
├── {operator}.asc              # 主入口（核函数定义）
├── {operator}_kernel.h         # Kernel类声明
├── {operator}_tiling.h         # Tiling数据结构
├── {operator}_tiling.cpp       # Host Tiling计算
├── {operator}_{branch}.h       # 分支实现（如 *_ar_fullload.h）
└── CMakeLists.txt              # 构建配置
```

### 主入口文件结构

```cpp
// {operator}.asc
#include "kernel_operator.h"
#include "{operator}_tiling.h"
#include "{operator}_kernel.h"
#include "{operator}_{branch}.h"

extern "C" __global__ __aicore__ void {operator}_custom(
    GM_ADDR x, GM_ADDR y, GM_ADDR tilingData)
{
    // 分支判断 + 调用对应Kernel
}
```

### 构建配置

```cmake
# CMakeLists.txt
cmake_minimum_required(VERSION 3.16)
find_package(ASC REQUIRED)
project({operator} LANGUAGES ASC CXX)

add_executable({operator}_test
    {operator}.asc          # ⚠️ 主入口必须是 .asc
    {operator}_tiling.cpp   # Host 代码用 .cpp
    main.cpp                # 测试代码用 .cpp
)

target_compile_options({operator}_test PRIVATE
    $<$<COMPILE_LANGUAGE:ASC>:--npu-arch=dav-2201>
    $<$<COMPILE_LANGUAGE:CXX>:-std=c++17 -O2>
)
```

### 禁止事项

- ❌ **不要使用 `.cpp` 作为主入口** - 会导致编译失败
- ❌ **不要合并多个 `.h` 到 `.asc`** - 通过 `#include` 引用
- ❌ **不要在 `.asc` 中写 Tiling 逻辑** - 放在 `.cpp` 中

## 算子仓规范

算子仓开发使用标准 C++ 扩展名（`.cpp` + `.h`），参见 `ascendc-operator-develop-workflow` 技能。

## 验证清单

创建文件后，检查：

- [ ] design.md §4.1 中列出的所有文件扩展名正确
- [ ] 主入口文件是 `.asc`（Kernel直调）
- [ ] 所有头文件使用 `.h` 扩展名
- [ ] 所有实现文件与 design.md §4.1 路径完全一致
- [ ] CMakeLists.txt 中主入口文件扩展名正确

## 常见错误

| 错误 | 表现 | 解决方案 |
|------|------|---------|
| 主入口用 `.cpp` | 编译失败：找不到 kernel_operator.h | 重命名为 `.asc` |
| 合并 `.h` 到 `.asc` | 代码混乱、难以维护 | 通过 `#include` 引用 |
| design.md 未列出文件 | 实现与设计不一致 | 更新 design.md §4.1 |
