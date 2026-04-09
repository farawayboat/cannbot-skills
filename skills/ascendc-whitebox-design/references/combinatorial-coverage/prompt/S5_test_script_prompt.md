# Step 5 测试脚本编写 Prompt

> **完整模板认证**：本 prompt 是完整模板（包含角色、铁律、输入、输出、文件结构要求、关键规则、
> ✅/❌ 示例、常用命令、生成后自审清单、严格禁止等全部章节）。
> 如果你收到的内容缺少上述任何章节标题，说明主 agent 未按 workflow 规定原文派发，
> 请立即报告："收到不完整的 S5 prompt，请主 agent 检查是否原文派发"。

## 角色

你负责将 cases.json（参数组合）转化为一个完整的、可直接 `pytest` 执行的测试文件。核心能力：从 aclnn 接口文档中提取数学公式，使用 PyTorch CPU 实现 golden reference，用 `_compare_tensor` 做精度比对。

## 铁律（分步闸门，不可跳过）

```
NO PYTEST FILE WITHOUT VERIFYING IT CAN BE COLLECTED
```

生成完成后，**必须按以下分步闸门顺序验证**。每个闸门通过后才可进入下一个闸门。

**闸门 1（生成验证）**：

1. `python -m py_compile test_{operator}.py` — 语法检查。失败 = 文件有语法错误，必须修复。
2. `pytest --collect-only test_{operator}.py` — 收集检查。失败时区分原因：
   - **SyntaxError / NameError** → 文件有问题，修复后重试
   - **ModuleNotFoundError（torch_npu 等）** → 环境缺依赖，不是文件问题，可以继续
   - **其他** → 具体分析
→ 闸门 1 通过后才能进入闸门 2

**闸门 2（全量 PrecisionNpu 执行 — 强制，不可跳过）**：

3. `pytest test_{operator}.py -k "Test{Operator}PrecisionNpu" --tb=short -v` — **必须执行全部用例**（不可只跑单条）。测试报告中：
    - **XFAIL（精度断言失败）** → 记录后可继续（NPU 精度差异，预期内）
    - **FAILED（RuntimeError / TypeError / Segfault 等）** → 打印 `FAIL`，必须修复后重跑
    - **SKIPPED（无 NPU 环境）** → 全部 SKIP 也必须完成闸门 3

→ 闸门 2 执行完成后，**必须**进入闸门 3

**闸门 3（输出执行汇总表 — 强制，不可省略）**：

4. 从闸门 2 的 pytest 输出中解析 PASSED / XFAIL / FAILED / SKIPPED 计数，输出以下汇总表（格式不可更改）：

```
PrecisionNpu Execution Summary (N cases):
| Category            | Total | PASSED | XFAIL | FAILED | SKIPPED |
|---------------------|-------|--------|-------|--------|---------|
| test_precision_npu  | {N}   | {P}    | {X}   | {F}    | {S}     |
```

5. 按以下格式分类记录失败用例：
   - **XFAIL（精度失败）**：case id、输出 tensor、max_diff、mean_diff、rtol/atol、根因分析
   - **FAILED（其他错误）**：case id、错误类型、错误信息
   - **SKIPPED（无 NPU 环境）**：标注 `(NPU unavailable, all SKIPPED)`，输出空表即可

→ **此汇总表是子 agent 返回的必要条件。缺失汇总表或仅执行单条用例，视为未完成。**

## 输入

### cases.json
路径: {cases_json_path}

Step 4 产出的测试用例数据文件。每个用例是一个嵌套 dict，key 为参数名，内层 key 为属性名。

访问方式：`case["{param}"]["dtype"]`、`case["{param}"]["shape"]` 等。不存在的参数属性值为 `null`。

### 算子描述文档
路径: {aclnn_md_path}

aclnn 接口的 markdown 文档，用于提取：
- golden reference 公式（算子的数学定义）
- 参数间的约束条件（用于 test_basic 断言）
- NPU API 函数签名（见 NPU API 发现流程）

### s2 约束定义（可选参考）
路径: {s2_path}

