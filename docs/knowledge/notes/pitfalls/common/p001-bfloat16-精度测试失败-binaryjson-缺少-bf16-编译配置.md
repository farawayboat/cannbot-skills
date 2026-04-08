---
type: pitfall
platform: common
verified: true
tags: [pitfall, verified]
related_apis: []
note_id: pit_p001-bfloat16-精度测试失败-binaryjson-缺少-bf16-编译配置
aliases: [pit_p001-bfloat16-精度测试失败-binaryjson-缺少-bf16-编译配置]
---

# P001: bfloat16 精度测试失败 -- binary.json 缺少 bf16 编译配置

**平台**: ascend950 regbase / ascend910b membase (通用)
**来源**: `draft/950/regbase/pitfalls_dtype.md` §15, `draft/910b/pitfalls_dtype.md` §15
**症状**: TTK 精度测试中 bfloat16 用例出现 `STC_COMPILE_FAILURE`，fp16/fp32 用例正常通过。
**case**: 统计数据：此问题导致 7/9 个精度测试失败（fast_gelu、neg、gelu_grad、sinh、reciprocal、log1p、hardtanh_grad）。典型报告：
```
testcase_name: FastGelu_ND_bfloat16_xxx
stc_gold: STC_COMPILE_FAILURE
precision_status: FAIL
```
**原因**: `_binary.json` 中没有为 bfloat16 生成编译配置条目。TTK 在 STC 编译阶段找不到匹配的 kernel binary。
**修复**: binary.json 必须为每个声明支持的 dtype 都包含独立的编译配置条目。
