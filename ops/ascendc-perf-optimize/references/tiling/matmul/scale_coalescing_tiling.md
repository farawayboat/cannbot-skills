# Scale 合并载入（增强层 1）— Tiling 建模门禁与字段差量

> **本文件定位**：[`analysis.md`](analysis.md) **Step 3 增强层 1** 的"Scale 合并载入"建模知识。仅含 *Tiling 侧* 的门禁、补丁字段、相似性判定。pingpong/L1 布局/事件释放等 Kernel 设计细节请阅 [`ascendc-performance-best-practices/reference/matmul/scale_coalescing_design.md`](../../../ascendc-performance-best-practices/reference/matmul/scale_coalescing_design.md)。

> 本优化不是独立策略分支，而是**在 SWAT / A-Full-Load / B-Full-Load 基线 TilingData 上叠加**的一组补丁字段。仅改 Scale 侧的 L1 覆盖范围与 pingpong 周期；A/B 的 `baseM/baseN/baseK/stepK/usedCoreNum` 推导不变。**StreamK 路径下永不进入**。

## 1. 适用性门禁（建模前必过）

建模专家在决定是否为本算子 Shape 输出"小数据块合并载入"相关 TilingData 之前，**必须**按顺序校验：

```text
┌──── 1. 策略条件 ────┐
│ 已走 SWAT 或 A-Full-Load 分支（StreamK 路径不叠加本优化）
│   └─ 未过则标注「不开合并载入」并结束
│
├──── 2. 小数据门槛 ──┐
│ 存在 K 方向的小侧输入：Scale / Bias / LUT / Mask 之一，
│ 单份覆盖 1 个 kL1 时 Bytes < 20 KB
│   └─ 未命中则标注「无小侧输入，不开合并载入」并结束
│
├──── 3. K 循环次数 ─┐
│ kL1Iter = K / kL1 ≥ 4
│   └─ 未命中则标注「K 循环次数不足，合并收益 < 1%，不开」并结束
│
├──── 4. L1 预算 ────┐
│ SCALE_BUFFER_NUM × (scaleAL1OneBuffer + scaleBL1OneBuffer)
│   ≤ L1_SIZE − 已被 A/B pingpong 占用的空间
│ 其中 scaleXL1OneBuffer = baseX × CeilDiv(scaleKL1, 32) × MULTI_BASE_SIZE
│   └─ 未满足时按 §3.2 SCALE_L1_BUFFER_NUM 回退；回退到 2 仍溢出则放弃
│
└──── 5. 整除约束 ───┐
    scaleKL1 % kL1 == 0（scaleKL1 = SCALE_L1_BUFFER_NUM × kL1 天然成立）
      └─ 此条由搜索空间直接保证，无需单独判定
```

全部通过 → 进入 §2 Tiling 增强推导；任何一条不过 → 在输出的 TilingData 里标注"不开合并载入"并给出原因。

## 2. Tiling 增强推导

### 2.1 新增字段（在 SWAT / A-Full-Load TilingData 基础上追加）

| 字段 | 含义 | 取值来源 |
|------|------|---------|
| `scaleL1BufferNum` | Scale 相对 A/B kL1 的 K 覆盖倍数（= `SCALE_L1_BUFFER_NUM`），**新增** | §3.2 搜索 |
| `scaleKL1` | Scale 在 L1 的 K 覆盖（**重新赋值**：= `scaleL1BufferNum × kL1`） | 直接计算 |
| `scaleBufferNum` | Scale 侧 L1 pingpong 深度，**固定为 2** | 常量 |

> `scaleKL1` 字段本身在基线 TilingData 中就存在（SWAT 基线里被置为 `min(A侧窗口, B侧窗口)`）；启用本优化后，**`scaleKL1` 被本推导覆盖**，语义从"Scale 跟随 A/B 的 K 覆盖"变为"Scale 拉长覆盖若干倍 A/B 的 K 覆盖"。对照时 agent 必须在报告中显式说明这一重新赋值。

### 2.2 `SCALE_L1_BUFFER_NUM` 搜索公式（§3 主流程）

参考 `scale_coalescing_design.md` §3.1：按 **"先吃满 20 KB 带宽拐点 → 再校验 L1 预算"** 两步搜索。

```python
# 单次合并后 scale MTE2 字节数
def merged_scale_bytes(baseX, scaleKL1, dtype_scale_bytes=1):
    return baseX * (scaleKL1 // 32) * dtype_scale_bytes  # MX 分组 size=32

# 候选序列：从最大开始，遇 L1 溢出回退
CANDIDATES = [16, 8, 4, 2]

for ratio in CANDIDATES:
    scaleKL1 = ratio * kL1
    scaleA_one_buf = baseM * ceil_div(scaleKL1, 32) * MULTI_BASE_SIZE
    scaleB_one_buf = baseN * ceil_div(scaleKL1, 32) * MULTI_BASE_SIZE
    scale_total   = 2 * (scaleA_one_buf + scaleB_one_buf)   # SCALE_BUFFER_NUM = 2
    ab_total      = (aL1_one_buf + bL1_one_buf) * l1BufferNum * pingpongNum
    if scale_total + ab_total <= L1_SIZE:
        if min(merged_scale_bytes(baseM, scaleKL1), merged_scale_bytes(baseN, scaleKL1)) >= 20 * 1024:
            return ratio   # 首个同时满足带宽拐点 + L1 预算的值
        # 若带宽拐点不满足但 L1 还有空间，继续尝试更小的 ratio 看是否至少能跨 20 KB 门槛
return None   # 回退链用完仍不满足，标注"不开合并载入"
```

