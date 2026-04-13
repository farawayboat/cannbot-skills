# 设计指南

主 agent 执行算子设计时的参考指南。

## design.md 必须包含的章节列表

每个章节的"必须包含"是质量基线 — design.md 缺少这些内容项视为不合格。

1. **基本信息** — 必须包含：
   - 算子名（op_name）、类名（class_name）、类别（category）、目标 repo
   - 目标平台和 kernel_mode
   - invoke_mode（full / direct）
   - 参考模板卡片名

2. **编程范式** — 必须包含：
   - 选择的范式（regbase / membase / dag）
   - 选择理由（为什么选这个范式而不是其他的，至少一句话）

3. **计算流程** — 必须包含：
   - 完整的数据流图（从 GM 输入到 GM 输出，用 ASCII 图或步骤列表）
   - 每一步使用的具体 API 或指令名称（不能只写"计算"）
   - 中间数据的 dtype 和形状变化
   - 类型提升/cast 的位置和原因
   - 如果有多条 dtype 路径（如 bf16 单独路径），每条都要画出来

4. **数值格式说明**（精度敏感算子必填）— 必须包含：
   - 数据格式的位级布局（sign/exponent/mantissa 位数、偏移量）
   - 关键常量标注表（每个十六进制/魔数常量的名称、值、含义、推导过程）
   - 量化算法的逐步数学推导（从公式到位操作）
   - 至少一个端到端数值示例（用具体数字走完整个流程）
   - 类型转换管线表（每次 cast 的 from/to/mode/原因）

5. **性能策略**（归约/归一化类算子必填）— 必须包含：
   - Full-Load 可行性分析（UB 预算公式、单行内存占用计算、判定结论）
   - 归约策略（具体使用哪个 Reduce API，禁止 for 循环标量归约）
   - 如果支持 Split 模式：行内切分的 tileK 计算公式
   - 尾部对齐填充策略（不足对齐时如何处理，填充值是什么）
   - Workspace vs Recompute 决策及理由
   - Buffer 策略（Double Buffer / Single Buffer，选择理由）

6. **Tiling 策略** — 必须包含：
   - 框架选择及理由（为什么选 manual_elewise 而不是 ElewiseBaseTiling 等）
   - TilingKey 编码表（每个 key 值 → dtype 组合 + 处理模式）
   - BlockDim 计算公式（如何从设备核心数推导）
   - 每核数据切分逻辑（按行/按元素/按 block，含计算公式）
   - 尾块处理方案（不足一个 tile 时如何处理）
   - UB buffer 分配方案（每个 buffer 多大、为什么这样分）

7. **内存估算** — 必须包含：
   - 每个 buffer 的名称、用途、大小计算公式
   - 总 UB 占用量 vs UB 容量，明确是否富余
   - 如果需要 Workspace：大小计算公式

8. **Dtype 分发** — 必须包含：
   - dtype → 计算类型 → TilingKey 的映射表
   - 每种 dtype 的特殊处理（如 bf16 需要额外 cast）

9. **文件清单** — 必须包含：
   - 完整的文件目录树（包含完整路径）
   - 每个文件标注属于 Phase 1 还是 Phase 2
   - 文件名严格遵循命名规范（regbase: `{op_name}_regbase.h`、`{op_name}_tiling_arch35.cpp` 等）

10. **参考算子** — 必须包含：
    - 每个参考算子的名称
    - 具体复用了什么（tiling 策略 / 计算模式 / 文件结构）
    - 与当前算子的差异点

