---
title: DataCopy 最佳实践
purpose: 记录 `DataCopy` 和 `DataCopyPad` 在兼容或回退路径中的使用规则，避免把它们误当成默认 RegBase 数据搬运模型。
read_when:
  - 需要比较 RegBase 路径和队列式兼容路径。
  - 回退或对照设计需要明确 `DataCopy` / `DataCopyPad` 规则。
not_for:
  - 默认 VF load/store 语义。
  - RegBase kernel 主心智模型。
keywords:
  - datacopy
  - datacopypad
  - compatibility
  - fallback
next_reads:
  - pipeline_and_buffer.md
  - regbase_api_whitelist.md
  - ../pitfalls/api_misuse.md
depth: intermediate
topic_type: api
---

# DataCopy 最佳实践

本卡片把 GM/UB 搬运规则作为 RegBase 直接调用的兼容材料和对照材料记录下来。需要与 MemBase 风格 buffer 处理对比，或需要描述非 RegBase 回退路径时读这里。

## 选择规则

当你在记录或比较队列式兼容路径时，如果对齐不确定、tile size 不规则，或设计需要 copy-in / copy-out padding 对称性，优先考虑 `DataCopyPad`。

只有当数据布局已经明确满足该 transfer 的安全和对齐要求时，才在兼容路径中使用普通 `DataCopy`。

`SetValue` 和 `GetValue` 是调试辅助，不是生产数据搬运 API。它们对普通 kernel 代码太慢，不能被当成 RegBase 默认路径。

## 对齐规则

- `DataCopy` 要求 transfer 满足平台对齐约束。
- 在兼容 / 回退说明里，如果 layout 不是明显安全，选择 `DataCopyPad` 并把 padding 规则写清楚。
- 不要一侧 padded copy-in，另一侧 unpadded copy-out，除非已经证明下游 shape 仍然对齐且正确。

## Padding 行为

`DataCopyPad` 在兼容路径中可以让框架管理 padding，也可以使用显式 padding value：

- `isPad = false`：由框架控制 padding 行为。
- `isPad = true`：使用提供的 `paddingValue`。

copy-in 与 copy-out 应作为一对看待。输入侧需要 padding 时，输出侧通常也需要同等纪律。

## Kernel 侧参数结构

以下结构来自 CANN 9.0.0 `kernel_struct_data_copy.h`，用于说明 `DataCopyPad` 参数含义。这里记录字段语义，避免只写 API 名称。

```cpp
struct DataCopyParams {
    uint16_t blockCount = DEFAULT_DATA_COPY_NBURST;
    uint16_t blockLen = 0;
    uint16_t srcGap = 0; // 兼容旧名 srcStride
    uint16_t dstGap = 0; // 兼容旧名 dstStride
};

struct DataCopyPadParams {
    bool isPad = false;
    uint8_t leftPadding = 0;
    uint8_t rightPadding = 0;
    uint64_t paddingValue = 0;
};
```

在 `DAV_3510` / `__NPU_ARCH__ == 3510` 路径上，SDK 还提供扩展参数形态：

```cpp
struct DataCopyExtParams {
    uint16_t blockCount = DEFAULT_DATA_COPY_NBURST;
    uint32_t blockLen = 0;
    int64_t srcStride = static_cast<int64_t>(DEFAULT_DATA_COPY_STRIDE);
    int64_t dstStride = static_cast<int64_t>(DEFAULT_DATA_COPY_STRIDE);
    uint32_t rsv = 0;
};

template <typename T>
struct DataCopyPadExtParams {
    bool isPad = false;
    uint8_t leftPadding = 0;
    uint8_t rightPadding = 0;
    /* SDK 内部会按 T 的 padding value 类型保存 paddingValue。 */
};
```

字段解释：

- `blockCount`：burst 数量。
- `blockLen`：每个 burst 的长度；普通 `DataCopyParams` 中是 `uint16_t`，扩展形态是 `uint32_t`。
- `srcGap` / `dstGap` 或 `srcStride` / `dstStride`：相邻 burst 之间的间隔，必须按该 API 文档定义的单位解释。
- `leftPadding` / `rightPadding`：copy-in 时左右侧 padding 大小。
- `paddingValue`：`isPad = true` 时使用的填充值。

