# CANNBot Skills 全景目录

> 本文档描述当前生态中所有 Skill 的**定位**和**配合关系**。
> 创建新 Skill 前先查本文档：你的知识是否已被已有 Skill 覆盖？是补充已有 Skill 的 reference/ 还是独立成模块？
> 规范定义见 [`STANDARDS.md`](STANDARDS.md)。

---

## 1. 网格体系：系统架构层 × 开发流程阶段

34 个 Skill 沿着**两个正交维度**定位：

- **Y 轴 — 系统架构层**：Skill 作用于技术栈的哪一层
- **X 轴 — 开发流程阶段**：Skill 在算子开发生命周期的什么阶段发挥作用

```
             │  设计    │  开发/实现  │ 测试/验证  │ 调试/诊断  │ 性能优化  │ 工具/元能力 │
─────────────┼──────────┼────────────┼────────────┼────────────┼──────────┼─────────────┤
Host侧       │          │ registry   │            │            │          │             │
(注册/引擎)  │          │ template★  │            │            │          │             │
─────────────┼──────────┼────────────┼────────────┼────────────┼──────────┼─────────────┤
Kernel侧     │ tiling-  │ api-best   │ ut-dev★    │ precision  │ perf-    │             │
(设备侧实现) │ design★  │ -practices │ st-design  │ -debug★    │ best★    │             │
─────────────┼──────────┼────────────┼────────────┼────────────┼──────────┼─────────────┤
API层        │          │ regbase    │            │            │          │             │
(DSL规范)    │          │ -best★     │            │            │          │             │
─────────────┼──────────┼────────────┼────────────┼────────────┼──────────┼─────────────┤
框架层       │ pypto-   │ pypto-op   │ golden     │ pypto-     │ pypto-   │             │
(PyTorch/    │ design★  │ -develop   │ -generate★ │ precision  │ perf★    │             │
 PyPTO)      │          │            │            │ -debug     │          │             │
─────────────┼──────────┼────────────┼────────────┼────────────┼──────────┼─────────────┤
基础设施     │          │ env-setup  │ simulator  │            │ profiling│ npu-arch★   │
(环境/工具)  │          │            │     ★      │            │     ★    │ env-check★ │
```

★ 号位 = 该 (架构层, 开发阶段) 的**归属 Skill**（唯一真源）。新知识应优先贡献到归属 Skill 的 `references/`。

---

## 2. 技能详情 — 按系统架构层 × 开发阶段展开

### 2.1 Host侧 — 算子注册与引擎对接

| 名称 | 阶段 | 定位 | 配合关系 |
|------|------|------|----------|
| `ascendc-registry-invoke-template` | 开发 | 自定义算子完整工程模板（registry-invoke 方式，含 UT/ST/多架构） | 算子开发起点 |
| `ascendc-direct-invoke-template` | 开发 | Kernel 直调工程模板（`<<<>>>` 方式） | 与 registry-invoke-template 并列提供两种工程入口 |
| `ascendc-registry-invoke-to-direct-invoke` | 开发 | 注册算子 → kernel 直调迁移 | 依赖 registry-invoke-template + direct-invoke-template |
| `ascendc-direct-invoke-to-registry-invoke` | 开发 | kernel 直调 → 注册算子迁移 | 依赖 direct-invoke-template + registry-invoke-template |

### 2.2 Kernel侧 — 设备侧算子实现

#### 设计阶段

| 名称 | 定位 | 配合关系 |
|------|------|----------|
| `ascendc-tiling-design` | Tiling 设计通用方法论：多核切分、UB 切分、Buffer 规划、分支覆盖 | **通用层**。按算子族细化时，将专项 Tiling 知识注入本 skill 的 reference/，按算子族组织 |

#### 开发实现阶段

| 名称 | 定位 | 配合关系 |
|------|------|----------|
| `ascendc-api-best-practices` | AscendC MemoryBase API 最佳实践：算术/归约/数据搬运/Buffer管理/精度转换/流水线同步 | **通用层**。架构特定等价写法注入本 skill 的 reference/ |
| `ascendc-code-review` | 代码检视方法论 | 开发流程末端，上库前门禁 |

#### 测试验证阶段