11. **Phase 1: Host + Skeleton** — 必须包含：
    - TilingData 结构体定义（列出所有字段及含义）
    - Tiling 函数的核心逻辑（多核分配、UB 切分、TilingKey 选择）
    - Kernel 骨架代码结构（Process/CopyIn/Compute/CopyOut 或 __VEC_SCOPE__ 结构）
    - **UB 队列与 Buffer 分配方案**：
      - regbase：推荐默认使用 `TPipe + TQue<VECIN/VECOUT, depth=2>` 承载 GM↔UB 数据搬运，`TBuf<TPosition::VECCALC>` 只承载 VEC 域内中间量（reduce scratch、类型提升 temp 等）。**禁止使用 LocalMemAllocator，那是直调简化模式的过时用法**
      - regbase 例外：若是单 tile Full-Load、常量表一次性加载、双缓冲无明显收益、或 UB 预算极限场景，可使用 `TBuf + DataCopy`，但必须在 design.md §7 Buffer 分配中写清理由
      - membase：TQue（VECIN/VECOUT, depth=2 双缓冲）和 TBuf（VECCALC）的分配，每个队列/buffer 的用途、深度、大小
      - buffer 生命周期（何时 AllocTensor、何时 FreeTensor/可复用）
    - Phase 1 编译验证要点

12. **Phase 2: Kernel Implementation** — 必须包含：
    - **`__VEC_SCOPE__` + MicroAPI 计算设计**（仅 regbase/ascend950 必填，ascend910b 不适用）：
      - `__VEC_SCOPE__` 块内的 RegTensor 声明和 MicroAPI 调用序列
      - DataCopy（LoadDist/StoreDist）的参数和 dtype 转换模式
      - MaskReg 的使用（UpdateMask、Compare+Select 等）
      - 循环结构（loopNum = CeilDiv(count, VL)，每次处理 VL 个元素）
    - **VF 函数设计**（仅 regbase/ascend950，需要独立计算函数时必填；ascend910b 不需要 VF）：
      - 每个计算函数的职责、输入输出参数（`__ubuf__` 修饰的 UB 指针）
      - 如使用 `__simd_vf__`：不能调用其他 VF 函数，需用 `__simd_callee__` 辅助函数
    - **membase 计算设计**（仅 membase/ascend910b 必填）：
      - CopyIn/Compute/CopyOut 三阶段函数的 API 调用序列
      - TQue 的 AllocTensor/EnQue/DeQue/FreeTensor 生命周期
      - DataCopy 的搬运参数
    - **同步设计**：
      - regbase：默认通过 `TQue` 的 `EnQue/DeQue` 做跨 pipe 同步；`__VEC_SCOPE__` 块内由 framework 自动编排 MTE/VEC 交错。只有在显式跨 `__VEC_SCOPE__` 复用同一块 UB 或存在特殊依赖时，才使用 `PipeBarrier<PIPE_V>` 或更细粒度 `SetFlag/WaitFlag`。避免把 `PipeBarrier<PIPE_ALL>` 当默认兜底
      - membase：TQue 的 EnQue/DeQue 自动同步；多阶段计算之间的 PipeBarrier 需求
    - 计算逻辑的 API 调用序列（带函数签名）
    - 每个 API 调用的参数含义
    - 边界条件处理

13. **Smoke Test（M1 验证用）** — 必须包含：
    - 至少 3 个测试用例（覆盖不同 dtype、不同 shape）
    - 每个用例的输入 shape、dtype、预期行为
    - 精度容忍度

14. **组件算子知识来源**（融合算子必填）— 必须包含：
    - 每个组件对应的知识卡片名称
    - 卡片路径

15. **Kernel Decomposition**（分段开发模式，条件必填）— 必须包含：
    - 触发判定（VF/计算函数数量，是否 >= 2）
    - Fragment Table（每个 fragment 的 name、type、input/output tensors、core APIs、math definition）
    - 依赖关系（是否可并行）
    - 详细格式见 `references/guidelines/kernel-decomposition-guidelines.md`
    - **触发条件**：满足任一时必填：VF/计算函数 >= 2；单个计算单元较复杂且值得独立验证；用户显式要求；或设计者对是否需要分段存在不确定性
    - **默认偏置**：Kernel 直调模式默认优先 fragment-first；若无法明确证明“无需分段”，应保守加入本章节

