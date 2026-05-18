---
name: ascendc-conv-backward-st-design
description: aclnnConvolutionBackward 算子（仅此一个接口）的 3D ST 用例设计与生成专用技能。基于 aclnn 接口文档 + 限制条件输入（需求文档 / PR 链接或 diff / opsnn 代码仓目录 / 用户手动输入限制条件，4 项中至少 1 项），生成符合限制条件的 L0/L1/L2 ST 用例。当用户需要为 aclnnConvolutionBackward 生成 3D ST 用例、或为该接口的新特性/新分支验证准备测试用例时使用本技能。其它卷积反向接口（如 aclnnConvTbcBackward、aclnnConvolution2dBackward、Conv3DBackward 等）不在本技能支持范围。
---

# 3D 卷积反向算子 ST 用例设计技能

本技能是 [ascendc-st-design](../ascendc-st-design/SKILL.md) 针对 **aclnnConvolutionBackward 接口（且仅此接口）** 在 3D NCDHW 场景下的专用化版本，**复用其工程框架**（generate_factor_values.py / generate_test_cases.py / @solves 求解引擎），但固化以下 aclnnConvolutionBackward 3D 专属内容：

- 3D 卷积反向的标准 9 + 9 个 intermediate 因子（_N、_Cin_per_group、_groups、_Din/_Hin/_Win、_kD/_kH/_kW、_sD/_sH/_sW、_pD/_pH/_pW、_dD/_dH/_dW、_Cout_per_group）
- 卷积公式一可行性（`(in + 2p) >= (k-1)*d + 1`）的 assert 自校验
- 卷积输出尺寸推导公式（`Dout = floor((Din+2pD-dD*(kD-1)-1)/sD)+1` 等）
- groups × Cin_per_group 通道分组关系
- 标准 54 列 aclnn xlsx 模板的转换器（修复了官方 format_conversionpy_ttktoaclnn.py 的若干 bug）

## 使用说明

基于 aclnn 接口文档 + 至少 1 项限制条件输入，按限制条件圈定的范围生成用例。**禁止"无限制条件"地生成全量基线用例**——若用户没有提供任何限制条件，必须主动询问并要求其手动输入，待获得限制条件后方可继续。

**aclnn 文档来源（默认预装，无需向用户询问）**：

本技能已在 `references/aclnnConvolutionBackward.md` 预装一份 aclnn 接口文档快照（来源：`ops-nn/conv/convolution_backward/docs/aclnnConvolutionBackward.md`，拷贝日期 2026-05-13）。**默认直接 `Read` 该预装文档，不再询问用户**。

仅当用户在调用消息中**显式**给出另一份文档来源（本地路径、URL、或现场粘贴的 md 内容）时才覆盖默认；覆盖时必须在对话中明确告知"实际生效文档 = 用户提供的 XXX，已替代预装快照"，便于复现。

**强制前置动作（仅 1 轮提问）**：

只需向用户单独收集 **限制条件输入**（见下表 4 项中至少 1 项）。**禁止**在该轮中夹带 aclnn 文档询问。

**限制条件输入来源（4 项中至少 1 项；可同时给多项）**：

| 输入类型 | 怎么收集 | 关键提取动作 |
|---------|---------|-------------|
| 需求文档（md/doc） | `Read` 工具直读 | 抽取限制条件清单：dtype/format/shape 范围、属性取值、约束分支 |
| PR 链接 / diff | `gh pr view <num>`、`gh pr diff <num>`、`git diff main..feature-branch` | 锁定改动文件、新增/删除的 dtype/shape/tiling/host check 分支 |
| opsnn 代码仓目录 | `Read` / `Grep` 在指定目录下排查 | `ops-nn/conv/convolution_backward/op_host/`、`op_api/`、`tests/st/` |
| **用户手动输入限制条件** | 由主调者把限制条件以自由文本传入本技能 | 直接按用户给出的取值锁定到 02_test_factors.yaml |

**质量门**：若 4 项输入全部缺失，**停下来询问用户**收集限制条件，禁止自行套用模板默认值生成用例。