| 名称 | 定位 | 配合关系 |
|------|------|----------|
| `ascendc-ut-develop` | 算子 UT 开发与覆盖率增强：测试空白分析、UT 用例生成 | 与 st-design 互补覆盖 UT+ST 两个层级 |
| `ascendc-st-design` | 算子系统测试（ST）设计：aclnn 接口 L0/L1/L2 用例、测试因子提取 | 依赖 ops-precision-standard 获取精度基准 |
| `ascendc-whitebox-design` | 白盒测试用例生成 | 补充 UT+ST 的覆盖盲区 |

#### 调试诊断阶段

| 名称 | 定位 | 配合关系 |
|------|------|----------|
| `ascendc-precision-debug` | AscendC 算子精度调试：输出异常、atol/rtol 不达标、DataCopy 对齐 | 依赖 ops-precision-standard 获取精度基准 |
| `ascendc-runtime-debug` | AscendC 运行时错误调试：错误码 161xxx/361xxx、卡死/挂起/超时、plog 解析 | 与 precision-debug 互补覆盖精度+运行时两个维度 |
| `ascendc-crash-debug` | 卡死/崩溃调试：程序无法运行完、Kernel 挂起、Coredump | 与 runtime-debug 互补覆盖运行时崩溃场景 |

#### 性能优化阶段

| 名称 | 定位 | 配合关系 |
|------|------|----------|
| `ascendc-performance-best-practices` | 性能优化方法论，**按算子族组织** | 新算子族的性能经验**直接在本 skill 的 reference/ 下按算子族新增目录** |

### 2.3 API层 — AscendC DSL/API规范

| 名称 | 阶段 | 定位 | 配合关系 |
|------|------|------|----------|
| `ascendc-regbase-best-practice` | 开发 | Regbase 开发知识包：API 约束、实现模式、陷阱、工程经验、融合算子 | 仅 ascend950。与 api-best-practices 互补：前者对标量 API，本 skill 对 regbase 模式 |

### 2.4 框架层 — PyTorch/PyPTO 对接

#### 设计阶段

| 名称 | 定位 | 配合关系 |
|------|------|----------|
| `pypto-intent-understand` | PyPTO 意图理解：从描述/公式/代码片段提取计算逻辑和语义模式 | 为 pypto-op-design 提供需求层面的输入 |
| `pypto-api-explore` | PyPTO API 探索：API 映射、约束检查、Tiling 需求分析 | 为 pypto-op-design 提供 API 层面的输入 |
| `pypto-op-design` | PyPTO 算子设计方案生成（API 映射、Tiling 策略、Loop 结构） | 接收 pypto-api-explore + pypto-intent-understand 的输出 |

#### 开发实现阶段

| 名称 | 定位 | 配合关系 |
|------|------|----------|
| `pypto-op-develop` | PyPTO 算子完整实现（需求→设计→代码→测试→文档） | 依赖 pypto-intent-understand + pypto-op-design + pypto-precision-compare |
| `torch-ascendc-op-extension` | AscendC 直调工程通过 TORCH_LIBRARY 对接到 PyTorch | 与 direct-invoke-template 组合完成端到端 |

#### 测试验证阶段

| 名称 | 定位 | 配合关系 |
|------|------|----------|
| `pypto-golden-generate` | 生成纯 PyTorch golden 参考实现作为精度验证基准 | 与 pypto-op-develop 配合做精度对齐 |
| `pypto-precision-compare` | PyPTO 精度对比方法 | 与 pypto-golden-generate 组合做精度验证 |

#### 调试诊断阶段

| 名称 | 定位 | 配合关系 |
|------|------|----------|
| `pypto-precision-debug` | PyPTO 精度问题排查：用户代码语法逻辑检查 | PyPTO 版精度调试，与 ascendc-precision-debug 对称 |

#### 性能优化阶段

| 名称 | 定位 | 配合关系 |
|------|------|----------|
| `pypto-op-perf-tune` | PyPTO 算子性能分析和自动调优 | 依赖 ops-profiling 提供数据；输出可反馈到 pypto-op-design |
| `torch-ops-profiler` | torch_npu.profiler 维护 JSONL 用例并输出性能报告 | 与 ops-profiling 互补：本 skill 侧重 torch_npu 框架层面 |

### 2.5 基础设施 — 环境·工具·标准·仿真

#### 全流程（知识参考）