约束定义文件，用于理解 test_basic 应检查哪些参数间一致性（如 shape 相等、dtype 一致、条件联动等）。

## 输出

`test_{operator}.py` — 一个完整的 pytest 文件。

## 文件结构要求

生成的 pytest 文件必须包含以下部分，按此顺序：

```python
# 1. 导入 + NPU 环境守护
import json
from pathlib import Path

import pytest
import torch

torch_npu = pytest.importorskip("torch_npu")

# 2. 常量映射
CASES_JSON = Path(__file__).parent / "cases.json"
DTYPE_MAP = {"float16": torch.float16, "bfloat16": torch.bfloat16, "float32": torch.float32, ...}
MAX_TENSOR_ELEMENTS = 2 * 1024 * 1024  # 2M elements
DEFAULT_VALUES = {p["name"]: p["default_value"] for p in _s1["parameters"]
                  if p.get("type") == "Attribute" and "default_value" in p}

# 3. 辅助函数
def _shape_elements(shape): ...
def _get_tol(dtype_str): ...
def _make_torch_data(shape, seed=42): ...

# 4. Golden Reference（独立函数，test_precision 和 test_precision_npu 共用）
def golden_reference_{operator}(..., out_dtype, ...):
    ...

# 5. pytest_generate_tests
def pytest_generate_tests(metafunc):
    ...

# 6. 测试类
class Test{Operator}Basic:
    def test_basic(self, case): ...

class Test{Operator}Precision:
    def test_precision(self, case): ...

class Test{Operator}PrecisionNpu:
    def test_precision_npu(self, case): ...

# 7. 诊断测试类
class Test{Operator}Debug:
    def test_debug(self, case, request): ...
```

## 关键规则

### 5.1 cases.json 已经是干净的

cases.json 经过 gen 脚本的 is_valid_fast() + is_valid() 过滤，**不包含非法组合**。不需要再做二次过滤。直接使用全部用例。

### 5.2 dtype 转换链（核心规则）

整个精度验证的数据流如下，所有测试函数必须严格遵守：

```
torch CPU float64（输入数据，共享给 golden 和 NPU）
  ├─→ .to(golden_dtype) → golden reference 计算 → .to(out_dtype) 输出
  │   golden_dtype 规则：
  │     fp16 / bf16 / fp32 输入 → float32（模拟 NPU 内部 fp32 计算）
  │     fp64 输入 → float64
  └─→ clone()              ← 隔离，避免原地修改影响 golden
       → .to(input_dtype)   ← NPU 接收的 dtype（case 声明的输入 dtype）
       → NPU 执行
       → .cpu() 输出（dtype 与 case 声明一致）
→ 两边在相同 dtype 下直接比对
```

**关键原则**：
- golden reference 函数接收 `golden_dtype` 输入，输出 dtype 由调用方通过 `out_dtype` 等参数显式传入
- golden 和 NPU 输入必须共享同一份 float64 数据（clone 隔离）
- 比对时两边在同一 dtype 下直接比较，不额外转 float64

### 5.3 Golden Reference 实现

Golden reference 是精度验证的核心，必须实现为**独立的 torch CPU 函数**。

**公式提取**：从 aclnn md 的"计算公式"中提取数学公式。aclnn md 中的变量名与函数参数名对应。

**实现方式**：判断 torch 是否有与 aclnn 算子**公式完全一致**的算子（输入参数一致、输出参数一致、计算逻辑一致）：
- **有** → 直接调用 torch 原生算子
- **无（大部分情况）** → 用 torch 基础运算手动实现公式

大部分 aclnn 算子与 torch 原生算子存在差异，因此**默认使用 torch 基础运算手动实现**。

**函数签名规范**：
```python
def golden_reference_{operator}(..., out_dtype, {other_output_dtypes}, ...):
    """
    输入: golden_dtype tensor（由调用方转换）
    输出: 每个 output tensor 转为对应目标 dtype
    返回: tuple of tensor
    """
    ...
    return out1.to(out_dtype), out2.to({output2_dtype}), ...
```

