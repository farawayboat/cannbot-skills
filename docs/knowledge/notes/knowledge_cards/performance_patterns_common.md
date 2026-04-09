---
type: knowledge_card
platform: common
verified: false
patterns: [tiling, double_buffer]
tags: [performance, double_buffer, multi_row, MTE_efficiency]
related_apis: [DataCopy, DataCopyExtParams, DataCopyPad]
note_id: kc_performance_patterns_common
aliases: [kc_performance_patterns_common]
---
# 跨平台性能模式（ascend950 + ascend910b 通用）

本文件包含两个平台都适用的性能优化模式。平台专用模式见：
- ascend950: `docs/knowledge/950/performance_patterns.md`
- ascend910b: `docs/knowledge/910b/performance_patterns.md`（如有）

---

## 1. 输出队列 Double Buffer

### 1.1 原则

输出队列（outQueueY、outQueueScale 等）使用 depth=2 的 double buffer，使 MTE3 写出与下一轮 VEC 计算重叠执行。depth=1 时 MTE3 和 VEC 完全串行，浪费硬件并行能力。

### 1.2 反模式

```cpp
// depth=1：MTE3 和 VEC 串行
pipe_->InitBuffer(outQueueY_, 1, bufSize);
```

### 1.3 正确写法

```cpp
// depth=2：MTE3 和 VEC 重叠
constexpr uint32_t DOUBLE_BUFFER = 2;
pipe_->InitBuffer(outQueueY_, DOUBLE_BUFFER, bufSize);
```

注意：Double Buffer 需要 2 倍 UB 空间。如果 UB 空间紧张（full-load 模式下列数很大），可能无法使用。在 tiling 阶段应考虑 double buffer 的额外空间需求。

### 1.4 检测方法

- @detection_type: grep
- @pattern: `InitBuffer(outQueue.*,\s*1,` — depth 为 1 的输出队列
- @scope: op_kernel/**/*.h
- @severity: warning
- @keywords: double_buffer, output_queue, MTE3, overlap, performance

---

## 2. 多行批处理（通用原则）

### 2.1 原则

一次 DataCopy 搬运多行（`blockCount > 1`），利用 MTE 硬件的 cache line 效率。buffer 按 `baseM * stride` 分配而非 `1 * stride`。主循环按 batch（baseM 行）迭代而非逐行迭代。

### 2.2 反模式

```cpp
// 逐行搬运：每行一次 DataCopy，MTE 启动开销 × numRows
for (row = 0; row < numRows; row++) {
    DataCopyPad(xLocal, xGm[row * numN], {1, numN * sizeof(T), 0, 0, 0});
    // ... compute ...
    DataCopyPad(yGm[row * numN], yLocal, {1, numN * sizeof(T), 0, 0, 0});
}
```

### 2.3 正确写法

```cpp
// 多行搬运：一次 DataCopy 搬 baseM 行
DataCopyExtParams extParams{
    static_cast<uint16_t>(realM),                // blockCount = baseM 行
    static_cast<uint32_t>(baseN * sizeof(T)),    // blockLen = 每行字节数
    0, 0, 0
};
DataCopyPad(xLocal, xGm[batchOffset], extParams);
// ... compute baseM 行 ...
DataCopyPad(yGm[batchOffset], yLocal, extParams);
```

### 2.4 适用条件

- UB 能容纳 baseM 行数据
- 行数据连续存放（stride = 0 或 stride = numN）
- baseM 通常由 tiling 根据 UB 容量计算

### 2.5 检测方法

- @detection_type: structural
- @pattern: DataCopy 的 blockCount 始终为 1，且外层有逐行循环
- @scope: op_kernel/**/*.h
- @severity: warning
- @keywords: multi_row, batch, blockCount, MTE_efficiency, performance

平台专用实现细节见 `docs/knowledge/950/performance_patterns.md` §8。

## Related

- [[kc_performance_patterns_910b]] — shared: double_buffer, performance, DataCopy, double_buffer, tiling
- [[kc_performance_patterns_950]] — shared: double_buffer, performance, DataCopy, DataCopyExtParams, DataCopyPad
- [[oc_dynamic_mx_quant]] — shared: DataCopy, DataCopyExtParams, DataCopyPad
- [[api_DataCopy]] — related_apis references DataCopy
- [[api_DataCopyPad]] — related_apis references DataCopyPad
