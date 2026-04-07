# 量化功能（Quantization）

## 总体作用

FixPipe 接口支持在 L0C → GM 写回时执行量化操作，将高精度数据（float）转换为低精度数据（int8/half），减少存储和传输开销，提升性能。

## 量化原理

### 量化公式

```
量化（Quantization）：
Q = round(F / scale + offset)

其中：
- F: 浮点数（float）
- Q: 量化值（int8/half）
- scale: 缩放因子
- offset: 偏移量
```

### 反量化公式

```
反量化（Dequantization）：
F = (Q - offset) * scale
```

## 量化类型

### 1. INT8 量化（推荐）

```cpp
// float → int8
// 4 bytes → 1 byte
// 压缩比：4:1
// 传输量减少 75%
```

### 2. Half 量化

```cpp
// float → half
// 4 bytes → 2 bytes
// 压缩比：2:1
// 传输量减少 50%
```

## 使用示例

### 示例 1：INT8 量化

```cpp
using namespace AscendC;

// Mmad 输出：float（L0C）
auto l0cLayout = MakeNZLayout<float>(128, 256);
auto l0cTrait = MakeTensorTrait<float, TPosition::CO1>(l0cLayout);
LocalTensor<decltype(l0cTrait)> cL0C;

Mmad(cL0C, a2Local, b2Local);

// GM 输出：int8
auto gmLayout = MakeRowMajorLayout<int8_t>(128, 256);
auto gmTrait = MakeTensorTrait<int8_t, TPosition::GM>(gmLayout);
GlobalTensor<decltype(gmTrait)> cGlobalInt8;
cGlobalInt8.SetGlobalBuffer((__gm__ int8_t*)c_gm_addr);

// 量化参数
struct QuantParams {
    float scale = 0.1f;
    int32_t offset = 0;
};

// FixPipe with Quantization
FixPipe<QuantParams>(cGlobalInt8, cL0C);
// int8 = round(float * 0.1 + 0)
```

### 示例 2：Half 量化

```cpp
// L0C: float
auto l0cLayout = MakeNZLayout<float>(128, 256);
auto l0cTrait = MakeTensorTrait<float, TPosition::CO1>(l0cLayout);
LocalTensor<decltype(l0cTrait)> cL0C;

// GM: half
auto gmLayout = MakeRowMajorLayout<half>(128, 256);
auto gmTrait = MakeTensorTrait<half, TPosition::GM>(gmLayout);
GlobalTensor<decltype(gmTrait)> cGlobalHalf;
cGlobalHalf.SetGlobalBuffer((__gm__ half*)c_gm_addr);

// FixPipe: float → half
FixPipe(cGlobalHalf, cL0C);  // 自动转换
```

### 示例 3：动态量化参数

```cpp
// 根据数据范围动态计算 scale 和 offset

// Step 1: 计算 L0C 的最大最小值
float max_val = ReduceMax(cL0C);
float min_val = ReduceMin(cL0C);

// Step 2: 计算 scale 和 offset
float scale = (max_val - min_val) / 255.0f;
int32_t offset = -min_val / scale;

// Step 3: FixPipe with 动态量化
struct DynamicQuantParams {
    float scale;
    int32_t offset;
};

DynamicQuantParams params{scale, offset};
FixPipe<DynamicQuantParams>(cGlobalInt8, cL0C);
```

## 量化参数选择

### Scale 选择

```cpp
// ✅ 推荐：根据数据范围选择
// scale = (max - min) / 255 (int8)
// scale = (max - min) / 65535 (half)

// ❌ 不推荐：固定 scale
// scale = 0.1（可能精度差）
```

### Offset 选择

```cpp
// 对称量化：offset = 0
// 非对称量化：offset = -min / scale

// ✅ 推荐：对称量化（简单）
scale = max_val / 127.0f;
offset = 0;

// ✅ 也可以：非对称量化（精度高）
scale = (max_val - min_val) / 255.0f;
offset = -min_val / scale;
```

## 性能优化

### 1. INT8 量化（推荐）

```cpp
// ✅ 推荐：INT8 量化
// 压缩比 4:1
// 传输量减少 75%
// 性能提升显著

FixPipe<QuantParams>(cGlobalInt8, cL0C);
```

### 2. 动态量化

```cpp
// ✅ 推荐：动态量化（精度高）
// 根据数据范围计算 scale 和 offset

float max_val = ReduceMax(cL0C);
float scale = max_val / 127.0f;

QuantParams params{scale, 0};
FixPipe<QuantParams>(cGlobalInt8, cL0C);
```

## 常见错误

### 错误 1：Scale 过大/过小

```cpp
// ❌ 错误：Scale 过大
float scale = 10.0f;  // 精度极差，所有值都舍入到相同值

// ❌ 错误：Scale 过小
float scale = 0.0001f;  // 溢出，超出 int8 范围

// ✅ 正确：根据数据范围选择
float scale = max_val / 127.0f;
```

### 错误 2：Offset 不匹配

```cpp
// ❌ 错误：Offset 导致溢出
int32_t offset = 1000;  // 太大，超出 int8 范围

// ✅ 正确：对称量化
int32_t offset = 0;
```

## 总结

### 核心要点

1. **量化功能**：float → int8/half
2. **压缩比**：
   - INT8: 4:1
   - Half: 2:1
3. **量化公式**：Q = round(F / scale + offset)
4. **性能提升**：减少传输量

### 量化选择

- ✅ **INT8**：最大压缩比，推荐
- ✅ **Half**：精度高，压缩比中等

---

**相关文档**：
- [FixPipe 接口详解](fixpipe.md)
- [L0C→GM 总览](l0c2gm_overview.md)
- [返回目录](../README.md)
