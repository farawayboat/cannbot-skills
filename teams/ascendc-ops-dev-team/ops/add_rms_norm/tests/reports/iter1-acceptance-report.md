# Iteration 1 Acceptance Report - AddRmsNormCustom

**Date**: 2026-03-27
**Operator**: AddRmsNormCustom (aclnnAddRmsNormCustom)
**Iteration**: 1 (Skeleton)

**Status**: ✅通过

**验收摘要**:
| 验收项 | 结果 | 详情 |
|-------|------|------|
| 用例覆盖 | 通过 | 覆盖率: 100% (迭代一要求: float16 L0子集, 8条用例全部覆盖) |
| ST通过率 | 通过 | 通过率: 100% (8/8) |
| 回归测试 | 不适用 | - |

**关键指标**:
- 总用例数: 8
- 通过数: 8
- 失败数: 0
- 通过率: 100%

---

## 测试环境

- **执行模式**: Real (NPU)
- **设备**: Ascend910B
- **CANN版本**: 9.0.0
- **算子包路径**: /home/developer/Ascend/cann-9.0.0/opp/vendors/add_rms_norm_custom/

---

## 用例覆盖分析

### 迭代一覆盖要求

根据测试设计文档第8节"迭代用例分配":
> 迭代一（骨架）: dtype=float16 的 L0 子集

### 已覆盖用例

| 用例 | dtype | shape | 元素数 | y输出 | x输出 | 结果 |
|------|-------|-------|--------|-------|-------|------|
| L0-001-fp16-2D-basic | float16 | [4, 128] | 512 | PASS | PASS | PASS |
| L0-005-fp16-2D-subnormal-gamma | float16 | [4, 128] | 512 | PASS | PASS | PASS |
| L0-006-fp16-3D-large-values | float16 | [2, 4, 64] | 512 | PASS | PASS | PASS |
| L0-012-fp16-2D-large-x2 | float16 | [4, 128] | 512 | PASS | PASS | PASS |
| L0-013-fp16-3D-mixed-sign | float16 | [2, 3, 64] | 384 | PASS | PASS | PASS |
| L0-017-fp16-2D-neg-x2 | float16 | [4, 128] | 512 | PASS | PASS | PASS |
| L0-boundary-fp16-hidden1 | float16 | [8, 1] | 8 | PASS | PASS | PASS |
| L0-boundary-fp16-3D-small | float16 | [2, 4, 4] | 32 | PASS | PASS | PASS |

### 覆盖维度

| 维度 | 覆盖情况 | 说明 |
|------|---------|------|
| dtype | float16 | 迭代一仅要求float16 |
| 形状维度 | 2D + 3D | 6条2D, 2条3D |
| x1值域 | 5个范围段 | 负小值/正大值/混合区间 |
| x2值域 | 5个范围段 | 负大值/负小值/正值 |
| gamma值域 | 4个范围段 | 极小值/小值/中值/大值 |
| epsilon | 2个取值 | 0.0001, 5.37e-05 |
| 边界场景 | hidden_size=1, 小hidden_size | B-001, 小shape覆盖 |

---

## 精度验证

### 精度标准 (来源: TEST.md 第4节)

| 输出 | dtype | rtol | atol |
|------|-------|------|------|
| y (归一化结果) | float16 | 0.001 | 0.001 |
| x (残差和) | float16 | 0.001 | 0.001 |

### 验证结果

全部8条用例的y和x两个输出均通过精度比对, 无任何元素超出容差范围。

---

## CPU Golden 自测

CPU Golden 自测在ST执行前自动运行, 3个自测用例全部通过:
1. Basic 2D [2,3] fp32 - PASS
2. All zeros [1,4] - PASS
3. hidden_size=1 [2,1] - PASS

---

## 结论

迭代一测试工程师验收通过。全部8条L0 float16用例在NPU Real模式下执行, ST通过率100%, 精度符合测试设计文档标准。可以进入迭代二开发。
