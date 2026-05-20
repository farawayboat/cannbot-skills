# TileLang → AscendC API 映射参考

本文档提供 TileLang DSL API 到 AscendC C++ API 的完整映射表，用于 Lingxi Evolution Lite 的 AscendC 转译阶段。

> **原则**：先查阅本文档确认映射关系，再按需查阅 AscendC 官方 API 文档确认参数细节。

---

## 一、数据搬运

### GM → UB (Global Memory → Unified Buffer)

| TileLang API | AscendC API | 说明 |
|-------------|-------------|------|
| `T.copy(src, dst)` (GM→UB) | `AscendC::DataCopyPad(dst, src, copyParams)` | 带 padding 的数据搬运 |
| `T.copy(src, dst)` (GM→UB, 无 pad) | `AscendC::DataCopy(dst, src, copyParams)` | 直接数据搬运 |
| `T.copy(src, dst, pad_value)` | `AscendC::DataCopyPad(dst, src, copyParams, padValue)` | 指定 padding 值 |

**参数说明**：
- `copyParams`：通常包含 `blockLen`, `srcStride`, `dstStride`, `repeatTimes` 等
- `padValue`：padding 填充值，如 `0` 或 `static_cast<half>(0.0f)`

### UB → GM (Unified Buffer → Global Memory)

| TileLang API | AscendC API | 说明 |
|-------------|-------------|------|
| `T.copy(src, dst)` (UB→GM) | `AscendC::DataCopyPad(dst, src, copyParams)` | UB 到 GM 搬运 |
| `T.copy(src, dst)` (UB→GM, 无 pad) | `AscendC::DataCopy(dst, src, copyParams)` | 直接搬运 |

### UB ↔ L1 (Unified Buffer ↔ L1 Buffer)

| TileLang API | AscendC API | 说明 |
|-------------|-------------|------|
| `T.copy(src, dst)` (UB→L1) | `AscendC::DataCopy(dst, src, copyParams)` | UB 到 L1 |
| `T.copy(src, dst)` (L1→UB) | `AscendC::DataCopy(dst, src, copyParams)` | L1 到 UB |

---

## 二、逐元素计算（单目运算）

| TileLang API | AscendC API | 数据类型支持 |
|-------------|-------------|-------------|
| `T.tile.exp(dst, src)` | `AscendC::Exp(dst, src, repeatTimes, mask)` | half/float |
| `T.tile.log(dst, src)` | `AscendC::Ln(dst, src, repeatTimes, mask)` | half/float |
| `T.tile.log2(dst, src)` | `AscendC::Log2(dst, src, repeatTimes, mask)` | half/float |
| `T.tile.sqrt(dst, src)` | `AscendC::Sqrt(dst, src, repeatTimes, mask)` | half/float |
| `T.tile.relu(dst, src)` | `AscendC::Relu(dst, src, repeatTimes, mask)` | half/float/int32 |
| `T.tile.sigmoid(dst, src)` | `AscendC::Sigmoid(dst, src, repeatTimes, mask)` | half/float |
| `T.tile.tanh(dst, src)` | `AscendC::Tanh(dst, src, repeatTimes, mask)` | half/float |
| `T.tile.gelu(dst, src)` | `AscendC::Gelu(dst, src, repeatTimes, mask)` | half/float |
| `T.tile.abs(dst, src)` | `AscendC::Abs(dst, src, repeatTimes, mask)` | half/float/int32 |
| `T.tile.neg(dst, src)` | `AscendC::Muls(dst, src, -1, repeatTimes, mask)` | half/float/int32 |
| `T.tile.reciprocal(dst, src)` | `AscendC::Reciprocal(dst, src, repeatTimes, mask)` | half/float |
| `T.tile.sin(dst, src)` | `AscendC::Sin(dst, src, repeatTimes, mask)` | half/float |
| `T.tile.cos(dst, src)` | `AscendC::Cos(dst, src, repeatTimes, mask)` | half/float |

---

## 三、逐元素计算（双目运算）

