---
name: regbase_operator_patterns
description: Ascend950 regbase 直调算子的常见实现模式，重点覆盖 __VEC_SCOPE__、MicroAPI 链与寄存器复用；如果没有已验证参考算子，则继续按 manual/greenfield regbase 设计推进。
type: knowledge_card
platform: 950-regbase
verified: false
patterns: [operator, regbase, microapi_chain, direct_invoke]
---

# Ascend950 Regbase 算子模式

## 适用条件

- 平台：`ascend950`
- 范式：`regbase`
- 场景：direct-invoke 单工程算子开发

## 核心结论

regbase 的核心价值是把连续向量计算尽量收束在 `__VEC_SCOPE__` 内，让中间态停留在寄存器侧，减少 UB 往返与多次落盘。

## 常见模式

### 1. Elementwise 链

适用于连续逐元素计算，如：

- `mul -> add -> relu`
- `cast -> muls -> add`

建议：

- 尽量在一次 `__VEC_SCOPE__` 中完成
- 降低中间临时写回次数

### 2. Reduce + Post Process

适用于：

- RMSNorm
- LayerNorm 的局部归约阶段
- Softmax 的局部归约阶段

建议：

- reduce 与后处理保持同一设计链路
- 精度敏感中间态优先升到 fp32

### 3. 数值稳定链

适用于：

- `sub(max) -> exp -> reduce_sum -> reciprocal`
- `sum_sq -> mean -> add(eps) -> rsqrt`

建议：

- 设计阶段先结合 `precision_guide.md`
- 不要为省一次 cast 牺牲稳定性

## 设计提醒

- 先确认 API 在 `regbase_api_whitelist.md` 中存在
- 再到 `regbase_api_reference.md` 确认签名
- 涉及同步时查 `regbase_api_sync.md`
- 任何 910b membase 特有习惯都不要直接搬到 regbase

## 对照参考

- `ops/teams/ops-direct-invoke/workflows/development-guide.md`
- `/ascendc-api-best-practices`
- `precision_guide.md`
