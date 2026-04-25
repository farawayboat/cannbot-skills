# MrgSort API 使用指南

> **适用场景**：使用排序/归并 API（Sort/Concat/MrgSort/Extract）时，正确选择 API、计算偏移、避免常见错误。

---

## 概述

排序类 API 支持 tile 内排序和 4-way 外部归并：

| API | 功能 | 910b 支持 | 使用场景 |
|-----|------|----------|---------|
| **Sort<T, true>** | tile 内排序 | ✓ | Phase 1 tile 排序 |
| **Concat<T, true>** | 合成 proposal | ✓ | Sort 前准备 |
| **MrgSort<T, true>** | 4 路归并（高阶） | ✓ | Phase 2/3/4 归并 |
| **MrgSort** | 4 路归并（基础） | ✓ | Phase 2/3/4 归并 |
| **MrgSort4** | 4 路归并（基础） | ✗ | **禁止使用** |
| **Extract** | 分离 proposal | ✓ | Phase 4 输出 |

---

## API 选择对照表

| 平台 | 排序 API | 归并 API | 禁用 API |
|------|---------|---------|---------|
| **ascend910b (A2)** | `Sort<T, true>` | `MrgSort<T, true>` 或 `MrgSort` | `MrgSort4` |

**关键约束**:
- `MrgSort4` 基础 API 在 910b 上触发 VEC_ERROR
- 归并 API 输入的 4 路数据必须**各自有序**

---

## 场景1：tile 内排序（Sort + Concat）

### API 接口

**Sort 高阶 API**:
```cpp
AscendC::Sort<T, true>(dst, src, count, tmpBuffer);

// 参数:
//   dst: 输出 LocalTensor（proposal 格式）
//   src: 输入 LocalTensor（proposal 格式）
//   count: 元素个数
//   tmpBuffer: 临时 buffer
```

**Concat 高阶 API**:
```cpp
AscendC::Concat<T, true>(dst, srcValue, srcIndex, repeatTimes);

// 参数:
//   dst: 输出 LocalTensor（proposal 格式）
//   srcValue: 输入 value LocalTensor
//   srcIndex: 输入 index LocalTensor
//   repeatTimes: repeat 次数
```

### 完整示例

```cpp
// Phase 1: tile 排序完整流程

// 1. DataCopyPad 输入数据
DataCopyPad(inputLocal, inputValueGm_[offsetPerCore], copyParams, padParams);

// 2. 类型转换（如 bf16 → float）
Cast(inputValueTempLocal, inputLocal, AscendC::RoundMode::CAST_NONE, aglinTileNum);

// 3. 初始化索引
ArithProgression<int32_t>(tempIndexLocal, offsetPerCore, 1, tileNum);

// 4. Concat 合成 proposal
LocalTensor<float> concatTemp = concatTempBuf_.Get<float>();
Concat<float, true>(concatTemp, inputValueTempLocal, sortedValueIndexLocal, tileNum);

// 5. Sort 排序
LocalTensor<float> sortTemp = sortTempBuf_.Get<float>();
Sort<float, true>(sortedValueLocal, concatTemp, tileNum, sortTemp);

// 6. CopyOut 到 workspace
DataCopyPad(workspaceGm_[GetSortLen<float>(offsetPerCore)], sortedValueLocal, copyParams);
```

### tmpBuffer 大小计算

```cpp
// Sort tmpBuffer
uint32_t sortTmpSize = AscendC::GetSortTmpSize(platform, TILE_SIZE, 4);

// Concat tmpBuffer
uint32_t concatTmpSize = AscendC::GetConcatTmpSize(platform, TILE_SIZE, 4);
```

---

## 场景2：4 路归并（MrgSort）

### 高阶 API vs 基础 API

| API | 函数签名 | 消耗计数获取 | 推荐 |
|-----|---------|-------------|------|
| **MrgSort<T, true>** | 6 参数高阶 | `sortedNums[4]` 直接返回 | ⭐⭐⭐⭐⭐ |
| **MrgSort** | 3 参数基础 | 需 `GetMrgSortResult` | ⭐⭐⭐ |
| **MrgSort4** | 3 参数基础 | 需 `GetMrgSortResult` | **禁止** |

