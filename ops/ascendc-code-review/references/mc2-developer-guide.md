# MC2 代码检视 Skill 使用指南

> 本文档面向开发者，介绍如何使用 MC2 领域代码检视 skill 以及 skill 包含的检视规则。

---

## 什么是 MC2 检视 Skill

MC2 检视 Skill 是 ascendc-code-review skill 的领域特定补充，专门用于检视 ops-transformer 仓库 mc2 目录下的算子代码。

**MC2 = Matrix Computation Communication**（矩阵计算通信融合算子框架），将 HCCL 集合通信与矩阵乘法计算融合为单一算子，实现通信与计算的流水线并行。

---

## 适用场景

MC2 检视 Skill 仅适用于以下场景的代码检视：

| 通信模式 | 通信 API | 典型算子 |
|---------|---------|---------|
| TP 权重聚合 | `HcomAllGather` | AllGatherMatmul |
| TP 输出分发 | `HcomReduceScatter` | MatmulReduceScatter |
| EP 专家分发 | `HcomAllToAllv` | AlltoAllvGroupedMatMul |
| 全局归约 | `HcomAllReduce` | MatmulAllReduce |
| MoE 分发组合 | `HcomAllToAllv` + expert | MoeDistributeDispatch/Combine |

---

## 如何使用

### 方式一：通过 ascendc-code-review skill 调用

调用 ascendc-code-review skill 时，提供以下参数：

```
参数1：代码片段 — 待检视的 mc2 算子代码
参数2：检视规则描述 — 指定 "mc2领域规则" 或具体问题类型（如 "检查通信同步"、"检查量化参数类型"）
参数3：规范文件路径 — 可指定 references/mc2-specific.md
```

**示例调用**：
```
请使用 ascendc-code-review skill 检视以下代码，规则描述：检查MC2通信同步，规范文件：references/mc2-specific.md

代码片段：
[粘贴 mc2 算子代码]
```

### 方式二：选择性阅读规则（推荐）

如果你只想检视某个特定方面，通过 PR 差异关键词匹配规则，只阅读需要的部分：

| 你想检视的内容 | 差异关键词 | 应读规则 |
|--------------|-----------|---------|
| 通信同步问题 | `HcomAllGather`/`SyncAll`/`SetFlag` | MC2-01~04 |
| MoE 专家路由 | `expert`/`dispatch`/`combine` | MC2-05~08 |
| 量化精度 | `quant`/`QuantMode`/`scale` | MC2-09~12 |
| 硬件约束 | `CCU`/`256MB` | MC2-13~14 |
| HCCL 通信 API | `InitV2`/`HcclDataType` | MC2-18~19 |
| 安全问题 | `groupName`/`hcom` | MC2-15 |
| 编译规范 | `kernel_operator.h` | MC2-16 |

**示例**：如果 PR 差异中只有 `SyncAll` 和 `SetFlag` 相关改动，你只需阅读 MC2-01~03（通信同步规则），无需阅读全部 19 条规则。

---

## 规则清单（19 条）

### 一、通信同步规则（4 条）

| 条例 | 名称 | 严重级别 | 适用范围 | 一句话描述 |
|-----|------|---------|---------|----------|
| MC2-01 | 核间同步必要性 | 红线 | Kernel | 多轮计算和通信之间必须加核间同步 |
| MC2-02 | 流同步正确性 | 红线 | Kernel | SetFlag先于WaitFlag、EVENT_ID匹配、PipeBarrier保护 |
| MC2-03 | SyncAll同步生效 | 红线 | Kernel | 通算并行场景SyncAll必须确保V核同步 |
| MC2-04 | 全局操作一致性 | 红线 | Host/Kernel | 所有rank的通信参数必须一致 |

### 二、MoE 专家路由规则（4 条）

| 条例 | 名称 | 严重级别 | 适用范围 | 一句话描述 |
|-----|------|---------|---------|----------|
| MC2-05 | 专家索引边界检查 | 红线 | Kernel | 专家索引数组访问前必须边界检查 |
| MC2-06 | 专家分发组合一致性 | 红线 | Host/Kernel | Dispatch和Combine参数必须匹配 |
| MC2-07 | 专家参数校验与日志 | 红线 | Host | 参数合法性校验、日志精确性 |
| MC2-08 | MoE属性获取规范 | 红线 | Host | GetAttrPointer类型必须与IR定义一致 |