## 合格 vs 不合格示例

以下对比帮助判断 design.md 各章节是否达到质量基线。

### 计算流程 — 不合格 vs 合格

**不合格**：
> 对输入数据进行归一化计算，然后量化输出。

**合格**：
> ```
> GM bf16 [M, K]
>   │ DataCopy (LoadDist::DIST_UNPACK_B16 → fp32)
>   ▼
> REG fp32 [tileK]
>   │ Mul(x, x)           → x²
>   │ WholeReduceSum       → sum(x²)
>   │ Muls(1.0/K)          → mean(x²)
>   │ Adds(epsilon)         → mean + eps
>   │ Rsqrt                 → 1/sqrt(mean + eps)
>   │ Mul(x, rsqrt_val)    → x_norm
>   │ Mul(x_norm, gamma)   → y_norm
>   ▼
> REG fp32 [tileK]
>   │ StoreDist (fp32 → bf16 DIST_PACK_B16)
>   ▼
> GM bf16 [M, K]
> ```

### Tiling 策略 — 不合格 vs 合格

**不合格**：
> 采用手动 tiling 策略，按行切分数据，多核并行。

**合格**：
> **框架**：manual_elewise（算子包含 WholeReduceSum 行内归约，不适合 DAG 的 elementwise 框架）
>
> **TilingKey 编码**：
> | Key | dtype | 计算类型 | 模式 | 说明 |
> |-----|-------|---------|------|------|
> | 101 | fp16/fp32 | fp32 | Full-Load | fp16 通过 DIST_UNPACK 提升到 fp32 |
> | 102 | bf16 | fp32 | Full-Load | bf16 需要先 cast fp32 |
>
> **BlockDim**：blockDim = min(GetCoreNum(), M)，每核处理 ceil(M / blockDim) 行
>
> **每核切分**：Full-Load 模式下每行整行载入，tileLength = K（对齐到 32B）；loopCount = 分配到本核的行数
>
> **尾块**：最后一核的行数 = M - (blockDim - 1) * rowsPerCore
>
> **Buffer**：inputBuf = K * sizeof(fp32)，outputBuf = 同上，tmpBuf = K * sizeof(fp32)（reduce 中间结果）

### 内存估算 — 不合格 vs 合格

**不合格**：
> 预估 UB 使用量约 64KB，在 UB 容量范围内。

**合格**：
> | Buffer | 用途 | 大小公式 | 示例（K=4096, fp32） |
> |--------|------|---------|---------------------|
> | inputBuf | 一行输入数据 | K * sizeof(fp32) | 4096 * 4 = 16KB |
> | outputBuf | 一行输出数据 | K * sizeof(dtype_out) | 4096 * 2 = 8KB (fp16) |
> | tmpBuf | reduce 中间结果 | K * sizeof(fp32) | 4096 * 4 = 16KB |
> | gammaBuf | gamma 参数 | K * sizeof(fp32) | 4096 * 4 = 16KB |
> | **合计** | | | **56KB** |
>
> UB 容量 192KB，占用 56KB (29%)，Full-Load 可行。若 K=32768 则占用 448KB，超出 UB，需要 Split 模式。

## 用户设计模板集成规则

当用户在 Step 2.0 提供了填好的 design-template.md 内容时，MasterAgent 必须遵循以下规则：

