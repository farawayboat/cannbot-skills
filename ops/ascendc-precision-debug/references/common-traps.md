# 常见精度陷阱详解

## 陷阱1：FP16 精度不足

### 症状
- 简单计算也有明显误差
- FP16 误差明显大于 FP32
- 多次累加后误差累积

### 原因
FP16 只有约 3-4 位有效数字（FP32 约 6-7 位），在需要高精度的计算中容易丢失精度。

### 解决方案

**混合精度设计原则**：
- 输入/输出保持 FP16（节省带宽和存储）
- 关键中间计算用 FP32（提升精度）
- 累加类操作优先用 FP32

```cpp
// 关键中间值用 FP32
float sum_fp32 = 0.0f;
for (int i = 0; i < n; ++i) {
    sum_fp32 += static_cast<float>(values[i]);  // 先转为 FP32 累加
}
output = static_cast<half>(sum_fp32);  // 最后转回 FP16
```

**典型应用**：Reduce、Sum、Mean、Softmax 等

### Plan 阶段预防
在制定算子开发 Plan 时，主动询问：
> "该算子对精度要求如何？是否需要在中间计算过程中使用 FP32 提升精度？"

---

## 陷阱2：exp/log 溢出

### 症状
- 输出出现 Inf（无穷大）
- 输出出现 NaN（非数值）
- 大输入值结果异常

### 原因
- exp(x) 在 x > 88 时溢出（FP16）
- log(x) 在 x ≤ 0 时无定义

### 解决方案：数值稳定的 Softmax

```cpp
// 先减去最大值，再 exp，避免溢出
half max_val = input[0];
for (int i = 1; i < size; ++i) {
    max_val = max(max_val, input[i]);
}

half exp_sum = 0.0h;
for (int i = 0; i < size; ++i) {
    half shifted = input[i] - max_val;  // 关键！使最大输入为0
    half exp_val = Exp(shifted);
    exp_sum += exp_val;
    output[i] = exp_val;
}

for (int i = 0; i < size; ++i) {
    output[i] = output[i] / exp_sum;
}
```

**数值稳定原理**：
- 减去最大值后，最大输入变为 0，exp(0) = 1
- 其他输入变为负数，exp(负数) < 1
- 避免了 exp(大正数) 溢出

### 其他数值稳定技巧

```cpp
// 稳定的 log-sum-exp（用于 log-softmax）
half max_val = ReduceMax(input);
half sum_exp = 0.0h;
for (int i = 0; i < size; ++i) {
    sum_exp += Exp(input[i] - max_val);
}
output = max_val + Log(sum_exp);  // 数值稳定的 log(sum(exp(x)))

// 稳定的 sigmoid
half sigmoid = 1.0h / (1.0h + Exp(-x));

// 避免 exp(x) 过大的替代方案
// 如果知道 x 的范围，可以预先截断
half safe_exp = Exp(min(x, 10.0h));  // 限制最大指数为 10
```

---

## 陷阱3：减法抵消（Catastrophic Cancellation）

### 症状
- 两个接近的数相减时，误差突然变大
- a ≈ b 时，a - b 结果不准确

### 原因
当两个接近的数相减时，有效数字会大量丢失，导致相对误差增大。

### 示例
```
FP16: 1.234 - 1.233 = 0.001（可能只有 1 位有效数字）
```

### 解决方案

**方法1：重排计算公式**
```cpp
// 原始公式（数值不稳定）
half result = sqrt(x + 1) - sqrt(x);

// 稳定版本（有理化）
half result = 1.0h / (sqrt(x + 1) + sqrt(x));
```

**方法2：提升中间精度**
```cpp
// 使用 FP32 进行减法运算
float diff_fp32 = static_cast<float>(a) - static_cast<float>(b);
half result = static_cast<half>(diff_fp32);
```

