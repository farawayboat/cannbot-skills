# 算子开发流程数据流

> 各阶段输入输出文件说明

---

## 阶段表格

| 大阶段 | 子阶段 | 轨道 | 主要任务 | 输入文件 | 输出文件 | 输出位置 |
|--------|--------|------|----------|----------|----------|----------|
| **第一阶段：设计** | 1.1 开发准备 | - | 创建开发日志 | 用户描述 | DEVELOPMENT_LOG.md | `ops/{operator_name}/docs/` |
| | 1.2 需求分析 | - | 收集算子需求信息 | 用户描述 | REQUIREMENT_ANALYSIS.md | `ops/{operator_name}/docs/` |
| | 1.3 方案设计 | - | 制定技术方案 | REQUIREMENT_ANALYSIS.md | DETAILED_DESIGN.md | `ops/{operator_name}/docs/` |
| | 1.4 测试设计 | - | 设计测试用例 | DETAILED_DESIGN.md | TEST_DESIGN.md | `ops/{operator_name}/docs/` |
| | | | | | 测试用例.csv + 覆盖度报告 | `ops/{operator_name}/tests/st/testcases/` |
| **第二阶段：开发** | 2.1 初始化 | - | 创建目录 | - | - | `ops/{operator_name}/` |
| | Phase 1-3 | **轨道A** | 算子代码 + UT用例 | DETAILED_DESIGN.md + TEST_DESIGN.md | 算子代码 + UT测试代码 | `ops/{operator_name}/` |
| | Phase 1-3 | **轨道B** | ST用例开发 | TEST_DESIGN.md | ST测试代码 | `ops/{operator_name}/tests/st/` |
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
- `integration` = 开发联调（汇合验证），侧重"代码能否跑通"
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

---

## 并行开发模式数据流

> Fast Kernel Launch 并行开发模式的输入输出说明

### 并行开发流程

```mermaid
graph TB
    A[1.3 方案设计<br/>评估并行可行性] --> B{CP2确认<br/>采用并行模式?}
    B -->|是| C[任务拆分]
    B -->|否| D[串行开发<br/>标准流程]
    
    C --> E1[Task1]
    C --> E2[Task2]
    C --> E3[Task3]
    C --> E4[Task4]
    
    E1 --> F[代码整合]
    E2 --> F
    E3 --> F
    E4 --> F
    
    F --> G[编译验证]
    G --> H{通过?}
    H -->|是| I[进入迭代二]
    H -->|否| J[修复问题]
    J --> G
    
    D --> I
```

### 并行开发阶段表格

