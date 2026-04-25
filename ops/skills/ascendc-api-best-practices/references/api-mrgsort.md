<!-- @file: api-mrgsort.md
     @topic: sort, merge, mrgsort, api, ascendc
     @agents: designer, implementer, compile_debugger
     @platform: ascend910b -->
# MrgSort API 使用指南

归并排序 API 的使用规范、关键点与常见错误。

---

## 目录

1. [API 选择对照表](#api-选择对照表)
2. [Sort 高阶 API](#sort-高阶-api)
3. [Concat 高阶 API](#concat-高阶-api)
4. [MrgSort 高阶 API](#mrgsort-高阶-api)
5. [Extract 高阶 API](#extract-高阶-api)
6. [proposal 格式详解](#proposal-格式详解)
7. [常见错误](#常见错误)
8. [完整示例](#完整示例)

---

## API 选择对照表

| API | 函数签名 | 910b 支持 | 使用场景 |
|-----|---------|----------|---------|
| **Sort<T, true>** | 高阶 API | ✓ | tile 内排序，单次调用完成 |
| **MrgSort<T, true>** | 6 参数高阶 | ✓ | 外部归并，消耗计数通过 sortedNums 返回 |
| **MrgSort(dst, src, MrgSort4Info)** | 3 参数基础 | ✓ | 外部归并，消耗计数需 GetMrgSortResult |
| **MrgSort4** | 基础 API | ✗ | **禁止使用**，触发 VEC_ERROR |

**推荐使用高阶 API**（消耗计数更方便获取）。

---

## Sort 高阶 API

### API 签名

```cpp
AscendC::Sort<T, true>(dst, src, count, tmpBuffer);
```

**参数**：
- `dst`：输出 LocalTensor（proposal 格式）
- `src`：输入 LocalTensor（proposal 格式）
- `count`：元素个数（uint32_t）
- `tmpBuffer`：临时 buffer

### 使用示例

```cpp
// Phase 1: tile 内排序
LocalTensor<float> sortTemp = sortTempBuf_.Get<float>();  // tmp buffer
Sort<float, true>(sortedValueLocal, concatTemp, tileNum, sortTemp);
// 输出：降序排列的 proposal 序列
```

### tmpBuffer 大小计算

```cpp
uint32_t sortTmpSize = AscendC::GetSortTmpSize(platform, TILE_SIZE, 4);
```

参数说明：
- `platform`：平台信息对象
- `TILE_SIZE`：排序元素数量
- `4`：数据类型标识（float）

---

## Concat 高阶 API

### API 签名

```cpp
AscendC::Concat<T, true>(dst, srcValue, srcIndex, repeatTimes);
```

**参数**：
- `dst`：输出 LocalTensor（proposal 格式）
- `srcValue`：输入 value LocalTensor
- `srcIndex`：输入 index LocalTensor
- `repeatTimes`：repeat 次数

### 使用示例

调用 Sort 前需用 `Concat<T, true>` 将 value 和 index 合并为 proposal 格式：

```cpp
// Concat: 将 value(float) 和 index(uint32) 合并为 proposal 格式
LocalTensor<float> concatTemp = concatTempBuf_.Get<float>();
Concat<float, true>(concatTemp, inputValueTemp, sortedValueIndexLocal, tileNum);
// 输出：concatTemp 中每 2 个 float 组成 1 个 proposal
```

### tmpBuffer 大小计算

```cpp
uint32_t concatTmpSize = AscendC::GetConcatTmpSize(platform, TILE_SIZE, 4);
```

---

## MrgSort 高阶 API

### API 签名（6 参数高阶）

```cpp
AscendC::MrgSort<T, true>(dst, srcList, elementCountList, sortedNums, validBitTail, exhaustion);
```

**参数**：
- `dst`：输出 LocalTensor（proposal 格式）
- `srcList`：4 路输入源列表（MrgSortSrcList）
- `elementCountList`：4 路长度数组（uint16_t[4]）
- `sortedNums`：输出参数，每路消耗计数（uint32_t[4]）
- `validBitTail`：有效路掩码（uint8_t，如 0b1111 表示 4 路全有效）
- `exhaustion`： exhaustion 模式（通常为 1）

### 使用示例

```cpp
// MrgSort<T, true> 6 参数高阶 API
uint16_t elementCountList[4] = {len0, len1, len2, len3};  // 4 路长度
uint32_t sortedNums[4] = {0};  // 输出参数：每路消耗计数
uint8_t validBit = 0b1111;     // 有效路掩码（4 路全有效）

MrgSortSrcList<float> sl(src0, src1, src2, src3);
MrgSort<float, true>(dstBuffer, sl, elementCountList, sortedNums, validBit, 1);

// sortedNums[4] 包含每路本次消耗的元素数（用于后续 offset 更新）
```

### MrgSortSrcList 构建

```cpp
// 4 路输入
MrgSortSrcList sortList = MrgSortSrcList(src0, src1, src2, src3);

// 2 路输入（其余复用 src0）
MrgSortSrcList sortListTail = MrgSortSrcList(src0, src1, src0, src0);

// 3 路输入
MrgSortSrcList sortListTail = MrgSortSrcList(src0, src1, src2, src0);
```

### validBitTail 设置规则

| 活跃路数 | validBitTail | 说明 |
|---------|-------------|------|
| 4 路 | `0b1111` | 全部有效 |
| 3 路 | `0b0111` | src0, src1, src2 有效 |
| 2 路 | `0b0011` | src0, src1 有效 |
| 1 路 | `0b0001` | 仅 src0 有效 |

### 状态更新（UpdateSortInfo）

```cpp
// 每次 MrgSort 后，更新 offsets_ 和剩余计数
for (int64_t i = 0, j = 0; i < TOPK_LIST_MAX; i++) {
    if (dealLengths_[i] > 0) {
        offsets_[i] += GetSortOffset<float>(sortedNums[j]);  // 累加偏移
        listRemainElements_[i] -= sortedNums[j];              // 扣减剩余
        allRemainElements_ -= sortedNums[j];                  // 总量扣减
        j++;
    }
}
```

---

## Extract 高阶 API

### API 签名

```cpp
AscendC::Extract(dstValue, dstIndex, src, repeatTimes);
```

**参数**：
- `dstValue`：输出 value LocalTensor
- `dstIndex`：输出 index LocalTensor
- `src`：输入 proposal LocalTensor
- `repeatTimes`：repeat 次数

### 使用示例

```cpp
// Extract: 从 proposal 格式分离 value 和 index
LocalTensor<float> castValue = castValueQueue_.AllocTensor<float>();
LocalTensor<uint32_t> castIndex = castIndexQueue_.AllocTensor<uint32_t>();
LocalTensor<float> sortTempBuffer = sortedQueue_.DeQue<float>();

Extract(castValue, castIndex, sortTempBuffer,
    ((curLoopSortedNum_ + DEALING_EXTRACT_NUM_ONCE - 1) / DEALING_EXTRACT_NUM_ONCE));
```

---

## proposal 格式详解

### 格式结构

**proposal 格式**：每个 proposal 占 **8 字节**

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
// workspace 中第 proposalIdx 个 proposal 的地址
int64_t floatOffset = GetSortOffset<float>(proposalIdx);  // = proposalIdx × 2

// 读取 value 和 index
float value = workspace[floatOffset];      // 低 4 字节
uint32_t index = *(uint32_t*)(workspace + floatOffset + 1);  // 高 4 字节（+1 float = +4B）
```

---

## 常见错误

### 错误1：使用 MrgSort4 基础 API

```cpp
// ❌ 错误：MrgSort4 在 A2 上不支持，触发 VEC_ERROR
MrgSort4(ubDst, srcList, info);

// ✅ 正确：MrgSort 基础 API 或高阶 API
MrgSort(ubDst, srcList, info);
MrgSort<float, true>(dst, srcList, elementCountList, sortedNums, validBit, 1);
```

### 错误2：proposal 偏移计算错误

```cpp
// ❌ 错误：使用 4 字节偏移（实际是半个 proposal）
float* valuePtr = workspace + proposalIdx * 4;
uint32_t* indexPtr = workspace + proposalIdx * 4 + 4;  // 越界

// ✅ 正确：使用 GetSortOffset 或 × 2
int64_t floatOffset = GetSortOffset<float>(proposalIdx);  // = proposalIdx × 2
```

### 错误3：MrgSort 输入无序

```cpp
// ❌ 错误：地址偏移计算导致某一路输入内部无序
int64_t offset = blockIdx * kVal_;  // 假设每路长度为 K
// 实际上 workspace 中每路间隔可能是 addressStride_ × 4

// ✅ 正确：地址间隔与有效长度分开计算
int64_t addressStride = addressStride_ * 4;  // 地址间隔
int64_t effectiveLength = min(addressStride_, kVal_);  // 有效长度
offsets[i] = baseOffset + blockIdx * addressStride;
```

### 错误4：LocalTensor 偏移误解

```cpp
// ❌ 错误理解
LocalTensor<float> buf;
buf[proposalIdx * 4]  // 以为是 proposalIdx × 4B，实际是 proposalIdx × 4 × 4B

// ✅ 正确理解
buf[proposalIdx * 2]  // proposalIdx 个 proposal = proposalIdx × 2 个 float 元素
```

### 错误5：截断归并地址间隔被修改

```cpp
// ❌ 错误：截断后地址间隔被改为 K
addressStride_ = kVal_;  // 导致下一轮 offset 计算错误
offsets_[i] = blockNum × kVal_ × 2;

// ✅ 正确：截断只影响有效长度，地址间隔保持不变
addressStride_ = addressStride_ * TOPK_LIST_MAX;  // 地址间隔保持 ×4
effectiveLength = min(addressStride_, kVal_);  // 有效长度截断到 K
```

---

## 完整示例

### Phase 1：tile 排序

```cpp
// 1. DataCopyPad 输入数据
DataCopyPad(inputLocal, inputValueGm_[offsetPerCore], copyParams, padParams);

// 2. 类型转换（如 bf16 → float）
Cast(inputValueTempLocal, inputLocal, AscendC::RoundMode::CAST_NONE, aglinTileNum);

// 3. 初始化索引
ArithProgression<int32_t>(tempIndexLocal, offsetPerCore, 1, tileNum);

// 4. Concat 合成 proposal
Concat<float, true>(concatLocal, inputValueTempLocal, sortedValueIndexLocal, concatRepeatTimes);

// 5. Sort 排序
Sort<float, true>(sortedValueLocal, concatLocal, sortRepeatTimes, sortTempLocal);

// 6. CopyOut 到 workspace
DataCopyPad(workspaceGm_[GetSortLen<float>(offsetPerCore)], sortedValueLocal, copyParams);
```

### Phase 2/3：MrgSort 归并

```cpp
// 1. CopyIn 从 workspace
for (int64_t i = 0, j = 0; i < MERGE_SORT_LIST_MAX_NUM; i++) {
    if (dealLengths_[i] > 0) {
        DataCopyPad(ubMainInput[GetSortLen<float>(onceMaxElements_) * i],
            workspaceInput_[offsets_[i]], copyParams, padParams);
        elementCountList_[j] = dealLengths_[i];
        j++;
    }
}

// 2. 构建输入源列表
MrgSortSrcList sortList = MrgSortSrcList(tmpUbInputs[0], tmpUbInputs[1],
    tmpUbInputs[2], tmpUbInputs[3]);

// 3. 设置参数
uint8_t validBit = (remainListNum_ == 4) ? 0b1111 :
                   (remainListNum_ == 3) ? 0b0111 :
                   (remainListNum_ == 2) ? 0b0011 : 0b0001;

// 4. MrgSort 归并
MrgSort<float, true>(sortTempBuffer, sortList, elementCountList_,
    listSortedNums_, validBit, 1);

// 5. CopyOut 到 workspace
DataCopyPad(workspaceOutput_[outOffset_], sortTempBuffer, copyParams);
outOffset_ += GetSortLen<float>(curLoopSortedNum_);

// 6. 更新状态
for (int64_t i = 0, j = 0; i < MERGE_SORT_LIST_MAX_NUM; i++) {
    if (dealLengths_[i] > 0) {
        offsets_[i] += GetSortOffset<float>(listSortedNums_[j]);
        listRemainElements_[i] -= listSortedNums_[j];
        allRemainElements_ -= listSortedNums_[j];
        j++;
    }
}
```

### Phase 4：Extract 输出

```cpp
// 1. Extract 分离 proposal
Extract(castValue, castIndex, sortTempBuffer, extractRepeatTimes);

// 2. 类型转换（如 float → bf16）
Cast(ubOutput1, castValue, AscendC::RoundMode::CAST_RINT, sortedValueAlign);

// 3. CopyOut 到 GM
DataCopyPad(outValueGm_[outOffset_], ubOutput1, copyParamsValue);
DataCopyPad(outIndexGm_[outOffset_], ubOutput2, copyParamsIndex);
```

---

## API 文档查阅优先级

1. ⭐⭐⭐ **官方 API 文档**：ascendc API 参考手册
2. ⭐⭐⭐ **官方示例代码**：ops-math 仓库 sort 目录
3. 方案设计参考：[alg-merge-sort.md](../../ascendc-tiling-design/references/sort/alg-merge-sort.md)

---

## 参考实现

- `/mnt/workspace/cheng-ziyang2/code/ops-math/math/sort/op_kernel/arch35/merge_sort_big_size.h`