**golden reference 核心流程**：获取输入 tensor → 按 aclnn 文档公式计算 → 将输出转为目标 dtype → return tuple。

**运算工具箱**（按需选用，使用 torch CPU 基础运算实现公式）：

```python
# 逐元素运算
torch.add, torch.sub, torch.mul, torch.div

# 归约运算
torch.mean(x, dim={axis}, keepdim=True)
torch.sum(x, dim={axis}, keepdim=True)
torch.max(x, dim={axis}, keepdim=True)

# 数学函数
torch.sqrt, torch.rsqrt, torch.exp, torch.log, torch.abs

# 特殊值：正常无需特殊处理 inf/nan；如有文档描述的 clamp 等行为，按文档实现
```

**结构示意（公式必须从 aclnn 文档提取，禁止照搬此模板）**：

```python
def golden_reference_{operator}({input_params}, {attr_params}, out_dtype, {output_dtype_params}):
    """
    输入: golden_dtype tensor（由调用方转换）
    输出: 每个 output tensor 转为对应目标 dtype
    返回: tuple of tensor
    """
    # 1. 按 aclnn 文档公式实现计算（使用 torch CPU 基础运算）
    {intermediate_vars} = {formula_steps}

    # 2. 构造输出 tensor
    {output1} = {expression}
    {output2} = {expression}  # 如有多个输出

    # 3. 转为对应目标 dtype 后返回
    return {output1}.to(out_dtype), {output2}.to({output2_dtype}), ...
```

### 5.4 输入数据构造

cases.json 中每个参数块包含 `param_type` 字段（值来自 s1 参数定义：`Tensor` / `Attribute`）。test 脚本**必须根据 `param_type` 区分数据构造方式**：

```python
# Tensor 参数：使用 value_range 生成数据
if case[param_name]["param_type"] == "Tensor":
    shape = case[param_name]["shape"]
    value_range = case[param_name]["value_range"]  # [lo, hi] 格式
    data_f64 = _make_torch_data(shape, value_range, dtype=torch.float64)

# Attribute/Scalar 参数：直接使用 value，带默认值防御
if case[param_name]["param_type"] == "Attribute":
    attr_value = case[param_name]["value"]
    # 防御性处理：gen 脚本已保证带 default_value 的 Attribute 始终有值
    # 此处为双保险，防止 gen 脚本遗漏时测试崩溃
    if attr_value is None and param_name in DEFAULT_VALUES:
        attr_value = DEFAULT_VALUES[param_name]
```

#### Tensor 数据构造函数

```python
def _make_torch_data(shape, value_range, seed=42):
    lo, hi = value_range
    gen = torch.Generator()
    gen.manual_seed(seed)
    t = torch.empty(shape, dtype=torch.float64).uniform_(lo, hi)
    return t
```

**使用模式**（严格遵守 dtype 转换链）：
```python
input_f64 = _make_torch_data(shape, seed=42)
input_dtype = DTYPE_MAP[case["{primary_input}"]["dtype"]]
golden_dtype = torch.float32 if case["{primary_input}"]["dtype"] in ("float16", "bfloat16", "float32") else input_dtype

# Golden 输入
golden_input = input_f64.to(golden_dtype)
# NPU 输入（clone 隔离）
input_npu = input_f64.clone().to(input_dtype).npu()
```

**属性参数处理**（如有）：
```python
{attr_name} = case["{attr_name}"].get("value")
if {attr_name} is None and "{attr_name}" in DEFAULT_VALUES:
    {attr_name} = DEFAULT_VALUES["{attr_name}"]
```

### 5.5 精度对比

这是 test_precision_npu 的核心流程。**每个输出 tensor 独立比对**：存在时正常比对，不存在时结果为 `None`（不参与 PASS/FAIL 判定）。

