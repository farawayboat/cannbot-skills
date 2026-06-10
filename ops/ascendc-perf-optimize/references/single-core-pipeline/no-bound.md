# 无 Bound 优化策略

## 判定条件

- 各硬件单元利用率均不高
- 无明显单一瓶颈
- 总吞吐量未达预期

## 仿真图分析要点

- 识别流水线气泡与等待区间
- 检查搬移-计算 overlap 度
- 标记 UnitFlag 同步点，检查是否可以进一步减少

---

## 策略 1：开 PingPong

| 操作 | 说明 |
|------|------|
| Double Buffer | 搬入与计算交替进行，隐藏搬移延迟 |
| 双路流水编排 | 使用 Set/Dst 双队列实现搬移-计算 overlap |
| PingPong 粒度调优 | 控制每次搬移量，确保计算时间 ≥ 搬移时间 |

## 策略 2：MMAD 与 Fixp 间 UnitFlag

| 操作 | 说明 |
|------|------|
| UnitFlag 信号 | MMAD 输出 → Fixp 输入通过 UnitFlag 同步，避免同步开销 |
| 减少 Barrier | 以 UnitFlag 替代显式同步指令 |

## 策略 3：减少单次搬运量

| 操作 | 说明 |
|------|------|
| 避免全量搬移 | 仅搬移当前计算所需数据 |
| 渐进式搬移 | 边算边搬，不积压数据 |

## 策略 4：Preload

| 操作 | 说明 |
|------|------|
| 提早搬入下一轮数据 | 在当前计算未完成时启动下一批数据搬移 |
| 预取指令提前发射 | 利用 MTE2 的空闲窗口 |
| 调整 Preload 窗口大小 | 匹配计算耗时，避免搬移完成但计算未完成 |

## 策略 5：指令提早发射

| 操作 | 说明 |
|------|------|
| 搬移指令提前发射 | 不等待当前计算完全结束 |
| 计算指令流水线填充 | 减少流水线气泡 |

## 策略 6：Vec 指令融合减少重复搬运

| 操作 | 说明 |
|------|------|
| 识别重复搬移模式 | 同一数据被多次搬入的场景 |
| 融合 Vec 操作 | 在寄存器内连续处理，消除中间搬出搬入 |
| 一次性搬入多次复用 | 数据驻留 UB 期间完成所有消费 |

## 策略 7：临时 buffer 不占用 in/out 队列，保住 PingPong

| 操作 | 说明 |
|------|------|
| 识别反模式 | Compute 中从 in/out TQue 额外 AllocTensor 当临时 buffer，一次占走 DB=2 的两个 buffer，PingPong 实际失效 |
| 症状 | 当前 tile 的 VEC 必须等上一 tile 的 MTE3 写回释放 buffer，MTE3 与 VEC 串行，流水出现周期性气泡 |
| 原地计算 | 元素级算子在输入 tensor 上原地连续计算，最后一条指令写输出 tensor，不申请临时 buffer |
| 独立 scratch | 必须中转时（如 bf16 cast 到 f32），用独立 VECCALC 队列/TBuf，不与 VECIN/VECOUT 抢 DB buffer |

### 示例（sigmoid fp32）

反模式——scratch 从 outQueue 申请，占走输出队列两个 DB buffer：

```cpp
auto outLocal = outQueue_.AllocTensor<float>();
auto tmpLocal = outQueue_.AllocTensor<float>();   // 反模式：DB=2 的 outQueue 被一次占满

AscendC::Neg(tmpLocal, inLocal, count);
AscendC::Exp(tmpLocal, tmpLocal, count);
AscendC::Adds(tmpLocal, tmpLocal, 1.0f, count);
AscendC::Reciprocal(outLocal, tmpLocal, count);

outQueue_.FreeTensor(tmpLocal);
outQueue_.EnQue<float>(outLocal);
```

修复——在输入 tensor 上原地计算，输出队列仅占 1 个 buffer：

```cpp
auto xLocal = inQueueX.DeQue<float>();
auto yLocal = outQueueY.AllocTensor<float>();

AscendC::Muls(xLocal, xLocal, -1.0f, count);      // 原地：-x
AscendC::Exp(xLocal, xLocal, count);              // 原地：exp(-x)
AscendC::Adds(xLocal, xLocal, 1.0f, count);       // 原地：1 + exp(-x)
AscendC::Reciprocal(yLocal, xLocal, count);       // 最后一条写 yLocal

outQueueY.EnQue<float>(yLocal);
inQueueX.FreeTensor(xLocal);
```

效果：输出恢复双缓冲，MTE3 与 VEC 重叠，4M elems / 64 核 warm 时延 19.2us → 6.5us。

## Tiling 修正建议

- 调整 tile 粒度以实现搬移-计算平衡
- 优化 PingPong 分段大小
- 调整 Preload 窗口大小与时间节点
