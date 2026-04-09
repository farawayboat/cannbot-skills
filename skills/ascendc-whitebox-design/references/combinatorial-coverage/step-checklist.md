# 主 agent 自检清单

> 各 Step 完成后，主 agent **必须**逐项确认以下检查项，全部通过后才可进入下一个 Step。
> 发现问题就修，修完再确认。

---

## Step 0：输入收集

| # | 自检项 | 验证方式 |
|---|--------|---------|
| 1 | 算子名称已确认（必选项） | 主 agent 确认 |
| 2 | 描述文档已定位（aclnn md），且包含输入/输出/约束必要信息 | 读取文档确认三项必要信息齐全 |
| 3 | 文档查找策略合规：严格匹配算子名，排除带额外前缀/后缀的变体 | 搜索结果目录名等于 snake_case 算子名 |
| 4 | 目标平台已确认（默认 ascend950） | 主 agent 确认 |
| 5 | 用例数上限已确认（默认 2000） | 主 agent 确认 |
| 6 | 所有信息一次性问完并展示完整参数声明，用户已确认 | 主 agent 确认 |

---

## Step 1：参数定义

| # | 自检项 | 验证方式 |
|---|--------|---------|
| 1 | 参数完整性：s1 包含 def.cpp 中所有 INPUT/OUTPUT/ATTR（包括 aclnn 未暴露的参数） | 对比 def.cpp 注册的参数名与 s1 `parameters[].name` |
| 2 | dtype 正确性：每个参数的 dtype 列表与目标平台的 aicoreConfig 匹配（含降级回退规则） | 对比 s1 `dtype_with_ranges[].dtype` 与 def.cpp 中目标平台对应的配置列 |
| 3 | 列向量对齐：同一位置各参数 dtype 构成合法组合（def.cpp 多列配置按列对齐提取） | 检查 s1 中各参数的 dtype 数组长度一致，或确认 dtype 独立提取时有组合约束说明 |
| 4 | Attribute 子类型正确：枚举属性 `is_enum: true` + 候选值列表；范围属性 `is_enum: false` + `value_range` | grep s1 YAML 中 `is_enum` 字段值与结构一致性 |
| 5 | `validate_param_def.py` 校验通过（退出码 0，无 ERROR） | 执行脚本检查输出 |
| 6 | 约束信息已收集：aclnn md 中的参数间约束信息已提取并记录，供 Step 2 使用 | 主 agent 确认（无遗漏的 shape/dtype/exist 约束） |
| 7 | 产出物已写入输出目录（`s1_参数定义.yaml`） | 文件存在性检查 |

---

## Step 2：约束定义

| # | 自检项 | 验证方式 |
|---|--------|---------|
| 1 | Step 2.1 隐式约束脚本通过自检（self_check 通过），无 warnings | 脚本输出包含"自检通过"且无 WARN |
| 2 | 子 agent prompt 是否为 S2 模板**原文**替换占位符后的完整内容，未经过转述/摘要 | 主 agent 确认 |
| 3 | 替换后的 prompt 中 `{xxx}` 占位符是否已全部替换，无残留 | grep prompt 原文 |
| 4 | 子 agent 返回的显式约束中，每条 C-SHAPE-* calculate 是否有对应 C-DIM-* | 统计 C-SHAPE calculate 数 vs C-DIM 数 |
| 5 | 子 agent 返回的约束 sources/target 全部引用 s2 factors 中已定义的 key | `validate_constraints.py` 自动检查 |
| 6 | 无自环约束（source == target 且 `implicit` 不为 true） | `validate_constraints.py` 自动检查（环检测） |
| 7 | DAG 无环（所有约束不构成循环依赖） | `validate_constraints.py` 自动检查（环检测） |
| 8 | is_valid() 规则文档已保存到输出目录 | 文件存在性检查 |
| 9 | `validate_constraints.py` 校验通过（退出码 0） | 执行脚本检查输出 |
| 10 | 产出物 `s2_约束定义.yaml` 已写入输出目录 | 文件存在性检查 |

---

## Step 3：拓扑图构建

| # | 自检项 | 验证方式 |
|---|--------|---------|
| 1 | `build_topology.py` 执行成功，输出因子数、约束数、最大层级 | 脚本输出正常 |
| 2 | `validate_topology.py` 4 项检查全部 PASS（s3 因子字段 + 层级一致性 + 覆盖完整性 + 采样配置） | 脚本输出包含"校验通过" |
| 3 | s3 中 `max_cases` 值与用户指定一致（Step 0 的用例数上限） | grep s3 中 `max_cases` 值 |
| 4 | 产出物 `s3_参数关系拓扑图.yaml` 已写入输出目录 | 文件存在性检查 |

---

## Step 4：用例生成脚本编写

| # | 自检项 | 验证方式 |
|---|--------|---------|
| 1 | prompt 是否为 S4 模板**原文**替换占位符后的完整内容，未经过转述/摘要 | 主 agent 确认 |
| 2 | 替换后的 prompt 中 `{xxx}` 占位符是否已全部替换，无残留 | grep prompt 原文 |
| 3 | `py_compile` gen 脚本通过（退出码 0） | 执行命令检查 |
| 4 | gen 脚本执行成功生成 `cases.json`（退出码 0，文件存在） | 执行命令 + 文件存在性检查 |
| 5 | `cases.json` 中每个 Tensor 输入参数都包含 `value_range` 字段 | python 检查 cases.json |
| 6 | `cases.json` 中每个 case 包含唯一 `case_id` 字段（`"case_0"` 格式顺序编号） | python 检查 cases.json |
| 7 | `cases.json` 用例数 <= `max_cases` | python 检查 `len(cases)` |
| 7.1 | `cases.json` 中所有 shape 的总元素数 ≤ 1,000,000（无超过 1M 的 tensor） | python 检查 cases.json 中每个 shape 的元素数 |
| 8 | LEVEL_0_FACTORS 从 s3 动态提取（脚本中包含 `yaml.safe_load` 读取 s3） | grep gen 脚本 |
| 9 | 产出物 `gen_{operator}_cases.py` 和 `cases.json` 已写入输出目录 | 文件存在性检查 |