**方法3：使用数学等价变换**
```cpp
// 例如：计算 1 - cos(x)
// 不稳定：1 - cos(x)
// 稳定：2 * sin(x/2)^2
```

---

## 陷阱4：Reduce 操作精度损失

### 症状
- Reduce 结果误差比逐元素操作大
- Sum/Mean 等聚合操作精度不足

### 原因
Reduce 操作涉及多次累加，FP16 精度不足导致误差累积。

### 解决方案

```cpp
// 使用 FP32 累加器
float sum_fp32 = 0.0f;
for (int i = 0; i < size; ++i) {
    sum_fp32 += static_cast<float>(input[i]);
}
output = static_cast<half>(sum_fp32);

// ReduceMax/ReduceMin 不受影响，可以保持 FP16
half max_val = ReduceMax(input);  // FP16 足够

// ReduceSum/ReduceMean 建议使用 FP32
float mean_fp32 = 0.0f;
for (int i = 0; i < size; ++i) {
    mean_fp32 += static_cast<float>(input[i]);
}
mean_fp32 /= static_cast<float>(size);
```

---

## 陷阱5：除零风险

### 症状
- 输出出现 NaN
- 输出出现异常大的数值

### 解决方案

```cpp
// 方法1：添加小常数（Epsilon）
half eps = 1e-7h;
half safe_div = numerator / (denominator + eps);

// 方法2：条件判断
half eps = 1e-7h;
half safe_div = (abs(denominator) < eps) ? 0.0h : numerator / denominator;

// 方法3：使用最大值保护
half safe_div = numerator / max(denominator, eps);
```

---

## 陷阱6：硬件约束不满足

### 症状
- 特定输入规模结果异常
- 正常规模正常，边界规模错误

### 典型案例：SoftmaxV5

**发现**：ReduceMax/ReduceSum 在列数 < 8 时计算不正确

**原因**：硬件 reduce 操作的约束

**解决方案**：
```cpp
// 添加输入验证
if (cols < 8) {
    printf("Error: cols must be >= 8 (got %d)\n", cols);
    return;
}

// 或在文档中明确说明约束
// 已知限制：列数必须 ≥ 8
```

### 常见硬件约束

| 约束类型 | 要求 | 检查方法 |
|---------|------|---------|
| Reduce 操作 | 最小元素数 ≥ 8 | 检查 reduce 维度大小 |
| 数据对齐 | 32 字节对齐 | 检查尾轴长度 |
| 单次处理上限 | 受 UB 容量限制 | 大数据需要分块 |

**32 字节对齐参考**：
| 数据类型 | 每元素字节数 | 32 字节对齐元素数 |
|---------|-------------|----------------|
| FP16 | 2 字节 | 16 个元素 |
| FP32 | 4 字节 | 8 个元素 |
| INT8 | 1 字节 | 32 个元素 |

---

## 陷阱7：类型转换精度损失

### 症状
- FP32 → FP16 转换后精度下降
- 多次转换累积误差

### 解决方案

```cpp
// 避免不必要的类型转换
// 不推荐：频繁转换
half temp = static_cast<half>(float_value);
float result = static_cast<float>(temp);

// 推荐：保持一种类型
float result = float_value;  // 尽量用 FP32 计算

// 只在必要时转换
half output = static_cast<half>(final_result_fp32);
```

---

## 陷阱8：Cast API RoundMode 使用错误 ⭐

### 症状
- Cast 后数据完全错误（不是精度问题，是数据混乱）
- 多行数据输出完全相同
- 错误与 RoundMode 选择有关，而非精度损失

### 原因
Cast API 的 `RoundMode` 参数选择错误。关键认知：

**`CAST_NONE` 的语义**：在转换有精度损失时表示 `CAST_RINT` 模式，**不涉及精度损失时表示不舍入**。

### 正确用法

| 转换方向 | RoundMode | 原因 |
|---------|-----------|------|
| half → float | `CAST_NONE` | 低→高精度，无精度损失，不需要舍入 |
| float → half | `CAST_ROUND` | 高→低精度，有精度损失，需要舍入 |

