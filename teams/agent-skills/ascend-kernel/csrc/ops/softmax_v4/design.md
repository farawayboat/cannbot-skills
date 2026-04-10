# SoftmaxV4 算子设计文档

## 1. 算子接口

### 1.1 函数签名
```cpp
at::Tensor softmax_v4(
    const at::Tensor &self,
    int64_t dim
);
```

### 1.2 参数说明
| 参数名 | 类型 | 输入/输出 | 支持的数据类型 | 描述 | 约束条件 |
|--------|------|-------|-------|--------|------|
| self | at::Tensor | 输入 | bfloat16/float16/float32 | 输入tensor | 支持ND，归约轴dim需在[-N, N-1]范围内 |
| dim | int64_t | 输入 | int64 | 归约维度 | 支持单轴归约 |
| output | at::Tensor | 输出 | bfloat16/float16/float32 | 输出tensor | 与输入shape相同 |

### 1.3 支持的数据类型
- [x] bfloat16
- [x] float16
- [x] float32

---

## 2. 计算逻辑

### 2.1 算法描述

Softmax 计算公式：
```
softmax(x_i) = exp(x_i - max(x)) / sum(exp(x_j - max(x)))
```

计算步骤：
1. 沿指定维度 dim 计算最大值 max(x)
2. 计算 x_i - max(x)（数值稳定性）
3. 计算 exp(x_i - max(x))
4. 计算 sum(exp(x_j - max(x)))
5. 计算 exp(x_i - max(x)) / sum

### 2.2 伪代码
```
for each tile in input (excluding reduce axis):
    load tile to UB
    cast to fp32 if input is fp16/bf16
    reduce_max = ReduceMax(tile)
    sub = tile - reduce_max
    exp_val = Exp(sub)
    sum_val = ReduceSum(exp_val)
    output = exp_val / sum_val
    cast back to input dtype if needed
    store result to GM
```

### 2.3 实现路径选择
- [x] AscendC Kernel（纯vector实现）

**选择理由**: Softmax 是典型的归约+逐元素复合算子，不涉及矩阵乘法，适合使用 AscendC Vector API 实现。沿最后一维归约时内存访问连续，性能最优。

---

## 3. Tiling策略

AscendC 算子采用**两级 Tiling 策略**来充分利用硬件并行能力。

### 核心原则

- **Block级Tiling (核间切分)**: 按非归约维度元素总数切分到多个 AI Core
- **UB级Tiling (核内切分)**: 根据 UB 分配表确定单次循环处理量

**算子类型**: reduction（单轴归约，沿最后一维）

### 3.1 Tiling参数结构体定义

```cpp
struct SoftmaxV4TilingData {
    int64_t totalLength;        // 非归约维度元素总数（batch * other_dims）
    int64_t reduceLength;       // 归约轴长度
    int64_t reduceLengthAlign;  // 对齐后的归约长度（512字节对齐）

    int64_t formerNum;          // 整核数量
    int64_t formerLength;       // 整核数据长度
    int64_t tailNum;            // 尾核数量
    int64_t tailLength;         // 尾核数据长度

    int64_t tileLength;         // UB单次处理长度（tile数量）
    int64_t isReduceLastDim;    // 是否在最后一维归约（1=是，0=否）
    int64_t dtypeSize;          // 数据类型大小（字节）
};
```

### 3.2 Block级Tiling（核间切分）

**策略要点**:
1. **Cache Line对齐**: 每个核处理的数据块 512 字节对齐
2. **负载均衡**: 整核/尾核策略

| 参数 | 计算公式 | 说明 |
|------|----------|-----|
| totalLength | product(input_shape) / reduceLength | 非归约维度元素总数 |
| reduceLength | input_shape[dim] | 归约轴长度 |
| reduceLengthAlign | ((reduceLength + 255) / 256) * 256 | 256元素对齐（fp32: 256*4=1024B，满足512B对齐） |
| totalLengthCore | (totalLength + CORE_NUM - 1) / CORE_NUM | 每核平均处理tile数 |
| usedCoreNum | min(CORE_NUM, totalLength) | 实际使用核数 |
| formerNum | usedCoreNum - 1 | 整核数量 |
| tailNum | 1 | 尾核数量 |
| formerLength | totalLengthCore | 整核处理tile数 |
| tailLength | totalLength - formerNum * formerLength | 尾核处理tile数 |

**负载均衡验证**:
- 整核/尾核数据差异: formerLength >= tailLength
- 计算数据量是否正确: formerNum * formerLength + tailNum * tailLength == totalLength

### 3.3 UB级Tiling（核内切分）

**策略要点**:
1. 根据 UB 分配表确定 buffer 需求
2. tileLength 由 Host 端根据 UB 大小计算
3. 32 字节对齐（UB 内部对齐要求）

#### 精度处理说明

**重要**: NPU 计算单元不支持 float16/bfloat16 数据类型的直接计算，必须升精度到 float32 后再进行计算。

