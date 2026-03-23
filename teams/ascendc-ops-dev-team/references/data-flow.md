# 算子开发流程数据流

> 各阶段输入输出文件说明

---

## 阶段表格

**轨道代号**：A1-Main (主线代码) | A1-P (穿刺验证) | A2 (UT开发) | B (ST用例)

| 大阶段 | 子阶段 | 轨道 | 主要任务 | 输入文件 | 输出文件 | 输出位置 |
|--------|--------|------|----------|----------|----------|----------|
| **第一阶段：设计** | 1.1 开发准备 | - | 创建开发日志 | 用户描述 | DEVELOPMENT_LOG.md | `ops/{operator_name}/docs/` |
| | 1.2 需求分析 | - | 收集算子需求信息 | 用户描述 | REQUIREMENT_ANALYSIS.md | `ops/{operator_name}/docs/` |
| | 1.3 方案设计 | - | 制定技术方案 | REQUIREMENT_ANALYSIS.md | DETAILED_DESIGN.md | `ops/{operator_name}/docs/` |
| | 1.4 测试设计 | - | 设计测试用例 | DETAILED_DESIGN.md | TEST_DESIGN.md | `ops/{operator_name}/docs/` |
| | | | | | 测试用例.csv + 覆盖度报告 | `ops/{operator_name}/tests/st/testcases/` |
| **第二阶段：开发** | 2.1 初始化 | - | 创建目录 | - | - | `ops/{operator_name}/` |
| | Phase 1-3 | **A1-Main** | 主线代码开发 | DETAILED_DESIGN.md | 算子代码 | `ops/{operator_name}/` |
| | Phase 1-2 | **A1-P** | 穿刺验证 | DETAILED_DESIGN.md | 穿刺工程 + RESULT.md | `ops/{operator_name}/probe/` |
| | Phase 1-3 | **A2** | UT用例开发 | TEST_DESIGN.md | UT测试代码 | `ops/{operator_name}/tests/ut/` |
| | Phase 1-3 | **B** | ST用例开发 | TEST_DESIGN.md | ST测试代码 | `ops/{operator_name}/tests/st/` |
| **第二阶段：开发** | 汇合验证 | - | 开发联调 | UT + ST代码 | iter{N}_integration_report.md | `ops/{operator_name}/tests/reports/` |
| | 测试工程师验收 | - | 迭代验收 | 汇合验证报告 | iter{N}_acceptance_report.md | `ops/{operator_name}/tests/reports/` |
| **第三阶段：验收** | 3.1 精度验收 | - | 执行精度验证 | ST代码 + 测试用例 | final_precision_report.md | `ops/{operator_name}/docs/` |
| | 3.2 性能验收 | - | 性能分析（可选） | 算子二进制 | final_performance_report.md | `ops/{operator_name}/docs/` |
| **第四阶段：上库** | 4.1 代码检视 | - | 代码规范检查 | 算子代码 + 设计文档 | final_code_review_report.md | `ops/{operator_name}/docs/` |
| | 4.2 开发总结 | - | 总结输出文档 | 所有文档 | README.md + DEVELOPMENT_LOG.md | `ops/{operator_name}/` |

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

**命名规范**：{operator_name} 使用 snake_case 风格（小写字母+下划线），例如：add_custom、matmul_v2、reduce_sum

| 阶段 | 文件类型 | 路径 |
|------|---------|------|
| **第一阶段** | 开发日志 | `ops/{operator_name}/docs/DEVELOPMENT_LOG.md` |
| | 需求文档 | `ops/{operator_name}/docs/REQUIREMENT_ANALYSIS.md` |
| | 设计文档 | `ops/{operator_name}/docs/DETAILED_DESIGN.md` |
| | 测试设计文档 | `ops/{operator_name}/docs/TEST_DESIGN.md` |
| | 测试用例（L0/L1） | `ops/{operator_name}/tests/st/testcases/` |
| **第二阶段** | 算子代码 | `ops/{operator_name}/` |
| | UT测试报告 | `ops/{operator_name}/tests/ut/test_report.md` |
| | 汇合验证报告（迭代N） | `ops/{operator_name}/tests/reports/iter{N}_integration_report.md` |
| | 迭代验收报告（迭代N） | `ops/{operator_name}/tests/reports/iter{N}_acceptance_report.md` |
| **第三阶段** | 最终精度验收报告 | `ops/{operator_name}/docs/final_precision_report.md` |
| | 最终性能验收报告 | `ops/{operator_name}/docs/final_performance_report.md` |
| **第四阶段** | 代码检视报告 | `ops/{operator_name}/docs/final_code_review_report.md` |
| | README文档 | `ops/{operator_name}/README.md` |

**报告命名规则**：
- `final_*_report.md` = 最终交付报告，放 `docs/`
- `iter{N}_*_report.md` = 中间态报告，放 `tests/reports/`
- `integration` = 开发联调（汇合验证），侧重"ST在NPU上精度验证通过"，禁止仅编译通过或CPU Mock通过
- `acceptance` = 正式验收，侧重"功能是否达标"

---

## 算子代码目录结构

```
{operator_name}/
├── CMakeLists.txt
├── README.md
├── op_host/
│   ├── {operator_name}_def.cpp
│   ├── {operator_name}_infershape.cpp
│   └── {operator_name}_tiling.cpp
├── op_kernel/
│   ├── {operator_name}.cpp
│   ├── {operator_name}.h
│   └── {operator_name}_tiling_data.h
├── tests/
│   ├── ut/
│   ├── st/
│   │   └── testcases/
│   │       ├── L0_test_cases.csv
│   │       ├── L1_test_cases.csv
│   │       └── L*_coverage_report.yaml
│   └── reports/                           # 中间态报告
│       ├── iter1_integration_report.md    # 迭代一联调
│       ├── iter1_acceptance_report.md     # 迭代一验收
│       ├── iter2_integration_report.md
│       ├── iter2_acceptance_report.md
│       └── iter3_integration_report.md
│       └── iter3_acceptance_report.md
└── docs/
    ├── {operator_name}_REQUIREMENT_ANALYSIS.md
    ├── {operator_name}_DETAILED_DESIGN.md
    ├── {operator_name}_TEST_DESIGN.md
    ├── final_precision_report.md          # 最终精度验收
    ├── final_performance_report.md        # 最终性能验收（可选）
    └── final_code_review_report.md        # 代码检视报告
```

---

## 精度标准

| 数据类型 | diff_thd | pct_thd |
|----------|----------|---------|
| fp16 | 0.001 | 0.001 |
| fp32 | 0.0001 | 0.0001 |
| bf16 | 0.004 | 0.004 |
| int/uint | 0 | 0 |


