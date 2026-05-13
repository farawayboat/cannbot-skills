# 算子开发流程数据流

> 各阶段输入输出文件说明

---

## 阶段表格

**轨道说明**：A1-Main (主线代码) | A2 (UT开发) | B (C++ ST测试) | 黑盒用例设计 | 白盒设计与用例生成（主 Agent 直接编排）

| 大阶段 | 子阶段 | 轨道 | 主要任务 | 输入文件 | 输出文件 | 输出位置 |
|--------|--------|------|----------|----------|----------|----------|
| **第一阶段：设计** | 1.1 开发准备 | - | 创建开发日志 | 用户描述 | LOG.md | `operators/{operator_name}/docs/` |
| | 1.2 需求分析 | - | 收集算子需求信息 | 用户描述 | REQUIREMENTS.md | `operators/{operator_name}/docs/` |
| | | | | | aclnn{OperatorName}.md | `operators/{operator_name}/docs/` |
| | 1.3 方案设计 | - | 制定技术方案 | REQUIREMENTS.md | DESIGN.md | `operators/{operator_name}/docs/` |
| | 1.3R 方案评审 | - | 评审技术方案 | REQUIREMENTS.md + DESIGN.md + PLAN.md | DESIGN_REVIEW.md | `operators/{operator_name}/docs/` |
| **第一阶段：设计** | CP1 后并行 | **黑盒用例设计** | 黑盒用例设计 | REQUIREMENTS.md + aclnn{OperatorName}.md + DESIGN.md | TEST.md + 黑盒用例 + 覆盖报告 | `operators/{operator_name}/docs/` + `operators/{operator_name}/tests/st/` |
| **第二阶段：开发** | 2.1 初始化 | - | 创建目录 | - | - | `operators/{operator_name}/` |
| | Phase 1-3 | **A1-Main** | 主线代码开发 | DESIGN.md | 算子代码 | `operators/{operator_name}/` |
| | Phase 1-3 | **A2** | UT用例开发 | TEST.md | UT测试代码 | `operators/{operator_name}/tests/ut/` |
| | Phase 1-3 | **B** | C++ ST测试开发 | TEST.md + 黑盒 L0/L1/L2 CSV | C++ ST测试代码 + case_coverage.md + case_manifest.json + st_dev_result.json + st/design/provenance.json | `operators/{operator_name}/tests/st/` |
| **第二阶段：开发** | CP2 前门禁 | - | 工作流状态验证 | iter3-integration-report.md + case_coverage.md + case_manifest.json + st_dev_result.json + st/design/provenance.json + workflow_trace.jsonl + `/tmp/ops-registry-observer/{operator_name}.audit.jsonl` + 黑盒 CSV | `validate-workflow-state.py --stage cp2 --require-trace --observer-audit-log ...` 输出 `STATUS: PASSED` | 控制台 + LOG.md |
| **第二阶段：开发** | CP2 后 | **白盒设计与用例生成** | 主 Agent 直接编排 `ascendc-whitebox-design` | 算子源码 + REQUIREMENTS.md + DESIGN.md | cases.json + coverage_report.json + review_report.json + test_{op_name}.py + whitebox/provenance.json + pytest_collect.json + pytest_result.json | `operators/{operator_name}/tests/whitebox/` |
| **第二阶段：开发** | 汇合验证 | - | 开发联调 | UT + ST代码 | iter{N}-integration-report.md | `operators/{operator_name}/tests/reports/` |
| | 测试工程师验收 | - | 迭代验收 | 汇合验证报告 | iter{N}-acceptance-report.md | `operators/{operator_name}/tests/reports/` |
| **第三阶段：验收** | 3.0 测试分支汇合并执行 | - | 基础用例验收后汇合黑盒和白盒 | iter3-acceptance-report.md + case_manifest.json + st_real_result.json + 黑盒/白盒 provenance + workflow_trace.jsonl + observer audit log + 白盒 evidence | test-branches-merge-exec-report.md + process_provenance.json + evidence_index.json + `validate-workflow-state.py --stage cp3 --require-trace --observer-audit-log ...` 输出 `STATUS: PASSED` | `operators/{operator_name}/tests/reports/` + 控制台/LOG.md |
| **第三阶段：验收** | 3.1 性能验收 | - | 性能分析（可选） | 算子二进制 | performance-report.md | `operators/{operator_name}/docs/` |
| **第四阶段：上库** | 4.1 文档与示例 | - | 生成文档示例 | 需求+设计+代码 | README.md + examples/ | `operators/{operator_name}/` |
| | 4.2 代码检视 | - | 代码规范检查 | 算子代码 + 设计文档 | review-report.md | `operators/{operator_name}/docs/` |
| | 4.3 开发总结 | - | 总结输出文档 | 所有文档 | aclnn{OperatorName}.md（更新）+ LOG.md | `operators/{operator_name}/` |