## 适用算子清单

- **`aclnnConvolutionBackward` —— 唯一支持的接口，仅 3D（NCDHW）场景**

## 不支持范围（明确排除）

- aclnnConvolutionBackward 的 1D（NCL）、2D（NCHW）场景 → 走 ascendc-st-design 通用流程
- 卷积**正向**类接口（如 aclnnConvolution）
- 其它卷积反向接口：aclnnConvTbcBackward、aclnnConvolution2dBackward、aclnnConvDepthwise2dBackward、Conv3DBackward 等
- 任何非卷积族算子

---

## 工作流总览

```
步骤 1：限制条件收集 + 参数清洗（aclnn 文档默认走预装）
  ├─ 1A. 默认加载 references/aclnnConvolutionBackward.md（仅当用户显式覆盖时才换源）
  ├─ 1B. 收集 需求文档 / PR / 代码仓 / 用户手动输入 中至少 1 项限制条件
  └─ 1C. 综合 aclnn 文档 → 产出 design/01_parameter_description.md

步骤 2：拷贝因子模板并按限制条件锁定
  └─ 拷贝 templates/02_test_factors.yaml.template → design/02_test_factors.yaml
     按限制条件设置 .value / .dtype / value_range；未提及的因子保留模板默认

步骤 3：拷贝场景与约束模板
  └─ 拷贝 templates/03_scenario_enumeration.md.template → design/03_scenario_enumeration.md
  └─ 拷贝 templates/04_constraints.py.template → design/04_constraints.py

步骤 4：约束校验与用例生成（复用 ascendc-st-design 步骤 4 工具）
  └─ 阶段 A: generate_factor_values.py --validate
  └─ 阶段 B: generate_test_cases.py --level L0/L1/L2

步骤 5：xlsx 模板转换（本技能专用脚本）
  └─ scripts/convert_to_xlsx_template.py
  └─ 产出 testcases/aclnnConvolutionBackward_3D.xlsx（3 sheet × 54 列）

步骤 6：测试设计结果总结
  └─ 在 tests/st/SUMMARY.md 记录全过程指标
```

---

## 步骤 1：限制条件收集 + 参数清洗

### 1A. aclnn 接口文档加载（默认走预装，不询问用户）

**目的**：所有下游产出（01_parameter_description.md、02_test_factors.yaml、03/04 模板适配）都依赖 aclnn 接口文档作为权威来源。

**执行规则**：

1. **默认**直接 `Read` 本技能预装的 `references/aclnnConvolutionBackward.md`，无需向用户询问、无需用户确认
2. **覆盖条件**：仅当用户在调用本技能的消息中**显式**提供了另一份文档来源（本地路径、URL、或粘贴 md），才用 `Read` / `WebFetch` 改读用户提供的版本；并在对话中明确告知"实际生效文档 = 用户提供的 XXX，已替代预装快照"
3. 预装快照的 header 注释中包含来源路径与拷贝日期，便于追溯

**质量门**：
- 预装文档读取失败（文件被误删/损坏） → 报错并提示用户修复 references/ 或显式提供文档来源
- 用户显式提供的覆盖文档读取失败（路径不存在/链接 401） → 报错并请用户重新提供，或回退使用预装快照（需明确告知用户"已回退到预装快照"）

### 1B. 限制条件收集

**目的**：在写任何因子/约束/用例前，先把"本次要生成的用例覆盖哪些取值范围"固化下来。下游所有阶段必须严格按收集到的限制条件取值。

按上文"限制条件输入来源"表收集 4 项中至少 1 项：

- **需求文档**：用 `Read` 工具直读，抽取限制条件清单
- **PR / diff**：用 `gh pr view <num>` / `gh pr diff <num>` / `git diff main..feature-branch`，锁定改动点对应的取值范围
- **代码仓目录**：用 `Read` / `Grep` 排查 `op_host/`、`op_api/`、`tests/st/` 等
- **用户手动输入**：由主调者把限制条件以自由文本（如 `outputMask=[False,True,False]、dtype=[float16]、groups=1`）传入本技能；直接按用户给出的取值锁定到 02_test_factors.yaml