### 错误示例

```cpp
// ❌ 错误：half → float 使用 CAST_ROUND
AscendC::Cast<float, half>(xLocal, xLocalHalf, AscendC::RoundMode::CAST_ROUND, cols);
// 结果：数据完全错误，多行输出相同
```

### 正确示例

```cpp
// ✅ 正确：half → float 使用 CAST_NONE
AscendC::Cast<float, half>(xLocal, xLocalHalf, AscendC::RoundMode::CAST_NONE, cols);

// ✅ 正确：float → half 使用 CAST_ROUND
AscendC::Cast<half, float>(yLocalHalf, xLocal, AscendC::RoundMode::CAST_ROUND, cols);
```

### RoundMode 完整说明

```cpp
enum class RoundMode {
    CAST_NONE = 0,   // 无精度损失时不舍入，有精度损失时等同 CAST_RINT
    CAST_RINT,       // 四舍六入五成双（银行家舍入）
    CAST_FLOOR,      // 向负无穷舍入
    CAST_CEIL,       // 向正无穷舍入
    CAST_ROUND,      // 四舍五入
    CAST_TRUNC,      // 向零舍入
    CAST_ODD,        // 最近邻奇数舍入
    CAST_HYBRID,     // 随机舍入（特定场景）
};
```

### 实战案例：SoftmaxV5 FP16 混合精度

```cpp
__aicore__ inline void ComputeFp16()
{
    // Step 1: half → float（低→高精度）
    AscendC::Cast<float, half>(xLocal, xLocalHalf, AscendC::RoundMode::CAST_NONE, cols);
    
    // Step 2: 在 FP32 上进行 softmax 计算
    // ... ReduceMax, Adds, Exp, ReduceSum, Muls ...
    
    // Step 3: float → half（高→低精度）
    AscendC::Cast<half, float>(yLocalHalf, xLocal, AscendC::RoundMode::CAST_ROUND, cols);
}
```

### 预防措施

1. **使用 Cast API 前，必须查阅官方文档确认 RoundMode**
2. **低精度 → 高精度：使用 `CAST_NONE`**
3. **高精度 → 低精度：使用 `CAST_ROUND` 或其他舍入模式**

---

## 陷阱9：输出全为 0 ⭐⭐⭐

### 症状
- 输出数据全部为 0 或随机错误
- 预期有值但实际为 0

### 原因1：流水线同步问题（EnQue/DeQue 缺失）⭐⭐⭐

**核心问题**：DataCopy 是异步 DMA，立即返回。直接使用搬运后的数据可能读到未完成的旧数据。

| 模式 | 代码 | 评价 |
|------|------|------|
| ❌ 错误 | `DataCopy(x, gm, n); Compute(x);` | 缺少同步 |
| ✅ 正确 | `DataCopy → EnQue → DeQue → Compute` | 推荐 |
| ⚠️ 调试 | `DataCopy → PipeBarrier → Compute` | 验证用 |

```cpp
// ❌ 错误
LocalTensor<T> x = allocator.Alloc<T, 64>();
DataCopy(x, xGm, count);
Cast<half, int8_t>(xHalf, x, ...);  // ⛔️ 数据可能未就绪

// ✅ 正确：EnQue/DeQue
void CopyIn() {
    LocalTensor<T> x = inQueue.AllocTensor<T>();
    DataCopy(x, xGm, count);
    inQueue.EnQue(x);
}
void Compute() {
    LocalTensor<T> x = inQueue.DeQue<T>();  // 等待数据就绪
    Cast<half, int8_t>(xHalf, x, ...);
    inQueue.FreeTensor(x);
}

// ⚠️ 调试验证：临时加 PipeBarrier
DataCopy(x, xGm, count);
PipeBarrier<PIPE_ALL>();  // 若结果正确则确认是同步问题
```