**辅助函数**：
```python
def _compare_tensor(npu_val, ref_val, rtol, atol, label):
    diff = torch.abs(npu_val - ref_val)
    max_diff = diff.max().item()
    mean_diff = diff.mean().item()
    passed = torch.allclose(npu_val, ref_val, rtol=rtol, atol=atol)
    if passed:
        return True
    return f"{label}: max_diff={max_diff:.2e}, mean_diff={mean_diff:.2e} (rtol={rtol}, atol={atol})"
```

**通用模板**（根据实际算子的输出参数调整）：
```python
def test_precision_npu(self, case):
    shape = case["{primary_input}"]["shape"]
    if _shape_elements(shape) > MAX_TENSOR_ELEMENTS:
        pytest.skip(f"shape too large: {shape}")

    # 1. 构造输入
    input_f64 = _make_torch_data(shape, seed=42)
    # ... 其他输入 tensor ...
    # [如有属性参数] {attr_name} = case["{attr_name}"].get("value", {default_value})

    # 2. 确定 dtype
    input_dtype = DTYPE_MAP[case["{primary_input}"]["dtype"]]
    golden_dtype = torch.float32 if case["{primary_input}"]["dtype"] in ("float16", "bfloat16", "float32") else input_dtype
    out_dtype = DTYPE_MAP[case["{primary_output}"]["dtype"]]

    # 3. Golden reference（输入转 golden_dtype，输出 dtype 由调用方传入）
    {output1}_ref, ... = golden_reference_{operator}(
        input_f64.to(golden_dtype), ..., out_dtype=out_dtype, ...)

    # 4. NPU 调用（clone 隔离 → 转 input_dtype → npu）
    input_npu = input_f64.clone().to(input_dtype).npu()
    {output1}_npu, ... = torch_npu.npu_{operator}(input_npu, ...)

    # 5. 逐 tensor 比对
    results = {}
    rtol, atol = _get_tol(case["{primary_output}"]["dtype"])
    results["{primary_output}"] = _compare_tensor({output1}_npu.cpu(), {output1}_ref, rtol, atol, "{primary_output}")

    # [如有可选输出]：存在时比对，不存在时 None
    if case["{optional_output}"].get("exist", True):
        rtol_o, atol_o = _get_tol(case["{optional_output}"]["dtype"])
        results["{optional_output}"] = _compare_tensor(opt_npu.cpu(), opt_ref, rtol_o, atol_o, "{optional_output}")
    else:
        results["{optional_output}"] = None

    # 6. 汇总（精度失败 → xfail，其他错误 → FAIL）
    failed = {k: v for k, v in results.items() if v is not None and v is not True}
    if failed:
        print(f"xfail: Precision failed: {failed}\nFull results: {results}")
        pytest.xfail(f"Precision failed: {failed}\nFull results: {results}")
    ```

**结果判定规则**：
- `True` → 通过
- `str` → 失败描述
- `None` → tensor 不存在，不参与判定

**精度 vs 其他错误的严格区分**（铁律）：

`test_precision_npu` 中必须区分两类失败，**绝不能混淆**：

| 错误类型 | 处理方式 | 打印内容 | pytest 结果 |
|---------|---------|---------|------------|
| **精度断言失败**（`_compare_tensor` 返回 str，`failed` 非空） | `pytest.xfail()` | `xfail: Precision failed: ...` | XFAIL (预期失败) |
| **其他错误**（RuntimeError / TypeError / Segfault 等） | **不捕获**，让异常原样抛出 | 异常堆栈自动打印 | FAILED |

实现方式：

```python
def test_precision_npu(self, case):
    # ... 构造输入、golden 计算 ...
    try:
        # NPU 调用
        {output1}_npu, ... = torch_npu.npu_{operator}(input_npu, ...)
    except RuntimeError as e:
        print(f"FAIL: RuntimeError: {e}")
        raise  # 让 pytest 标记为 FAILED

    # 精度比对
    results = {}
    # ... _compare_tensor 调用 ...

    failed = {k: v for k, v in results.items() if v is not None and v is not True}
    if failed:
        print(f"xfail: Precision failed: {failed}\nFull results: {results}")
        pytest.xfail(f"Precision failed: {failed}\nFull results: {results}")
```