典型输出：`baseM=128, baseK=512, kL1=1024, K=8192, dtype_scale=1B` → `ratio=16, scaleKL1=16384=2×K`（受 K 实际长度裁剪为 `min(16×kL1, K)=8192`）。

### 2.3 L1 预算校验（硬约束）

$$
\underbrace{(\text{aL1OneBuf}+\text{bL1OneBuf}) \times \text{l1BufferNum} \times 2}_{\text{A/B pingpong}}
\;+\;
\underbrace{2 \times (\text{scaleAL1OneBuf}+\text{scaleBL1OneBuf})}_{\text{Scale pingpong（合并后）}}
\;\le\; L_1\text{Size}\ (524288\ B)
$$

校验不过 → 回退 `SCALE_L1_BUFFER_NUM`（16 → 8 → 4 → 2）；回退到 2 仍溢出说明 A/B pingpong 已吃满 L1，本优化不可用。

### 2.4 字段下发 TilingData 的字节差异

| 指标 | 未开合并（基线） | 开合并（ratio=16） |
|------|----------------|---------------------|
| `scaleKL1` 字段值 | = `kL1`（e.g. 1024） | = `ratio × kL1`（e.g. 16384 或 K） |
| 单次 scaleA MTE2 Bytes | `baseM × kL1 / 32` ≈ 2 KB | `baseM × scaleKL1 / 32` ≈ 32 KB |
| 整核 scale MTE2 指令数 | `2 × K / kL1` | `2 × K / scaleKL1` = **基线 / 16** |
| L1 占用 | A/B + 2×(baseM+baseN)×kL1/32 ≈ 含 Scale 的一个 buffer | A/B + 2×(baseM+baseN)×scaleKL1/32 |

## 3. 与 SWAT / A-Full-Load 的叠加点

- **SWAT + 合并载入**：SWAT 的 `_calc_scale_kl1()` 产出的 `scaleKL1` 被本推导**覆盖**；其他字段（baseM/N/K、stepK、usedCoreNum、mTailTile/nTailTile 等）不变。
- **A-Full-Load + 合并载入**：A-Full-Load 下 A 本来就大部分驻留 L1，剩余 L1 给 B 流式 + Scale；合并载入只影响 Scale 部分，A 的驻留容量不变。通常此路径下 `SCALE_L1_BUFFER_NUM` 会因 L1 更紧张被回退到 8 或 4。
- **双缓冲档位（`nBufferNum`）**：合并载入叠加后 L1 占用上升，部分 Shape 可能触发 `nBufferNum` 从 4 回退到 2；**这是预期行为**，建模报告中应显式给出 `nBufferNum` 变化。

## 4. 与 StreamK 的互斥性

StreamK 把 K 向分给多个 AIC 核独立累加，每个核上的 `skSingleCoreK` 通常已 ≥ 2048，单次 scale 搬运量天然 ≥ 20 KB，**合并载入的收益不存在**；且 StreamK 强制 `l1BufferNum=2`、workspace 布局固定，L1 预算无法让出给 scale 合并 buffer。**建模时若 Shape 已判定走 StreamK 分支，直接不输出本文件所述字段**。

## 5. TilingData 字段 Diff（SWAT 基线 → 开合并载入）

```diff
  m: M
  n: N
  k: K
  baseM: ...
  baseN: ...
  baseK: ...
  usedCoreNum: ...
  stepK: ...
  nBufferNum: 4 或 2          ← 可能因 L1 占用上升回退
- scaleKL1: kL1                ← 基线：跟随 A/B
+ scaleKL1: SCALE_L1_BUFFER_NUM × kL1   ← 合并后：拉长覆盖
+ scaleL1BufferNum: 16/8/4/2   ← 新增字段，搜索结果
+ scaleBufferNum: 2            ← 新增字段，固定值
  dbL0c: ...
  mTailTile / nTailTile / ...
```

## 6. 建模专家自检清单

- [ ] §1 五条门禁全部走过，结果记录在报告中
- [ ] §2.2 的 `SCALE_L1_BUFFER_NUM` 搜索已给出最终值与回退轨迹（如 `16 → 8` 因 L1 溢出回退一次）
- [ ] §2.3 的 L1 预算不等式已给出**具体字节数**（不能只写公式）
- [ ] 报告中显式标注 `scaleKL1` 字段被重新赋值，以及对比基线的 Bytes 差异（§2.4 表）
- [ ] 若 `nBufferNum` 因合并载入从 4 回退到 2，报告中显式说明
- [ ] 与 StreamK 分支互斥的判断已完成（若走 StreamK，本文件不输出）

## 7. 参考

- 设计/Kernel 实施：[`ascendc-performance-best-practices/reference/matmul/scale_coalescing_design.md`](../../../ascendc-performance-best-practices/reference/matmul/scale_coalescing_design.md)
- 基线 Host 推导（mxfp4/8）：[`mxfp4_with_scale.md §4.5–4.7`](mxfp4_with_scale.md)
- 参考生成器：[`tiling_gen.py`](../../../scripts/tiling/matmul/tiling_gen.py)（当前脚本**尚未实现** `SCALE_L1_BUFFER_NUM` 搜索逻辑；手动对齐本文公式即可）