**高阶 API 签名**:
```cpp
AscendC::MrgSort<T, true>(dst, srcList, elementCountList, sortedNums, validBitTail, exhaustion);

// 参数:
//   dst: 输出 LocalTensor（proposal 格式）
//   srcList: 4 路输入源列表（MrgSortSrcList）
//   elementCountList: 4 路长度数组（uint16_t[4]）
//   sortedNums: 输出参数，有效路消耗计数（uint32_t[4]）
//   validBitTail: 有效路掩码（uint8_t）
//   exhaustion: exhaustion 模式（通常为 1）
```

### sortedNums 返回值说明

**关键约束**: `sortedNums` 数组**仅填充有效路对应的元素**，按有效路顺序紧凑排列：

| 活跃路数 | sortedNums 有效元素 | 索引访问方式 |
|---------|-------------------|-------------|
| 4 路 | `sortedNums[0..3]` 全部有效 | 按 validBitTail 顺序访问 |
| 3 路 | `sortedNums[0..2]` 有效，`sortedNums[3]` 未填充 | 仅访问前 3 个 |
| 2 路 | `sortedNums[0..1]` 有效 | 仅访问前 2 个 |
| 1 路 | `sortedNums[0]` 有效 | 仅访问第 1 个 |

**注意**: 无效路对应的 `sortedNums` 元素**不一定为 0**，不应直接用 `sortedNums[i]` 按 4 路索引访问，应配合有效路计数器 `j` 紧凑访问。

### validBitTail 设置

| 活跃路数 | validBitTail | MrgSortSrcList 构建 |
|---------|-------------|-------------------|
| 4 路 | `0b1111` | `MrgSortSrcList(src0, src1, src2, src3)` |
| 3 路 | `0b0111` | `MrgSortSrcList(src0, src1, src2, src0)` |
| 2 路 | `0b0011` | `MrgSortSrcList(src0, src1, src0, src0)` |
| 1 路 | `0b0001` | `MrgSortSrcList(src0, src0, src0, src0)` |

### 状态更新

```cpp
// 每次 MrgSort 后，更新 offsets_ 和剩余计数
curLoopSortedNum_ = 0;
for (int64_t i = 0, j = 0; i < 4; i++) {
    if (dealLengths_[i] > 0) {
        offsets_[i] += GetSortOffset<float>(sortedNums[j]);  // 累加偏移
        listRemainElements_[i] -= sortedNums[j];              // 扣减剩余
        allRemainElements_ -= sortedNums[j];                  // 总量扣减
        curLoopSortedNum_ += sortedNums[j];
        j++;
    }
}
```

---

## 场景3：proposal 分离（Extract）

```cpp
// Extract: 从 proposal 格式分离 value 和 index
LocalTensor<float> castValue = castValueQueue_.AllocTensor<float>();
LocalTensor<uint32_t> castIndex = castIndexQueue_.AllocTensor<uint32_t>();
LocalTensor<float> sortTempBuffer = sortedQueue_.DeQue<float>();

uint32_t extractRepeatTimes = (curLoopSortedNum_ + 32 - 1) / 32;
Extract(castValue, castIndex, sortTempBuffer, extractRepeatTimes);

// Cast 回原类型（如 float → bf16）
Cast(ubOutput1, castValue, AscendC::RoundMode::CAST_RINT, sortedValueAlign);

// CopyOut 到 GM
DataCopyPad(outValueGm_[outOffset_], ubOutput1, copyParamsValue);
DataCopyPad(outIndexGm_[outOffset_], ubOutput2, copyParamsIndex);
```

---

## proposal 格式详解

### 格式结构

**proposal 格式**: 每个 proposal 占 **8 字节**