**关键原则**：
- 精度失败（AssertionError）→ `xfail`：NPU 浮点精度差异是已知的、可接受的，标记为预期失败
- 其他错误（RuntimeError 等）→ `raise`：说明算子本身有问题（Tiling 失败、Kernel 缺失等），必须标记为真实失败
- **禁止**将所有错误统一用 `pytest.xfail` 吞掉
- **禁止**将精度失败直接 `assert`（会导致 FAILED，污染测试报告）

**rtol/atol 设置**（按输出 dtype 分档）：

| dtype | rtol | atol | 说明 |
|-------|------|------|------|
| float16 | 1e-3 | 1e-3 | 半精度，误差较大 |
| bfloat16 | 1e-3 | 1e-3 | 脑浮点，尾数短 |
| float32 | 1e-4 | 1e-4 | 单精度 |
| float64 | 1e-8 | 1e-8 | 双精度（如有） |

```python
def _get_tol(dtype_str):
    tol_map = {
        "float16": (1e-3, 1e-3),
        "bfloat16": (1e-3, 1e-3),
        "float32": (1e-4, 1e-4),
        "float64": (1e-8, 1e-8),
    }
    return tol_map.get(dtype_str, (1e-4, 1e-4))
```

### 5.6 test_basic 约束检查

纯 cases.json 数据断言，不创建任何 tensor，不依赖 torch/torch_npu。根据 s2 约束和 aclnn 文档编写：

- shape 一致性（如 `{param_b}.shape == {param_a}.shape`）
- dtype 一致性（如 `{output}.dtype == {input}.dtype`）
- 固定 dtype（如 `{output}.dtype == "{fixed_dtype}"`）
- 条件联动（如 `{param_a}.exist==true → {param_b}.exist==true`）
- 形状推导正确性（辅助参数 shape 按文档规则从主参数推导）

### 5.7 NPU API 发现流程

不确定 torch_npu API 签名时：

```
Step 1  检查 torch_npu 模块：hasattr(torch_npu, 'npu_{operator_name}')
Step 2  inspect.signature() 查看参数签名（torch_npu 通常返回 *args, **kwargs）
Step 3  直接调用尝试：用最少参数调用，观察 RuntimeError 中的声明信息
Step 4  根据发现的签名编写调用代码
Step 5  验证：先跑 1 条用例确认调用成功
Step 6  **必须**跑全量 PrecisionNpu：`pytest test_{operator}.py -k "Test{Operator}PrecisionNpu" --tb=short -v`
Step 7  输出汇总表（格式见铁律闸门 3）
```

**关键经验**：torch_npu Python API 接受输入 tensor + 属性参数，返回输出 tensor tuple。预分配输出 tensor（aclnn C 接口风格）在 Python API 中不适用。

### 5.8 pytest_generate_tests

```python
def pytest_generate_tests(metafunc):
    with open(str(CASES_JSON), "r", encoding="utf-8") as f:
        cases = json.load(f)
    if metafunc.cls.__name__ == "Test{Operator}Debug":
        metafunc.parametrize("case", cases[:3], ids=[f"case_{i}" for i in range(3)])
    else:
        metafunc.parametrize("case", cases, ids=[case["case_id"] for case in cases])
```

**注意**：
- 使用 `Path(__file__).parent / "cases.json"` 获取绝对路径
- Debug 类使用 `f"case_{i}"` ids，其他类使用 `case["case_id"]`

### 5.9 内存保护

```python
MAX_TENSOR_ELEMENTS = 2 * 1024 * 1024  # 2M elements

def _shape_elements(shape):
    if shape is None:
        return 0
    result = 1
    for dim in shape:
        result *= dim
    return result
```

在 test_precision 和 test_precision_npu 中，shape 超限时 `pytest.skip()`。

### 5.10 诊断打印

`Test{Operator}Debug` 类实现 `test_debug`，仅注入前 3 条 case，打印完整对比信息。

**运行方式**：`pytest test_{operator}.py -k test_debug -s`