1. **用户填写的字段为硬约束** — AI 必须采纳用户的选择，不得覆盖或替换。即使 AI 认为有更优方案，也必须尊重用户决定。
2. **用户留空的字段由 AI 补充** — 根据 spec.json + 知识库 + 参考算子生成最佳推荐方案。
3. **AI 补充标注** — AI 补充的内容在 design.md 中用 `<!-- AI 推荐 -->` 注释标注，方便用户识别哪些决策是 AI 做的。
4. **矛盾检测与警告** — 如果用户的选择与知识库建议存在矛盾（如用户选 Full-Load 但根据 UB 计算明显不够），design.md 中须在对应位置标注警告：`<!-- ⚠️ 警告：用户选择 Full-Load，但 UB 预算分析显示 K=65536 时需要 256KB，超出 UB 容量 192KB。建议增加 Split 模式作为回退。 -->`
5. **模板章节映射** — 用户模板按决策维度组织（计算流程、tiling、内存、性能、数值），与 design.md 的 14 章不是一一对应。映射关系：
   - 模板§1（计算流程）→ design.md §3（计算流程）+ §2（编程范式）
   - 模板§2（Tiling 策略）→ design.md §6（Tiling 策略）+ §8（Dtype 分发）
   - 模板§3（内存与 Buffer）→ design.md §7（内存估算）
   - 模板§4（性能策略）→ design.md §5（性能策略）
   - 模板§5（数值格式）→ design.md §4（数值格式说明）
   - 模板§6（其他偏好）→ 按内容分散到对应章节

## 融合算子知识加载规则

当 spec.json 包含非空 `reference_algorithm_cards` 时，在开始设计之前，**必须**：

1. 加载模板卡片：读取 `docs/knowledge/operator_cards/templates/{reference_template_card}.md`
2. 对每个算法卡片：读取 `docs/knowledge/operator_cards/algorithms/{name}.md`
   - 有卡片：直接使用
   - 无卡片：读源码生成卡片

不允许跳过任何算法卡片。即使是常见算子（如 matmul、add），在 Ascend C 上的实现细节（tiling、UB 分配、API 调用）与通用知识差异大，必须以算法卡片为准。

设计文档中必须包含「组件算子知识来源」章节，注明每个组件参考了哪张卡片。

## 平台知识文件选择规则

**PLATFORM_DIR** 由目标平台决定：`docs/knowledge/950`（ascend950）或 `docs/knowledge/910b`（ascend910b）。

**读取顺序（按重要性递增）：**

1. `${PLATFORM_DIR}/op_structure_guide_regbase.md` 或 `op_structure_guide_dag.md`（按 kernel_mode 选择）
2. `${PLATFORM_DIR}/hardware_spec.md` — 硬件参数
3. `docs/knowledge/common/operator_classification.md` — 分类指南
4. `${PLATFORM_DIR}/tiling_strategies.md` — Tiling 策略细节
5. `${PLATFORM_DIR}/pitfalls_api.md` + `pitfalls_structure.md` + `pitfalls_tiling.md` — 已知陷阱
6. `${PLATFORM_DIR}/reduce_kernel_patterns.md` — 归约/归一化类必读
7. `${PLATFORM_DIR}/api_reference.md` 或 `regbase/api_reference.md` — API 规范
8. 参考算子代码 — 只读关键文件
9. `docs/knowledge/common/ascendc_programming_guide.md` — 编程范式核心参考
10. spec.json — 需求规格

**regbase（ascend950）**：优先读取 `${PLATFORM_DIR}/regbase/*` 下的文件。

**membase（ascend910b）**：读取 `${PLATFORM_DIR}/` 根目录下的 API 和 tiling 文件。

**条件加载的 tiling 知识文件**：根据 spec.json 的 `shape_constraint` 或算子类别，只读取对应的 tiling 知识文件：
- reduction 类：`${PLATFORM_DIR}/tiling_pattern_reduction.md`
- loss 类（有 reduction 属性）：`${PLATFORM_DIR}/tiling_pattern_loss.md`
- elementwise：`${PLATFORM_DIR}/tiling_strategies.md` section 2
- normalization：`${PLATFORM_DIR}/tiling_pattern_norm.md`
- index_scatter：`${PLATFORM_DIR}/tiling_pattern_index.md`
- interpolation：`${PLATFORM_DIR}/tiling_pattern_interpolation.md`

## TilingData 设计原则