```
| 字段 | 偏移 | 大小 |
|------|------|------|
| value (float) | +0 | 4B |
| index (uint32) | +4 | 4B |
```

### GetSortLen / GetSortOffset 单位

| 函数 | 返回值单位 | 用途 |
|------|-----------|------|
| `GetSortLen<T>(n)` | **float 数** = n × 2 | proposal 数量转为 float 索引 |
| `GetSortOffset<T>(n)` | **float 数** = n × 2 | proposal 偏移转为 float 索引 |

### 正确使用

```cpp
// ✅ 正确：使用 GetSortOffset
int64_t floatOffset = GetSortOffset<float>(proposalIdx);  // = proposalIdx × 2

// ✅ 正确：直接 × 2
int64_t floatOffset = proposalIdx * 2;
```

---

## 常见错误

| 错误 | 原因 | 解决方案 |
|-----|------|---------|
| **VEC_ERROR** | 使用 `MrgSort4`（910b 禁用） | 使用 `MrgSort` 或 `MrgSort<T, true>` |
| **归并结果错误** | 输入 4 路数据不是各自有序 | 正确计算地址偏移 |
| **越界崩溃** | proposal 偏移用 4B | 使用 `GetSortOffset<T>(n)` 或 `× 2` |
| **偏移理解错误** | `buf[proposalIdx * 4]` 以为 4B 偏移 | `LocalTensor[]` 是元素偏移，`buf[idx]` = idx × sizeof(T) 字节 |
| **截断后地址错误** | 地址间隔被改为 K | 地址间隔保持 ×4，仅有效长度截断到 K |
| **tailBlock 计算错误** | 用输出长度计算尾块长度 | 使用公式：`currentElements × (remainListNum-1) + currentTailElements` |

### 错误示例

```cpp
// ❌ 错误：使用 MrgSort4
MrgSort4(ubDst, srcList, info);  // 910b 触发 VEC_ERROR

// ✅ 正确：使用 MrgSort
MrgSort(ubDst, srcList, info);
MrgSort<float, true>(dst, srcList, elementCountList, sortedNums, validBit, 1);
```

```cpp
// ❌ 错误：proposal 偏移用 4B
float* valuePtr = workspace + proposalIdx * 4;

// ✅ 正确：proposal 偏移用 × 2（每个 proposal = 2 个 float）
int64_t floatOffset = GetSortOffset<float>(proposalIdx);  // = proposalIdx × 2
```

```cpp
// ❌ 错误：截断后地址间隔被改为 K
addressStride_ = kVal_;
offsets_[i] = blockNum * kVal_ * 2;

// ✅ 正确：地址间隔保持不变，有效长度截断
addressStride_ = addressStride_ * 4;  // 地址间隔保持 ×4
effectiveLength = min(addressStride_, kVal_);  // 有效长度截断到 K
```

---

## 检查清单

使用排序/归并 API 时，确保：

**API 选择**：
- [ ] 使用 `Sort<T, true>` 高阶 API 进行 tile 内排序
- [ ] 使用 `MrgSort<T, true>` 或 `MrgSort` 基础 API（910b）
- [ ] **禁止**使用 `MrgSort4`（910b 触发 VEC_ERROR）

**proposal 格式**：
- [ ] 每个 proposal = 8B（value 4B + index 4B）
- [ ] `GetSortLen/GetSortOffset` 返回 float 数（= n × 2）
- [ ] `LocalTensor[]` 是元素偏移，不是字节偏移

**MrgSort 归并**：
- [ ] 输入 4 路数据必须各自有序
- [ ] 正确设置 `validBitTail`（4路=0b1111, 3路=0b0111, 2路=0b0011）
- [ ] `sortedNums` 仅填充有效路元素，需配合有效路计数器 `j` 紧凑访问
- [ ] 状态更新使用 `sortedNums` 返回的消耗计数

**地址计算**：
- [ ] 截断后地址间隔保持不变（×4 递增）
- [ ] 有效长度单独计算并截断到 K
- [ ] 尾块长度使用公式而非输出长度

---