### 原因2：DataCopy 非 32 字节对齐

**问题**：`DataCopy(dst, src, count)` 要求 `count * sizeof(T)` 是 32 字节对齐。

| 数据类型 | 32B 对齐元素数 |
|---------|---------------|
| FP16 | 16, 32, 48... |
| FP32/INT32 | 8, 16, 24... |
| INT8 | 32, 64, 96... |

```cpp
// ❌ 错误：8 字节非对齐
DataCopy(indicesGm, indicesLocal, 2);  // 2 * 4 = 8B

// ✅ 正确：使用 DataCopyPad
DataCopyExtParams p{1, rowsThisCore * sizeof(int32_t), 0, 0};
DataCopyPad(indicesGm, indicesLocal, p);
```

### 原因3：GlobalTensor.SetValue

**问题**：GlobalTensor.SetValue 可能不生效。

```cpp
// ❌ 避免
outGm.SetValue(0, 10);

// ✅ 推荐
LocalTensor<T> tmp = buf.Get<T>();
tmp.SetValue(0, value);
DataCopyPad(dstGm, tmp, {1, sizeof(T), 0, 0});
```

### 诊断流程

```
输出全为 0？
│
├─ [1] 检查流水线同步 ⭐⭐⭐
│   └─ DataCopy 后有 EnQue/DeQue？
│       └─ 否 → 添加同步（临时用 PipeBarrier 验证）
│
├─ [2] 检查数据对齐
│   └─ count * sizeof(T) 是 32 的倍数？
│       └─ 否 → 改用 DataCopyPad
│
└─ [3] 检查 GlobalTensor
    └─ 使用了 SetValue？
        └─ 是 → 改用 LocalTensor + DataCopyPad
```

### 实战案例

**Abs 算子输出全为 0**：
- 原因：DataCopy 后直接 Cast，缺少同步
- 修复：改用 EnQue/DeQue 机制

**ArgMax 40核失败**：
- 原因：每核输出 8B，非 32B 对齐
- 修复：改用 DataCopyPad

---

## 陷阱10：量化场景对齐不足 ⭐

### 症状
- MX量化场景Scale计算错误
- Scale末尾值为脏数据
- 量化精度偶现失败

### 原因

MX量化有特殊对齐要求：
| 场景 | 对齐要求 | 说明 |
|-----|---------|------|
| Scale计算 | 128B对齐 | 每32值算1个scale，输出需偶数 |
| Scale搬入 | 128B对齐 | 避免搬入脏数据 |
| Token填充 | 128B对齐 | 避免scale计算错误 |

### 解决方案

```cpp
// MX量化填充计算
// 原错误：仅64对齐
int aligned_64 = ((H + 63) / 64) * 64;  // ❌ 不够

// 正确：128对齐
int aligned_128 = ((H + 127) / 128) * 128;  // ✅ 正确

// 示例：H=7836
// 64对齐：7872 → scale末尾错误
// 128对齐：7936 → scale正确
```

### 典型案例

**dispatchv2 mxfp量化**：
- 原因：MX量化仅64对齐，需128对齐
- 症状：dynamic_scales单卡失败
- 修复：改为128对齐填充

---

## 陷阱11：量化模式混淆 ⭐

### 症状
- perblock/mxfp/pertensor场景精度异常
- Tiling切分未区分量化模式
- 走错量化路径

### 原因

不同量化模式有不同切分策略：
| 模式 | 特点 | Tiling切分 |
|-----|------|----------|
| PerBlock | 按block量化 | block粒度切分 |
| MXFP8 | MX标准量化 | 32元素组scale |
| PerTensor | 整tensor量化 | tensor粒度切分 |

### 解决方案

