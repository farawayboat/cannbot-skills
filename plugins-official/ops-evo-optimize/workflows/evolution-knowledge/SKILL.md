---
name: evolution-knowledge
description: AscendC 算子进化优化的架构知识库。专注 DAV_2201 / DAV_3510 双架构的硬件约束、API 差异、跨架构翻译规则与已验证方案索引。
---

# Evolution Knowledge Base

AscendC 进化优化**架构知识库**，覆盖 DAV_2201 (Membase) 和 DAV_3510 (Regbase) 的硬件约束、API 参考、跨架构翻译规则与已验证方案索引。

## 文件布局

```
references/
  dav2201/
    proven_solutions/
      INDEX.md                  # 已验证方案索引（可追加写入）

  dav3510/                      # DAV_3510 (Regbase) 架构知识
    INDEX.md                    # Phase 1 translation vs Phase 2 evolution 指南
    hardware/
      ascend950_arch.md         # 硬件约束（UB 248KB, 8 banks, VL=256B 等）
    regbase_api/
      reg_tensor.md, load_store.md, addr_reg.md, mask_reg.md, local_mem_bar.md
    vf_programming/
      simd_vf_basics.md, hardware_loop.md, vf_fusion_rules.md, simd_simt_hybrid.md
    optimization_patterns/
      register_reuse.md, instruction_dual_issue.md, loop_unrolling.md, low_latency_reduce.md
    translation_rules/
      membase_to_regbase.md, data_path_migration.md, host_side_migration.md, sync_migration.md
```

> **注**: `dav2201/algorithm_insights/` 的原始文件仍保留在目录下，但算法级优化内容（tiling 原则、attention、reduction、elementwise 融合）已由 `evolution-strategies` 策略卡片和 `ascendc-performance-best-practices` 算子族设计文档覆盖，不再作为独立查询路径。

## 查询协议

### 按工作流阶段查询

| 阶段 | 必读 | 按需 |
|---|---|---|
| Init (世界模型初始化) | `ascendc-performance-best-practices/reference/<family>/guide.md`（算子族已收录时） | `evolution-strategies/references/strategy_index.md` |
| Sub-agent 代码生成前 | `evolution-strategies/references/strategies/*.md`（按选中策略 ID） | `ascendc-performance-best-practices/reference/<family>/*.md` |
| Refine (新颖性评估) | `dav2201/proven_solutions/INDEX.md` | — |

**DAV_3510 特有场景**（非通用工作流阶段，仅在目标架构为 DAV_3510 时触发）：

- **Membase → Regbase 翻译**：必读 `dav3510/translation_rules/*.md`，按需 `dav3510/hardware/ascend950_arch.md`
- **Regbase 核内优化**：必读 `dav3510/optimization_patterns/*.md`，按需 `dav3510/vf_programming/*.md`

## 写入协议

- `dav2201/proven_solutions/INDEX.md`: 当策略提炼出通用方案时，追加条目
- `dav3510/` 下所有文件为只读参考（硬件约束、API 文档、翻译规则），不涉及写入

## 架构选择

- 目标芯片 DAV_2201 (Membase) → 算法级优化查 `ascendc-performance-best-practices` + `evolution-strategies`；架构知识无需额外读取（Membase 为默认编程模型）
- 目标芯片 DAV_3510 (Regbase) → 基础优化同上；额外读取 `references/dav3510/` 获取硬件约束、Regbase API、翻译规则
