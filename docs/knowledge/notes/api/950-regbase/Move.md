---
type: api
platform: 950-regbase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_copy_intf.h:30"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [DataCopy]
note_id: api_Move
---
# Move

数据移动。 <!-- source: inferred -->

- **SDK 来源**: `$INCLUDE_DIR/basic_api/reg_compute/kernel_reg_compute_copy_intf.h:30`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T = DefaultType, MaskMergeMode mode = MaskMergeMode::MERGING, typename U>
void Move(U& dstReg, U& srcReg, MaskReg mask);

// 重载 2
template <typename T = DefaultType, typename U>
void Move(U& dstReg, U& srcReg);
```

## 相关

- [[DataCopy]] — 数据搬运
- [[Copy]] — 拷贝
