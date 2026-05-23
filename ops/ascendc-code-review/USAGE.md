# AI 代码检视使用说明

## 快速开始

提供**代码片段**和**检视规则描述**即可启动检视：

```
代码片段：[粘贴代码]
检视规则描述：检查整数溢出 / 检查内存泄漏 / MC2通信同步
```

## 规则选择

### 通用规则（默认）

| 场景 | 规则文件 |
|------|---------|
| C++ 安全性 | `references/cpp-secure.md`（47条） |
| C++ 代码质量 | `references/cpp-general.md`（46条） |
| 编译配置 | `references/compile-secure.md`（7条） |
| Kernel API | `references/ascendc-api.md`（9条） |
| Kernel 性能 | `references/ascendc-perf.md`（12条） |
| SIMT API | `references/simt-api-analysis.md`（13条） |
| TOPK 问题 | `references/ascendc-topk.md`（13条） |

### MC2 领域规则（通信计算融合算子）

识别到代码涉及通信计算融合算子时启用。**不要全量启用**，先分析代码所属场景再选取对应规则子集。

检视方法：查看 PR 差异关键词，对照 `references/mc2-specific.md` 的「PR 差异→规则速查」表，仅阅读对应分类的规则。

| 差异关键词 | 应读规则 |
|-----------|---------|
| `HcomAllGather` / `SyncAll` / `SetFlag` | MC2-01~04（通信同步） |
| `expert` / `dispatch` / `combine` | MC2-05~08（MoE专家路由） |
| `quant` / `QuantMode` / `scale` | MC2-09~12（量化精度） |
| `CCU` / `256MB` | MC2-13~14（硬件约束） |
| `InitV2` / `HcclDataType` | MC2-18~19（HCCL通信API） |
| `groupName` / `hcom` | MC2-15（安全） |
| `kernel_operator.h` | MC2-16（编译） |
| `Mc2CcTilingConfig` | MC2-17（API使用） |

## 检视流程

1. **选择规则** — 根据代码语言和场景选择规则文件
2. **假设检验** — 对每个代码段建立 H0（安全）/ H1（有风险）
3. **证据收集** — 按规范违反(+40%)、防御缺失(+30%)、调用链风险(+25%)、数据流风险(+25%)评分
4. **决策判定** — 自信值超过 60% 则判定存在风险
5. **生成报告** — 包含条例编号、代码片段、证据链、修复建议

## Kernel 代码特殊要求

涉及 Kernel 侧 API 用法时，**必须使用 `/ascendc-docs-search` skill 查阅官方文档**，禁止凭记忆或推测判断。