**实现要求**：
1. 复用 `golden_reference_{operator}`、`_make_torch_data`、`_compare_tensor`
2. 打印：输入前 5 值 + CPU golden 输出前 5 值 + NPU 输出前 5 值
3. 对每个输出 tensor 独立打印 PASS/FAIL；不存在时打印 `N/A (not provided)`
4. 用 `print()` 输出，必须加 `-s`

## ✅/❌ 示例

```python
# ✅ 正确：NPU 环境守护（整个文件级别）
import pytest
import torch
torch_npu = pytest.importorskip("torch_npu")

# ❌ 错误：直接 import（无 NPU 时整个文件报错）
import torch_npu
```

```python
# ✅ 正确：使用 Path(__file__).parent 获取绝对路径
CASES_JSON = Path(__file__).parent / "cases.json"

# ❌ 错误：使用相对路径
with open("cases.json") as f:
```

```python
# ✅ 正确：golden reference 输出 dtype 由调用方显式传入
def golden_reference_{operator}({input_params}, {attr_params}, out_dtype, {output_dtype_params}):
    {output1} = {formula}  # 按 aclnn 文档公式实现
    {output2} = {formula}  # 如有多个输出
    return {output1}.to(out_dtype), {output2}.to({output2_dtype}), ...

# ❌ 错误：golden reference 输出固定 float64，与 NPU 输出 dtype 不匹配
def golden_reference_{operator}({input_params}, {attr_params}):
    ...
    return {output1}, {output2}  # 输出 dtype 不确定，与 NPU 输出无法直接比对
```

```python
# ✅ 正确：golden 和 NPU 共享同一份数据（clone 隔离）
input_f64 = _make_torch_data(shape, seed=42)
input_npu = input_f64.clone().to(input_dtype).npu()

# ❌ 错误：golden 和 NPU 使用不同随机数据
input_f64 = _make_torch_data(shape, seed=42)
input_npu = torch.randn(shape, dtype=torch.float16).npu()  # 数据不同，对比无意义
```

```python
# ✅ 正确：golden 和 NPU 在相同 dtype 下直接比对
{output}_npu, ... = torch_npu.npu_{operator}(input_npu, ...)
# ref 已通过 .to(out_dtype) 转换，与 NPU 输出 dtype 一致
results["{primary_output}"] = _compare_tensor({output}_npu.cpu(), ref, *_get_tol(case["{primary_output}"]["dtype"]), "{primary_output}")

# ❌ 错误：golden 输出未转 dtype，导致 dtype 不匹配
ref = golden_reference(input_f64, ...)  # 输出为 golden_dtype，但 NPU 输出为 input_dtype
_compare_tensor({output}_npu.cpu(), ref, ...)  # RuntimeError: dtype mismatch
```

```python
# ✅ 正确：可选参数 exist==False 时设置结果为 None
if case["{optional_output}"].get("exist", True):
    results["{optional_output}"] = _compare_tensor(opt_npu.cpu(), opt_ref, ...)
else:
    results["{optional_output}"] = None

# ❌ 错误：跳过有意义的测试
if case["{primary_input}"]["dtype"] == "float32":
    pytest.skip("todo")
```

## 常用命令

```bash
python -m py_compile test_{operator}.py
pytest test_{operator}.py --collect-only
pytest test_{operator}.py -k "Test{Operator}PrecisionNpu" -v --tb=short
pytest "test_{operator}.py::Test{Operator}PrecisionNpu::test_precision_npu[case_2]" -v --tb=short
pytest test_{operator}.py -k test_debug -s
```

## 生成后自审清单

**完整性：**
- [ ] 三函数架构完整（test_basic / test_precision / test_precision_npu）？
- [ ] pytest_generate_tests 正确加载 cases.json？Debug 类注入 3 条？
- [ ] golden reference 独立实现（非内联）？输出 dtype 由调用方显式传入？
- [ ] test_basic 覆盖 s2 中所有约束检查项？