---

## Step 5：pytest 脚本编写

| # | 自检项 | 验证方式 |
|---|--------|---------|
| 1 | prompt 是否为 S5 模板**原文**替换占位符后的完整内容，未经过转述/摘要 | 主 agent 确认 |
| 2 | 替换后的 prompt 中 `{xxx}` 占位符是否已全部替换，无残留 | grep prompt 原文 |
| 3 | `py_compile` pytest 脚本通过（退出码 0）【闸门 1】 | 执行命令检查 |
| 4 | `pytest --collect-only` 能成功收集用例（退出码 0）【闸门 1】 | 执行命令检查 |
| 5 | 收集到的测试类恰好 4 个（Basic/Precision/PrecisionNpu/Debug） | grep `--collect-only` 输出中 `<Class` 行 |
| 6 | 测试方法名与 S5 模板一致（`test_basic`/`test_precision`/`test_precision_npu`/`test_debug`） | grep `--collect-only` 输出中 `<Function` 行 |
| 7 | Debug 类收集数恰好为 3（通过 `pytest_generate_tests` 类名判断注入，非 fixture skip） | grep `--collect-only` 输出统计 |
| 8 | 非 Debug 类各收集数 = `len(cases.json)` | grep `--collect-only` 输出统计 |
| 9 | `_make_torch_data` 签名为 `(shape, seed=42)`，内部使用 `torch.randn` + `dtype=torch.float64` | grep pytest 脚本 |
| 10 | golden reference 输入转 golden_dtype（fp16/bf16/fp32 输入用 float32 计算，模拟 NPU 内部精度），输出 dtype 由调用方从 case 声明显式传入 | grep pytest 脚本 |
| 11 | golden reference 和 NPU 结果在相同 dtype 下直接比对（不额外转 float64） | grep pytest 脚本 |
| 12 | `test_basic` 为单个方法（非多个拆分方法） | grep pytest 脚本中 `def test_basic` 数量 |
| 13 | `pytest_generate_tests` 通过类名判断 Debug 类（`metafunc.cls.__name__`），不使用 autouse fixture skip | grep pytest 脚本 |
| 14 | 需要标识用例的地方（parametrize ids、调试输出、失败信息等）均引用 `case["case_id"]` 字段 | grep pytest 脚本 |
| 15 | `_compare_tensor` 辅助函数存在，返回 `True` 或描述字符串（非直接 assert） | grep pytest 脚本 |
| 16 | 产出物 `test_{operator}.py` 已写入输出目录 | 文件存在性检查 |
| 17a | PrecisionNpu **全量执行**（非单条）：pytest 输出中 PrecisionNpu 用例总数 = `len(cases.json)`【闸门 2】 | 检查 pytest 输出统计行 |
| 17b | 子 agent 返回结果包含 **PrecisionNpu Execution Summary** 汇总表（格式含 Total/PASSED/XFAIL/FAILED/SKIPPED 列）【闸门 3】 | 检查子 agent 返回文本 |
| 17c | 汇总表中 Total 数与 PrecisionNpu 收集数一致（交叉验证） | 比对汇总表 Total 与 `--collect-only` 统计 |
| 17d | 失败用例分类记录：XFAIL 记录 case id + diff 信息，FAILED 记录 case id + 错误类型 | 检查子 agent 返回文本 |

---

## Step 6：多类别覆盖率校验

| # | 自检项 | 验证方式 |
|---|--------|---------|
| 1 | prompt 是否为 S6 模板**原文**替换占位符后的完整内容 | 主 agent 确认 |
| 2 | 替换后的 prompt 中 `{xxx}` 占位符是否已全部替换，无残留 | grep prompt 原文 |
| 3 | cases_tool.py 5 个基础子命令均正常 | 逐一执行 summary/show/filter/diff/stats |
| 4 | 报告中包含 Context 定义段：声明了 L0 参数枚举、context 锚点（含排序说明）、自由因子、被锁因子 | 读取报告确认 |
| 5 | A 类：context 分组表完整（覆盖所有 context 组合），M_A/N_A 数值可由 filter 结果交叉验证 | 主 agent 抽查 2-3 个 context |
| 6 | B 类：值域类别统计表完整（覆盖所有 param×dtype），类别分类正确（positive/negative/cross_zero/zero/point/inf/neg_inf/nan） | 主 agent 抽查 1-2 个 param×dtype |
| 7 | C 类：Shape 规模统计表完整（覆盖所有 context），S/M/L 分类正确（S<1000, M<100000, L>100000） | 主 agent 抽查 2-3 个 context |
| 8 | 综合判定正确：A≥95% PASS, B≥80% PASS, C≥80% PASS，全 PASS 才 ALL PASS | 读取报告确认 |
| 9 | FAIL 类别已列出具体缺失项（A: 缺失组合, B: 缺失类别, C: 缺失规模） | 读取报告确认 |
| 10 | 产出物 `s6_覆盖率报告.md` 已写入算子结果目录 | 文件存在性检查 |
