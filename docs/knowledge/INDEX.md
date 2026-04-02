# 知识库索引

> Agent 查询入口：根据目标平台到 `${PLATFORM_DIR}/` 下搜索，或按关键词定位。

## 平台无关文件（docs/knowledge/common/）

| 文件 | 主题 | 消费者 Agent |
|------|------|-------------|
| common/operator_classification.md | 算子 5 级复杂度分类 | req_analyst, designer |
| common/requirements_question_checklist.md | 需求提问检查清单 | req_analyst (Mode A) |
| common/ascendc_programming_guide.md | 编程模型概述（regbase/membase） | designer |
| common/process_cards.md | 过程恢复卡 | 所有 Agent（上下文压缩后） |
| common/hook_interface.md | Hook 接口定义 | 系统级 |
| common/repo_cmake_conventions.md | CMake 构建规范 | implementer |
| common/performance_patterns_shared.md | 通用性能优化模式 | designer, implementer |

## ascend950 知识（docs/knowledge/950/）

PLATFORM_DIR = `docs/knowledge/950/`

### 950/ 根（平台级共享）
| 文件 | 主题 |
|------|------|
| hardware_spec.md | 950 硬件规格（248KB UB、32 AIC） |
| coding_conventions.md | 编码规范 |
| tiling_strategies.md | Tiling 框架策略 |
| tiling_checklist.md | Tiling 机械检查清单（arch35） |
| op_structure_guide.md | 算子文件结构（regbase 布局） |
| api_reference_host.md | Host 侧 API |
| api_reference_sync.md | 同步 API |
| performance_patterns.md | 性能优化模式 |
| reduction_optimization.md | 归约优化（regbase API） |
| ops_math_build_guide.md | ops-math 编译指南 |
| tiling_pattern_reduction.md | Tiling 模式-归约 |
| tiling_pattern_norm.md | Tiling 模式-归一化 |
| tiling_pattern_index.md | Tiling 模式-索引 |
| tiling_pattern_interpolation.md | Tiling 模式-插值 |
| tiling_pattern_loss.md | Tiling 模式-损失 |

### 950/regbase/（regbase 编程范式）
| 文件 | 主题 |
|------|------|
| api_reference.md | regbase kernel API（MicroAPI、RegTensor） |
| api_whitelist.md | 合法 API 清单 + 禁止 API |
| kernel_code_patterns.md | regbase/DAG 代码模式 |
| pitfalls_api.md | API 陷阱（§4,§12,§22,§25,§26,§28,§29,§31,§33） |
| pitfalls_tiling.md | Tiling 陷阱（§3,§14,§21,§34） |
| pitfalls_structure.md | 目录/编译陷阱（§1,§5,§6,§9-§11,§13,§18-§20,§30,§32） |
| pitfalls_dtype.md | dtype/精度陷阱（§2,§15,§24,§27） |
| pitfalls_runtime.md | 运行时/TTK 陷阱（§7,§8,§17,§23） |

### 950/dag/（DAG 框架）
| 文件 | 主题 |
|------|------|
| api_reference.md | DAG Vec:: API 白名单 |
| pitfalls_dag.md | DAG 陷阱（§16） |

## ascend910b 知识（docs/knowledge/910b/）

PLATFORM_DIR = `docs/knowledge/910b/`

| 文件 | 主题 |
|------|------|
| hardware_spec.md | 910b 硬件规格（192KB UB、24 AIC） |
| api_reference.md | membase kernel API（LocalTensor、TPipe） |
| api_reference_host.md | Host 侧 API |
| api_reference_sync.md | 同步 API |
| api_whitelist.md | 合法 API 清单 + 禁止 API |
| coding_conventions.md | 编码规范 |
| tiling_strategies.md | Tiling 框架策略 |
| tiling_checklist.md | Tiling 机械检查清单（membase） |
| op_structure_guide.md | 算子文件结构（membase 布局） |
| performance_patterns.md | 性能优化模式 |
| reduction_optimization.md | 归约优化（membase API） |
| kernel_code_patterns.md | membase 代码模式 |
| ops_math_build_guide.md | ops-math 编译指南 |
| tiling_pattern_reduction.md | Tiling 模式-归约 |
| tiling_pattern_norm.md | Tiling 模式-归一化 |
| tiling_pattern_index.md | Tiling 模式-索引 |
| tiling_pattern_interpolation.md | Tiling 模式-插值 |
| tiling_pattern_loss.md | Tiling 模式-损失 |
| pitfalls_api.md | API 陷阱 |
| pitfalls_tiling.md | Tiling 陷阱 |
| pitfalls_structure.md | 目录/编译陷阱 |
| pitfalls_dtype.md | dtype/精度陷阱 |
| pitfalls_runtime.md | 运行时/TTK 陷阱 |