**质量门**：

1. **4 项全部缺失** → **停下来询问用户**补充输入，禁止套用模板默认值
2. 收集到的限制条件需在对话或日志中明确列出（如哪些因子被限制、限制到什么值），便于后续 SUMMARY 引用

### 1C. 参数清洗

按 ascendc-st-design 步骤 1，读取 aclnn 接口文档产出 `design/01_parameter_description.md`（11 列标准表）。

**卷积反向特别提醒**（务必清洗到补充说明列）：
- input/gradOutput/weight 三者 dtype 必须一致
- gradInput.dtype == input.dtype；gradWeight.dtype == weight.dtype；gradBias.dtype == gradOutput.dtype
- weight.shape = `[Cout, Cin/groups, kD, kH, kW]`
- gradOutput.shape 由公式一推导，不能独立采样
- biasSizes = `[Cout]`；transposed 时 = `[weight.shape[1]*groups]`
- groups × (Cin/groups) = Cin（C 通道必须能被 groups 整除）
- A2/A3 约束：stride/padding/dilation 各自的取值上限

---

## 强约束（不可在使用时违反）

1. **仅 3D**：input/gradOutput/weight dimensions=5、format=NCDHW；stride/padding/dilation/outputPadding 长度=3；biasSizes 长度=1；gradBias format=ND dimensions=1。
2. **transposed 默认 false**，outputPadding 强制 `[0,0,0]`。如果限制条件指定 transposed=true，必须修改 04_constraints.py 中 `solve_outputPadding_value` 的实现。
3. **公式一必须 assert**：`(Din+2pD) >= (kD-1)*dD+1`，HW 同理。模板已实现，不要删除。
4. **输出 shape 必须用公式严格推导**，禁止采样 gradOutput 形状再"凑"input 形状（这是 ascendc-st-design 通用流程下卷积算子的常见错误）。
5. **必须按限制条件锁定**：限制条件中明确指定的因子取值，必须严格落到 02_test_factors.yaml 的 `.value` / `.dtype`；未提及的因子保留模板默认值。**禁止在未与用户确认的情况下擅自给出"默认全量"用例**。

---

## 步骤详解

### 步骤 1

参见上文「## 步骤 1：aclnn 文档收集 + 限制条件收集 + 参数清洗」节。

### 步骤 2：拷贝并按限制条件适配 02_test_factors.yaml

```bash
cp {SKILL_DIR}/templates/02_test_factors.yaml.template \
   {OPS_DIR}/tests/st/design/02_test_factors.yaml
```

**必须替换的占位符**：
| 占位符 | 替换内容 | 示例 |
|--------|---------|------|
| `{ACLNN_NAME}` | 算子接口名 | `aclnnConvolutionBackward` |
| `{OUTPUT_MASK_VALUES}` | outputMask.value 列表，按限制条件填写。**注意**：生成器对嵌套列表会独立采样，必须配合 04_constraints.py 中的 `solve_outputMask_value()` 使用，否则会产生非法组合 | 默认 6 种有效组合（模板已内置 `@solves` 约束排除 `[F,F,F]` 和 `[F,F,T]`） |
| `{TRANSPOSED_VALUES}` | transposed.value 列表，按限制条件填写 | `[false]` 或 `[false, true]` |
| `{DTYPE_LIST}` | 三个 tensor 的 dtype 列表，按限制条件填写 | `[float32, float16, bfloat16]` |
| `{CUBE_MATH_TYPE}` | cubeMathType.value 列表，按限制条件填写 | `[1, 2]`（A2 约束下 0/3 在 FP32 输入时不支持） |

**适配规则**：

- 限制条件中**明确指定**的因子：严格按指定值替换占位符或修改 yaml（如 `_kD.value: [1, 3]` → `_kD.value: [3]`、`dtype: [float32, float16, bfloat16]` → `dtype: [float16]`）
- 限制条件中**未提及**的因子：保留模板默认值