- `kernel_mode == "regbase"`：使用 `BEGIN_TILING_DATA_DEF` 宏定义手写 tiling 结构，列出所有字段（totalLength, tileLength, blockNum, loopCount, tailLength 等）
- `kernel_mode == "dag"`：使用 `EleBaseTilingData baseTiling` 成员
- `kernel_mode == "membase"`：使用 membase 模式的 tiling 文件
- 数据如何均分到多核，每核内如何按 UB 容量分片
- 所有内存操作需考虑 32 字节对齐（DataCopy 要求）

## Kernel 计算流程设计原则

### regbase 范式（ascend950）

设计 `__VEC_SCOPE__` 内的 MicroAPI 计算流程：
```
DataCopy(Load) -> (Cast to fp32) -> Compute1 -> Compute2 -> ... -> (Cast back) -> DataCopy(Store)
```

确定：
- 是否需要类型提升（如 half -> float 计算 -> half，通过 LoadDist::DIST_UNPACK_B16 + CastTrait）
- 需要哪些 MicroAPI 指令（Mul/Add/Sub/Abs/Sqrt 等）
- 运行时属性通过 TilingData 传入
- BF16 是否需要单独处理路径
- DAG Vec:: 操作可用性：如果使用 DAG 框架，必须确认计算中所需的每个操作在 Vec:: 白名单中存在

**DAG Vec:: 操作白名单**（仅 `kernel_mode == "dag"` 时适用）：
```
Abs, Add, Adds, And, Ands, AtanPolyApprox, Axpy, Brc, Cast, Compare,
Copy, CopyIn, CopyInBrc, CopyOut, Cos, Div, DivHighPrecision, Divs,
Duplicate, Erf, Exp, Fmod, FmodHighPrecision, FusedMulAdd, LeakyRelu,
Log, Max, Maxs, Min, Mins, Mul, Muls, Not, Or, Ors, Power, Reciprocal,
ReduceOp, Relu, Select, Sin, Sqrt, Sqrt0ULP, Sub, Subs, Truncate
```

如果所需操作不在列表中，design.md 必须明确指出需要"自定义 compute struct"，并描述用哪些已有 Vec:: 操作组合实现：
- Neg(x) -> `Muls(x, -1)` 或自定义 struct
- Log1p(x) -> `Adds(x, 1.0)` + `Log`
- Sign(x) -> `Compare` + `Select`
- Round(x) -> `Truncate` + RoundMode

### membase 范式（ascend910b）

设计 membase 阶段：
```
Init -> Process (循环) -> { CopyIn -> Compute -> CopyOut }
```

确定：
- TQue 配置（VECIN/VECOUT 或自定义）
- Buffer 分配策略
- 每核处理的数据量

## TilingKey 编码规则

- BF16 路径通常需要单独的 key（因为中间计算类型不同）
- 其他 dtype 可以共用一个 key（通过 `DTYPE_X` 编译时分发）
- key 值从 101 开始递增
- TilingKey 值必须是具体整数，不能留占位符

## 数值稳定性分析要求

### 精度敏感算子必须详解数值格式

当算子涉及 FP8、MXFP8、E8M0、动态量化或混合精度转换时，design.md 必须包含完整的"数值格式说明"章节：

1. **数据格式位级说明**：格式名称、位布局、指数偏移、值域范围、与 BF16/FP32 的对比
2. **关键常量标注表**：每个十六进制魔数常量需标注常量名、值、含义、推导过程
3. **量化算法逐步推导**：从数学定义到位操作的完整推导链
4. **端到端数值示例**：用具体数值走完整个量化流程
5. **类型转换管线说明**：说明每次 Cast 的原因和使用的 CastTrait

### 归约类算子必须有性能策略

当 spec.json 标注 `global_aggregation: true` 或 `multi_pass: true` 时，design.md 必须包含：
- Full-Load 可行性分析（UB 预算、单行内存占用、判定）
- 归约策略（使用向量化 ReduceMax/ReduceSum，禁止 for 循环 + GetValue() 标量逐元素归约）
- ReduceSum 必须使用数据级二分折叠
- 尾部对齐填充策略
- Workspace vs Recompute 决策
- Buffer 策略（输出队列使用 Double Buffer）