```cpp
// 量化模式判断
enum QuantMode {
    PER_BLOCK,
    MXFP8,
    PER_TENSOR
};

// Tiling 根据模式选择切分策略
if (quant_mode == MXFP8) {
    // MXFP8: 32元素组scale
    block_size = 32;
} else if (quant_mode == PER_BLOCK) {
    // PerBlock: 按block
    block_size = tiling_block_size;
} else {
    // PerTensor: 整tensor
    block_size = total_size;
}
```

### 典型案例

**allgathermatmulv2 pertensor/mxfp失败**：
- 原因：未区分perblock/mxfp/pertensor切分差异
- 修复：根据模式选择不同Tiling切分

---

## 陷阱12：量化地址偏移计算错误 ⭐

### 症状
- 非连续量化精度失败
- 量化后数据踩踏
- Scale数据被覆盖

### 原因

量化后数据量减小，地址偏移需重新计算：
```cpp
// 错误：按原数据大小计算偏移
offset = size * sizeof(T);  // ❌ 未考虑压缩比

// 正确：按量化后数据大小计算
// MXFP8: 1 byte per element (压缩比 1:2 或 1:4)
offset = quant_size * sizeof(int8_t);  // ✅
```

### 解决方案

```cpp
// 非连续量化场景
// 问题：多段非连续输入量化后可能落入同一32B范围

// 检查是否落入同一对齐范围
int start_block = (offset_start / 32);
int end_block = (offset_end / 32);

if (start_block == end_block) {
    // 需特殊处理，避免踩踏
    // 添加额外填充或调整搬入顺序
}
```

### 典型案例

**aclnnAlltoallQuantMatmul非连续量化失败**：
- 原因：量化后不同block间32B连续排布假设不正确
- 修复：检查非连续输入是否落入同一32B范围

---

## 陷阱13：集合通信 Base 对齐缺失 ⭐

### 症状
- 8卡场景精度失败
- 2p正常，8p失败
- 集合通信API偶现失败

### 原因

高阶API要求BaseM/BaseN/BaseK按分形对齐：
```cpp
// 分形对齐要求
// 典型分形大小：16

// 检查对齐
bool aligned = (BaseM % 16 == 0) && (BaseN % 16 == 0) && (BaseK % 16 == 0);
```

### 解决方案

```cpp
// 分形对齐计算
int fractal_size = 16;

// 调整Base值
BaseM = ((BaseM + fractal_size - 1) / fractal_size) * fractal_size;
BaseN = ((BaseN + fractal_size - 1) / fractal_size) * fractal_size;
BaseK = ((BaseK + fractal_size - 1) / fractal_size) * fractal_size;
```

### 典型案例

**allgatherv1 8p失败**：
- 原因：BaseM/BaseN/BaseK未按分形对齐
- 症状：2p evb正常，8p server失败
- 修复：添加分形对齐

---

## 陷阱14：集合通信 SetVecTile 影响寻址 ⭐

### 症状
- 修改切块方式后精度失败
- shmem_signal功能异常
- 特定场景通信失败

### 原因

SetVecTile修改切块方式后，影响shmem_signal寻址：
```cpp
// SetVecTile 修改切块
SetVecTile(tile_params);

// shmem_signal 寻址可能受影响
// 需重新计算信号地址
```

### 解决方案

```cpp
// 切块方式修改后，检查寻址
// 1. 确认 shmem_signal 地址计算是否依赖切块参数
// 2. 切块改变后重新计算地址

// 检查点：
// - 信号地址是否与tile参数关联？
// - tile改变后地址是否重新计算？
```

### 典型案例

**Allreduce setvectile失败**：
- 原因：setvectile影响shmem_signal寻址
- 修复：切块方式改变后重新计算寻址

---

## 陷阱15：Tiling Token=0 场景遗漏 ⭐

### 症状
- 输出全0
- 专家0分配Token为0时失败
- 共享专家未计算

### 原因

MoE场景Token分配为0时，Tiling参数M=0，导致：
```cpp
// Tiling根据专家0 tokens生成M
if (tokens_for_expert[0] == 0) {
    M = 0;  // ❌ 导致kernel跳过计算
}
```

