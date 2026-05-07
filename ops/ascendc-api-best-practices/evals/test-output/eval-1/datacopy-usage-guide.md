# DataCopy API 使用指南：GM 数据复制到 UB

## 核心结论

**优先使用 DataCopyPad**，不要直接使用 DataCopy（除非数据严格 32 字节对齐）。

---

## 两种 API 选择

| 场景 | API | 原因 |
|-----|-----|------|
| 非对齐或不确定对齐 | `DataCopyPad` | 自动处理对齐/非对齐，避免边界 bug |
| 数据量严格 32 字节对齐 | `DataCopy` 或 `DataCopyPad` | 确定对齐时 DataCopy 可用，DataCopyPad 更安全 |

---

## 基本用法

### 方法1：DataCopyPad（推荐）

```cpp
#include "kernel_operator.h"

__aicore__ inline void CopyIn()
{
    // 1. 分配 UB 缓冲区
    LocalTensor<float> xLocal = inQueueX.AllocTensor<float>();

    // 2. 设置搬运参数
    AscendC::DataCopyParams copyParams;
    copyParams.blockCount = 1;           // 块数量
    copyParams.blockLen = cols * sizeof(float);  // 每块字节数
    copyParams.srcStride = 0;            // 源 stride
    copyParams.dstStride = 0;            // 目标 stride

    // 3. 设置填充参数（处理非对齐）
    AscendC::DataCopyPadParams padParams;
    padParams.isPad = false;             // false: 自动填充
    padParams.leftPadding = 0;
    padParams.rightPadding = 0;
    padParams.paddingValue = 0;

    // 4. 执行 GM → UB 搬运
    AscendC::DataCopyPad(xLocal, xGm[offset], copyParams, padParams);

    // 5. 入队，通知 MTE 任务完成
    inQueueX.EnQue(xLocal);
}
```

### 方法2：DataCopy（仅对齐情况）

```cpp
// 仅当数据严格 32 字节对齐时可以使用
// float: 8 元素 = 32 字节
// half: 16 元素 = 32 字节
AscendC::DataCopy(xLocal, xGm[offset], elementsCount);
```

---

## 32 字节对齐要求

| 数据类型 | 对齐元素数 | 最小对齐字节数 |
|---------|-----------|--------------|
| half (2 bytes) | 16 | 32 |
| float (4 bytes) | 8 | 32 |
| int32_t (4 bytes) | 8 | 32 |

**如果数据量不是 32 字节的整数倍，必须使用 DataCopyPad**

---

## 实战示例：GM → UB 复制

### 示例1：单行数据搬运

```cpp
// 假设有 cols=5 个 float 数据（非对齐，20 字节）
uint32_t cols = 5;
uint32_t offset = 0;  // GM 偏移

LocalTensor<float> xLocal = inQueueX.AllocTensor<float>();

// CopyIn: GM -> UB
AscendC::DataCopyParams copyParams{1, cols * sizeof(float), 0, 0};
AscendC::DataCopyPadParams padParams{false, 0, 0, 0};
AscendC::DataCopyPad(xLocal, xGm[offset], copyParams, padParams);

inQueueX.EnQue(xLocal);
```

### 示例2：多行批量搬运

```cpp
__aicore__ inline void CopyInBatch(uint32_t startLocalRow, uint32_t rowsThisTile)
{
    LocalTensor<float> xLocal = inQueueX.AllocTensor<float>();

    AscendC::DataCopyExtParams copyParams;
    copyParams.blockCount = rowsThisTile;              // 行数
    copyParams.blockLen = cols * sizeof(float);        // 每行字节数
    copyParams.srcStride = 0;
    copyParams.dstStride = 0;

    AscendC::DataCopyPadExtParams<float> padParams;
    padParams.isPad = false;
    padParams.leftPadding = 0;
    padParams.rightPadding = 0;
    padParams.paddingValue = 0;

    // 从 GM 的第 startLocalRow 行开始搬运
    AscendC::DataCopyPad(xLocal, xGm[startLocalRow * cols], copyParams, padParams);
    inQueueX.EnQue(xLocal);
}
```

### 示例3：UB → GM 写回

```cpp
__aicore__ inline void CopyOut()
{
    // 1. 出队，获取计算结果
    LocalTensor<float> yLocal = outQueueY.DeQue<float>();

    // 2. 写回到 GM
    AscendC::DataCopyParams copyParams{1, cols * sizeof(float), 0, 0};
    AscendC::DataCopyPad(yGm[offset], yLocal, copyParams);

    // 3. 出队，通知 MTE 任务完成
    outQueueY.EnQue(yLocal);
}
```

---

## 常见错误

### 错误1：非对齐数据使用 DataCopy

```cpp
// ❌ 错误：cols=5 非 32 字节对齐
AscendC::DataCopy(xLocal, xGm, 5);

// ✅ 正确：使用 DataCopyPad
AscendC::DataCopyPad(xLocal, xGm, copyParams, padParams);
```

### 错误2：CopyIn 用 DataCopyPad，CopyOut 用 DataCopy

```cpp
// ❌ 错误：两边都需要处理非对齐
AscendC::DataCopyPad(xLocal, xGm, copyParams, padParams);
AscendC::DataCopy(yGm, yLocal, 4);  // 输出错误

// ✅ 正确：两边都用 DataCopyPad
AscendC::DataCopyPad(xLocal, xGm, copyParams, padParams);
AscendC::DataCopyPad(yGm, yLocal, copyParams);
```

---

## 总结

1. **始终优先使用 DataCopyPad**，它能自动处理对齐和非对齐情况
2. **只有当数据严格 32 字节对齐时**，才考虑使用 DataCopy
3. **CopyIn 和 CopyOut 都需要用 DataCopyPad**（如果是非对齐场景）
4. 禁止在生产代码中使用 `SetValue()` / `GetValue()` 单点操作，效率极低