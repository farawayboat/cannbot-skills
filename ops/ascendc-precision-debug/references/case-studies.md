# 实战调试案例

## 案例1：SoftmaxV5 精度调试

### 问题描述

Softmax 算子在特定输入规模下输出精度不符合预期，验证脚本报告精度失败。

### 调试过程

#### Step 1: 最小可复现测试

```bash
# 从最小形状开始，32字节对齐
./softmaxv5 16 16 8 fp32

# 如果通过，测试 FP16
./softmaxv5 16 16 8 fp16
```

**结果**：小规模测试通过，大规模测试失败

#### Step 2: 误差分析

```python
# 分析误差分布
pred = np.load('output.npy')
truth = np.load('expected.npy')
error = np.abs(pred - truth)

print(f"Max error: {error.max():.2e}")
print(f"Mean error: {error.mean():.2e}")

# 找出最差样本
worst_idx = error.argmax()
print(f"Worst @{worst_idx}: pred={pred.flat[worst_idx]}, truth={truth.flat[worst_idx]}")
```

**发现**：误差主要集中在特定列

#### Step 3: 二分拆解验证

```cpp
// Softmax 公式: softmax(x) = exp(x-max) / sum(exp(x-max))

// 第1步：验证 ReduceMax
half max_val = ReduceMax(input);
printf("Step1 - max: %.6f\n", static_cast<float>(max_val));

// 第2步：验证广播后的 Sub
for (int i = 0; i < size; ++i) {
    half shifted = input[i] - max_val;
    if (i < 3) {
        printf("Step2 - shifted[%d]: %.6f (input=%.6f, max=%.6f)\n",
               i, static_cast<float>(shifted),
               static_cast<float>(input[i]), static_cast<float>(max_val));
    }
}

// 第3步：验证 Exp
for (int i = 0; i < size; ++i) {
    half exp_val = Exp(input[i] - max_val);
    if (i < 3) {
        printf("Step3 - exp[%d]: %.6f\n", i, static_cast<float>(exp_val));
    }
}

// 第4步：验证 ReduceSum
half exp_sum = ReduceSum(exp_values);
printf("Step4 - exp_sum: %.6f\n", static_cast<float>(exp_sum));

// 第5步：验证归一化
for (int i = 0; i < size; ++i) {
    output[i] = exp_values[i] / exp_sum;
    if (i < 3) {
        printf("Step5 - output[%d]: %.6f\n", i, static_cast<float>(output[i]));
    }
}

// 验证：输出之和应该接近1
half output_sum = ReduceSum(output);
printf("Verification - output_sum: %.6f (should be 1.0)\n",
       static_cast<float>(output_sum));
```

**Step 4: 边界条件测试**

```bash
# 测试硬件约束边界
./softmaxv5 8 8 8 fp32    # 最小列数=8
./softmaxv5 16 8 8 fp16   # FP16 最小列数

# 测试大规模
./softmaxv5 1024 256 8 fp32

# 测试非方形
./softmaxv5 256 512 4 fp32
```

**关键发现**：
- 列数必须 ≥ 8，否则 ReduceMax/ReduceSum 计算不正确
- 这是硬件 reduce 操作的约束

#### Step 5: 解决方案

1. 添加输入验证：
```cpp
if (cols < 8) {
    printf("Error: cols must be >= 8 (got %d)\n", cols);
    return;
}
```

2. 在文档中明确说明这一约束：
```markdown
## 已知限制
- 列数必须 ≥ 8（硬件 Reduce 操作约束）
```

### 经验总结

| 问题 | 根因 | 解决方案 |
|-----|------|---------|
| 特定规模精度异常 | 硬件约束不满足 | 添加输入验证 + 文档说明 |
| Reduce 结果错误 | 列数 < 8 | 确保列数 ≥ 8 |

---

## 案例2：Sinh 算子 FP16 精度不足

### 问题描述

Sinh 算子在 FP16 下精度明显不足，相对误差超过 1%。

### 数学公式