### 解决方案

```cpp
// 正确处理Token=0
// 1. 共享专家 vs 路由专家 分离判断
// 2. 不以专家0的tokens作为M计算依据

// Dump Tiling参数验证
printf("tiling: expert_id=%d, tokens=%d, M=%d\n",
       expert_id, tokens_for_expert[expert_id], M);

// 检查M是否为0
if (M == 0) {
    // 检查是否应该跳过？还是计算逻辑错误？
}
```

### 典型案例

**quantgmmalltoallv 输出全0**：
- 原因：专家0 tokens=0 → M=0 → kernel未进入计算
- 修复：不以专家0作为M计算依据

---

## 陷阱16：三维 Shape 强行合轴 ⭐

### 症状
- 三维(b,s,k)场景失败
- 合轴(bs,k)计算错误
- MatMul结果不匹配

### 原因

公式化Tiling未支持三维场景，强行合轴：
```cpp
// 原始shape: (batch, seq, hidden)
// 强行合轴: (batch*seq, hidden)

// 问题：与后续MatMul计算未对齐
```

### 解决方案

```cpp
// 检查三维支持
// 方案1：支持三维Tiling
// 方案2：合轴后确保与MatMul对齐

// 验证合轴逻辑
int M_merged = batch * seq;
int K = hidden;

// 检查是否与MatMul M/K一致
```

### 典型案例

**QuantMatmuAllReduceV4 mx量化失败**：
- 原因：三维强行合轴(bs,k)，未与MatMul对齐
- 修复：支持三维Tiling或调整合轴策略

---

## 陷阱17：Fusion Pass 未识别 ⭐

### 症状
- transpose图外执行失败
- mx量化.t()位置错误
- 组网失败

### 原因

Fusion Pass需要识别计算图节点：
| 场景 | 要求 | 原因 |
|-----|------|------|
| KC量化 | .t()可在forward外 | 不走fusion pass |
| MX量化 | .t()必须在forward内 | 走fusion，需识别节点 |

### 解决方案

```python
# KC量化：.t() 可在 forward 外
class ModelKC:
    def __init__(self):
        self.x2 = None

    def forward(self, x):
        x2 = x.t()  # 或 self.x2 = x.t() 在外部
        return self.op(x2)

# MX量化：.t() 必须在 forward 内
class ModelMX:
    def forward(self, x):
        x2 = x.t()  # 必须在这里
        return self.op(x2)

# 原因：fusion pass会找transpose节点，修改transpose_x2属性
# 若在forward外，计算图中无该节点，fusion无法执行
```

### 典型案例

**aclnnAlltoAllQuantMatmul transpose图外失败**：
- 原因：mx量化.t()在forward外，fusion未识别
- 修复：.t()移到forward内

---

## 陷阱18：空 Tensor 拦截不统一 ⭐

### 症状
- m=0正常，n=0失败
- 空Tensor处理不一致
- 精度比对失败

### 原因

ACLNN层对空Tensor拦截逻辑不统一：
```cpp
// m=0 拦截
if (m == 0) {
    return success;  // 一种处理
}

// n=0 拦截
if (n == 0) {
    return error;    // 另一种处理 → 不统一！
}
```

### 解决方案

```cpp
// 统一空Tensor处理
if (m == 0 || n == 0) {
    // 统一逻辑
    return handle_empty_tensor();  // 同样处理
}

// 或明确区分并文档化
```

### 典型案例

**allgatherv2 n=0失败**：
- 原因：m=0拦截返回成功，n=0报错拦截
- 修复：统一空Tensor处理逻辑

---

## 陷阱19：偶现精度问题（流水同步） ⭐⭐⭐

### 症状
- 同一用例有时通过有时失败
- 批跑失败单跑通过
- 大shape场景失败

### 原因