| 名称 | 定位 | 配合关系 |
|------|------|----------|
| `npu-arch` | NPU 架构知识中枢：芯片型号映射、架构代际、特性支持、条件编译 | 被所有 arch 相关 skill 依赖；新架构特性应**优先注入本 skill 的 reference/** |
| `ops-precision-standard` | 算子精度标准：各种 dtype 的 atol/rtol | 被所有精度验收类流程引用 |
| `ascendc-docs-search` | AscendC 开发资源检索：本地优先，在线兜底 | 作为知识库类的检索入口，不承载领域知识本身 |

#### 全流程（环境与工具）

| 名称 | 定位 | 配合关系 |
|------|------|----------|
| `ascendc-env-check` | 开发环境检查：npu-smi、CANN Toolkit、依赖验证 | 前置检查，与 cann-env-setup 组合使用 |
| `cann-env-setup` | CANN 安装与环境配置指导 | 开发前置；与 ascendc-env-check 组合完成环境准备 |
| `ascendc-task-focus` | 任务聚焦与注意力管理（todo.md 避免"迷失在中间"） | 辅助工具，不承载领域知识 |
| `ascendc-docs-gen` | AscendC 算子文档生成 | 开发流程末端，依赖 ST/UT 通过 |

#### 测试验证

| 名称 | 定位 | 配合关系 |
|------|------|----------|
| `ops-simulator` | CANN Simulator 使用指导：精度仿真、性能仿真、流水线分析 | 无硬件的替代验证方案 |

#### 性能分析

| 名称 | 定位 | 配合关系 |
|------|------|----------|
| `ops-profiling` | NPU 性能采集与分析：上板测试、CSV 指标解读 | 为性能优化类 skill 提供数据 |

---

## 3. 知识域归属（knowledge ownership）

跨 skill 的知识域归属关系。遵循 **架构层×阶段归属原则**：每个 (系统架构层, 开发阶段) 有唯一的归属 Skill（★）。具体业务知识（quant 族、matmul 族等）作为归属 Skill 的 reference/ 按算子族组织，不独立成模块。

| 架构层 | **阶段** | **归属 Skill** | 已有扩展 | 特化方向（应贡献到归属 Skill 的 reference/） |
|--------|----------|----------------|----------|------------------------------------------|
| Kernel侧 | 设计 | `ascendc-tiling-design` | pypto-op-design（PyPTO Tiling） | quant 族 Tiling 切分策略、per-channel 三维枚举 |
| Kernel侧 | 开发 | `ascendc-api-best-practices` | ascendc-regbase-best-practice（regbase 约束） | 架构特定等价写法、CastTrait 字段值 |
| API层   | 开发 | `ascendc-regbase-best-practice` | — | quant 族 regbase 实现模式、编译陷阱 |
| Kernel侧 | 性能 | `ascendc-performance-best-practices` | pypto-op-perf-tune（PyPTO） | quant 族实测高效做法、UB 利用率验收 |
| 基础设施 | 性能 | `ops-profiling` | torch-ops-profiler（PyTorch 框架层） | 算子 pipeline 分析特征 |
| Kernel侧 | 调试 | `ascendc-precision-debug` | pypto-precision-debug、pypto-precision-compare | quant mask byte 异常、Cast round 模式漂移 |
| Kernel侧 | 调试 | `ascendc-runtime-debug` | ascendc-crash-debug | codegen 模板推导失败、卡死/挂起分析 |
| 基础设施 | 全流程 | `ops-precision-standard` | （各处引用） | quant 算子的 atol/rtol 分 dtype 精度基准 |
| Kernel侧 | 测试 | `ascendc-st-design` + `ascendc-ut-develop` | ascendc-whitebox-design、pypto-golden-generate | quant 族测试因子、Tiling 覆盖用例 |
| 基础设施 | 全流程 | `npu-arch` + `ascendc-env-check` | cann-env-setup | 架构兼容性差异、特性支持矩阵 |

### 使用指南

- **按层+阶段定位**：先确定知识在哪个系统架构层、哪个开发阶段 → 找该交点的归属 Skill
- **贡献到 reference/**：将具体知识注入归属 Skill 的 `references/` 目录
- **判断创建新 Skill**：只有当知识在矩阵中**找不到对应的 (层, 阶段) 交点**时才独立成模块

---

## 4. 技能配合关系链

### 4.1 通用→专项 关系

```
ascendc-tiling-design (Kernel侧·设计 — 通用 Tiling 方法论)
  ├── pypto-op-design (框架层·设计 — PyPTO Tiling 策略)
  └── [新算子族 Tiling] → 应注入 ascendc-tiling-design/reference/<算子族>/

ascendc-api-best-practices (Kernel侧·开发 — 通用 API 用法)
  ├── ascendc-regbase-best-practice (API层·开发 — regbase 约束)
  ├── pypto-api-explore (框架层·设计 — PyPTO API)
  └── [架构特定 API] → 应注入 ascendc-api-best-practices/reference/<arch>/

ascendc-performance-best-practices (Kernel侧·性能 — 通用性能方法论)
  ├── pypto-op-perf-tune (框架层·性能 — PyPTO 调优)
  └── [新算子族性能] → 应注入 ascendc-performance-best-practices/reference/<算子族>/
```

### 4.2 组合范式：算子开发全链路

```
设计阶段（Kernel侧+框架层）：  ascendc-docs-search (知识获取)
                              ascendc-tiling-design (Tiling 参考)
                              pypto-api-explore / pypto-intent-understand (需求分析)

工程搭建（Host侧）：            ascendc-registry-invoke-template (或 direct-invoke-template)

开发阶段（Kernel侧+API层+框架层）：  ascendc-api-best-practices (API 参考)
                                    ascendc-regbase-best-practice (regbase 参考)
                                    pypto-op-develop (PyPTO 实现)

测试验证（Kernel侧+框架层+基础设施）：  ascendc-ut-develop → ascendc-st-design
                                      pypto-golden-generate → pypto-precision-compare
                                      ops-simulator (无硬件验证)

调试诊断（Kernel侧+框架层）：      ascendc-precision-debug (精度) + ascendc-runtime-debug (运行时)
                                ascendc-crash-debug (崩溃/卡死)
                                pypto-precision-debug (PyPTO 精度)

性能验收（Kernel侧+基础设施）：      ops-profiling → ascendc-performance-best-practices (优化建议)

上库门禁（Kernel侧）：            ascendc-code-review → ascendc-docs-gen
```

### 4.3 高依赖 Skill 识别

以下 Skill 声明依赖 ≥3 个已有 Skill，创建时应优先论证"为什么不由已有 Skill 的 reference/ 承担"：

| Skill | 依赖数 | 架构层×阶段 | 知识归属分析 |
|-------|--------|------------|-------------|
| `pypto-op-perf-tune` | 3+ | 框架层·性能 | 知识可归属 performance-best-practices reference/ |
| `pypto-op-develop` | 3 | 框架层·开发 | 需求→设计→代码→测试→文档，编排型高依赖合理 |
| `pypto-op-design` | 3+ | 框架层·设计 | 知识可归属 tiling-design / api-best-practices reference/ |

---

## 5. 目录速查

```
ops/
├── ascendc-api-best-practices/
├── ascendc-code-review/
├── ascendc-crash-debug/
├── ascendc-direct-invoke-template/
├── ascendc-direct-invoke-to-registry-invoke/
├── ascendc-docs-gen/
├── ascendc-docs-search/
├── ascendc-env-check/
├── ascendc-performance-best-practices/
├── ascendc-precision-debug/
├── ascendc-regbase-best-practice/
├── ascendc-registry-invoke-template/
├── ascendc-registry-invoke-to-direct-invoke/
├── ascendc-runtime-debug/
├── ascendc-st-design/
├── ascendc-task-focus/
├── ascendc-tiling-design/
├── ascendc-ut-develop/
├── ascendc-whitebox-design/
├── cann-env-setup/
├── npu-arch/
├── ops-precision-standard/
├── ops-profiling/
├── ops-simulator/
├── pypto-api-explore/
├── pypto-golden-generate/
├── pypto-intent-understand/
├── pypto-op-design/
├── pypto-op-develop/
├── pypto-op-perf-tune/
├── pypto-precision-compare/
├── pypto-precision-debug/
├── torch-ascendc-op-extension/
└── torch-ops-profiler/
```

共 34 个 Skill。

> 详细内容执行 `ls ops/` 查看。