```
sinh(x) = (exp(x) - exp(-x)) / 2
```

### 调试过程

#### Step 1: FP32 vs FP16 对比

```python
# FP32 测试
result_fp32 = sinh_fp32(test_input)
error_fp32 = np.abs(result_fp32 - expected)
print(f"FP32 max error: {error_fp32.max():.2e}")  # ~1e-6

# FP16 测试
result_fp16 = sinh_fp16(test_input)
error_fp16 = np.abs(result_fp16 - expected)
print(f"FP16 max error: {error_fp16.max():.2e}")  # ~1e-2
```

**发现**：FP16 误差明显大于 FP32

#### Step 2: 二分调试

```cpp
// 拆解计算步骤
half x = 1.5h;

// 第1步：exp(x)
half exp_x = Exp(x);
printf("exp(%.2f) = %.6f\n", static_cast<float>(x), static_cast<float>(exp_x));

// 第2步：exp(-x)
half exp_neg_x = Exp(-x);
printf("exp(%.2f) = %.6f\n", static_cast<float>(-x), static_cast<float>(exp_neg_x));

// 第3步：减法
half numerator = exp_x - exp_neg_x;
printf("numerator = %.6f - %.6f = %.6f\n",
       static_cast<float>(exp_x),
       static_cast<float>(exp_neg_x),
       static_cast<float>(numerator));

// 第4步：除法
half result = numerator / 2.0h;
printf("result = %.6f / 2 = %.6f\n",
       static_cast<float>(numerator),
       static_cast<float>(result));
```

**发现**：减法步骤 `exp_x - exp_neg_x` 在 FP16 下精度损失较大

#### Step 3: 解决方案

使用 FP32 中间精度：

```cpp
half SinhStable(half x) {
    // 使用 FP32 进行中间计算
    float x_f32 = static_cast<float>(x);

    float exp_x = exp(x_f32);
    float exp_neg_x = exp(-x_f32);
    float numerator_f32 = exp_x - exp_neg_x;

    return static_cast<half>(numerator_f32 / 2.0f);
}
```

### 经验总结

| 问题 | 根因 | 解决方案 |
|-----|------|---------|
| FP16 精度不足 | 减法抵消导致精度损失 | 关键步骤使用 FP32 |
| sinh(x) FP16 误差大 | exp(x)-exp(-x) 精度损失 | 中间计算用 FP32 |

---

## 案例3：ReduceSum 累加精度损失

### 问题描述

ReduceSum 在大量元素累加时精度不足，特别是 FP16。

### 调试过程

#### Step 1: 问题复现

```python
# 生成测试数据
size = 1000
input_data = np.ones(size, dtype=np.float16) * 0.1

# 期望结果
expected = 100.0  # 1000 * 0.1

# 实际结果
result = reducesum_fp16(input_data)
print(f"Expected: {expected}, Got: {result}, Error: {abs(result - expected)}")
```

**结果**：误差达到 1.5（相对误差 1.5%）

#### Step 2: 分析原因

FP16 精度有限，多次累加导致误差累积：
- FP16 约 3-4 位有效数字
- 1000 次累加，每次累积误差

#### Step 3: 解决方案

使用 FP32 累加器：

```cpp
half ReduceSumAccurate(half* input, int size) {
    // 使用 FP32 累加器
    float sum_fp32 = 0.0f;

    for (int i = 0; i < size; ++i) {
        sum_fp32 += static_cast<float>(input[i]);
    }

    return static_cast<half>(sum_fp32);
}
```

**验证**：误差降至 1e-4 以下

### 经验总结

| 问题 | 根因 | 解决方案 |
|-----|------|---------|
| Reduce 精度损失 | FP16 累加误差累积 | 使用 FP32 累加器 |

---

## 案例4：exp 溢出导致 Inf

### 问题描述

Softmax 算子在输入值较大时输出 Inf。

### 调试过程

#### Step 1: 问题定位

```python
# 测试大输入
large_input = np.array([[100.0, 101.0, 102.0]], dtype=np.float16)
result = softmax(large_input)
print(result)  # [nan, nan, nan]
```

