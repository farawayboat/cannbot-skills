# CANN Reference & Test 生成技能

## 概述

本技能对应 CANNBot 设计方案中 `cann-reference-and-test` Skill 的完整实现，支撑 TestDesigner Agent 完成以下工作：

1. **math_semantics 映射**：将 spec 中的数学语义精确转成 Python 实现
2. **数值稳定性技巧**：max-sub、log-sum-exp、重标定、Kahan 求和等技巧的实现模式
3. **四类测试用例生成**：random、boundary、extreme、dynamic_shape 的生成规范
4. **对拍逻辑标准**：严格按照 `ops-precision-standard` 使用 MERE/MARE 指标进行精度验证
5. **Backward reference**：前向与反向 reference 的配对生成、gradient check 实现
6. **测试种子管理**：固定随机种子策略，确保测试可复现

## 精度标准（严格按照 ops-precision-standard）

本技能严格按照 `ops-precision-standard` 精度标准实现，从 REQUIREMENTS.md 读取 `precision_standard` 字段确定使用哪种标准：

### 精度指标定义

使用 **MERE/MARE 指标**：

```python
# 平均相对误差（MERE）
MERE = avg(|actual - golden| / (|golden| + 1e-7))

# 最大相对误差（MARE）
MARE = max(|actual - golden| / (|golden| + 1e-7))
```

### 标准类型

| 标准 | 类型 | Threshold 来源 | 使用场景 |
|------|------|---------------|----------|
| **community** | 单标杆 | ops-precision-standard/reference/float_compute_community.md | 开源验证 |
| **enterprise** | 双标杆 Ratio | ops-precision-standard/reference/float_compute.md | 商用验收 |

### 社区标准通过条件

```python
# 判定条件（Threshold 值从 ops-precision-standard 获取）
threshold = get_threshold_from_standard(dtype, "community")
mare_threshold = 10 * threshold

is_pass = (mere < threshold) and (mare < mare_threshold)
```

### 商用标准通过条件

| 精度等级 | 适用场景 | MARE Ratio | MERE Ratio | RMSE Ratio |
|---------|---------|-----------|-----------|-----------|
| **L0** | 常规算子 | ≤10 | ≤2 | ≤2 |
| **L1** | 重要算子 | ≤5 | ≤1.5 | ≤1.5 |
| **L2** | 关键算子 | ≤2 | ≤1.2 | ≤1.2 |

## 文件结构

```
skills/cann-reference-and-test/
├── SKILL.md                           # 技能定义文档
├── README.md                          # 本文档
├── scripts/
│   ├── gen_test_cases.py              # 测试用例生成脚本
│   └── compare_result.py              # MERE/MARE 对拍脚本
└── references/
    └── reference_template.py          # Reference 实现模板
```

## 使用方法

### 1. 作为 Agent 调用

在 `agents/ascendc-test-designer.md` 中声明依赖：

```yaml
skills:
  - cann-reference-and-test
```

### 2. 生成测试用例

```bash
python scripts/gen_test_cases.py \
    --operator add \
    --requirements ops/add/docs/REQUIREMENTS.md \
    --output ops/add/tests/test_cases.yaml \
    --random-count 50 \
    --boundary-count 30 \
    --extreme-count 20 \
    --dynamic-count 20
```

### 3. 生成 Reference

参考 `references/reference_template.py` 中的模板实现算子的 reference 函数。

## 知识域覆盖

| 知识域 | 覆盖内容 | 文档位置 |
|--------|---------|----------|
| math_semantics 映射 | NumPy/PyTorch 映射规则 | SKILL.md §1 |
| 数值稳定性技巧 | max-sub、Kahan 求和等 | SKILL.md §2 |
| 四类测试用例生成 | random/boundary/extreme/dynamic_shape | SKILL.md §3 |
| 对拍逻辑标准 | MERE/MARE 指标、Threshold 获取 | SKILL.md §4 |
| Backward reference | 配对生成、gradient check | SKILL.md §5 |
| 测试种子管理 | 固定种子策略 | SKILL.md §6 |

## 依赖关系

| 依赖组件 | 关系 |
|---------|------|
| `ops-precision-standard` | 获取 MERE/MARE Threshold（community/enterprise 标准） |
| `ascendc-st-design` | ST 测试用例设计（并行） |
| `pypto-golden-generate` | Golden 生成模式（参考） |

## 输出规范

```
ops/{operator_name}/tests/
├── reference.py                  # CPU reference 实现
├── test_cases.yaml               # 测试用例定义
├── validation_report.json        # 验证报告模板
└── scripts/
    ├── gen_test_data.py          # 测试数据生成脚本
    └── compare_result.py         # 对拍脚本
```

## 与 CANNBot 设计方案的对应

| 设计方案要求 | 实现状态 | 说明 |
|-------------|---------|------|
| math_semantics 映射 | ✅ 已实现 | SKILL.md §1 |
| 数值稳定性技巧 | ✅ 已实现 | SKILL.md §2 + reference_template.py |
| 四类测试用例生成 | ✅ 已实现 | SKILL.md §3 + gen_test_cases.py |
| 对拍逻辑标准 | ✅ 已实现 | SKILL.md §4 |
| Backward reference | ✅ 已实现 | SKILL.md §5 |
| 测试种子管理 | ✅ 已实现 | SKILL.md §6 |

## 更新日志

| 版本 | 日期 | 内容 |
|------|------|------|
| v1.1 | 2026-04-15 | 修复文档与 SKILL.md 不一致问题：统一使用 MERE/MARE 指标，添加精度标准章节 |
| v1.0 | 2026-04-14 | 初始版本，对应 CANNBot v3.0 设计方案 |
