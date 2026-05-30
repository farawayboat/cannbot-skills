---
name: ascendc-st-design
description: Ascend C 算子系统测试（ST）设计技能。基于 aclnn 接口文档，完成算子参数定义、测试因子提取、约束关系分析、测试用例生成（L0/L1/L2）的完整流程。当需要以下任务时使用此技能：设计算子测试用例、生成ST用例。
---

# Ascend C 算子测试设计

本技能提供 Ascend C 算子测试设计的完整工作流程：从原始接口文档出发，经过参数清洗、因子提取、约束建模，最终输出结构化的 L0/L1/L2 测试用例 CSV，支撑算子功能和精度验证。

## 目录

- [目录结构与路径规范](#目录结构与路径规范)
- [步骤 1：输入文件校准与参数清洗](#步骤-1输入文件校准与参数清洗) — 产出 `01_parameter_description.md`
- [步骤 2：生成测试因子](#步骤-2生成测试因子) — 产出 `02_test_factors.yaml`
- [步骤 3：场景枚举与约束实现](#步骤-3场景枚举与约束实现) — 产出 `03_scenario_enumeration.md` + `04_constraints.py`
- [步骤 4：约束校验与用例生成](#步骤-4约束校验与用例生成) — 产出 L0/L1/L2 CSV + `05_topology.md`
- [步骤 5：测试设计结果总结](#步骤-5测试设计结果总结)
- [参考文件索引](#参考文件索引)

---

## 目录结构与路径规范

所有测试设计结果统一存放到算子目录下：

```
operators/{operator_name}/tests/st/
├── testcases/                    # 最终测试用例（下游直接消费）
│   ├── {operator_name}_L0_test_cases.csv
│   ├── {operator_name}_L1_test_cases.csv
│   └── {operator_name}_L2_test_cases.csv
└── design/                       # 测试设计中间产物
    ├── 01_parameter_description.md
    ├── 02_test_factors.yaml      # 因子定义 + intermediate 区段
    ├── 03_scenario_enumeration.md # 场景枚举表（防范语义折叠）
    ├── 04_constraints.py         # 约束模块（Python @solves 函数）
    └── 05_topology.md            # 拓扑可视化（自动生成）
```

**路径变量**：
- `OPS_DIR`：算子目录，`operators/{operator_name}/`
- `DESIGN_DIR`：测试设计中间产物目录，`{OPS_DIR}/tests/st/design/`
- `TESTCASE_DIR`：最终测试用例目录，`{OPS_DIR}/tests/st/testcases/`

---

## 步骤 1：输入文件校准与参数清洗

**目的**：将分散在多个章节的参数信息综合归纳，补全隐含约束，生成一份清晰完备的参数说明文档，为后续因子提取和约束分析奠定基础。

**产出**：`01_parameter_description.md`

### 1.1 获取输入文件

从以下文档获取算子接口信息：
- 需求文档：`operators/{operator_name}/docs/REQUIREMENTS.md`
- ACLNN 接口文档：`operators/{operator_name}/docs/aclnn{OperatorName}.md`

或者由用户指定文件路径。

### 1.2 参数功能说明内容清洗

原始文档中的参数说明往往存在描述含糊、隐含约束未显式说明、信息分散等问题。在进入参数定义之前，需要先对原始文档做一轮系统性清洗，生成清晰、完备的参数说明文档。

清洗规范和列填写规则分布在参考文件中，跳过阅读会导致推断标注不完整——因此执行本步骤前需要先完整读取 [parameter-cleaning-guide.md](references/parameter-cleaning-guide.md)。

**清洗目标**：

1. **补全含糊描述**：如"shape需要是self经过计算后的shape" → 推断并写明具体的shape计算方式
2. **提取隐含约束**：从错误码、约束说明中提取参数间未显式说明的约束关系
3. **消除信息分散**：将分布在功能说明、函数原型、参数说明表、返回值、错误码中的参数信息综合归纳
4. **跨属性逻辑推断**：组合多条已知事实推导（如"元素不重复"结合取值范围→长度上界），详见 [parameter-cleaning-guide.md §2.3](references/parameter-cleaning-guide.md)

**清洗流程**：

1. **信息收集**：从aclnn接口文档中收集产品支持情况、功能说明、函数原型、GetWorkspaceSize参数说明表、返回值与错误码、约束说明章节
2. **综合分析与补全**：
   - 根据功能说明推断输出参数的计算规则（如shape计算方式）
   - 逐条分析错误码，提取参数间隐含约束关系
   - 系统性检查参数内跨属性逻辑推断（唯一性→长度上界、负索引等价、耦合长度传播、条件化绑定、求和→长度上界），详见 [parameter-cleaning-guide.md §2.3](references/parameter-cleaning-guide.md)
   - 交叉验证各信息源，检测矛盾
3. **生成清洗结果**：所有参数合并为一张统一的11列表格（见下方"输出格式要点"），按函数原型中的参数顺序排列，保存至输出路径
4. **矛盾处理**：若参数描述矛盾或约束无法推断，立即中断流程并汇总告知用户需要确认的内容

**排除项**：workspaceSize、executor参数无需处理

### 1.3 输出格式要点

**文件头部**：包含 `## 基本信息` 节（含算子名称、目标产品系列、功能说明），然后是 `## 参数列表` 节。

**参数列表格式**：所有参数合并为一张标准11列 Markdown 表格：

| 参数名 | 类型 | 输入/输出 | 必选/可选 | 维度/长度 | 数据格式 | 数据类型 | 取值范围 | 空tensor | 非连续 | 补充说明 |

各列填写规则详见 [parameter-cleaning-guide.md](references/parameter-cleaning-guide.md) 的列说明表。

**推断标注要求**：
- **维度/长度列**：若存在推断得出的动态上界（如 ≤ self.dim()），须在此列写明并标注 `（推断自：...）`
- **补充说明列**：推断结论须标注来源，格式：`（推断自：事实A + 事实B）`

**格式禁忌**：禁止使用 `###` 按参数逐个分节描述；禁止使用 bullet list 替代表格；禁止将参数间约束关系单独列表。

**正确示例**（以 aclnnReduceNansum 为例）：

| self | aclTensor | 输入 | 必选 | 0-8维 | ND | FLOAT16、FLOAT32、INT8、INT16、INT32、INT64、UINT8、BOOL、BFLOAT16 | 依赖具体数据类型，包含NaN值（NaN将被处理为0参与计算） | 支持 | 支持 | 数据类型需和out的dtype满足可转换关系 |
| dim | aclIntArray | 输入 | 必选 | [0, self.dim()]。长度为0时表示对所有轴做ReduceNansum计算（推断自：元素不重复 + 范围[-self.dim(), self.dim()) + 负索引等价） | - | INT64 | 每个元素取值范围为[-self.dim(), self.dim())，各元素不允许重复 | - | - | - |
| keepDim | bool | 输入 | 必选 | - | - | bool | true / false | - | - | 影响out的shape计算方式 |
| dtype | aclDataType | 输入 | 必选 | - | - | FLOAT16、FLOAT32、INT8、INT16、INT32、INT64、UINT8、BOOL、BFLOAT16 | 枚举值，取值范围同self和out的数据类型列表 | - | - | 必须与out的数据类型一致（推断自错误码：dtype和out的数据类型不一致时报错） |
| out | aclTensor | 输出 | 必选 | 0-8维 | ND | FLOAT16、FLOAT32、INT8、INT16、INT32、INT64、UINT8、BOOL、BFLOAT16 | 不适用（输出参数） | 支持 | 支持 | 数据类型需和self的dtype满足可转换关系；数据类型必须与dtype参数一致；shape计算规则：若keepDim=true，out.shape中dim指定的维度值为1，其余维度与self.shape相同；若keepDim=false，out.shape中不包含dim指定的维度 |

---

## 步骤 2：生成测试因子

**目的**：将参数说明文档转化为求解引擎可消费的结构化因子定义，每个参数对应一组可枚举或可采样的因子（如 dtype、shape、exist 等）。

**产出**：`02_test_factors.yaml`

读取 `01_parameter_description.md`，按照映射规则（参考 [test-factor-mapping-rules.md](references/test-factor-mapping-rules.md)），生成 `02_test_factors.yaml`。

**关键原则**：

- **aclnn_name 必填**：在 YAML 文件顶层添加 `aclnn_name` 字段，值为算子的 aclnn 接口名称（从 `01_parameter_description.md` 头部算子名称获取）
- 每个参数包含 `io_type: input` 或 `io_type: output`，用于引擎区分输入输出
- 无特殊取值要求的参数不定义 `value_range_{dtype}` 字段——默认值在步骤4阶段B自动填充，提前定义反而会限制采样空间
- 有特殊取值要求的参数（如 dim 轴范围受限），显式定义 `value_range_{dtype}`
- 输出参数不定义 `value_range` 和 `value`
- 枚举参数使用 `.value` 而非 `.value_range`
- 无需定义workspaceSize和executor参数

**中间因子**：若算子存在共享语义变量（如 batch、dim 等）——即同一变量驱动多个参数的 shape/value 但本身不是算子参数——在 YAML 中添加 `intermediate` 区段（详见 [constraint-writing-guide.md §3](references/constraint-writing-guide.md)）。每个中间因子的域值定义需在 YAML 中以注释标注文档来源（溯源规则见 [constraint-writing-guide.md §3.5.1 决策树](references/constraint-writing-guide.md) 和 [§3.5.2 文档溯源](references/constraint-writing-guide.md)）。

**参数类型与因子映射**：

| 类别 | type 值 | 因子字段 |
| ---- | ------- | -------- |
| Tensor 类 | aclTensor, aclTensorList | exist, format, dimensions, dtype |
| Array 类 | aclIntArray, aclFloatArray, aclBoolArray, aclScalarList | exist, length_ranges, dtype |
| Scalar 类(枚举) | bool, string 等 | exist, dtype, value |
| Scalar 类(非枚举) | aclScalar, int4_t~string 等 | exist, dtype, value_range_{dtype}(可选) |

**详细映射规则和示例**：参考 [test-factor-mapping-rules.md](references/test-factor-mapping-rules.md)

---

## 步骤 3：场景枚举与约束实现

**目的**：将参数间的依赖关系编码为 Python 约束函数，引擎按拓扑顺序自动求解。先通过场景枚举确保每条约束的语义空间被完整覆盖，防止语义折叠。

**产出**：`03_scenario_enumeration.md` + `04_constraints.py`

**详细规范**：参考 [constraint-writing-guide.md](references/constraint-writing-guide.md)（§0 场景枚举 + §1~§4 @solves 规范、返回值语义、方向选择、翻译模式）

### 3.1 场景枚举

约束关系被正确识别不等于被正确实现。最常见的缺陷是**语义折叠**：@solves 只实现了最简子场景（如将"广播"实现为"完全相同 shape"），覆盖率报告不会报警。场景枚举通过在写每个 @solves 函数之前显式列出该约束的所有合法子场景来防范此问题。

1. **提取约束关系**：从 `01_parameter_description.md` 的"补充说明"列提取所有参数间约束关系，标注关键词（广播/可转换/条件化/公式）
2. **识别需枚举的约束**：含多义性关键词（如"广播"有 ≥3 种合法形态）的约束需要枚举；"一致/等于"等单一语义的约束跳过
3. **枚举子场景**：对每条需枚举的约束，列出所有合法子场景（参考 [constraint-writing-guide.md §0.2 预设场景库](references/constraint-writing-guide.md)）
4. **输出枚举表**：保存至 `03_scenario_enumeration.md`；步骤 4 阶段B（测试用例生成）执行时通过 `--scenarios` 参数自动验证场景覆盖

### 3.2 约束实现

**核心机制**：使用 `@solves(target, sources)` 装饰器声明因子间的依赖关系和求解逻辑，引擎自动构建拓扑图并按顺序求解。

```python
from solver import solves, Candidates

@solves('out.dtype', sources=['dtype.value'])
def solve_out_dtype(dtype_value):
    return dtype_value

@solves('out.shape', sources=['self.shape', 'dim.value', 'keepDim.value'])
def solve_out_shape(self_shape, dim_value, keepDim_value):
    ndim = len(self_shape)
    if not dim_value:
        return [1] * ndim if keepDim_value else []
    norm_dims = set(d + ndim if d < 0 else d for d in dim_value)
    if keepDim_value:
        return [1 if i in norm_dims else s for i, s in enumerate(self_shape)]
    return [s for i, s in enumerate(self_shape) if i not in norm_dims]
```

**返回值语义**：

| 返回值 | 引擎行为 | 适用场景 |
|--------|---------|---------|
| 单个值 | 直接赋值 | 固定推导 |
| `Candidates([v1, v2])` | 扩展 BC 组合 | convertible、broadcast |
| `SKIP` | 保留原始域采样值 | 条件域缩小 |
| `NOT_APPLICABLE` | 标记因子不适用 | 可选参数不存在 |
| `[]` | 设为空值 | dim 为空 |

**约束分析维度**（按优先级）：数据类型依赖 → 形状依赖 → 数值依赖 → 存在性依赖

### 3.3 因子类型契约（引擎自动校验）

引擎自动校验 `@solves` 和内置推导的返回值是否符合类型契约，不合法的组合会被丢弃并打印 `[CONTRACT]` 告警。

| 因子后缀 | 合法返回 | 非法返回 | exist=False 时 |
|---------|---------|---------|---------------|
| `.shape` | `list[int]`，每个元素 ≥ 0 | `None`、`NaN`、含负数 | 返回 `NOT_APPLICABLE` |
| `.shape_list` | `list[list[int]]`，元素 ≥ 0 | 独立随机导致不兼容 | 返回 `NOT_APPLICABLE` |
| `.dtype` | 合法 dtype 字符串 | 数值、空字符串、未知类型 | 返回 `NOT_APPLICABLE` |
| `.dimensions` | `int`，0 ≤ n ≤ 8 | 负数、浮点数 | 返回 `NOT_APPLICABLE` |
| `.length` | `int` ≥ 0 | 负数、浮点数 | 返回 `NOT_APPLICABLE` |
| `.value_range` | `list`，每个元素为 `[min, max]` | 非列表 | 返回 `NOT_APPLICABLE` |

### 3.4 约束函数 assert（断言式自校验）

引擎在因子值生成阶段自动拦截 `AssertionError`（跳过该组合并统计），因此在 `@solves` 函数的 `return` 前用 `assert` 表达核心约束不变量。

assert 模板速查表、工具函数和完整示例见 [assert-templates.md](references/assert-templates.md)。

### 3.5 检查清单

对照以下清单逐项验证约束模块：

- 每个 `@solves` 的 target 对应有约束关系的因子
- sources 中因子在更低 Level（查看拓扑文件确认）
- 函数覆盖所有分支（if/else）
- 返回值类型正确（单值 vs Candidates vs SKIP vs NOT_APPLICABLE）
- 需要中间因子时在 `02_test_factors.yaml` 的 `intermediate` 区段定义
- 对照场景枚举表验证子场景覆盖
- 无语义折叠反模式（`[shape]*N` 复制、始终返回 `sources[0]`、广播取 `shape_list[0]`）
- 无约束模块时（element-wise 算子），引擎自动使用内置隐式推导
- 每个 `@solves` 函数在 return 前 assert 核心约束不变量（模板见 [assert-templates.md](references/assert-templates.md)）
- assert 消息包含实际值，便于定位

---

## 步骤 4：约束校验与用例生成

**目的**：验证约束模块的正确性（阶段A），然后生成 L0/L1/L2 三级测试用例（阶段B）。

**产出**：`05_topology.md` + L0/L1/L2 CSV 文件

```
步骤 4：约束校验与用例生成
├── 阶段 A：约束校验（前置）
│   ├── 中间因子溯源校验
│   ├── 拓扑可视化生成（--topology-only）
│   └── 试探性求解 + 约束满足率报告（--validate）
└── 阶段 B：用例生成
    ├── L0 门槛用例（≤200条）
    ├── L1 功能/精度/性能用例（500~700条）
    └── L2 异常用例（≤50条）
```

### 4.1 阶段 A：约束校验（前置）

使用 `generate_factor_values.py` 脚本的 `--validate` 模式进行约束正确性校验。该模式用少量样本运行约束求解，复用 `solve()` 内部已有的 `_report_satisfaction` 和 `_clean_nan_cases`，直接从 stderr 输出获取诊断信息。

**中间因子溯源校验（阶段A前置）**：

在执行 `--validate` 之前，对 `02_test_factors.yaml` 的 `intermediate` 区段按 [constraint-writing-guide.md §3.5.1](references/constraint-writing-guide.md) 决策树和 [§3.5.2](references/constraint-writing-guide.md) 文档溯源规则执行以下校验：

| 校验项 | 不通过处理 |
|--------|-----------|
| 模式合规：无文档约束的变量使用 `value_range` 而非 `.value` | 回退步骤2修改 YAML |
| 溯源标注：每个中间因子有 `# 来源:` 注释 | 补充注释后继续 |
| assert 可追溯：`04_constraints.py` 中间因子相关 assert 的边界值在文档中有对应描述 | 移除无依据的 assert 或补充文档依据 |

**前置校验命令**：

```bash
python skills/ascendc-st-design/scripts/generate_factor_values.py \
    operators/{operator_name}/tests/st/design/02_test_factors.yaml \
    --constraints operators/{operator_name}/tests/st/design/04_constraints.py \
    --validate \
    --topology-out operators/{operator_name}/tests/st/design/05_topology.md \
    --sample-size 100 \
    --seed 42
```

**生成拓扑报告**（仅拓扑，不校验）：
```bash
python skills/ascendc-st-design/scripts/generate_factor_values.py \
    operators/{operator_name}/tests/st/design/02_test_factors.yaml \
    --constraints operators/{operator_name}/tests/st/design/04_constraints.py \
    --topology-only \
    --topology-out operators/{operator_name}/tests/st/design/05_topology.md
```

**校验后自检**：

`--validate` 执行后，检查引擎日志中的告警前缀：

| 告警前缀 | 含义 | 处理建议 |
|----------|------|---------|
| `[CONTRACT]` | 返回值违反类型契约被丢弃 | 定位对应 `@solves` 函数修复返回值 |
| `[WARN] ... contain invalid NaN/None` | 非法 NaN 被丢弃 | 定位因子→追溯约束函数→修复 |
| `[INFO] ... all from optional params with exist=False` | 可选参数 NaN（正常现象） | 无需处理 |
| `[WARN] ... solve failed` | 约束函数执行异常 | 检查函数逻辑 |

**判定规则**：若 `[CONTRACT]` 或 NaN 丢弃率 > 10%，或约束满足率 FAIL（<95%），则定位对应约束函数修复后重跑阶段A。

**修复步骤**：
1. 从日志中找到告警的因子名（如 `values.shape`）
2. 在 `04_constraints.py` 中找到 `@solves('values.shape', ...)` 函数
3. 常见问题：`SKIP` 误用（改为 `raise AssertionError`）、广播不兼容、缺少 else 分支
4. 修复后重跑阶段A

**可选参数**：
- `--validate`（校验模式，用少量样本运行约束求解，输出满足率报告和告警）
- `--sample-size N`（校验模式样本数，默认100）
- `--topology-only`（仅生成拓扑文件，不求解）
- `--topology-out PATH`（生成拓扑可视化文件）
- `--seed N`（随机数种子）

### 4.2 阶段 B：用例生成（L0/L1/L2）

**使用 `generate_test_cases.py` 脚本**

由于 L0 和 L1 算法复杂度较高，建议分两步执行，并设置 **5分钟超时**（在调用 Bash 工具时设置 `timeout=300000`）。

```bash
# 生成 L0 用例（单因子覆盖，≤200条）
python skills/ascendc-st-design/scripts/generate_test_cases.py \
    operators/{operator_name}/tests/st/design/02_test_factors.yaml \
    operators/{operator_name}/tests/st/testcases/ \
    --level L0 \
    --constraints operators/{operator_name}/tests/st/design/04_constraints.py \
    --scenarios operators/{operator_name}/tests/st/design/03_scenario_enumeration.md \
    --verbose

# 生成 L1 用例（两两组合覆盖，500~700条）
python skills/ascendc-st-design/scripts/generate_test_cases.py \
    operators/{operator_name}/tests/st/design/02_test_factors.yaml \
    operators/{operator_name}/tests/st/testcases/ \
    --level L1 \
    --constraints operators/{operator_name}/tests/st/design/04_constraints.py \
    --scenarios operators/{operator_name}/tests/st/design/03_scenario_enumeration.md \
    --target-count 500 \
    --seed 42 \
    --verbose
```

**用例级别说明**：

| 级别 | 定义 | 覆盖目标 | 用例数 |
| ---- | ---- | -------- | ------ |
| L0 | 门槛用例 | 离散因子值覆盖 + InfNan覆盖 + 存在性覆盖 + 维度边界覆盖 + 格式交叉覆盖 + 场景覆盖验证（详见 [standards.md](references/standards.md)）| ≤200 |
| L1 | 功能/精度/性能用例 | 两两因子组合覆盖 + 边界覆盖 + 长度边界覆盖 + 数据范围覆盖 + 场景交叉覆盖 + 随机填充（详见 [standards.md](references/standards.md)）| 500~700 |
| L2 | 异常用例 | 域外异常 + 约束违反 + 补充异常（详见 [standards.md](references/standards.md)）| ≤50 |

**参数说明**：

| 参数 | 必选 | 说明 |
|------|------|------|
| `test_factors` | 是 | 测试因子 YAML 文件路径（`02_test_factors.yaml`）|
| `output_dir` | 是 | 输出目录 |
| `--level L0 L1 L2` | 是 | 用例级别，可多选（如 `--level L0 L1`）|
| `--constraints PATH` | 否 | 约束模块 `04_constraints.py`，不传则仅使用内置推导 |
| `--scenarios PATH` | 否 | 场景枚举文件 `03_scenario_enumeration.md`，用于 L0 场景覆盖验证和 L1 场景交叉覆盖 |
| `--target-count N` | 否 | L1 目标用例数量（默认500）|
| `--aclnn-name NAME` | 否 | 覆盖算子名称（默认从 YAML 的 `aclnn_name` 字段提取）|
| `--seed N` | 否 | 随机数种子 |
| `--verbose` | 否 | 输出详细日志 |

**输出文件**：

| 级别 | 文件名 | 说明 |
|------|-------|------|
| L0 | `{aclnn_name}_L0_test_cases.csv` | L0 测试用例 |
| L1 | `{aclnn_name}_L1_test_cases.csv` | L1 测试用例 |
| L2 | `{aclnn_name}_L2_test_cases.csv` | L2 异常用例 |

### 4.3 用例自检与修复

`generate_test_cases.py` 在保存用例前自动执行格式合法性校验（L2 跳过）——检查 tensor 列是否存在 nan/None 禁止值以及 shapes/dtypes/formats 长度一致性，不合法的用例会被自动丢弃并尝试修复（最多 3 轮）。这套自检机制是安全网，无需手动干预。

**回退处理**：若最终丢弃率 > 5%，说明约束函数存在系统性缺陷（而非个别边界情况），自检无法从根因层面修复。此时回退至步骤 3，参照 §4.1 的修复步骤（日志→定位 `@solves` 函数→修复→重跑阶段 A）定位并修复约束模块，然后重新执行阶段 B 生成。此回退-修复循环最多 3 次——每次正确的修复应使丢弃率显著下降，3 次后仍 > 5% 则问题可能超出约束函数能修复的范围（如原始文档矛盾），汇总日志输出告知用户。

---

## 步骤 5：测试设计结果总结

在 `operators/{operator_name}/tests/st/` 目录总结算子测试设计过程与结果：

- 参数功能说明内容清洗
- 从参数说明直接生成测试因子（含 intermediate 区段）
- 编写约束模块（场景枚举 + @solves 函数实现）
- 约束校验与测试用例生成（引擎自动拓扑排序 + 隐式推导 + L0/L1/L2 用例）

---

## 参考文件索引

### 技能文档

- **[parameter-cleaning-guide.md](references/parameter-cleaning-guide.md)** — 参数功能说明内容清洗指南（含已知问题、清洗流程、输出格式模板和完整示例）
- **[test-factor-mapping-rules.md](references/test-factor-mapping-rules.md)** — 01_parameter_description.md 到 02_test_factors.yaml 映射规则
- **[standards.md](references/standards.md)** — 算子验收标准和用例级别规范
- **[constraint-writing-guide.md](references/constraint-writing-guide.md)** — 场景枚举（§0）+ 约束编写指南（§1~§4：@solves 规范、方向选择、中间因子、12 种翻译模式）
- **[assert-templates.md](references/assert-templates.md)** — 约束函数 assert 模板速查表、工具函数和示例

### 自动化工具

- **[scripts/generate_factor_values.py](scripts/generate_factor_values.py)** — 约束校验与拓扑可视化工具（`--validate` 校验模式、`--topology-only` 拓扑生成）
- **[scripts/generate_test_cases.py](scripts/generate_test_cases.py)** — 测试用例生成脚本（支持L0/L1/L2）
- **[scripts/solver/](scripts/solver/)** — 求解引擎核心模块（@solves 装饰器、拓扑排序、内置推导、引擎主体、共享工具函数）
