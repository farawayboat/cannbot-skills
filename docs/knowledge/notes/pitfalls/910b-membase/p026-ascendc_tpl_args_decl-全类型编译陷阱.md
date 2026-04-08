---
type: pitfall
platform: 910b-membase
verified: true
tags: [pitfall, verified]
related_apis: [Abs, AscendC::Abs]
note_id: pit_p026-ascendc_tpl_args_decl-全类型编译陷阱
aliases: [pit_p026-ascendc_tpl_args_decl-全类型编译陷阱]
---

# P026: ASCENDC_TPL_ARGS_DECL 全类型编译陷阱

**平台**: ascend910b membase
**来源**: `draft/910b/pitfalls_structure.md` §6.10
**症状**: 编译错误（所有类型失败）。
**case**: 列了 7 个 schMode 值，其中 int16(4)/int64(6) 不支持 AscendC::Abs on ascend910b。编译日志显示 `the 1st parameter maybe need a type '__ubuf__ half *'`，但实际只有不支持的类型有问题。
**原因**: ASCENDC_TPL_ARGS_DECL 宏在编译时实例化所有列出的 schMode 模板变体，任一变体编译失败导致整个算子编译失败。
**修复**: 只列硬件支持的类型。四文件一致性规则：tiling_key.h schMode list, binary.json dtype entries, tiling_pipeline.cpp supportedDtype set, kernel .cpp if constexpr branches 必须同步。

## Related

- [[api_Abs]] — related_apis references Abs