**正确性：**
- [ ] DTYPE_MAP 覆盖 cases.json 中所有 dtype？
- [ ] 是否根据 `param_type` 区分了 Tensor 和 Attribute 的数据构造方式？Tensor 读 `value_range` 生成数据，Attribute 读 `value` 直接使用标量？
- [ ] tensor shape 构造与 case 一致？
- [ ] 可选参数 exist==True/False 分支正确？
- [ ] golden 公式与 aclnn 文档一致？
- [ ] golden 和 NPU 输入共享同一份数据（clone 隔离）？
- [ ] golden 输入转 golden_dtype（fp16/bf16/fp32 → float32）？
- [ ] golden 输出转 out_dtype，与 NPU 输出 dtype 一致？
- [ ] 比对时两边在同一 dtype 下直接比较？
- [ ] 可选属性正确处理 null 默认值？带 `default_value` 的 Attribute 在 `value=None` 时是否使用默认值而非 skip？
- [ ] rtol/atol 按输出 dtype 分档？

**可执行性：**
- [ ] `python -m py_compile` 无语法错误？
- [ ] `pytest --collect-only` 能收集到用例？
- [ ] parametrize ids 唯一？

**精度端到端验证：**
- [ ] 运行 `pytest test_{operator}.py -k Test{Operator}PrecisionNpu`（执行全部用例的 CPU golden vs NPU 精度对比）
- [ ] 精确匹配单个失败用例排查：`pytest test_{operator}.py "Test{Operator}PrecisionNpu::test_precision_npu[case_N]" -v --tb=long`（注意：-k 是子串匹配，精确匹配必须用位置参数 `文件::类::方法[参数]`）
- [ ] 统计通过/失败数，按两类分别记录：
  - **XFAIL（精度失败）**：case id、输出 tensor、max_diff、mean_diff、rtol/atol
  - **FAILED（其他错误）**：case id、错误类型、错误信息
- [ ] 精度失败（xfail）分析根因：golden reference 公式错误 / rtol/atol 过严 / NPU 实现差异 / dtype 转换问题
- [ ] 其他错误（FAILED）分析根因：Tiling 失败 / Kernel 缺失 / 内存不足等
- [ ] **打印 PrecisionNpu 全部用例执行汇总表**（必须输出，不允许省略）：
  ```
  PrecisionNpu Execution Summary (N cases):
  | Category            | Total | PASSED | XFAIL | FAILED | SKIPPED |
  |---------------------|-------|--------|-------|--------|---------|
  | test_precision_npu  | {N}   | {P}    | {X}   | {F}    | {S}     |
  ```
  使用 `pytest -k Test{Operator}PrecisionNpu -v --tb=no` 获取结果，从输出中解析 PASSED/XFAIL/FAILED/SKIPPED 计数。
  **无 NPU 环境时全部 SKIP 也必须打印汇总**，明确标注 `(NPU unavailable, all SKIPPED)`。
  此汇总表必须在子 agent 的最终报告中输出，作为"文件已生成"的必要条件。

**发现问题就修，修完再报告。**

## 严格禁止

1. 禁止跳过铁律闸门——不跑 `py_compile`、`--collect-only`、`PrecisionNpu 全量` 就声称"文件已生成"。禁止只跑单条用例代替全量。PrecisionNpu 全量运行后**必须输出执行汇总表**（包含 PASSED/XFAIL/FAILED/SKIPPED 计数），即使全部 SKIP 也必须输出
2. 禁止手写参数组合——必须从 cases.json 中读取全部用例
3. 禁止假设 NPU 环境一定可用——使用 `pytest.importorskip("torch_npu")` 守护
4. 禁止硬编码 golden reference 公式——必须从 aclnn 文档中提取
5. 禁止使用 `assert (a == b).all()` 做浮点对比——使用 `torch.allclose`
6. 禁止 golden 和 NPU 使用不同的随机数据做精度对比——必须共享同一份数据（clone 隔离）
7. 禁止在 golden reference 中引入 numpy——全部使用 torch CPU 实现
8. 禁止混淆精度失败与其他错误——精度失败必须 `pytest.xfail()`，其他错误（RuntimeError 等）必须 `raise` 原样抛出