#### Step 2: Printf 调试

```cpp
// 直接 exp 会溢出
half x = 100.0h;
half exp_x = Exp(x);
printf("exp(%.1f) = %f\n", static_cast<float>(x), static_cast<float>(exp_x));
// 输出: exp(100.0) = inf
```

#### Step 3: 解决方案

数值稳定的 Softmax：

```cpp
half SoftmaxStable(half* input, int size) {
    // 先求最大值
    half max_val = input[0];
    for (int i = 1; i < size; ++i) {
        max_val = max(max_val, input[i]);
    }

    // 计算 exp(x - max)，避免溢出
    float exp_sum = 0.0f;
    for (int i = 0; i < size; ++i) {
        half shifted = input[i] - max_val;  // 最大输入变为 0
        exp_sum += static_cast<float>(Exp(shifted));
    }

    // 归一化
    for (int i = 0; i < size; ++i) {
        half shifted = input[i] - max_val;
        output[i] = Exp(shifted) / static_cast<half>(exp_sum);
    }
}
```

### 经验总结

| 问题 | 根因 | 解决方案 |
|-----|------|---------|
| exp 溢出 | 输入值过大 | 先减 max，再 exp |
| Softmax 输出 Inf | exp(x) 当 x>88 时溢出 | 数值稳定算法 |

---

## 调试经验总结

### 调试效率排序

| 方法 | 适用场景 | 效率 |
|-----|---------|------|
| 误差分析 | 初步诊断 | ⭐⭐⭐ |
| Printf 调试 | 快速定位 | ⭐⭐⭐ |
| 常见陷阱排查 | 典型问题 | ⭐⭐ |
| 二分调试 | 复杂问题 | ⭐⭐ |
| 数据对比 | 系统验证 | ⭐ |

### 快速诊断提示

| 症状 | 可能原因 | 快速检查 |
|-----|---------|---------|
| 所有结果都差 | 公式/API 问题 | 检查公式实现 |
| FP16 特别差 | 精度不足 | 尝试 FP32 中间值 |
| 出现 Inf/NaN | 溢出/除零 | 检查边界值 |
| 特定规模错误 | 硬件约束 | 检查对齐/最小元素数 |
| 减法误差大 | 减法抵消 | 重排公式 |

---

## 真实案例精选（基于28个精度问题）

> 来源：真实算子精度问题单分析，按问题类别组织

---

## 案例5：流水同步缺失导致偶现失败

### 问题信息
- **算子**：dispatch_combine
- **案例ID**：#11
- **类别**：流水线与同步

### 症状
- 批跑执行偶现精度失败
- 单跑不复现
- 大shape场景失败

### 调试过程

#### Step 1: 现象分析

```
现象特征：
- 偶现失败 → 怀疑流水同步问题
- 批跑失败单跑通过 → buffer冲突或同步缺失
- 大shape失败 → 数据竞争概率增大
```

#### Step 2: 定位根因

检查代码发现：
```cpp
// 问题代码：statusTensor_ Duplicate后直接Scalar操作
Duplicate(statusTensor_, ...);
// 缺少同步！
ScalarOperation(statusTensor_);
```

**根因**：Duplicate与Scalar操作间缺少流水同步，数据可能未就绪即开始计算。

#### Step 3: 解决方案

```cpp
// 修复：添加流水同步
Duplicate(statusTensor_, ...);
SyncFuncAscendC::HardEvent::V_S();  // Vector → Scalar 同步
ScalarOperation(statusTensor_);
```

### 关键经验

| 症状 | 诊断方向 | 根因类型 |
|-----|---------|---------|
| 偶现失败 | 流水同步 | SyncFunc缺失 |
| 批跑失败单跑通过 | buffer冲突 | 同步问题 |
| 大shape失败 | 数据竞争概率增大 | 异步操作未同步 |

---

## 案例6：MX量化Scale对齐不足

### 问题信息
- **算子**：dispatchv2
- **案例ID**：#17
- **类别**：量化与数值精度

