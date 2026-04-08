# P040: 小通道 NCHW→NHWC 转置踩坑集

**平台**: ascend910b membase

---

## P040a: Transpose API 对小 C 极慢

**症状**: Transpose(NCHW2NHWC) API 处理 C=3 uint8 耗时 640us（scalar=595us, vec=407us）。
**原因**: API 内部用软件标量循环处理小 C，不走硬件优化路径。
**修复**: 直接用 vnchwconv + Gather，快 10× 以上。

---

## P040b: DataCopyPad(blockLen<32) UB→GM 逐像素提取极慢

**症状**: DataCopyPad(blockLen=3, blockCount=N) MTE3 耗时 545us。
**原因**: 每 block 42ns 固定 DMA setup 开销，N=13000 blocks 累积。
**修复**: 不要用小 blockLen 逐像素写 GM。改为 UB 内 compact 后 burst 写出。

---

## P040c: Gather 不支持 uint8

**症状**: `Gather<uint8_t>` 编译失败或结果错误。
**原因**: 910B 硬件 Gather 指令只支持 uint16/uint32/half/float。
**修复**: 先 Cast uint8→half，再 Gather(half)，再 Cast half→uint8。

---

## P040d: Cast fp32→half 精度丢失

**症状**: fp32 值 97.4727 → half 97.5 → round → 98（应为 97），2% 像素 off-by-1。
**原因**: half 只有 10bit 尾数，非整数值 cast 时发生舍入。
**修复**: Cast 前做 in-place round：
```cpp
auto int32L = fp32L.ReinterpretCast<int32_t>();  // 零 UB 开销
Cast(int32L, fp32L, CAST_ROUND, count);
Cast(fp32L, int32L, CAST_NONE, count);
```

---

## P040e: GM 写字节精确，UB 读写 32B 粒度

**症状**: DataCopyPad UB→GM blockLen=1 源地址跳 32B 而非 1B。
**原因**: UB 读写最小粒度 32B datablock。GM 侧字节精确。
**修复**: 不要假设 UB 可以做 sub-32B stride。需要 compact 操作在 UB 内用 Gather 或标量完成。

---

## P040f: TQue\<VECOUT\> depth 必须 ≥2

**症状**: `TQue<VECOUT, 1>` 在多 tile 循环中死锁（单 tile 正常）。
**原因**: depth=1 时 AllocTensor 和 FreeTensor 在同一 slot 竞争。
**修复**: 改为 `TQue<VECOUT, 2>`。

---

## P040g: FetchEventID 不能跨 tile 复用

**症状**: 跨 tile SetFlag(tile t) → WaitFlag(tile t+1) 导致死锁或精度错误。
**原因**: FetchEventID 一次性，Set+Wait 后自动释放。
**修复**: 用 TQue 自动管理同步，或 FetchEventID per-call（仅限 within-tile Set+Wait）。

---

## P040h: AllocEventID 在 .asc 直调模式不可靠

**症状**: 2 tiles 精度正确，200 tiles 精度错误。
**原因**: .asc 直调模式对 persistent event 管理可能有限制。
**修复**: 用 TQue 替代手动 event 管理。

---

## P040i: MTE3_MTE2 同步不可省略

**症状**: 去掉 MTE3_MTE2 后大 N 时随机精度错误。
**原因**: fp32 buffer 跨 tile 复用，需保证 V(t) 完成后 MTE2(t+1) 才写入。MTE3_MTE2 间接提供此保证。
**修复**: 保留 `SetFlag<MTE3_MTE2>` + `WaitFlag<MTE3_MTE2>` 在每个 tile 末尾。

---

## P040j: NPU 死锁进程阻塞后续 kernel

**症状**: 所有 kernel（包括正确的）都超时挂起。
**原因**: 之前的 kernel 卡死占住 NPU 设备。
**修复**: `npu-smi info` 查看占用进程，`kill -9` 清理。