| 输入数据类型 | 处理方式 | 计算精度 | UB 影响 |
|------------|---------|---------|--------|
| float16 | **升精度到 float32** | float32 | 需要额外 float32 buffer |
| bfloat16 | **升精度到 float32** | float32 | 需要额外 float32 buffer |
| float32 | 直接计算 | float32 | 无额外开销 |

#### UB 分配表

**float32 输入:**

| Buffer名称 | 大小(字节) | 用途 | 数量 | 总大小 |
|-----------|-----------|------|------|--------|
| inQueueX | tileLength * reduceLengthAlign * 4 | 输入数据缓冲 (fp32) | 2 | tileLength * reduceLengthAlign * 8 |
| outQueueZ | tileLength * reduceLengthAlign * 4 | 输出数据缓冲 (fp32) | 2 | tileLength * reduceLengthAlign * 8 |
| maxBuffer | reduceLengthAlign * 4 | ReduceMax 中间结果 | 1 | reduceLengthAlign * 4 |
| sumBuffer | 32 | ReduceSum 结果（单值对齐） | 1 | 32 |
| **总计** | - | - | - | **tileLength * reduceLengthAlign * 16 + reduceLengthAlign * 4 + 32** |

**float16/bfloat16 输入（需要升精度到 float32）:**

| Buffer名称 | 大小(字节) | 用途 | 数量 | 总大小 |
|-----------|-----------|------|------|--------|
| inQueueX | tileLength * reduceLengthAlign * 2 | 输入数据缓冲 (fp16/bf16) | 2 | tileLength * reduceLengthAlign * 4 |
| outQueueZ | tileLength * reduceLengthAlign * 2 | 输出数据缓冲 (fp16/bf16) | 2 | tileLength * reduceLengthAlign * 4 |
| fp32InBuf | tileLength * reduceLengthAlign * 4 | fp32计算缓冲（升精度后） | 1 | tileLength * reduceLengthAlign * 4 |
| fp32OutBuf | tileLength * reduceLengthAlign * 4 | fp32计算缓冲（降精度前） | 1 | tileLength * reduceLengthAlign * 4 |
| maxBuffer | reduceLengthAlign * 4 | ReduceMax 中间结果 (fp32) | 1 | reduceLengthAlign * 4 |
| sumBuffer | 32 | ReduceSum 结果（单值对齐） | 1 | 32 |
| **总计** | - | - | - | **tileLength * reduceLengthAlign * 16 + reduceLengthAlign * 4 + 32** |

#### bufferCoefficient 计算

bufferCoefficient 表示每个元素（以 tileLength * reduceLengthAlign 为单位）占用的字节系数：

| 数据类型 | bufferCoefficient | 计算公式 |
|----------|-------------------|----------|
| float32 | **16** | (8 + 8) / reduceLengthAlign ≈ 16 |
| float16 | **16** | (4 + 4 + 4 + 4) = 16 |
| bfloat16 | **16** | (4 + 4 + 4 + 4) = 16 |

#### tileLength 计算

| 参数 | 计算公式 | 说明 |
|------|----------|-----|
| bufferCoefficient | 16（所有dtype） | 见上表 |
| ubSizeLimit | 192 * 1024（通过接口获取） | UB 大小限制 |
| fixedBuffer | reduceLengthAlign * 4 + 32 | 固定大小缓冲区 |
| maxTileElements | (ubSizeLimit - fixedBuffer) / (reduceLengthAlign * bufferCoefficient) | 最大tile数 |
| tileLength | max(maxTileElements, 1) | 至少为1 |

#### UB 约束验证

以 Ascend 910B 为例（UB_SIZE_LIMIT = 192KB = 196608 bytes）：

假设 reduceLength = 1024，reduceLengthAlign = 1024：
- fixedBuffer = 1024 * 4 + 32 = 4128 bytes
- maxTileElements = (196608 - 4128) / (1024 * 16) = 192480 / 16384 ≈ 11
- UB使用 = 11 * 1024 * 16 + 4128 = 184448 bytes (93.8% of 192KB)
- **是否满足约束**: 是

**对齐要求**: 
- reduceLengthAlign: 256元素对齐（保证fp32时512字节对齐）
- tileLength: 无特殊对齐要求（由UB容量自然约束）

---

## 4. Workspace需求

### 4.1 Workspace 大小计算

| 算子类别 | workspace size | 说明 |
|----------|---------------|------|
| reduction 类 | sizeof(SoftmaxV4TilingData) | tiling data 大小 |

- **tiling data size**: sizeof(SoftmaxV4TilingData) = 9 * 8 = 72 bytes

### 4.2 Workspace 分配示例
```cpp
// Host 端分配 workspace
size_t workspaceSize = sizeof(SoftmaxV4TilingData);
auto workspace = at::empty({static_cast<int64_t>(workspaceSize)},
                           at::TensorOptions().dtype(at::kByte).device(self.device()));
```

---