### 症状
- mxfp量化场景失败
- dynamic_scales单卡精度失败
- Scale末尾值错误

### 调试过程

#### Step 1: 分析MX量化逻辑

```cpp
// MX量化要求：
// - 每32个值计算出1个scale
// - 输出scale数量需为偶数
// - 每次搬入128个值进行计算

// 原代码：64对齐填充
int aligned = ((H + 63) / 64) * 64;
```

#### Step 2: 定位问题

```
示例：H=7836
- 64对齐填充：7872 → scale末尾错误
- 128对齐填充：7936 → scale正确

分析：每次搬入128个值计算scale，若仅64对齐，末尾可能搬入脏数据
```

#### Step 3: 解决方案

```cpp
// 修复：改为128对齐
int aligned_128 = ((H + 127) / 128) * 128;

// 每个token值搬入前，需128对齐的0填充
```

### 关键经验

| 量化场景 | 对齐要求 | 原因 |
|---------|---------|------|
| MX Scale计算 | 128B对齐 | 每次搬入128值计算 |
| Scale输出 | 奇偶校验 | 需偶数个scale |

---

## 案例7：H轴非对齐导致末尾脏数据

### 问题信息
- **算子**：dispatchv2
- **案例ID**：#16
- **类别**：内存与地址对齐

### 症状
- 精度99.96%，偶现失败
- 只错末尾部分值
- 错误值随机

### 调试过程

#### Step 1: 误差分析

```
误差特征：
- 只错末尾部分 → 数据搬运末尾问题
- 错误值随机 → 读到脏数据
- 精度接近通过 → 大部分正确，局部问题
```

#### Step 2: 定位根因

```cpp
// 问题：H轴非对齐，DataCopy向下32对齐
// scales搬入时，末尾部分存在数个随机值

// 原代码：
DataCopy(dst, src, H);  // H非32对齐时，末尾读到脏数据
```

#### Step 3: 解决方案

```cpp
// 修复：使用DataCopyPad
DataCopyPad(dst, src, params);  // 自动处理非对齐场景
```

### 关键经验

| 现象 | 根因 | 解决方案 |
|-----|------|---------|
| 末尾随机值 | H轴非对齐 | DataCopyPad |
| 偶现失败 | 脏数据随机性 | 确保对齐 |

---

## 案例8：Token=0导致输出全0

### 问题信息
- **算子**：quantgmmalltoallv
- **案例ID**：#10
- **类别**：Tiling与边界逻辑

### 症状
- 路由专家和共享专家输出都存在精度问题
- 对应卡输出全0

### 调试过程

#### Step 1: Dump Tiling参数

```cpp
// 发现：gmm的M=0
printf("tiling: expert_id=%d, tokens=%d, M=%d\n",
       expert_id, tokens, M);

// 输出：expert_id=0, tokens=0, M=0
```

#### Step 2: 定位根因

```cpp
// 问题：根据专家0分配的tokens生成gmm的M
if (expert_id == 0) {
    M = tokens_for_expert[0];  // 若为0 → M=0
}

// M=0 → kernel未进入gmm计算阶段 → 输出全0
```

#### Step 3: 解决方案

```cpp
// 修复：不以专家0作为M计算依据
// 使用所有专家的tokens总和或其他策略

// 或正确处理Token=0场景
if (M == 0) {
    // 根据算子逻辑决定是否跳过或特殊处理
}
```

### 关键经验

| 现象 | 诊断 | 根因 |
|-----|------|------|
| 输出全0 | Dump Tiling M | Token=0导致M=0 |
| 专家路由异常 | 检查Token分配 | Tiling参数下发错误 |

---

## 案例9：集合通信Base对齐缺失

### 问题信息
- **算子**：allgatherv1
- **案例ID**：#28
- **类别**：集合通信与API

### 症状
- 8p server场景精度失败
- 2p evb场景正常

### 调试过程

#### Step 1: 多卡场景对比

