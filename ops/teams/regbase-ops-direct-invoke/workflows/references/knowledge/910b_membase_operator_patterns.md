---
name: 910b_membase_operator_patterns
description: Ascend910b membase 直调算子的常见实现模式，重点覆盖 TQue、TBuf、流水与中间缓冲复用
type: knowledge_card
platform: 910b-membase
verified: true
patterns: [operator, membase, direct_invoke, pipeline]
tags: [operator, TQue, TBuf, CopyIn-Compute-CopyOut, buffer_reuse]
aliases: [kc_910b_operator_patterns]
---

# Ascend910b Membase 算子模式

## 适用条件

- 平台：`ascend910b`
- 范式：`membase`
- 场景：direct-invoke 单工程算子开发

## 核心结论

membase 的关键在于围绕 UB、`TQue` 与 `TBuf` 组织 CopyIn-Compute-CopyOut 流水，让中间结果尽量停留在片上缓冲区而不是回写 GM。

## 常见模式

### 1. Elementwise 流水链

适用于多个逐元素步骤串联：

- 一次 CopyIn
- 多次 Compute
- 一次 CopyOut

### 2. Reduce + Elementwise

适用于：

- RMSNorm
- LayerNorm
- 行级 softmax

建议：

- 明确 reduce 中间缓冲
- 注意 broadcast 和对齐处理

### 3. Buffer 复用

适用于中间临时生命周期互斥的链路。

建议：

- 输入输出走 `TQue`
- 中间态走 `TBuf`
- 先验证生命周期，再做复用

## 设计提醒

- 先确认 API 在 `910b_membase_api_whitelist.md` 中存在
- 再到 `910b_membase_api_reference.md` 确认签名
- 涉及同步时查 `910b_membase_api_sync.md`
- 不要把 regbase 的寄存器链式思路直接当成 membase 模板

## 对照参考

- `950_regbase_operator_patterns.md`
- `operator_precision_guide.md`
