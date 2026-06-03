# DAV_3510 (Regbase) 知识库索引

本知识库为 Membase→Regbase 跨架构进化优化提供参考知识。

## 目录结构

| 目录 | 内容 | 使用阶段 |
|------|------|---------|
| `hardware/` | DAV_3510 硬件架构、Regbase 模型、UB bank 结构 | Phase 1 翻译 + Phase 2 优化 |
| `regbase_api/` | Regbase API 完整参考：RegTensor、MaskReg、AddrReg、Load/Store | Phase 1 翻译 + Phase 2 优化 |
| `vf_programming/` | VF 函数编程规范、融合规则、SIMD/SIMT 混合编程 | Phase 2 优化（evo） |
| `translation_rules/` | Membase→Regbase 确定性翻译规则 | Phase 1 翻译（skill） |
| `optimization_patterns/` | Regbase 优化模式：寄存器复用、双发射、循环展开 | Phase 2 优化（evo） |

## 使用指南

### Phase 1: 确定性翻译（Membase→Regbase）
1. 先读 `translation_rules/` 获取完整的 Membase→Regbase 转换规则
2. 参考 `regbase_api/` 确认 Regbase API 签名
3. 参考 `hardware/ascend950_arch.md` 确认硬件约束

### Phase 2: 探索性优化（evo agent）
1. World Model Init 时读 `hardware/ascend950_arch.md` 获取硬件参数
2. 策略选择时参考 `optimization_patterns/` 获取具体优化方案
3. 子 agent 代码生成时参考 `regbase_api/` 和 `vf_programming/`

## 硬件关键约束速查

| 参数 | 值 | 来源 |
|------|-----|------|
| Vector Length (VL) | 256 Bytes | 架构规格 |
| UB 总大小 | 248KB (253952B) | ini 配置 |
| UB Bank 结构 | 8 groups × 2 banks × 16KB | 架构规格 |
| 每个 VF 最多 RegTensor | 32 | 编译器约束 |
| 每个 VF 最多 MaskReg | 8 | 编译器约束 |
| 每个 VF 最多 UnalignRegLoad | 4 | 编译器约束 |
| 每个 VF 最多 UnalignRegStore | 4 | 编译器约束 |
| MaskReg 宽度 | VL/8 = 32B | 架构规格 |
| SIMT 最大线程数 | 2048 | 架构规格 |
| 基础对齐 | 32B (UB), 512B (L0A/L0B), 64B (L0C) | 架构规格 |
| SSBuffer 大小 | 3KB (非MIX: 1KB/核, MIX: 共享3KB) | 架构规格 |