**因子规模调节提示**：
- `_N`、`_Cin_per_group`、`_Cout_per_group` 默认 `[1,4]` 区间，扩大可提升 L1 多样性但增加生成时间
- 空间维度 `_Din/_Hin/_Win` 默认 `[5,16]`，下界 5 是为保证 kD=3,dD=2,pD=0 时公式一仍可满足

### 步骤 3：拷贝 03/04

```bash
cp {SKILL_DIR}/templates/03_scenario_enumeration.md.template \
   {OPS_DIR}/tests/st/design/03_scenario_enumeration.md
cp {SKILL_DIR}/templates/04_constraints.py.template \
   {OPS_DIR}/tests/st/design/04_constraints.py
```

模板已包含 18 条卷积反向约束的完整实现，**默认情况下无需修改 .py**。仅当限制条件触发下列偏差时需要修改：
- 算子的 dtype 一致性规则与「全 4 个张量 dtype 都一致」不同
- transposed=true 启用：需要让 `solve_outputPadding_value` 按 `[0, stride[i])` 范围采样
- outputMask 不同组合：模板已内置 `solve_outputMask_value()` 默认 6 种有效组合（排除 `[F,F,F]` 和 `[F,F,T]`）；若限制条件需要其他子集，修改 `_VALID_OUTPUT_MASKS` 列表即可
- 限制条件新增了一类约束（如"dilation>1 时公式一更严"）：需要添加对应的 `@solves` 函数或加严 `assert`

**场景剪裁**：如果限制条件让某些子场景不再适用，在 `03_scenario_enumeration.md` 中**整行删除**对应子场景（不要只标注"不覆盖"，会让 L0 场景覆盖校验误判）。

### 步骤 4：校验与生成

**阶段 A 校验**（必须通过，遵守 ascendc-st-design §4.1 判定规则）：

```bash
python {ASCENDC_ST_DESIGN}/scripts/generate_factor_values.py \
    {OPS_DIR}/tests/st/design/02_test_factors.yaml \
    --constraints {OPS_DIR}/tests/st/design/04_constraints.py \
    --validate \
    --topology-out {OPS_DIR}/tests/st/design/05_topology.md \
    --sample-size 100 --seed 42
```

通过标准：
- 全部因子满足率 100%（OK）
- NaN 丢弃率 < 10%
- 无 [CONTRACT] 告警

**阶段 B 生成**（5 分钟超时 timeout=300000）：

```bash
# L0
python {ASCENDC_ST_DESIGN}/scripts/generate_test_cases.py \
    {OPS_DIR}/tests/st/design/02_test_factors.yaml \
    {OPS_DIR}/tests/st/testcases/ \
    --level L0 \
    --constraints {OPS_DIR}/tests/st/design/04_constraints.py \
    --scenarios {OPS_DIR}/tests/st/design/03_scenario_enumeration.md \
    --seed 42

# L1
python {ASCENDC_ST_DESIGN}/scripts/generate_test_cases.py \
    {OPS_DIR}/tests/st/design/02_test_factors.yaml \
    {OPS_DIR}/tests/st/testcases/ \
    --level L1 \
    --constraints {OPS_DIR}/tests/st/design/04_constraints.py \
    --scenarios {OPS_DIR}/tests/st/design/03_scenario_enumeration.md \
    --target-count 500 --seed 42

# L2
python {ASCENDC_ST_DESIGN}/scripts/generate_test_cases.py \
    {OPS_DIR}/tests/st/design/02_test_factors.yaml \
    {OPS_DIR}/tests/st/testcases/ \
    --level L2 \
    --constraints {OPS_DIR}/tests/st/design/04_constraints.py \
    --scenarios {OPS_DIR}/tests/st/design/03_scenario_enumeration.md \
    --seed 42
```

**L1 达标判据**：实际条数应在限制条件圈定的组合空间所能支撑的合理范围内。
- 若限制条件取值面较宽（如多 dtype × 多 groups × 多 shape）：实际条数 ≥ 475（target_count=500，丢弃率 ≤ 5%）。不达标按 ascendc-st-design §4.3 触发回退-修复循环。
- 若限制条件锁得很死（如只 1 个 dtype + 1 个 groups + 单 kernel）：实际条数 < 475 属正常，但要确保**每一个限制条件指定的取值都至少出现在一条 L0 用例中**（用 grep 抽查）。

