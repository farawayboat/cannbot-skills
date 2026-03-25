# 自定义算子仓 UT 开发最佳实践

> **适用范围**：不属于标准算子仓（ops-math/ops-nn/ops-transformer/ops-cv）的自定义算子仓

---

## 一、UT 测试层级

| 层级 | 测试内容 | 运行环境 | 优先级 |
|------|---------|---------|--------|
| **op_host** | Tiling、InferShape | CPU | P0 必须 |
| **op_api** | 参数校验、异常处理 | CPU | P1 按需 |

---

## 二、UT 目录结构

```
${OP_NAME}/tests/ut/
├── CMakeLists.txt                 # 顶层 CMake
├── cmake/
│   └── BuildGoogleTest.cmake      # Google Test 编译配置
├── op_host/                       # op_host UT
│   ├── CMakeLists.txt
│   ├── framework/                 # op_host UT 框架
│   │   ├── CMakeLists.txt
│   │   └── test_op_host_main.cpp
│   ├── test_op_host_main.cpp
│   ├── test_${OP_NAME}_tiling.cpp
│   └── test_${OP_NAME}_infershape.cpp
└── op_api/                        # op_api UT
    ├── CMakeLists.txt
    ├── framework/                 # op_api UT 框架
    │   ├── CMakeLists.txt
    │   └── test_op_api_main.cpp
    └── test_aclnn_${OP_NAME}.cpp
```

---

## 三、op_host UT 开发

### CMakeLists.txt 配置

待补充

### InferShape 测试模板

待补充

### Tiling 测试模板

待补充

---

## 四、op_api UT 开发

### CMakeLists.txt 配置

待补充

---
