# 算子开发流程数据流

> 各阶段输入输出文件说明

---

## 阶段表格

| 大阶段 | 子阶段 | 轨道 | 主要任务 | 输入文件 | 输出文件 | 输出位置 |
|--------|--------|------|----------|----------|----------|----------|
| **第一阶段：设计** | 1.1 开发准备 | - | 创建开发日志 | 用户描述 | DEVELOPMENT_LOG.md | `docs/` |
| | 1.2 需求分析 | - | 收集算子需求信息 | 用户描述 | REQUIREMENT_ANALYSIS.md | `docs/` |
| | 1.3 方案设计 | - | 制定技术方案 | REQUIREMENT_ANALYSIS.md | DETAILED_DESIGN.md | `docs/` |
| | 1.4 测试设计 | - | 设计测试用例 | DETAILED_DESIGN.md | TEST_DESIGN.md + 测试用例.csv | `docs/` |
| **第二阶段：开发** | 2.1 初始化 | - | 创建目录、移动文档 | 设计文档 | 符号链接、最终文档 | `{算子仓}/{子类别}/{算子名}/` |
| | Phase 1-3 | **轨道A** | 算子代码 + UT用例 | DETAILED_DESIGN.md + TEST_DESIGN.md | 算子代码 + UT测试代码 | `{算子名}/` |
| | Phase 1-3 | **轨道B** | ST用例开发 | TEST_DESIGN.md | ST测试代码 | `{算子名}/tests/st/` |
| **第三阶段：验收** | 3.1 精度验收 | - | 执行精度验证 | ST代码 + 测试用例 | ST测试报告 | `{算子名}/tests/st/` |
| | 3.2 性能验收 | - | 性能分析（可选） | 算子二进制 | 性能报告 | `{算子名}/tests/st/` |
| **第四阶段：上库** | 4.1 代码检视 | - | 代码规范检查 | 算子代码 + 设计文档 | 检视报告 | `review_result/` |
| | 4.2 开发总结 | - | 总结输出文档 | 所有文档 | README.md + DEVELOPMENT_LOG.md | `{算子名}/` |

---

## 测试用例分发

```
TEST_DESIGN.md
    │
    ├─→ L0 级别（门槛用例，≤50个）→ ST（核心功能直通）
    ├─→ L1 级别（功能/精度，500~700个）→ ST（BC组合测试）
    └─→ L2 级别（异常用例，≤50个）→ UT（异常拦截、Host逻辑验证）
```

---

## 文件路径速查表

| 阶段 | 文件类型 | 路径 |
|------|---------|------|
| **第一阶段** | 开发日志 | `docs/{算子名}_DEVELOPMENT_LOG.md` |
| | 需求文档 | `docs/{算子名}_REQUIREMENT_ANALYSIS.md` |
| | 设计文档 | `docs/{算子名}_DETAILED_DESIGN.md` |
| | 测试设计 | `docs/{算子名}_TEST_DESIGN.md` |
| | 测试用例表 | `docs/{算子名}-testcase-{时间戳}.csv` |
| **第二阶段后** | 算子代码 | `{算子仓}/{子类别}/{算子名}/` |
| | 设计文档（最终） | `{算子仓}/{子类别}/{算子名}/docs/` |
| | 开发日志（最终） | `{算子仓}/{子类别}/{算子名}/DEVELOPMENT_LOG.md` |
| | UT 代码 | `{算子仓}/{子类别}/{算子名}/tests/ut/` |
| | ST 代码 | `{算子仓}/{子类别}/{算子名}/tests/st/` |
| | 符号链接 | `docs/{算子名} -> {算子仓}/{子类别}/{算子名}` |

---

## 算子代码目录结构

```
{算子名}/
├── CMakeLists.txt
├── README.md
├── op_host/
│   ├── {算子名}_def.cpp
│   ├── {算子名}_infershape.cpp
│   └── {算子名}_tiling.cpp
├── op_kernel/
│   ├── {算子名}.cpp
│   ├── {算子名}.h
│   └── {算子名}_tiling_data.h
├── tests/
│   ├── ut/
│   └── st/
└── docs/
    ├── {算子名}_REQUIREMENT_ANALYSIS.md
    ├── {算子名}_DETAILED_DESIGN.md
    └── {算子名}_TEST_DESIGN.md
```

---

## 精度标准

| 数据类型 | diff_thd | pct_thd |
|----------|----------|---------|
| fp16 | 0.001 | 0.001 |
| fp32 | 0.0001 | 0.0001 |
| bf16 | 0.004 | 0.004 |
| int/uint | 0 | 0 |