**L1 不达标常见根因**（卷积反向专属）：
| 症状 | 根因 | 修复 |
|------|------|------|
| L1 < 50 | 离散因子不足，组合空间太小 | 把 `_kD/_kH/_kW`、`_sD/_sH/_sW` 从 `value_range` 改为 `value: [1, 3]` 等离散值 |
| 公式一 assert 大量触发 | `_Din/_Hin/_Win` 下界过小 | 调高下界至 5 或 7 |
| dtype 推导失败 | 04_constraints.py 中 dtype 函数 sources 不全 | 补全 dtype 一致性 @solves |
| groups 不整除报错 | input.shape 没经 _Cin_per_group * _groups 推导 | 检查 solve_input_shape 是否正确使用 _groups |

### 步骤 5：xlsx 模板转换

本技能自带 `scripts/convert_to_xlsx_template.py`，修复了官方 `format_conversionpy_ttktoaclnn.py` 的以下 bug：
- attr 含逗号的列表值被截断为 `[1`
- output_mask 未被强制锁定
- 输出列名带 `.1/.2` 后缀（pandas 重名后缀）
- output_tensor_format 拼写为 `output_tensor_formate`（模板原拼写错误，已对齐）

```bash
python {SKILL_DIR}/scripts/convert_to_xlsx_template.py \
    --testcases-dir {OPS_DIR}/tests/st/testcases/ \
    --aclnn-name aclnnConvolutionBackward \
    --output {OPS_DIR}/tests/st/testcases/aclnnConvolutionBackward_3D.xlsx \
    --bin-dir /npu/traindata/aclnnConvolutionBackward/Conv3DBackward \
    --force-output-mask "False,True,False"
```

**参数说明**：
- `--force-output-mask`：可选，强制覆盖所有用例的 output_mask（按限制条件设置）。不传则保留 CSV 中的原值
- `--bin-dir`：写入 xlsx 的 bin_dir 列
- 输出 xlsx 含 3 个 sheet（L0/L1/L2），每 sheet 54 列严格匹配标准模板（red_range、output_tensor_range 默认为空）

### 步骤 6：测试设计结果总结

在 `{OPS_DIR}/tests/st/SUMMARY.md` 记录：
1. 本次限制条件清单（哪些因子被限制、限制到什么值、来源是 需求/PR/代码仓/手动输入 中哪一项或几项）
2. 各设计文件路径与字节数
3. 阶段 A 校验最终指标（满足率、丢弃率）
4. L0/L1/L2 实际条数
5. xlsx 路径与抽样验证（任选 1 条 L0 用例展示形状互洽性核验：`Dout = _conv_out(Din, pD, dD, kD, sD)` 的实际值）
6. 如触发过 §4.3 回退，列出每轮修复的根因
7. 抽查："限制条件中每一个明确指定的取值是否都至少出现在一条 L0 用例中"（用 grep）

---

## 与 ascendc-st-design 的关系

本技能 **不重复实现** 求解引擎、用例生成器、约束校验器，而是：
- 复用 `ascendc-st-design/scripts/generate_factor_values.py` 与 `generate_test_cases.py`
- 复用 `ascendc-st-design/references/` 全部规范文档
- 仅新增：3D 卷积反向专属的 yaml/scenarios/constraints 模板 + 修复版 xlsx 转换器

如果你正在实现的算子不是 3D 卷积反向，请使用 ascendc-st-design 通用流程。

---

## 已知限制

- **仅 3D**：1D（NCL）和 2D（NCHW）需独立模板（未来可扩展）
- **transposed=false 为主**：模板默认 transposed=false 且 outputPadding=[0,0,0]，开启 transposed=true 需手动改 04_constraints.py 中 `solve_outputPadding_value`
- **L0 用例数较少**：本场景下 L0 由 离散因子覆盖目标决定（约 9~20 条），属正常现象，不是缺陷
