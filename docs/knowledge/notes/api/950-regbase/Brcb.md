---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_operator_vec_brcb_intf.h:46"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [DataCopy]
note_id: api_Brcb
---
# Brcb

广播拷贝。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_vec_brcb_intf.h:46`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T>
void Brcb(const LocalTensor<T>& dst, const LocalTensor<T>& src0, const uint8_t repeatTime,
    const BrcbRepeatParams& repeatParams);
```

## 参数

| 参数 | 方向 | 说明 |
|------|------|------|
| dst | out | output LocalTensor |
| src0 | in | input LocalTensor |
| repeatTime | in | repeat times |

## 相关

- [[Broadcast]] — 广播
- [[DataCopy]] — 数据搬运