---

## 测试用例分发

```
TEST.md
    │
    ├─→ L0 级别（门槛用例，≤50个）→ ST（核心功能直通）
    ├─→ L1 级别（功能/精度，500~700个）→ ST（BC组合测试）
    └─→ L2 级别（异常用例，≤50个）→ UT/Host 或 ST 异常验证（必须写入 case_coverage.md）

`case_coverage.md` 是人类可读账本，`case_manifest.json` 是机器对账源，`tests/st/results/*.json` 是执行证据，`provenance.json` 是 skill 调用自证明和关键输出哈希账本，`workflow_trace.jsonl` 是流程事件链，`/tmp/ops-registry-observer/{operator_name}.audit.jsonl` 是算子目录外观察器采样账本。迭代三和 3.0 汇合执行必须证明 L0/L1/L2 的每个 required `case_id` 已执行或已路由验证，manifest/result/provenance/trace/audit 动态对账不一致时不得进入 CP2/CP3。主 Agent 必须在 CP2 前运行 `validate-workflow-state.py --stage cp2 --require-trace --observer-audit-log /tmp/ops-registry-observer/{operator_name}.audit.jsonl`，在 CP3 前运行 `validate-workflow-state.py --stage cp3 --require-trace --observer-audit-log /tmp/ops-registry-observer/{operator_name}.audit.jsonl`。
```

---

## 文件路径速查表

**命名规范**：{operator_name} 使用 snake_case 风格（小写字母+下划线）。文档和测试 fixture 使用占位符，不写入具体算子名。

| 阶段 | 文件类型 | 路径 |
|------|---------|------|
| **第一阶段** | 开发日志 | `operators/{operator_name}/docs/LOG.md` |
| | 需求文档 | `operators/{operator_name}/docs/REQUIREMENTS.md` |
| | aclnnAPI 接口文档 | `operators/{operator_name}/docs/aclnn{OperatorName}.md` |
| | 设计文档 | `operators/{operator_name}/docs/DESIGN.md` |
| | 方案评审报告 | `operators/{operator_name}/docs/DESIGN_REVIEW.md` |
| | 测试设计文档 | `operators/{operator_name}/docs/TEST.md` |
| | 测试用例（L0/L1/L2） | `operators/{operator_name}/tests/st/testcases/` |
| | 黑盒覆盖账本 | `operators/{operator_name}/tests/st/case_coverage.md` |
| | 黑盒用例 manifest | `operators/{operator_name}/tests/st/case_manifest.json` |
| | 黑盒开发期执行证据 | `operators/{operator_name}/tests/st/results/st_dev_result.json` |
| | 黑盒流程 provenance | `operators/{operator_name}/tests/st/design/provenance.json` |
| | 图模式定义 | `operators/{operator_name}/op_graph/{operator_name}_proto.h` |
| | 问题记录 | `operators/{operator_name}/issues/issue_{YYYYMMDD}_{关键词}.md` |
| | UT测试报告 | `operators/{operator_name}/tests/ut/test-report.md` |
| | 汇合验证报告（迭代N） | `operators/{operator_name}/tests/reports/iter{N}-integration-report.md` |
| | 迭代验收报告（迭代N） | `operators/{operator_name}/tests/reports/iter{N}-acceptance-report.md` |
| | 工作流状态验证器 | `plugins-official/ops-registry-invoke/workflow/resources/validate-workflow-state.py` |
| | 工作流事件观测器 | `plugins-official/ops-registry-invoke/workflow/resources/observe-workflow.py` |
| | 外部观察 audit log | `/tmp/ops-registry-observer/{operator_name}.audit.jsonl` |
| **第二阶段** | 白盒测试目录 | `operators/{operator_name}/tests/whitebox/` |
| | 白盒用例定义 | `operators/{operator_name}/tests/whitebox/cases.json` |
| | 白盒覆盖报告 | `operators/{operator_name}/tests/whitebox/coverage_report.json` |
| | 白盒评审报告 | `operators/{operator_name}/tests/whitebox/review_report.json` |
| | 白盒 pytest | `operators/{operator_name}/tests/whitebox/test_{op_name}.py` |
| | 白盒流程 provenance | `operators/{operator_name}/tests/whitebox/provenance.json` |
| | 白盒收集证据 | `operators/{operator_name}/tests/whitebox/results/pytest_collect.json` |
| | 白盒执行证据 | `operators/{operator_name}/tests/whitebox/results/pytest_result.json` |
| **第三阶段** | 测试分支汇合执行报告 | `operators/{operator_name}/tests/reports/test-branches-merge-exec-report.md` |
| | 黑盒真实/汇合执行证据 | `operators/{operator_name}/tests/st/results/st_real_result.json` |
| | 流程 provenance 汇总 | `operators/{operator_name}/tests/reports/process_provenance.json` |
| | 测试分支证据索引 | `operators/{operator_name}/tests/reports/evidence_index.json` |
| | 工作流事件链 | `operators/{operator_name}/tests/reports/workflow_trace.jsonl` |
| **第三阶段** | 最终性能验收报告 | `operators/{operator_name}/docs/performance-report.md` |
| **第四阶段** | 算子 README | `operators/{operator_name}/README.md` |
| | 调用示例 | `operators/{operator_name}/examples/` |
| | 代码检视报告 | `operators/{operator_name}/docs/review-report.md` |

**报告命名规则**：
- `*-report.md` (小写+连字符) = 最终交付报告，放 `docs/`
- `iter{N}-*-report.md` = 中间态报告，放 `tests/reports/`
- `integration` = 开发联调（汇合验证），侧重"ST在NPU上精度验证通过"，禁止仅编译通过或CPU Mock通过
- `acceptance` = 正式验收，侧重"功能是否达标"

---

## 算子代码目录结构

```
{operator_name}/
├── CMakeLists.txt
├── README.md
├── examples/                            # 调用示例
│   ├── test_aclnn_{operator_name}.cpp   # aclnn调用示例
│   └── test_geir_{operator_name}.cpp    # 图模式调用示例
├── op_graph/                            # 图模式适配
│   └── {operator_name}_proto.h          # 图模式算子定义（REG_OP）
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
│   │   ├── CMakeLists.txt              # C++ 测试构建配置
│   │   ├── run.sh                      # 测试执行脚本
│   │   ├── test_aclnn_{operator_name}.cpp  # C++ 测试主程序
│   │   ├── case_coverage.md            # 黑盒 CSV case_id 覆盖账本
│   │   ├── case_manifest.json           # 黑盒 CSV case_id 机器对账源
│   │   ├── design/
│   │   │   └── provenance.json          # 黑盒 skill 调用与输出哈希证据
│   │   ├── results/
│   │   │   ├── st_dev_result.json       # 开发期执行证据
│   │   │   └── st_real_result.json      # CP3 前真实/汇合执行证据
│   │   └── testcases/
│   │       ├── L0_test_cases.csv
│   │       ├── L1_test_cases.csv
│   │       ├── L2_test_cases.csv
│   │       └── L*_coverage_report.yaml
│   ├── whitebox/
│   │   ├── cases.json
│   │   ├── coverage_report.json
│   │   ├── review_report.json
│   │   ├── test_{op_name}.py
│   │   ├── provenance.json
│   │   └── results/
│   │       ├── pytest_collect.json
│   │       └── pytest_result.json
│   └── reports/                           # 中间态报告
│       ├── iter1-integration-report.md    # 迭代一联调
│       ├── iter1-acceptance-report.md     # 迭代一验收
│       ├── iter2-integration-report.md
│       ├── iter2-acceptance-report.md
│       ├── iter3-integration-report.md
│       ├── iter3-acceptance-report.md
│       ├── test-branches-merge-exec-report.md
│       ├── process_provenance.json
│       ├── workflow_trace.jsonl
│       └── evidence_index.json
│   外部观察：/tmp/ops-registry-observer/{operator_name}.audit.jsonl
├── issues/                              # 问题解决记录
│   ├── issue_{YYYYMMDD}_{关键词}.md    # 单个问题记录
│   └── ...
└── docs/
    ├── LOG.md                             # 开发日志
    ├── REQUIREMENTS.md                    # 需求分析
    ├── aclnn{OperatorName}.md             # aclnnAPI 接口文档
    ├── DESIGN.md                          # 详细设计
    ├── DESIGN_REVIEW.md                   # 方案评审报告
    ├── TEST.md                            # 测试设计
    ├── PLAN.md                            # 迭代计划
    ├── performance-report.md              # 最终性能验收（可选）
    └── review-report.md                   # 代码检视报告
```

---

## 精度标准

精度标准统一从 `ops-precision-standard` 技能获取，根据算子类型和数据类型自动匹配对应的精度比对标准。

- 技能入口：`skills/ops-precision-standard/SKILL.md`
- 根据算子计算类型（浮点/整数/量化/随机数/非计算）和数据类型（FP16/FP32/BF16/INT 等）选择对应标准文档

---

## Git Checkpoint 对照表

> 集中式管理：主 Agent 统一执行 git commit + tag，Subagent 不操作 git
> 分支策略：每个算子在独立分支 `operators/{operator_name}` 上开发，1.1 阶段创建，4.3 完成后合回主线

### Tag 命名规范

| Tag | 触发时机 | 说明 |
|-----|---------|------|
| `operators/{operator_name}/requirements-approved` | 1.2 需求分析完成 | 需求文档锚点 |
| `operators/{operator_name}/design-approved` | CP1 确认通过 | 设计锁定 |
| `operators/{operator_name}/iter1-passed` | 迭代一验收通过 | 回滚锚点 |
| `operators/{operator_name}/iter2-passed` | 迭代二验收通过 | 回滚锚点 |
| `operators/{operator_name}/iter3-passed` | 迭代三验收通过 | 回滚锚点 |
| `operators/{operator_name}/test-branches-passed` | 测试分支汇合执行通过 | CP3 前置锚点 |
| `operators/{operator_name}/performance-passed` | 性能验收通过 | 可选 |
| `operators/{operator_name}/done` | 4.3 上库完成 | 最终交付，合回主线 |

### Commit 消息规范

| 格式 | 示例 |
|------|------|
| `feat({operator_name}): {描述}` | `feat({operator_name}): 迭代一验收通过` |
| `fix({operator_name}): {描述}` | `fix({operator_name}): 修复精度越界` |
| `docs({operator_name}): {描述}` | `docs({operator_name}): 补充 README 调用示例` |
| `revert({operator_name}): 回退到 {tag}` | `revert({operator_name}): 回退到 iter2-passed` |
