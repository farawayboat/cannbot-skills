---
type: knowledge_card
platform: 910b-membase
verified: true
patterns: [double_buffer]
tags: [double_buffer, TQue, VECIN, VECOUT, pipeline, MTE2, MTE3, overlap]
related_apis: [AllocTensor, DataCopyPad, DeQue, EnQue, FreeTensor, SetFlag, WaitFlag]
note_id: kc_double_buffer_tque_910b
aliases: [kc_double_buffer_tque_910b]
---

# TQue 双缓冲流水

## 适用条件

- msprof 显示 MTE2/V/MTE3 串行（overlap < 20%）
- MTE2 和 V 耗时相当（隐藏 DMA 有收益）

## 核心思路

`TQue<VECIN, 2>` 双缓冲输入，`TQue<VECOUT, 2>` 双缓冲输出。TQue 自动管理 SetFlag/WaitFlag。

## 代码模板

```cpp
// 成员
TQue<QuePosition::VECIN, 2> inQue_;
TQue<QuePosition::VECOUT, 2> outQue_;   // depth 必须 2
TBuf<QuePosition::VECCALC> workBuf_;     // 中间 buffer 不双缓冲

// Init
pipe_->InitBuffer(inQue_, 2, inputSize);
pipe_->InitBuffer(outQue_, 2, outputSize);
pipe_->InitBuffer(workBuf_, workSize);

// CopyIn — MTE2
void CopyIn(uint32_t t) {
    auto inL = inQue_.AllocTensor<float>();
    DataCopyPad(inL, gmIn[offset], params, padParams);
    inQue_.EnQue(inL);
}

// Compute — V
void Compute(uint32_t t) {
    auto inL = inQue_.DeQue<float>();
    auto work = workBuf_.Get<half>();
    // ... 计算 ...
    inQue_.FreeTensor(inL);   // 尽早释放 → MTE2 可写下一 tile
    auto outL = outQue_.AllocTensor<uint8_t>();
    // ... 写结果到 outL ...
    outQue_.EnQue(outL);
}

// CopyOut — MTE3
void CopyOut(uint32_t t) {
    auto outL = outQue_.DeQue<uint8_t>();
    DataCopyPad(gmOut[offset], outL, params);
    outQue_.FreeTensor(outL);
}

// Process
void Process() {
    for (uint32_t t = startTile; t < endTile; t++) {
        CopyIn(t);
        Compute(t);
        CopyOut(t);
    }
}
```

## UB 预算

双缓冲额外：输入 × 2 + 输出 × 2。VECCALC 中间 buffer 不需要双缓冲。

## 已知陷阱

1. **VECOUT depth 必须 ≥ 2** — depth=1 多 tile 死锁（单 tile 正常）
2. **FreeTensor 位置** — 在 Compute 中 inL 不再需要时立即 Free，释放越早 overlap 越好
3. **VECCALC buffer 用 TBuf** — 中间 buffer 不走 TQue
4. **不要混用 TQue 和手动 SetFlag/WaitFlag** — TQue 内部管理 event，手动 event 冲突
5. **FetchEventID 不能跨 tile** — 用 TQue 替代
6. **AllocEventID 在 .asc 直调不可靠** — 多 tile 精度出错
7. **NPU 死锁** — `npu-smi info` + `kill -9` 清理

## Related

- [[kc_kernel_code_patterns_910b]] — shared: AllocTensor, DeQue, EnQue, FreeTensor
- [[api_AllocTensor]] — related_apis references AllocTensor
- [[api_DataCopyPad]] — related_apis references DataCopyPad
- [[api_FreeTensor]] — related_apis references FreeTensor
- [[api_SetFlag]] — related_apis references SetFlag
- [[api_WaitFlag]] — related_apis references WaitFlag