```
现象对比：
- 2p evb：正常
- 8p server：失败

→ 怀疑多卡场景特有的问题
```

#### Step 2: 定位根因

```cpp
// 问题：高阶API中BaseM/BaseN/BaseK未按分形对齐
// 2p场景可能刚好满足，8p场景暴露问题

// 原代码：
BaseM = raw_M;  // 未对齐
```

#### Step 3: 解决方案

```cpp
// 修复：分形对齐
int fractal_size = 16;  // 根据硬件要求

BaseM = ((raw_M + fractal_size - 1) / fractal_size) * fractal_size;
BaseN = ((raw_N + fractal_size - 1) / fractal_size) * fractal_size;
BaseK = ((raw_K + fractal_size - 1) / fractal_size) * fractal_size;
```

### 关键经验

| 现象 | 诊断 | 根因 |
|-----|------|------|
| 多卡失败 | 检查Base对齐 | 分形对齐缺失 |
| 2p正常8p失败 | 约束暴露 | 多卡场景更严格 |

---

## 案例10：Fusion Pass未识别Transpose

### 问题信息
- **算子**：aclnnAlltoAllQuantMatmul
- **案例ID**：#13
- **类别**：框架与图编译

### 症状
- transpose在图外时精度失败
- mx量化场景失败

### 调试过程

#### Step 1: 分析Fusion Pass逻辑

```python
# Fusion Pass工作原理：
# 1. 找到计算图中的transpose节点
# 2. 将transpose_x2属性从false改为true
# 3. 执行相关融合操作

# 问题：若.t()在forward外，计算图中无transpose节点
# → Fusion Pass找不到节点 → 所有操作不执行
```

#### Step 2: 对比KC和MX量化

```python
# KC量化：.t()可在forward外（不走fusion pass）
class ModelKC:
    def __init__(self):
        self.x2 = None

    def forward(self, x):
        return self.op(x.t())

# MX量化：.t()必须在forward内（走fusion）
class ModelMX:
    def forward(self, x):
        x2 = x.t()  # 必须在这里！
        return self.op(x2)
```

#### Step 3: 解决方案

```python
# 修复：mx量化.t()必须写在forward内
class ModelMX:
    def forward(self, x):
        x2 = x.t()  # Fusion Pass可识别
        return self.op(x2)
```

### 关键经验

| 场景 | .t()位置 | 原因 |
|-----|---------|------|
| KC量化 | forward外可接受 | 不走fusion |
| MX量化 | forward内必须 | 走fusion需识别 |

---

## 案例13：模板特化缺失导致BF16精度失败 ⭐⭐⭐（新增）

### 问题信息
- **算子**：matmulreducescatterv2
- **案例ID**：模板特化缺失经典案例
- **类别**：类型推导与模板特化

### 症状
- FP32 通过（rmse=0.01）
- BF16 失败（输入与bias均为BF16）
- FP16 通过
- **关键特征**：FP32通过但BF16失败，类似算子v1版本正常

### 调试过程

#### Step 1: 现象分析

```
现象特征：
- FP32通过 → 核心算法正确
- BF16失败 → BF16类型处理问题
- v1版本正常 → 版本对比线索

怀疑：
- Cast RoundMode问题？
- API不支持BF16？
- 模板特化缺失？
```

#### Step 2: 首次定位（错误）

检查Cast RoundMode：

```cpp
// matmul_reduce_scatter_aiv_mode_block_epilogue_dequant.h
AscendC::Cast(ubCFp32, ubC, AscendC::RoundMode::CAST_RINT, ...);
AscendC::Cast(ubD, ubPerTokenMul, AscendC::RoundMode::CAST_RINT, ...);
```

发现使用了CAST_RINT（应使用CAST_NONE/CAST_ROUND），定位为Cast RoundMode问题。

**评分**：40分

**错误原因**：
1. 被Cast RoundMode陷阱误导（skill高频陷阱）
2. 没有深入追问"为什么BF16会走错误路径"
3. 忽略了模板特化的隐蔽性

#### Step 3: 版本对比分析