### 半精度提升

fp16/bf16 的复杂计算（exp、log、div 等）需提升到 fp32。BF16 通常需要单独 TilingKey。

## 文件清单生成规则

文件清单中标注每个文件属于哪个 Phase（Phase 1 = host tiling + kernel 骨架，Phase 2 = kernel 计算逻辑）。

**文件名规范**：
- 文件清单必须严格使用规范文件名（如 `{op_name}_regbase.h`、`{op_name}_struct.h`、`{op_name}_tiling_arch35.cpp`）
- 禁止自创命名（如 `{op_name}_tiling.cpp`）
- DAG 模式算子使用 `{op_name}_dag.h` 是规范命名
- 文件名必须使用完整 `{op_name}`，禁止缩写
- ascend950 tiling 文件必须带 `_arch35` 后缀

**regbase 范式文件清单（ascend950）：**
```
<repo>/<category>/<op_name>/
├── op_host/
│   ├── <op_name>_def.cpp
│   ├── <op_name>_infershape.cpp
│   ├── arch35/
│   │   ├── <op_name>_tiling_arch35.h
│   │   └── <op_name>_tiling_arch35.cpp
│   └── config/ascend950/
│       ├── <op_name>_binary.json
│       └── <op_name>_simplified_key.ini
├── op_kernel/
│   ├── <op_name>_apt.cpp
│   ├── <op_name>_struct.h
│   └── arch35/
│       └── <op_name>_regbase.h
├── examples/
│   └── test_aclnn_<op_name>.cpp
├── CMakeLists.txt
└── README.md
```

**membase 文件清单（ascend910b）：**
```
<repo>/<category>/<op_name>/
├── op_host/
│   ├── <op_name>_def.cpp
│   ├── <op_name>_infershape.cpp
│   ├── <op_name>_tiling.h
│   ├── <op_name>_tiling.cpp
│   └── config/ascend910b/
│       ├── <op_name>_binary.json
│       └── <op_name>_simplified_key.ini
├── op_kernel/
│   ├── <op_name>.cpp
│   ├── <op_name>.h
│   ├── <op_name>_tiling_data.h
│   └── <op_name>_tiling_key.h
├── examples/
│   └── test_aclnn_<op_name>.cpp
├── CMakeLists.txt
└── README.md
```

**多策略 tiling 算子**：
- 每个 TilingKey 对应一个独立的 kernel 实现文件，放在 `op_kernel/arch35/` 下
- 命名规则：`<op_name>_<strategy>.h`
- 可以有一个 `<op_name>_base.h` 放公共工具函数
- `_apt.cpp` 中通过 `TILING_KEY_IS()` 分派到不同的策略实现
- 文件清单中必须列出所有策略文件

## 参考算子阅读方法

根据 kernel_mode 选择要读的文件：

**kernel_mode == "regbase" 或 "dag"（ascend950）**：
- `arch35/*_regbase.h`：了解计算模式和 MicroAPI 用法
- `op_host/*_tiling_arch35.cpp` 或 `op_host/*_tiling.cpp`：了解 tiling 策略
- `*_apt.cpp`：了解核函数入口和 TilingKey 分发

**kernel_mode == "membase"（ascend910b）**：
- `op_kernel/*.h`（非 arch35/ 子目录下的）：了解 membase Kernel 类结构、TQue/TBuf 使用模式、CopyIn/Compute/CopyOut 三阶段流程
- `op_host/*_tiling.cpp` 或 `op_host/*_tiling.h`：了解 tiling 策略
- `*_apt.cpp` 或 `*.cpp`（入口文件）：了解核函数入口和 TilingKey 分发
- 重点关注：输入输出使用 TQue 还是 TBuf、buffer 生命周期管理、gamma 等常驻数据的加载方式