| TileLang API | AscendC API | 说明 |
|-------------|-------------|------|
| `T.tile.add(dst, src0, src1)` | `AscendC::Add(dst, src0, src1, repeatTimes, mask)` | tensor + tensor |
| `T.tile.add(dst, src0, scalar)` | `AscendC::Adds(dst, src0, scalar, repeatTimes, mask)` | tensor + scalar |
| `T.tile.sub(dst, src0, src1)` | `AscendC::Sub(dst, src0, src1, repeatTimes, mask)` | tensor - tensor |
| `T.tile.sub(dst, scalar, src)` | `AscendC::Muls + Add` 或自定义 | scalar - tensor |
| `T.tile.mul(dst, src0, src1)` | `AscendC::Mul(dst, src0, src1, repeatTimes, mask)` | tensor * tensor |
| `T.tile.mul(dst, src, scalar)` | `AscendC::Muls(dst, src, scalar, repeatTimes, mask)` | tensor * scalar |
| `T.tile.div(dst, src0, src1)` | `AscendC::Div(dst, src0, src1, repeatTimes, mask)` | tensor / tensor |
| `T.tile.div(dst, src, scalar)` | `AscendC::Divs(dst, src, scalar, repeatTimes, mask)` | tensor / scalar |
| `T.tile.max(dst, src0, src1)` | `AscendC::Max(dst, src0, src1, repeatTimes, mask)` | element-wise max |
| `T.tile.min(dst, src0, src1)` | `AscendC::Min(dst, src0, src1, repeatTimes, mask)` | element-wise min |
| `T.tile.pow(dst, src, exp)` | `AscendC::Power(dst, src, exp, repeatTimes, mask)` | power |

---

## 四、逐元素计算（三目/复合运算）

| TileLang API | AscendC API | 说明 |
|-------------|-------------|------|
| `T.tile.fma(dst, a, b, c)` | `AscendC::Madd(dst, a, b, c, repeatTimes, mask)` | dst = a * b + c |
| `T.tile.select(dst, cond, t, f)` | `AscendC::Select(dst, cond, t, f, repeatTimes, mask)` | 条件选择 |

---

## 五、规约运算（Reduction）

| TileLang API | AscendC API | 说明 |
|-------------|-------------|------|
| `T.reduce.sum(dst, src)` | `AscendC::ReduceSum<...>(dst, src, workLocal, count)` | 求和规约 |
| `T.reduce.max(dst, src)` | `AscendC::ReduceMax<...>(dst, src, workLocal, count)` | 最大规约 |
| `T.reduce.min(dst, src)` | `AscendC::ReduceMin<...>(dst, src, workLocal, count)` | 最小规约 |
| `T.reduce.prod(dst, src)` | 多步 Mul 实现 | 乘积规约 |
| `T.reduce.mean(dst, src)` | `ReduceSum + Divs` | 均值规约 |

**模板参数说明**：
- `<isReduceLastDim, type>`：是否规约最后一维，数据类型
- `workLocal`：workspace buffer 用于中间结果
- `count`：规约元素个数

---

## 六、矩阵运算

| TileLang API | AscendC API | 说明 |
|-------------|-------------|------|
| `T.tile.matmul(dst, a, b)` | `AscendC::MatMul<...>(dst, a, b, m, n, k)` | 矩阵乘法 |
| `T.tile.batch_matmul(dst, a, b)` | `AscendC::MatMul<...>` + 循环/Batch处理 | 批量矩阵乘 |
| `T.tile.vector_dot(dst, a, b)` | `AscendC::Dot<...>(dst, a, b, count)` | 向量点积 |

---

## 七、数据重排与变换