流水线同步缺失导致数据竞争：
```cpp
// Duplicate后立即Scalar操作
Duplicate(statusTensor_, ...);
// 缺少同步
ScalarOperation(statusTensor_);  // ❌ 可能读到未完成数据
```

### 解决方案

```cpp
// 添加流水同步
Duplicate(statusTensor_, ...);
SyncFuncAscendC::HardEvent::V_S();  // ✅ 等待Duplicate完成
ScalarOperation(statusTensor_);
```

### 典型案例

**dispatch_combine批跑偶现失败**：
- 原因：statusTensor_ Duplicate与Scalar间同步缺失
- 症状：批跑失败，单跑通过
- 修复：添加V_S同步

---

## 陷阱10：模板特化缺失导致类型推导错误 ⭐⭐⭐（新增）

### 症状
- FP32 通过但 BF16/FP16 失败
- 输入 dtype 与实际处理 dtype 不一致
- 新增 dtype 支持（如 BF16）后精度问题
- 类似算子 v1 版本正常，v2 版本失败
- **BF16 失败但 FP16 通过**

### 原因
模板特化只适配了部分 dtype（如 FP16），缺少新 dtype（如 BF16）的特化，导致编译器按默认模板推导出错误的类型。

> **核心认知**：这是精度问题的**隐形杀手**，比显式 Cast RoundMode 错误更隐蔽，因为编译器自动推导，无显式代码。

### 典型案例：BiasType 特化缺失（matmulreducescatterv2）

```cpp
// ❌ 问题代码：只有 FP16 特化
template <class T>
struct BiasType {
    using type = float;  // 默认类型
};

template <>
struct BiasType<half> {
    using type = half;  // FP16特化存在
};

// ❌ 缺少 BF16 特化 → BiasType<bfloat16_t>::type 推导为 float

// 实际行为：
// 输入 BF16 → BiasType<bfloat16_t> → 推导为 float（而非 bfloat16_t）
//            ↓
//        bias 类型不匹配 → 整个计算链精度错误
//        FP32 通过（因为 FP32 路径不受 BiasType 影响）
//        BF16 失败（因为 bias 类型推导错误）

// ✅ 修复：添加 BF16 特化
template <>
struct BiasType<bfloat16_t> {
    using type = bfloat16_t;
};
```

### 影响范围
- **bias 处理链**：BiasType、OffsetType、ScaleType、DtypeTraits 等
- **数据搬运**：GlobalTensor<推导类型> vs GlobalTensor<输入类型>
- **API调用**：SetBias(biasGlobal_[...]) 类型不匹配
- **模板参数**：所有依赖类型推导的模板类

### 诊断方法

**方法1：grep搜索模板特化**
```bash
# 搜索所有 BiasType 特化
grep -rn "struct BiasType<" --include="*.h" --include="*.cpp"

# 检查是否存在 BF16 特化
grep -rn "struct BiasType<bfloat16_t>" --include="*.h" --include="*.cpp"
```

**方法2：对比版本差异**
```bash
# 对比 v1（工作版本）和 v2（失败版本）
diff v1/common_def.h v2/common_def.h

# 查找 v1 中是否有 BF16 相关适配
grep -rn "bfloat16_t" v1_dir/ --include="*.h" --include="*.cpp"
```

**方法3：编译器类型检查**
```cpp
// 在代码中插入类型打印（调试用）
using ActualBiasT = typename BiasType<bfloat16_t>::type;
printf("ActualBiasT: %s\n", typeid(ActualBiasT).name());
// 预期输出：bfloat16_t
// 实际输出：float（说明推导错误）
```

### 解决方案

**方案1：补全模板特化（推荐）**
```cpp
template <>
struct BiasType<bfloat16_t> {
    using type = bfloat16_t;
};

// 其他可能缺失的特化
template <>
struct OffsetType<bfloat16_t> {
    using type = bfloat16_t;
};
```