### 三、量化精度规则（4 条）

| 条例 | 名称 | 严重级别 | 适用范围 | 一句话描述 |
|-----|------|---------|---------|----------|
| MC2-09 | 量化参数类型一致性 | 红线 | Host/Kernel | quantMode等类型声明与使用必须一致 |
| MC2-10 | 量化模式校验完整性 | 红线 | Host | 校验必须覆盖所有量化模式 |
| MC2-11 | 量化精度保护 | 红线 | Kernel | 低精度cast使用饱和模式 |
| MC2-12 | EP/TP配置类型匹配 | 红线 | Host | ep/tp参数类型必须匹配避免溢出 |

### 四、硬件约束规则（2 条）

| 条例 | 名称 | 严重级别 | 适用范围 | 一句话描述 |
|-----|------|---------|---------|----------|
| MC2-13 | CCU通信数据量限制 | 红线 | Host | CCU单次传输不得超过256MB |
| MC2-14 | Tiling校验与结构规范 | 设计原则 | Host | 校验放Tiling、struct对齐、非连续输入、并发安全 |

### 五、HCCL 通信 API 规则（2 条）

| 条例 | 名称 | 严重级别 | 适用范围 | 一句话描述 |
|-----|------|---------|---------|----------|
| MC2-18 | HCCL通信生命周期与参数 | 红线 | Host/Kernel | InitV2/Finalize配对、HcclDataType匹配、HcclReduceOp一致 |
| MC2-19 | AlltoAllV跨rank参数一致性 | 红线 | Host/Kernel | sendCounts/recvCounts跨rank必须一致 |

### 六、安全规则（1 条）

| 条例 | 名称 | 严重级别 | 适用范围 | 一句话描述 |
|-----|------|---------|---------|----------|
| MC2-15 | PTA通信域字符串深拷贝 | 红线 | Host | groupName必须std::string深拷贝 |

### 七、编译规范（1 条）

| 条例 | 名称 | 严重级别 | 适用范围 | 一句话描述 |
|-----|------|---------|---------|----------|
| MC2-16 | 禁止直接引用kernel_operator.h | 红线 | Kernel | 必须用ASC_DEVKIT_MAJOR宏版本隔离 |

### 八、API 使用规范（1 条）

| 条例 | 名称 | 严重级别 | 适用范围 | 一句话描述 |
|-----|------|---------|---------|----------|
| MC2-17 | HCCL API参数查阅验证 | 红线 | Host/Kernel | 涉及HCCL API必须查阅官方文档 |

---

## 每条规则的检视方法

每条规则都包含以下标准化结构，让 Agent 能立即搜索、判断和报告：

1. **规则**：一句话描述要求
2. **搜索方法**：具体的 grep 命令或搜索策略
3. **判断标准**：什么情况判风险、什么情况判安全
4. **错误示例**：真实问题代码片段
5. **正确示例**：修复后的代码片段
6. **检视要点补充**：从真实检视意见归纳的额外关注点

---

## 检视流程

1. **查看 PR 差异** → 找到差异中的关键词
2. **匹配规则分类** → 对照「PR 差异→规则速查」表，确定应读规则
3. **仅阅读对应规则** → 无需阅读全部 19 条规则
4. **按搜索方法检查代码** → 用 grep 命令定位潜在问题点
5. **按判断标准判定** → 判定是风险还是安全
6. **生成检视报告** → 包含条例编号、代码片段、判断结果、修复建议

---

## 规则详细内容

所有规则的完整内容（搜索方法、判断标准、错误/正确示例、检视要点补充）请查阅：

`skills/ops/ascendc-code-review/references/mc2-specific.md`

---

## 与通用检视规范的关系

MC2 检视 Skill 是 ascendc-code-review skill 的**领域特定补充**，不是替代。检视 mc2 算子时，需要同时遵守：

- **通用规范**：C++ 安全编码规范、编译规范、API 最佳实践等
- **MC2 领域规则**：通信同步、MoE 专家路由、量化精度等 MC2 特有规则

通用规范检视安全问题（空指针、溢出等），MC2 规则检视领域特定问题（通信同步失效、量化精度异常等）。