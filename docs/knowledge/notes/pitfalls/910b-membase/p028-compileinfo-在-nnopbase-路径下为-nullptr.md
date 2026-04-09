---
type: pitfall
platform: 910b-membase
verified: true
tags: [pitfall, verified]
related_apis: []
note_id: pit_p028-compileinfo-在-nnopbase-路径下为-nullptr
aliases: [pit_p028-compileinfo-在-nnopbase-路径下为-nullptr]
---

# P028: CompileInfo 在 nnopbase 路径下为 nullptr

**平台**: ascend910b membase
**来源**: `draft/910b/pitfalls_tiling.md` §35
**症状**: segfault 或硬件参数（coreNum, ubSize）为 0。
**case**: `context->GetCompileInfo()` 返回 nullptr，直接解引用导致崩溃。nnopbase aclnn 路径下 TilingParse 回调不一定被调用。
**原因**: nnopbase 框架可能跳过 CompileInfo 解析阶段，直接调用 tiling 函数。
**修复**: 加 nullptr 检查和 fallback，通过 `context->GetPlatformInfo()` + `PlatformAscendC` 直接获取 coreNum 和 ubSize。