```bash
# 用户提示：v1版本没问题
# Step 1：对比 common_def.h
diff v1/common_def.h v2/common_def.h

# 发现差异：
# v1：有 BiasType<bfloat16_t> 特化或kernel侧适配
# v2：只有 BiasType<half> 特化，缺少BF16
```

#### Step 4: 检查模板特化

```bash
# Step 2：grep搜索模板特化
grep -rn "struct BiasType<" v2_dir/ --include="*.h"

# 输出：
# common_def.h:33: struct BiasType<half>
# （缺少 BiasType<bfloat16_t>）

# Step 3：检查默认模板定义
# common_def.h
template <class T>
struct BiasType {
    using type = float;  // 默认类型
};

// BiasType<bfloat16_t>::type 推导为 float（而非 bfloat16_t）
```

#### Step 5: 定位根因

```cpp
// 根因确认：
// 输入 BF16 → BiasType<bfloat16_t> → 推导为 float（因缺少特化）
//            ↓
//        bias 类型不匹配 → 整个计算链精度错误
//        FP32 通过（FP32路径不受BiasType影响）
//        BF16 失败（bias类型推导错误）
```

#### Step 6: 修复方案

```cpp
// ✅ 修复：添加 BF16 特化
template <>
struct BiasType<bfloat16_t> {
    using type = bfloat16_t;
};
```

**验证结果**：BF16精度通过

### 诊断评分反思

| 诊断阶段 | 错误做法 | 正确做法 |
|---------|---------|---------|
| 类型推导分析 | 未优先检查 ⭐⭐⭐ | 应优先检查模板特化 |
| 版本对比 | 忽略用户线索 ⭐⭐ | 应立即对比v1/v2 |
| Cast检查 | 直接排查API ⭐ | 应先确认类型推导 |

### 关键经验

| 症状 | 诊断方向 | 根因类型 |
|-----|---------|---------|
| FP32通过但BF16失败 | 优先检查模板特化 ⭐⭐⭐ | BiasType特化缺失 |
| v1通过v2失败 | 版本对比 ⭐⭐ | 缺少适配逻辑 |
| BF16失败但FP16通过 | grep搜索特化定义 ⭐⭐⭐ | 模板特化不完整 |

---

## 案例分类索引（修订版）

按问题类别索引真实案例：

