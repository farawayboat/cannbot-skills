# UT 目录结构通用模式

> 各仓库适配器中记录的是特有模式，以下为通用模式说明。

---

## 标准目录结构

```
<repo>/<category>/<op>/tests/ut/
├── CMakeLists.txt              # 顶层 CMake 配置
├── op_api/                     # [P1] API 层（按需创建）
│   ├── CMakeLists.txt
│   └── test_aclnn_<op>.cpp
├── op_host/                    # [P0] Host 层（优先创建）
│   ├── CMakeLists.txt
│   ├── test_<op>_tiling.cpp
│   ├── test_<op>_infershape.cpp
│   ├── arch32/                 # 芯片架构目录（部分算子）
│   │   └── test_<op>.cpp
│   ├── arch35/                 # 芯片架构目录（部分算子）
│   │   └── test_<op>.cpp
│   └── op_api/                 # API 层嵌套（部分算子）
│       ├── CMakeLists.txt
│       └── test_aclnn_<op>.cpp
├── op_kernel/                  # [P2] AscendC Kernel（与 op_kernel_aicpu 互斥）
│   ├── CMakeLists.txt
│   ├── test_<op>.cpp
│   ├── <op>_tiling_def.h       # Tiling 定义头文件（部分算子）
│   └── <op>_data/              # 测试数据目录（部分算子）
├── op_kernel_aicpu/            # [P2] AICPU Kernel（与 op_kernel 互斥）
│   ├── CMakeLists.txt
│   ├── test_<op>.cpp
│   └── data/                   # 测试数据目录（可选）
├── op_tiling/                  # [特殊] 独立 Tiling 层（复杂算子专用）
│   ├── CMakeLists.txt
│   └── test_<op>_tiling.cpp
├── op_graph/                   # [P3] Graph 层（部分仓库支持）
│   ├── CMakeLists.txt
│   └── test_<op>.cpp
└── graph_plugin/               # [P3] Graph 插件层（部分算子）
    └── fusion_pass/
```

---

## 层级互斥关系

| 关系 | 说明 |
|------|------|
| op_kernel ⟷ op_kernel_aicpu | 互斥，同一算子只存在一种 |
| op_graph ⟷ graph_plugin | 不同仓库的 Graph 层实现方式 |

---

## CMakeLists.txt 通用模板

### 顶层 CMakeLists.txt

```cmake
# 根据需要启用子目录
file(GLOB CURRENT_DIRS RELATIVE ${CMAKE_CURRENT_SOURCE_DIR} ${CMAKE_CURRENT_SOURCE_DIR}/*)
foreach(SUB_DIR ${CURRENT_DIRS})
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/${SUB_DIR}/CMakeLists.txt")
        add_subdirectory(${SUB_DIR})
    endif()
endforeach()
```

### op_api CMakeLists.txt

```cmake
if(UT_TEST_ALL OR OP_API_UT)
    add_modules_ut_sources(UT_NAME ${OP_API_MODULE_NAME} MODE PRIVATE DIR ${CMAKE_CURRENT_SOURCE_DIR})
endif()
```

### op_host CMakeLists.txt

```cmake
if(UT_TEST_ALL OR OP_HOST_UT)
    add_modules_ut_sources(UT_NAME ${OP_INFERSHAPE_MODULE_NAME} MODE PRIVATE DIR ${CMAKE_CURRENT_SOURCE_DIR})
    add_modules_ut_sources(UT_NAME ${OP_TILING_MODULE_NAME} MODE PRIVATE DIR ${CMAKE_CURRENT_SOURCE_DIR})
endif()

# 子目录（如 arch35）
file(GLOB CURRENT_DIRS RELATIVE ${CMAKE_CURRENT_SOURCE_DIR} ${CMAKE_CURRENT_SOURCE_DIR}/*)
foreach(SUB_DIR ${CURRENT_DIRS})
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/${SUB_DIR}/CMakeLists.txt")
        add_subdirectory(${SUB_DIR})
    endif()
endforeach()
```

### op_kernel CMakeLists.txt

```cmake
if (UT_TEST_ALL OR OP_KERNEL_UT)
    set(<op>_tiling_files
        ${CMAKE_CURRENT_SOURCE_DIR}/../../../op_host/<op>_tiling.cpp
    )
    AddOpTestCase(<op> "ascend910b" "-DDTYPE_X=float" "${<op>_tiling_files}")
endif()
```

### op_kernel_aicpu CMakeLists.txt

```cmake
if(UT_TEST_ALL OR OP_KERNEL_AICPU_UT)
    add_modules_ut_sources(UT_NAME ${OP_KERNEL_AICPU_MODULE_NAME} MODE PRIVATE DIR ${CMAKE_CURRENT_SOURCE_DIR})
endif()
```

---

## 编译命令通用模式

> 仓库特有命令见各仓库适配器

```bash
# 编译并运行所有 UT
bash build.sh -u

# 编译指定 SoC 的 UT
bash build.sh -u --soc=<soc_version>

# 编译指定算子的 UT
bash build.sh -u --soc=<soc_version> --ops=<op_name>

# 按层测试
bash build.sh --ophost_test --soc=<soc> --ops=<op>
bash build.sh --opapi_test --soc=<soc> --ops=<op>
bash build.sh --opkernel_test --soc=<soc> --ops=<op>
```

---

## 覆盖率路径通用模式

```bash
cd <repo>/build/tests/ut/cov_report/cpp_utest
lcov --extract ops.info_filtered \
    "*/<category>/<op>/op_api/*" \
    "*/<category>/<op>/op_host/*" \
    "*/<category>/<op>/op_kernel/*" \
    "*/<category>/<op>/op_kernel_aicpu/*" \
    "*/<category>/<op>/op_tiling/*" \
    "*/<category>/<op>/op_graph/*" \
    "*/<category>/<op>/graph_plugin/*" \
    -o /tmp/<op>_cov.info
lcov --summary /tmp/<op>_cov.info
```

> **注意**：根据算子实际支持的层级选择对应的路径，不需要的层级可以省略。