**方案2：kernel侧适配（如v1做法）**
```cpp
// 在 kernel 中显式处理 BF16 → FP32
if constexpr (std::is_same_v<T, bfloat16_t>) {
    // 将 BF16 bias 转为 FP32 处理
    CastBiasToFP32();
    ProcessWithFP32Bias();
    CastOutputToBF16();
}
```

### 预防措施

**开发阶段**：
1. 新增 dtype 支持时，**必须检查所有模板特化**
2. 使用自动化检查脚本验证完整性
3. 参考已通过的 dtype（如 FP16）的特化列表

**代码检视阶段**：
1. 检查模板特化列表是否覆盖所有支持的 dtype
2. 对比已通过测试的 dtype 与新增 dtype 的处理差异
3. 确认默认模板定义是否合理

**测试阶段**：
1. FP32 + FP16 + BF16 三种 dtype 都必须测试
2. 交叉验证：确保新增 dtype 的测试覆盖所有特化场景

### 实战教训

> **matmulreducescatterv2 BF16精度问题诊断反思**：
> 
> **错误定位**：曾将问题定位为"Cast RoundMode错误"
> 
> **实际根因**：BiasType<bfloat16_t>模板特化缺失
> 
> **教训**：
> 1. 模板特化缺失是**隐形杀手**，比显式Cast更隐蔽
> 2. FP32通过说明核心算法正确，但不能直接推断为"精度转换问题"
> 3. 必须优先检查类型推导，而非直接排查API用法
> 4. 版本对比（v1/v2）是定位根因的捷径

---

## 陷阱排查清单（修订版）

当遇到精度问题时，按顺序检查：

- [ ] **输入dtype vs 实际处理dtype是否一致？**（检查模板特化）⭐⭐⭐
- [ ] **是否有版本对比线索？**（v1通过v2失败）⭐⭐
- [ ] **输出是否全为 0？**（检查 DataCopy 对齐 / GlobalTensor.SetValue）⭐⭐⭐
- [ ] 是否使用了 Cast API？（检查 RoundMode 是否正确）⭐
- [ ] 是否使用了 FP16 累加器？（改用 FP32）
- [ ] 是否有 exp/log 操作？（检查溢出）
- [ ] 是否有接近数的减法？（重排公式或提升精度）
- [ ] 是否有 Reduce 操作？（使用 FP32 累加器）
- [ ] 是否有除法？（检查除零保护）
- [ ] 是否满足硬件约束？（对齐、最小元素数）
- [ ] 类型转换是否合理？（避免不必要转换）

### 新增检查（量化场景）
- [ ] **MX量化Scale对齐是否为128B？**（而非64B）⭐
- [ ] **量化模式是否区分？**（perblock/mxfp/pertensor）⭐
- [ ] **量化后地址偏移是否重新计算？**（考虑压缩比）⭐
- [ ] Golden脚本PyTorch版本是否一致？

### 新增检查（集合通信）
- [ ] **多卡场景Base是否分形对齐？**（BaseM/N/K）⭐
- [ ] **SetVecTile后shmem_signal寻址是否正确？** ⭐
- [ ] 多卡流水同步是否完善？

### 新增检查（Tiling与边界）
- [ ] **Tiling M/K/N是否为0？**（Dump验证）⭐
- [ ] **Token=0场景是否有正确分支？**（共享专家/路由专家）
- [ ] 三维Shape是否正确处理？（合轴对齐）

### 新增检查（框架与图编译）
- [ ] **MX量化.t()是否在forward内？**（Fusion Pass识别）⭐
- [ ] **空Tensor拦截是否统一？**（m=0 vs n=0）
- [ ] Transpose是否被正确融合？

### 新增检查（偶现问题）
- [ ] **批跑是否失败？**（流水同步问题）⭐⭐⭐
- [ ] **Duplicate/Scalar间是否有同步？**
- [ ] **多核分核前后是否有全核同步？**
