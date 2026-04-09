---
type: pitfall
platform: 910b-membase
verified: true
tags: [pitfall, verified]
related_apis: [Abs, AscendC::Abs, AscendC::Floor, Cast]
note_id: pit_p027-membase-bf16-必须使用独立-cast-类
aliases: [pit_p027-membase-bf16-必须使用独立-cast-类]
---

# P027: membase bf16 必须使用独立 Cast 类

**平台**: ascend910b membase
**来源**: `draft/910b/pitfalls_structure.md` §6.11
**症状**: 编译错误。
**case**: ascend910b 上大多数一元向量 API（如 AscendC::Abs, AscendC::Floor）不直接支持 bfloat16_t。Bf16Op 类需要额外 fp32 tmpBuf，内存约为普通类型的 1.5-2 倍。
**原因**: 硬件限制，bf16 需要先 Cast 到 fp32 计算再 Cast 回 bf16。
**修复**: 创建独立 Bf16Op 类实现 Cast bf16->fp32 -> compute -> Cast fp32->bf16 路径，tiling 需为 bf16 路径单独估算 UB 内存预算。

## Related

- [[api_Abs]] — related_apis references Abs
- [[api_Floor]] — related_apis references Floor
- [[api_Cast]] — related_apis references Cast
