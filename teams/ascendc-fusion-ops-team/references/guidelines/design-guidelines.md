# 设计指南

主 agent 执行算子设计时的参考指南。

## design.md 必须包含的章节列表

1. **基本信息** — 算子名、类名、类别、目标 repo
2. **编程范式** — regbase / membase，选择理由
3. **计算流程** — regbase 或 membase 的数据流描述
4. **数值格式说明**（精度敏感算子必填）— 数据格式位级说明、关键常量标注、量化算法推导、端到端数值示例、类型转换管线
5. **性能策略**（归约/normalization 类算子必填）— Full-Load 可行性分析、归约策略、行处理模式、rsqrt 计算方式、尾部对齐填充策略、Workspace vs Recompute、Buffer 策略、参考实现
6. **Tiling 策略** — 框架选择、TilingKey 方案、Workspace、BlockDim
7. **内存估算** — 输入 buffer、输出 buffer、临时 buffer
8. **Dtype 分发** — dtype / 计算类型 / TilingKey 映射表
9. **文件清单** — 完整文件列表，标注每个文件属于哪个 Phase
10. **参考算子** — 参考算子及复用模式说明
11. **Phase 1: Host + Skeleton** — Tiling 策略详解、Kernel 骨架、Phase 1 编译验证要点
12. **Phase 2: Kernel Implementation** — 计算逻辑、实现细节
13. **Smoke Test（M1 验证用）** — dtype、shape、预期行为
14. **组件算子知识来源**（融合算子必填）— 每个组件参考了哪张卡片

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