## 5. 性能优化

### 5.1 关键优化点
1. **使用 double buffer 隐藏内存延迟**: inQueueX 和 outQueueZ 使用 BUFFER_NUM=2
2. **归约轴对齐**: reduceLengthAlign 按 256 元素对齐，保证内存访问效率
3. **数值稳定性**: 先减 max 再 exp，避免溢出
4. **原地计算优化**: 在 fp32InBuf/fp32OutBuf 上就地完成 Sub → Exp → Div 流水线

### 5.2 算子特性
- **计算模式**: memory-bound（大量访存+归约）
- **访存模式**: 顺序访问（归约轴为最后一维时）
- **并行性**: 高（非归约维度完全并行）

---

## 6. Kernel端实现要点

### 6.1 AscendC API 调用序列

```cpp
// 1. 拷贝输入到 UB
DataCopy(inQueueX[pipeIdx], xGm[offset], currentLength);

// 2. 升精度（fp16/bf16 时）
Cast(fp32InBuf, inQueueX[pipeIdx], RoundMode::CAST_NONE, currentLength);

// 3. ReduceMax 求最大值
ReduceMax(maxBuffer, fp32InBuf, reduceLengthAlign);

// 4. Sub: x - max
Sub(fp32InBuf, fp32InBuf, maxBuffer, currentLength);

// 5. Exp: exp(x - max)
Exp(fp32InBuf, fp32InBuf, currentLength);

// 6. ReduceSum 求和
ReduceSum(sumBuffer, fp32InBuf, reduceLengthAlign);

// 7. Div: exp / sum
Div(fp32OutBuf, fp32InBuf, sumBuffer, currentLength);

// 8. 降精度（fp16/bf16 时）
Cast(outQueueZ[pipeIdx], fp32OutBuf, RoundMode::CAST_ROUND, currentLength);

// 9. 写回 GM
DataCopy(yGm[offset], outQueueZ[pipeIdx], currentLength);
```

### 6.2 执行流程（核内循环）

```cpp
__aicore__ inline void Process() {
    int64_t coreLength = AscendC::GetBlockIdx() == tiling->usedCoreNum - 1 ? this->tailLength : this->formerLength;
    int64_t tileNum = (coreLength + this->tileLength - 1) / this->tileLength;
    int64_t tailTileLength = coreLength - (tileNum - 1) * this->tileLength;

    for (int64_t i = 0; i < tileNum - 1; ++i) {
        CopyIn(i, this->tileLength);
        Compute(i, this->tileLength);
        CopyOut(i, this->tileLength);
    }
    // 处理尾块
    CopyIn(tileNum - 1, tailTileLength);
    Compute(tileNum - 1, tailTileLength);
    CopyOut(tileNum - 1, tailTileLength);
}
```

### 6.3 FP16/BF16 升精度流程

```
GM (fp16/bf16) 
    → DataCopy → inQueueX (fp16/bf16)
    → Cast (CAST_NONE) → fp32InBuf (fp32)
    → Compute (fp32): Sub → Exp → ReduceMax → ReduceSum → Div
    → fp32OutBuf (fp32)
    → Cast (CAST_ROUND) → outQueueZ (fp16/bf16)
    → DataCopy → GM (fp16/bf16)
```

---

## 7. 实现检查清单

### 7.1 文件结构
- [x] `csrc/ops/softmax_v4/CMakeLists.txt`
- [ ] `csrc/ops/softmax_v4/op_host/softmax_v4.cpp`
- [ ] `csrc/ops/softmax_v4/op_kernel/softmax_v4.cpp`
- [ ] `csrc/ops.h` (添加声明)
- [ ] `csrc/register.cpp` (添加注册)

### 7.2 Host端实现
- [ ] 定义 SoftmaxV4TilingData 结构体
- [ ] 实现 Block 级 Tiling 参数计算
- [ ] 根据 UB 分配表计算 tileLength
- [ ] 分配 workspace
- [ ] 调用 kernel 入口函数

### 7.3 Kernel端实现
- [ ] 实现 Init 函数（整核/尾核偏移计算）
- [ ] 实现 CopyIn 函数（GM -> UB）
- [ ] 实现 Compute 函数（ReduceMax → Sub → Exp → ReduceSum → Div）
- [ ] 实现 CopyOut 函数（UB -> GM）
- [ ] 实现 Process 主循环
- [ ] 处理最后一个 tile 的边界情况
- [ ] fp16/bf16 升/降精度处理

### 7.4 测试验证
- [ ] 准备测试数据（小规模）
- [ ] 准备测试数据（大规模）
- [ ] 正确性验证（与 PyTorch softmax 对比）
- [ ] 性能测试
- [ ] 边界 case 测试

---

## 8. 参考实现

- **PyTorch参考**: `torch.softmax(input, dim)`
- **相似算子**: 项目中 layer_norm / reduction 类算子
- **文档参考**: AscendC 归约操作 Tiling 策略