## 查询路由

确定目标平台后，在 `${PLATFORM_DIR}/` 下搜索关键词定位文件。

| 问题类别 | 搜索位置 |
|---------|---------|
| API 怎么用/是否存在 | `${PLATFORM_DIR}/regbase/api_whitelist.md` (950) 或 `${PLATFORM_DIR}/api_whitelist.md` (910b) |
| 编译报错 | `${PLATFORM_DIR}/pitfalls_structure.md` + `pitfalls_api.md` |
| 精度不对 | `${PLATFORM_DIR}/pitfalls_dtype.md` |
| Tiling 问题 | `${PLATFORM_DIR}/pitfalls_tiling.md` + `tiling_checklist.md` |
| 性能优化 | `${PLATFORM_DIR}/performance_patterns.md` |
| 算子结构 | `${PLATFORM_DIR}/op_structure_guide.md` |

## CANN 官方文档（深度参考）

> ⚠ CANN 官方文档 100% 覆盖 membase（LocalTensor），0% 覆盖 regbase（RegTensor/MicroAPI）。
> 从官方文档查到的 API 签名和约束**不可直接套用到 regbase 代码**。

| 目录 | 内容 | 文件数 | 典型用途 |
|------|------|--------|---------|
| ascendc_dev_guide/01_入门教程/ | Ascend C 概述、快速入门 | 3 | 新手参考 |
| ascendc_dev_guide/02_编程指南/ | 编程模型、编译运行、语言扩展、硬件实现 | 9 | API 行为深究、硬件细节 |
| ascendc_dev_guide/03_算子实践参考/ | SIMD 实现、调试、性能优化、最佳实践 | 7 | 性能优化参考 |
| ascendc_dev_guide/04_API参考/ | 完整 API 签名和约束（1.4MB+） | 10 | API 参数精确查询 |
| op_dev_tool_guide/03_msKPP/ | 性能建模工具 | 6 | 性能预测 |
| op_dev_tool_guide/05_msOpST/ | 算子测试框架 | 6 | 测试方法参考 |
| op_dev_tool_guide/06_msSanitizer/ | 内存/竞争检测 | 9 | 运行时错误排查 |
| op_dev_tool_guide/07_msDebug/ | Kernel 级调试器 | 14 | 断点调试 |
| op_dev_tool_guide/08_msProf/ | 性能 profiler | 15 | 流水线分析 |

## 数据文件（data/）

| 文件 | 内容 | 用法 |
|------|------|------|
| operator_catalog.json | 694 个算子结构化元数据 | Grep 搜索 |
| tiling_index.json | 535 个算子的 Tiling 模式索引 | Grep 搜索 |

## @keywords 标签规范

知识文件中每个章节可包含 `@keywords` 元数据，供 `scripts/fusion_ops/knowledge_match.py` 做 proactive 匹配：

```html
<!-- @keywords: 关键词1, 关键词2, 关键词3 -->
```

### 编写规范

1. 放在 `<!-- @agents: ... -->` 行之后、`## N.` 标题之前
2. 包含最可能出现在 spec/design/代码中的术语
3. 中英文都列（如 "非连续, non_contiguous"）
4. 包含 API 名、属性名、错误码等精确标识符
5. 排除泛化词（tensor, buffer, data, size, shape, kernel）
6. 5-15 个关键词为宜
7. 新增知识章节时必须同时添加 @keywords