**限制**：最多阅读 2 个参考算子的关键文件。阅读完成后必须立即开始撰写 design.md。membase 算子必须优先选择有 membase 实现的参考算子。

## 输出质量红线

- design.md 中禁止出现：TODO、TBD、PLACEHOLDER、placeholder、"to be determined"、"to be implemented"、"fill in"、"insert here"
- 所有章节必须有实质技术内容，不得留空或用占位符
- 如果某个设计决策尚未确定，直接给出最佳推荐方案
- 类名/目录名一致性：`snake_case(ClassName) == op_name`
- VF 函数必须展开说明：使用 `__simd_vf__` / `VF_CALL` 模式的函数，必须逐行解释内部逻辑
- 新增特性不可改变已有默认行为：为算子添加新 Attr 时，默认值必须保持原有行为不变
- 常量必须可追溯：每个十六进制常量都必须有标注说明其来源
- **设计决策必须标注来源**：详见下方「设计决策溯源规则」

## 设计决策溯源规则

design.md 中每个非显然的技术决策必须标注来源，格式为行内 `[来源: xxx]`。

### 来源格式

| 来源类型 | 格式 | 示例 |
|---------|------|------|
| 已知陷阱 | `[来源: pitfalls_{platform} § {ID}]` | `[来源: pitfalls_950_regbase § P003]` |
| 参考算子 | `[来源: {op_name}/{file}:{line}]` | `[来源: add_rms_norm/arch32/_regbase.h:45]` |
| API 白名单 | `[来源: api_whitelist_{platform} § {API名}]` | `[来源: api_whitelist_950_regbase § ReduceSum]` |
| 硬件规格 | `[来源: hardware_{platform} § {条目}]` | `[来源: hardware_950_regbase § UB容量248KB]` |
| 算子卡片 | `[来源: operator_cards/{name} § {章节}]` | `[来源: operator_cards/dynamic_mx_quant § 量化算法]` |
| 知识卡片 | `[来源: knowledge_cards_{pattern}_{platform} § {章节}]` | `[来源: knowledge_cards_memory_management_950_regbase § ELU示例]` |
| CANN 文档 | `[来源: {doc_dir}/{file}]` | `[来源: ascendc_dev_guide/regbase_programming.md]` |
| 用户指定 | `[来源: 用户模板]` | `[来源: 用户模板 § Tiling策略]` |
| AI 推荐 | `[来源: AI 推荐]` | 无权威来源时标注，表示 AI 基于通用知识推断 |

### 必须标来源的决策

- 计算流程中每个 API 选择（为什么用这个 API）
- 类型提升策略（为什么需要 cast）
- Tiling 框架选择理由
- TilingKey 编码方案
- Buffer 分配策略（TQue depth、TBuf 用途）
- 同步设计（为什么在这里加 PipeBarrier）
- 数值格式常量（E4M3_MAX=448 等的推导来源）
- 陷阱规避措施（如 ROUND_R、ReduceSum 传 actualK）
- 性能策略选择（Full-Load vs Split 的判定依据）

### 不需要标来源

- 基本信息（直接来自 spec.json）
- 标准数学推导（如 mean = sum / N）
- 文件命名（已在 guidelines 中固定）
- 代码骨架结构（已在 guidelines 中规定）

### 示例

```markdown
5. Sqrt → 标量倒数方式计算 rsqrt（不用 Rsqrt 向量指令）
   [来源: add_rms_norm/arch32/_regbase.h:112 — 参考实现使用 Sqrt+GetValue+标量除法]

17. Cast fp32 → fp8_e4m3 使用 ROUND_R 模式
   [来源: pitfalls_950_regbase § P003 — vcvt fp8 仅支持 ROUND_R，其他模式编译失败]

UB 容量 248KB，K=4096 时占用 95KB，Full-Load 可行
   [来源: hardware_950_regbase § UB容量 — ascend950 UB = 248KB]
```