## Kernel 侧代表重载

以下签名来自 CANN 9.0.0 `kernel_operator_data_copy_intf.h`，用于兼容 / 回退路径。它们是普通 kernel 侧 API，不是 `__VEC_SCOPE__` 内的 VF 侧 `AscendC::Reg::*` load/store。

```cpp
template <typename T, PaddingMode mode = PaddingMode::Normal>
__aicore__ inline __inout_pipe__(MTE2) void DataCopyPad(const LocalTensor<T>& dst,
                                                        const GlobalTensor<T>& src,
                                                        const DataCopyParams& dataCopyParams,
                                                        const DataCopyPadParams& padParams);

template <typename T, PaddingMode mode = PaddingMode::Normal>
__aicore__ inline __inout_pipe__(MTE3) void DataCopyPad(const GlobalTensor<T>& dst,
                                                        const LocalTensor<T>& src,
                                                        const DataCopyParams& dataCopyParams);

template <typename T, PaddingMode mode = PaddingMode::Normal>
__aicore__ inline __inout_pipe__(MTE2) void DataCopyPad(const LocalTensor<T>& dst,
                                                        const GlobalTensor<T>& src,
                                                        const DataCopyExtParams& dataCopyParams,
                                                        const DataCopyPadExtParams<T>& padParams);

template <typename T, PaddingMode mode = PaddingMode::Normal>
__aicore__ inline __inout_pipe__(MTE3) void DataCopyPad(const GlobalTensor<T>& dst,
                                                        const LocalTensor<T>& src,
                                                        const DataCopyExtParams& dataCopyParams);
```

用法边界：

- GM -> UB copy-in 使用 `LocalTensor<T>` 作为 `dst`、`GlobalTensor<T>` 作为 `src`，并显式提供 padding 参数。
- UB -> GM copy-out 使用 `GlobalTensor<T>` 作为 `dst`、`LocalTensor<T>` 作为 `src`，通常不带 `DataCopyPadParams`。
- 扩展参数适合 `DAV_3510` 上较大长度或更宽 stride 语义的路径；不要在未确认平台条件时替换普通参数。
- 这些 API 只描述 GM/UB staging，不描述 VF register compute。

## Stride 与 Layout

保持 stride 单位清晰：

- GM side stride 以 byte 计。
- UB side stride 以 32-byte block 计。

这个差异是 silent offset bug 的高频来源，尤其是 copy loop 来自 tiling 数据自动生成时。

## Tiling 与限制

- 保持 `blockCount` 在文档限制内。
- 多行 row length 相同时，优先 batch copy。
- tile size 要让 buffer shape 和 copy shape 一致。
- tail tile 必须显式处理，不要假设最后一批仍然规则。

## 非可编译结构示例

以下片段只表达设计记录方式，不替代 SDK 签名：

```cpp
// 对齐不确定或 tail 不规则时，在回退 copy 路径里优先记录 DataCopyPad。
DataCopyParams copyParams{blockCount, blockLen, srcGap, dstGap};
DataCopyPadParams padParams{true, leftPadding, rightPadding, paddingValue};
DataCopyPad(dstUb, srcGm, copyParams, padParams);

// 规则：copy 长度看有效元素，UB buffer / offset 看对齐后空间。
// VF mask 使用 tail 有效 lanes，不使用 padding 后 lanes。
```

## 调试顺序

copy 输出异常时按顺序排查：

1. 单独验证 copy-in。
2. 单独验证 copy-out。
3. 检查请求 size 是否实际满足 alignment。
4. 确认两端使用相同 padding discipline。
5. 重新检查 GM side 与 UB side stride 单位。

## 实用规则

- 兼容路径中对齐不明确：使用 `DataCopyPad`。
- 兼容路径中布局规则且已对齐：`DataCopy` 可以接受。
- 调试打印或单元素检查：只把 `GetValue` 当调试工具。

## 相关文档

- [[regbase_api_reference]]
- [[regbase_api_sync]]
- [[pipeline_and_buffer]]
- [[precision_and_runtime]]