| TileLang API | AscendC API | 说明 |
|-------------|-------------|------|
| `T.tile.broadcast(dst, src, axis)` | `AscendC::Broadcast<...>(dst, src, ...)` | 广播 |
| `T.tile.transpose(dst, src)` | `DataCopy + stride 调整` | 转置 |
| `T.tile.reshape(dst, src)` | `DataCopy`（数据布局一致时） | reshape |
| `T.tile.concat(dst, [src0, src1])` | 多次 `DataCopy` | 拼接 |
| `T.tile.split(src, axis)` | `DataCopy` 分段 | 分割 |
| `T.tile.gather(dst, src, indices)` | `DataCopy` + 索引计算 |  gather |
| `T.tile.scatter(dst, src, indices)` | `DataCopy` + 索引计算 | scatter |

---

## 八、内存管理

| TileLang API | AscendC API | 说明 |
|-------------|-------------|------|
| `T.alloc_buffer(shape, dtype, scope)` | `AscendC::AllocTensor<T>(shape)` | 分配 UB tensor |
| `T.alloc_buffer(shape, dtype, "l1")` | `AscendC::AllocTensor<T>(shape, L1)` | 分配 L1 tensor |
| `T.alloc_buffer(shape, dtype, "gm")` | `AscendC::GlobalTensor<T>` | GM tensor（通常由 host 分配） |
| `T.dealloc_buffer(buf)` | 自动管理/RAII | 释放（通常无需显式调用） |

---

## 九、同步与流水线

| TileLang API | AscendC API | 说明 |
|-------------|-------------|------|
| `T.pipeline.sync()` | `AscendC::PipeBarrier<PIPE_ALL>()` | 全局同步 |
| `T.pipeline.producer()` | `AscendC::PipeBarrier<PIPE_MTE1>()` | MTE1 同步 |
| `T.pipeline.consumer()` | `AscendC::PipeBarrier<PIPE_V>()` | Vector 同步 |
| `T.double_buffer()` | `AscendC::TQue<..., 2>` | 双缓冲队列 |
| `T.triple_buffer()` | `AscendC::TQue<..., 3>` | 三缓冲队列 |

---

## 十、标量运算

| TileLang API | AscendC API | 说明 |
|-------------|-------------|------|
| `T.scalar.add(a, b)` | 普通 C++ `a + b` | 标量加法 |
| `T.scalar.mul(a, b)` | 普通 C++ `a * b` | 标量乘法 |
| `T.scalar.max(a, b)` | 普通 C++ `max(a, b)` | 标量最大值 |
| `T.scalar.min(a, b)` | 普通 C++ `min(a, b)` | 标量最小值 |
| `T.scalar.cast(val, dtype)` | `static_cast<T>(val)` | 类型转换 |

---

## 十一、控制流

| TileLang API | AscendC 对应 | 说明 |
|-------------|-------------|------|
| `T.for_range(begin, end)` | `for (int i = begin; i < end; i++)` | 循环 |
| `T.if_then_else(cond, t, f)` | `if (cond) { t; } else { f; }` | 条件 |
| `T.where(cond, t, f)` | `cond ? t : f` | 三元表达式 |

---

## 十二、常用 Mask 模式

AscendC 向量指令需要 `mask` 参数控制有效元素：

| 场景 | Mask 设置 |
|------|----------|
| 全量计算（64 个 half） | `MASK_PLACEHOLDER` 或 `64` |
| 全量计算（32 个 float） | `32` |
| 最后不完整 tile | `actual_elements % vector_width` |
| 自定义长度 | 直接使用元素个数 |

**Repeat 次数计算**：
```cpp
repeatTimes = totalElements / (mask * sizeof(T) / 32)
// 对于 half: repeatTimes = totalElements / 128
// 对于 float: repeatTimes = totalElements / 64
```

---

## 十三、数据类型映射

| TileLang dtype | AscendC C++ 类型 | 说明 |
|---------------|-----------------|------|
| `float16` / `half` | `half` | 16位浮点 |
| `float32` / `float` | `float` | 32位浮点 |
| `bfloat16` | `bfloat16_t` | Brain float16 |
| `int8` | `int8_t` | 8位整数 |
| `int16` | `int16_t` | 16位整数 |
| `int32` | `int32_t` | 32位整数 |
| `int64` | `int64_t` | 64位整数 |
| `uint8` | `uint8_t` | 8位无符号整数 |
| `bool` | `uint8_t` | 布尔（通常用 uint8 存储） |

