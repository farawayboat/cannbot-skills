---
name: TQue double buffer deadlock with manual prefetch
platform: 910b
verified: true
tags: [pitfall, verified, double-buffer, TQue, deadlock]
---

# TQue 双缓冲手动预取导致死锁

## 症状
使用 depth=2 的 TQue 时，在循环内手动预取下一个 tile（先 Alloc+DataCopy+EnQue 下一个，再 DeQue 当前），导致 kernel 挂死（无限等待）。

## 错误写法

```cpp
// 预取第一个 tile
auto buf = bf16Que.AllocTensor<bfloat16_t>();
DataCopy(buf, inputGm[0], TILE);
bf16Que.EnQue(buf);

for (int r = 0; r < count; r++) {
    // 预取下一个 tile
    if (r + 1 < count) {
        auto next = bf16Que.AllocTensor();  // ← 可能阻塞！
        DataCopy(next, inputGm[nextOff], TILE);
        bf16Que.EnQue(next);
    }
    // 处理当前 tile
    auto cur = bf16Que.DeQue();
    // ... compute ...
    bf16Que.FreeTensor(cur);
}
```

手动预取打破了 TQue 的 EnQue/DeQue 流水假设，当两个 slot 都被占用时 AllocTensor 会死锁。

## 正确做法

使用标准 CopyIn → Compute → CopyOut 三阶段模式，让 TQue 自动管理流水：

```cpp
for (int i = 0; i < count; i++) {
    // CopyIn (MTE2)
    auto x = que.AllocTensor();
    DataCopy(x, gm[off], size);
    que.EnQue(x);

    // Compute (Vector)
    x = que.DeQue();
    // ... 计算 ...
    que.FreeTensor(x);
}
```

depth=2 的流水重叠由硬件调度器自动完成，不需要手动 prefetch。
