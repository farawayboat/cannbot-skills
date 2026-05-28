# Tail Block Design Source Mapping

## 文件映射关系

| 目标文件 | 来源 evolution 文件 | 说明 |
|---------|-------------------|------|
| `tail_block_design.md` | `perf_11_tail_block_handling.md` | 尾块处理核心策略 |
| `tail_block_design.md` (约束章节) | `perf_07_data_alignment.md` | 数据对齐约束 |

## 详细来源映射

### 1. 双轨制计算（Variant J）
- **来源**: `perf_11_tail_block_handling.md` Variant J
- **原文关键内容**:
  ```cpp
  normBlockLoop_ = Ops::Base::CeilDiv(normCoreHandleDefaultValues_, defaultUbFactor_);
  normBlockTailLoopSize_ = normCoreHandleDefaultValues_ - defaultUbFactor_ * (normBlockLoop_ - 1);
  tailBlockLoop_ = Ops::Base::CeilDiv(tailCoreHandleDefaultValues, defaultUbFactor_);
  tailBlockTailLoopSize_ = tailCoreHandleDefaultValues - defaultUbFactor_ * (tailBlockLoop_ - 1);
  ```
- **设计文档位置**: 4.2 节 "双轨制尾块处理"

### 2. GatherMask 向量化尾块（Variant C）
- **来源**: `perf_11_tail_block_handling.md` Variant C
- **原文关键内容**:
  ```cpp
  if constexpr (std::is_same_v<T, float>) {
      LocalTensor<uint32_t> bufPattern = tmpPattern.Get<uint32_t>();
      int32_t preLeftShift = numPerBlock + lastLeftShift;
      bufPattern.SetValue(0, (1u << preLeftShift) - (1u << lastLeftShift));
      GatherMask(outputLocal[gatherOffset], outputLocal[gatherOffset], 
                 bufPattern, true, mask, {1, 1, 8, 8}, rsvdCnt);
  }
  ```
- **设计文档位置**: 4.3 节 "GatherMask 向量化尾块处理"

### 3. 原子操作处理非对齐（Variant B）
- **来源**: `perf_11_tail_block_handling.md` Variant B
- **原文关键内容**:
  ```cpp
  uint64_t mask0 = (1ul << numPerBlock) - (1ul << validDataLen);
  uint64_t mask[2] = {mask0, 0};
  Duplicate<T>(outputLocal, 0, mask, 1, 1, 1);
  SetAtomicAdd<T>();
  DataCopy(outputGlobal[offset], outputLocal, cTailAlign);
  SetAtomicNone();
  ```
- **设计文档位置**: 4.4 节 "非对齐数据的原子操作处理"

### 4. 32B 对齐（Variant A）
- **来源**: `perf_07_data_alignment.md` Variant A
- **原文关键内容**:
  ```cpp
  constexpr uint8_t ADDCDIV_LIST_BYTE_PER_BLOCK = 32;
  if (uValue * sizeof(T) % ADDCDIV_LIST_BYTE_PER_BLOCK == 0) {
      DataCopy(dstLocal, tensor1Local, uValue);
  } else {
      int32_t dataCountInBlock = ADDCDIV_LIST_BYTE_PER_BLOCK / sizeof(T);
      DataCopy(dstLocal, tensor1Local, (uValue + dataCountInBlock - 1) / dataCountInBlock * dataCountInBlock);
  }
  ```
- **设计文档位置**: 3.1 节 "Tile 大小选取原则"

### 5. 多维度 Tiling（Variant F）
- **来源**: `perf_11_tail_block_handling.md` Variant F
- **原文关键内容**:
  ```cpp
  int64_t blockFactor = Ops::Base::CeilDiv(commonParams.patternA, static_cast<int64_t>(commonParams.coreNum));
  usedCoreNum = Ops::Base::CeilDiv(commonParams.patternA, blockFactor);
  td_.set_blockFactor(blockFactor);
  td_.set_tailCoreBlockFactor(commonParams.patternA - (usedCoreNum - 1) * blockFactor);
  ```
- **设计文档位置**: 2.2 节 "双轨制计算模型"

### 6. DataCopyPad 对齐处理（Variant G）
- **来源**: `perf_07_data_alignment.md` Variant G
- **原文关键内容**:
  ```cpp
  constexpr static int64_t BLOCK_SIZE = 32;
  __aicore__ inline int64_t AlignBytes(int64_t number) {
      return (number + BLOCK_SIZE - 1) / BLOCK_SIZE * BLOCK_SIZE;
  }
  ```
- **设计文档位置**: 3.1 节 "Ascend 对齐约束"

## 溯源说明

- 所有代码示例均直接引用自 evolution 源文件，保持原始实现细节。
- 设计文档的结构（8 章节）遵循 SKILL.md 要求，内容组织基于 evolution 源文件的策略分类。
- `perf_07_data_alignment.md` 中的对齐约束作为尾块处理的必要前置条件，被整合进设计文档的约束章节。