---

## 十四、Tiling 相关映射

| TileLang 概念 | AscendC 对应 | 说明 |
|--------------|-------------|------|
| `T.block_idx` | `GetBlockIdx()` | Block 索引 |
| `T.block_num` | `GetBlockNum()` | Block 总数 |
| `T.thread_idx` | `GetThreadIdx()` | 线程索引 |
| `T.thread_num` | `GetThreadNum()` | 线程总数 |
| `T.tile_size` | tiling 参数 | Tile 大小配置 |
| `T.block_size` | tiling 参数 | Block 大小配置 |

---

## 十五、完整转译示例

### TileLang 逐元素加法

```python
# TileLang
@T.prim_func
def add_kernel(A: T.Buffer, B: T.Buffer, C: T.Buffer, n: T.int32):
    with T.block("root"):
        for i in T.thread_binding(0, n, thread="threadIdx.x"):
            C[i] = A[i] + B[i]
```

### 转译后 AscendC

```cpp
extern "C" __global__ __aicore__ void add_kernel(
    GM_ADDR a, GM_ADDR b, GM_ADDR c, int n) {
    
    AscendC::GlobalTensor<half> gmA, gmB, gmC;
    gmA.SetGlobalBuffer(reinterpret_cast<__gm__ half*>(a), n);
    gmB.SetGlobalBuffer(reinterpret_cast<__gm__ half*>(b), n);
    gmC.SetGlobalBuffer(reinterpret_cast<__gm__ half*>(c), n);
    
    AscendC::TBuf<AscendC::TPosition::VECCALC> tmpBuf;
    AscendC::LocalTensor<half> localA = tmpBuf.Get<half>(128);
    AscendC::LocalTensor<half> localB = tmpBuf.Get<half>(128);
    AscendC::LocalTensor<half> localC = tmpBuf.Get<half>(128);
    
    int loopCount = n / 128;
    int remainder = n % 128;
    
    for (int i = 0; i < loopCount; i++) {
        int offset = i * 128;
        AscendC::DataCopyPad(localA, gmA[offset], {16, 1, 8, 0});
        AscendC::DataCopyPad(localB, gmB[offset], {16, 1, 8, 0});
        AscendC::PipeBarrier<PIPE_ALL>();
        
        AscendC::Add(localC, localA, localB, 1, 128);
        
        AscendC::PipeBarrier<PIPE_ALL>();
        AscendC::DataCopyPad(gmC[offset], localC, {16, 1, 8, 0});
    }
    
    if (remainder > 0) {
        int offset = loopCount * 128;
        AscendC::DataCopyPad(localA, gmA[offset], {1, 1, 8, 0}, 0, remainder);
        AscendC::DataCopyPad(localB, gmB[offset], {1, 1, 8, 0}, 0, remainder);
        AscendC::PipeBarrier<PIPE_ALL>();
        AscendC::Add(localC, localA, localB, 1, remainder);
        AscendC::PipeBarrier<PIPE_ALL>();
        AscendC::DataCopyPad(gmC[offset], localC, {1, 1, 8, 0}, 0, remainder);
    }
}
```

---

## 十六、注意事项

1. **Mask 对齐**：AscendC 向量指令要求数据按 32B 对齐，mask 通常为 64（half）或 32（float）
2. **Pipeline 同步**：GM↔UB 数据搬运和 Vector 计算之间必须插入 `PipeBarrier`
3. **Buffer 复用**：UB 空间有限，应尽量复用 buffer 减少 `AllocTensor` 次数
4. **尾块处理**：循环次数不是向量宽度的整数倍时，需要单独处理 remainder
5. **数据类型一致性**：`DataCopyPad` 的源和目的数据类型必须一致
6. **Tiling 参数传递**：Tiling 配置通常通过 `TilingData` 结构体从 host 传递到 kernel