> **并行开发工具来源**：所有模板、脚本、示例均来自 `ascendc-parallel-dev` skill，详见 [还原并行开发工程](#还原并行开发工程)

| 阶段 | 子阶段 | 主要任务 | 输入文件 | 输出文件 | 输出位置 |
|------|--------|----------|----------|----------|----------|
| **阶段二（并行模式）** | 2.1 任务拆分 | 按 TilingKey 拆分任务 | DETAILED_DESIGN.md | TASK_PLAN.md | `ops/{operator_name}/parallel_dev/` |
| | 2.2 并行开发 | 每个任务独立开发 | TASK_PLAN.md | kernel.cpp + test_kernel.py | `ops/{operator_name}/parallel_dev/tasks/{task_name}/` |
| | 2.3 代码整合 | 合并所有任务代码 | 所有任务的 kernel.cpp | {op}.cpp + {op}.h + {op}_tiling_data.h | `ops/{operator_name}/op_kernel/arch32/` |
| | 2.4 编译验证 | 验证整合后代码 | op_kernel 文件 | 编译日志 + 二进制文件 | `ops/{operator_name}/build/` |

### 还原并行开发工程

```bash
# 从 ascendc-parallel-dev skill 还原
OPERATOR_NAME="add"
TARGET_DIR="ops/${OPERATOR_NAME}/parallel_dev"

mkdir -p ${TARGET_DIR}/{tasks,integration,scripts,templates}
cp .opencode/skills/ascendc-parallel-dev/references/TASK_PLAN.md.template ${TARGET_DIR}/
cp .opencode/skills/ascendc-parallel-dev/references/test_kernel.py.template ${TARGET_DIR}/templates/
cp .opencode/skills/ascendc-parallel-dev/references/integration/* ${TARGET_DIR}/integration/
cp .opencode/skills/ascendc-parallel-dev/references/scripts/* ${TARGET_DIR}/scripts/
cp .opencode/skills/ascendc-parallel-dev/references/README.md ${TARGET_DIR}/
cp -r .opencode/skills/ascendc-parallel-dev/references/examples/* ${TARGET_DIR}/tasks/
```

### 并行开发过程产物

**任务拆分阶段**：
```
parallel_dev/
├── TASK_PLAN.md                    # 任务规划文档
└── tasks/                          # 任务目录
    ├── task_{dtype1}_{mode1}/
    │   ├── kernel.cpp              # Kernel 实现
    │   └── test_kernel.py          # pytest 测试
    ├── task_{dtype2}_{mode2}/
    └── ...
```

**代码整合阶段**：
```
parallel_dev/integration/
├── merge_kernel.py                 # 整合脚本（来自 skill）
└── tiling_template.h               # Tiling 模板（来自 skill）

op_kernel/arch32/
├── {operator_name}.cpp             # 整合后的 Kernel 实现
├── {operator_name}.h               # Kernel 头文件
├── {operator_name}_tiling_data.h   # 统一 Tiling 数据结构
└── {operator_name}_tiling_key.h    # Tiling Key 常量
```

### 并行开发文件路径速查表

| 阶段 | 文件类型 | 路径 |
|------|---------|------|
| **任务规划** | 任务规划文档 | `ops/{operator_name}/parallel_dev/TASK_PLAN.md` |
| **任务开发** | Kernel 代码 | `ops/{operator_name}/parallel_dev/tasks/{task_name}/kernel.cpp` |
| | 测试代码 | `ops/{operator_name}/parallel_dev/tasks/{task_name}/test_kernel.py` |
| **代码整合** | 整合脚本 | `ops/{operator_name}/parallel_dev/integration/merge_kernel.py`（来自 skill） |
| | 整合输出 | `ops/{operator_name}/op_kernel/arch32/` |

> **工具来源**：所有模板、脚本、示例均来自 `ascendc-parallel-dev` skill
| | 标准 Kernel 文件 | `ops/{operator_name}/op_kernel/arch32/{operator_name}.*` |

### 串行 vs 并行模式对比

| 维度 | 串行模式 | 并行模式 |
|------|---------|---------|
| **开发方式** | 单人串行迭代 | 多人并行开发 |
| **中间产物** | 无独立任务文件 | 每个任务独立的 kernel.cpp |
| **验证方式** | 完整工程编译 | 单文件 pytest 验证 |
| **整合步骤** | 无需整合 | 需要代码整合步骤 |
| **适用场景** | 简单算子 / 小团队 | 多 TilingKey / 大团队 |
| **开发周期** | 5-7天 | 2-3天 |

### 并行开发验收标准

**任务级验收**（每个任务）：
- [ ] pytest 测试通过率 = 100%
- [ ] 覆盖 ≥ 5 个基础 shape
- [ ] 覆盖 ≥ 2 个边界 case
- [ ] 代码符合编码规范（clang-format）

**整合级验收**（所有任务完成后）：
- [ ] 所有任务状态 = ✅完成
- [ ] Tiling 字段无冲突
- [ ] 生成的代码编译通过
- [ ] Kernel 二进制成功生成

### 数据流向图

```
用户需求
    ↓
需求分析 → REQUIREMENT_ANALYSIS.md
    ↓
方案设计 → DETAILED_DESIGN.md + 并行开发评估
    ↓
    ├─→ [串行模式] → 标准 AGENTS.md 流程
    │
    └─→ [并行模式]
            ↓
        任务拆分 → TASK_PLAN.md
            ↓
        并行开发 → tasks/{task}/kernel.cpp + test_kernel.py
            ↓
        代码整合 → merge_kernel.py
            ↓
        标准 op_kernel 文件
            ↓
        进入 AGENTS.md 迭代二（UT/ST 验证）
```