| 类别 | 案例号 | 关键根因 |
|-----|-------|---------|
| **类型推导与模板** | 案例13 | BiasType特化缺失 ⭐⭐⭐ |
| **流水线与同步** | 案例5 (#11) | Duplicate同步缺失 |
| **内存与对齐** | 案例7 (#16) | H轴非对齐脏数据 |
| **量化与数值** | 案例6 (#17) | MX Scale对齐不足 |
| **Tiling与边界** | 案例8 (#10) | Token=0导致M=0 |
| **集合通信** | 案例9 (#28) | Base分形对齐缺失 |
| **框架与图编译** | 案例10 (#13) | Fusion Pass未识别 |

---

## 案例11：权重转置不一致导致多路径精度失败 ⭐NEW

### 问题信息
- **算子**：alltoallvgroupedmatmul
- **案例ID**：#29
- **类别**：实现一致性

### 症状
- HCCL路径（小算子级联）精度正确
- NPU路径（融合算子API）精度失败
- CPU路径（升精度）精度正确
- **关键特征**：多路径间结果不一致

### 调试过程

#### Step 1: 现象分析

```
现象特征：
- HCCL正确，NPU失败 → 多路径实现不一致
- CPU也正确 → 问题不在算法本身
- 怀疑：路径间参数处理差异
```

#### Step 2: 检查多路径权重传递

**关键发现**：代码中存在 `before_trans` 和 `after_trans` 命名暗示状态管理：

```python
# 搜索状态命名
grep -rn "before_trans" aclnnAlltoAllvGroupedMatMul.py
grep -rn "after_trans" aclnnAlltoAllvGroupedMatMul.py

# 发现：
# 第143行：self.gmm_weight_before_trans = self.gmm_weight
# 第144行：self.gmm_weight = torch.transpose(self.gmm_weight, 1, 2)
```

对比各路径权重使用：

```python
# CPU路径（get_cpu）：用的是 self.gmm_weight（已转置）✅
cpu_gmm_y = torch.matmul(expert_tokens, self.gmm_weight[e])

# HCCL路径（get_hccl_mm）：用的是 self.gmm_weight（已转置）✅
self.hccl_gmm_y = gmm.npu_gmm(self.hccl_permute_out, self.gmm_weight, ...)

# NPU路径（get_npu）：用的是 self.gmm_weight_before_trans（未转置）❌
gmm_y = torch_npu.npu_alltoallv_gmm(
    gmm_weight=self.gmm_weight_before_trans,  # ❌ 未转置
    trans_gmm_weight=True                      # ❌ 又传了转置标志
)
```

#### Step 3: 定位根因

**根因确认**：

```
问题分析：
- CPU/HCCL：手动转置权重后传入 → API直接用已转置权重
- NPU：传入未转置权重 + trans_gmm_weight=True → API内部转置

关键问题：
- 手动 torch.transpose(1, 2) ≠ API内部转置逻辑
- 或者：API内部转置实现有精度损失

修复方案：
- 方案1：NPU路径也传入已转置权重，trans_gmm_weight=False
- 方案2：删除手动转置，统一依赖API内部转置（需验证API正确性）
```

#### Step 4: 诊断代码

```python
def diagnose_transpose_weight_issue(self):
    """诊断转置权重不一致问题"""
    
    print("=" * 80)
    print("转置权重不一致性诊断")
    print("=" * 80)
    
    # 关键信息
    print(f"\n[关键信息]")
    print(f"  trans_gmm_weight_flag: {self.trans_gmm_weight_flag}")
    print(f"  gmm_weight原始shape: {self.gmm_weight_before_trans.shape}")
    print(f"  gmm_weight当前shape: {self.gmm_weight.shape}")
    
    if self.trans_gmm_weight_flag:
        print(f"  ✅ gmm_weight已手动转置")
        
        # 检查各路径使用
        print(f"\n[路径检查]")
        print(f"  CPU路径：用的是 self.gmm_weight（已转置）✅")
        print(f"  HCCL路径：用的是 self.gmm_weight（已转置）✅")
        print(f"  NPU路径：用的是 self.gmm_weight_before_trans（未转置）❌")
        print(f"  ⚠️  [根因确认] NPU路径传入未转置权重 + API内部转置 ≠ 手动转置")
        
        # 修复建议
        print(f"\n[修复建议]")
        print(f"  方案1：NPU路径也传入已转置权重，trans_gmm_weight=False")
        print(f"  方案2：删除手动转置，依赖API内部转置（需验证API正确性）")
    
    print("=" * 80)
```

#### Step 5: 修复方案

```python
# 修复方案1：统一转置逻辑（推荐）

def get_npu(self):
    """NPU路径：统一用手动转置权重"""
    
    # ✅ 根据转置标志选择已转置或未转置权重
    gmm_weight_to_use = self.gmm_weight if self.trans_gmm_weight_flag else self.gmm_weight_before_trans
    
    gmm_y, mm_y, permute_out = torch_npu.npu_alltoallv_gmm(
        gmm_x=self.gmm_x,
        gmm_weight=gmm_weight_to_use,  # ✅ 统一状态
        trans_gmm_weight=False,  # ✅ 禁用API内部转置
        # ...
    )
```

### 关键经验

| 现象 | 诊断方向 | 根因类型 |
|-----|---------|---------|
| 多路径结果不一致 | 对比参数传递 | 权重状态不一致 ⭐⭐⭐ |
| 状态命名 before_trans | grep状态命名 | 检查各路径是否用错 ⭐⭐⭐ |
| API参数语义差异 | 查阅文档+测试 | trans_*含义可能不同 ⭐⭐ |

---

## 案例12：量化scale维度变化导致精度失败 ⭐NEW

### 问题信息
- **算子**：alltoallvquantgroupedmatmul
- **案例ID**：#30
- **类别**：实现一致性（量化场景）

### 症状
- 非量化场景正常
- 量化场景精度失败
- Scale值计算错误

### 调试过程

#### Step 1: 分析量化维度

```python
# 量化场景参数
E, K, N = 4, 2048, 2048

# 原始权重和scale
weight_original = torch.randn(E, K, N, dtype=torch.int8).npu()  # [E, K, N]
scale_original = torch.randn(E, N, dtype=torch.float16).npu()  # [E, N] ✅ 匹配N维度

# 手动转置后
weight_transposed = torch.transpose(weight_original, 1, 2)  # [E, N, K]
scale_original = torch.randn(E, N, dtype=torch.float16).npu()  # [E, N] ❌ 不匹配K维度

# 问题：scale维度[E, N]不再匹配转置后的权重[E, N, K]
# 需要调整为[E, K]或保持语义一致
```

#### Step 2: 定位根因

```
根因分析：
- 权重转置：[E, K, N] → [E, N, K]
- Scale原始：[E, N] → 匹配原始权重的输出列N
- Scale未调整：[E, N] → 不匹配转置后的维度K

修复方案：
- 方案1：Scale也transpose（如果语义允许）
- 方案2：重新生成scale [E, K]
- 方案3：根据量化模式调整
```

#### Step 3: 修复代码

```python
def get_input_weight(self, weight_same=0):
    # 量化权重
    self.gmm_weight = self.tensor(...)
    self.gmm_weight_before_trans = self.gmm_weight
    
    # ✅ 权重和scale一起处理
    if hasattr(self, 'gmm_weight_scale'):
        self.gmm_weight_scale_before_trans = self.gmm_weight_scale
        
        if self.trans_gmm_weight_flag:
            # 权重转置 [E, K, N] → [E, N, K]
            self.gmm_weight = torch.transpose(self.gmm_weight, 1, 2)
            
            # ✅ Scale维度调整：[E, N] → [E, K]
            # 根据量化模式调整
            self.gmm_weight_scale = self.adjust_scale_dimension(
                self.gmm_weight_scale_before_trans
            )
```

### 关键经验

| 现象 | 诊断方向 | 根因类型 |
|-----|---------|---------|
| 量化场景失败 | 检查scale维度 | 维度不匹配 ⭐⭐ |
| 权重转置后失败 | 对比shape变化 | Scale需跟随调整 ⭐⭐ |

---

## 调试黄金法则（完整版）

1. **先FP32，后FP16/BF16**：排除算法问题
2. **先对齐，后非对齐**：排除对齐问题
3. **先简单，后复杂**：从最小测试用例开始
4. **先快速，后深入**：快速方法无效再用二分调试
5. **记录一切**：每次修改都要记录误差变化
6. **应用现象-根因映射**：基于真实案例快速定位 ⭐
7. **关注偶现问题**：流水同步是主要原因 ⭐⭐⭐
8. **量化场景特殊检查**：Scale对齐、模式区分 ⭐
9. **多卡场景重点排查**：Base对齐、流水同步 ⭐
10. ⭐NEW：**多路径实现一致性**：对比CPU/HCCL/NPU路径参数传递 ⭐⭐⭐
11. ⭐NEW：**状态命名识别**：before_trans/after_trans暗示状态管理 ⭐⭐⭐
12. ⭐NEW：**参数语义验证**：trans_*等标志需验证实际含义 ⭐⭐
13. ⭐NEW：**量化维度跟随**：权重转置后scale维度需调整 ⭐⭐
14. ⭐NEW：**模板特化优先检查**：类型推导 > 版本对比 > API用法 ⭐⭐⭐
15. ⭐NEW：**版本对比捷径**：用户提供版本线索时立即对比 ⭐⭐
16. ⭐NEW：**grep搜索模板特化**：BiasType<dtype>是否存在 ⭐⭐⭐
