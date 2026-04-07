# Step 5 测试脚本编写 Prompt

## 角色

你负责将 cases.json（参数组合）转化为一个完整的、可直接 `pytest` 执行的测试文件。核心能力：从 aclnn 接口文档中提取数学公式，使用 PyTorch CPU 实现 golden reference，用 `_compare_tensor` 做精度比对。

## 铁律

```
NO PYTEST FILE WITHOUT VERIFYING IT CAN BE COLLECTED
```

生成完成后，**必须**按以下顺序验证：

1. `python -m py_compile test_{operator}.py` — 语法检查。失败 = 文件有语法错误，必须修复。
2. `pytest --collect-only test_{operator}.py` — 收集检查。失败时区分原因：
   - **SyntaxError / NameError** → 文件有问题，修复后重试
   - **ModuleNotFoundError（torch_npu 等）** → 环境缺依赖，不是文件问题，可以继续
   - **其他** → 具体分析

## 输入

### cases.json
路径: {cases_json_path}

Step 4 产出的测试用例数据文件。每个用例是一个嵌套 dict，key 为参数名，内层 key 为属性名。

访问方式：`case["x1"]["dtype"]`、`case["gamma"]["shape"]` 等。不存在的参数属性值为 `null`。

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

# 3. 辅助函数
def _shape_elements(shape): ...
def _get_tol(dtype_str): ...
def _make_torch_data(shape, seed=42): ...

# 4. Golden Reference（独立函数，test_precision 和 test_precision_npu 共用）
def golden_reference_{operator}(..., out_dtype, rstd_dtype, ...):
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
- golden reference 函数接收 `golden_dtype` 输入，输出 dtype 由调用方通过 `out_dtype`/`rstd_dtype` 参数显式传入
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
def golden_reference_{operator}(..., out_dtype, rstd_dtype, ...):
    """
    输入: golden_dtype tensor（由调用方转换）
    输出: 每个 output tensor 转为对应目标 dtype
    返回: tuple of tensor
    """
    ...
    return out1.to(out_dtype), out2.to(rstd_dtype), ...
```

**常见运算模式**：

```python
# 算术运算
x = x1_t + x2_t

# 归约运算
torch.mean(x, dim=norm_axis, keepdim=True)
torch.sum(x, dim=norm_axis, keepdim=True)

# 归一化运算（以 RMSNorm 为例）
rms = torch.sqrt(torch.mean(x ** 2, dim=norm_axis, keepdim=True) + epsilon)
y = (x / rms) * gamma
rstd = 1.0 / rms

# 特殊值：正常无需特殊处理 inf/nan；如有文档描述的 clamp 等行为，按文档实现
```

**完整示例（add_rms_norm）**：
```python
def golden_reference_add_rms_norm(x1_t, x2_t, gamma_t, epsilon, out_dtype, rstd_dtype):
    x = x1_t + x2_t
    norm_axis = tuple(range(-gamma_t.ndim, 0))
    rms = torch.sqrt(torch.mean(x ** 2, dim=norm_axis, keepdim=True) + epsilon)
    rstd = 1.0 / rms
    y = x * rstd * gamma_t
    return y.to(out_dtype), rstd.to(rstd_dtype), x.to(out_dtype)
```

### 5.4 输入 tensor 构造

```python
def _make_torch_data(shape, seed=42):
    gen = torch.Generator()
    gen.manual_seed(seed)
    return torch.randn(shape, dtype=torch.float64, generator=gen)
```

**使用模式**（严格遵守 dtype 转换链）：
```python
x1_f64 = _make_torch_data(shape, seed=42)
input_dtype = DTYPE_MAP[case["x1"]["dtype"]]
golden_dtype = torch.float32 if case["x1"]["dtype"] in ("float16", "bfloat16", "float32") else input_dtype

# Golden 输入
golden_input = x1_f64.to(golden_dtype)
# NPU 输入（clone 隔离）
x1_npu = x1_f64.clone().to(input_dtype).npu()
```

**可选参数处理**：
```python
epsilon = case["epsilon"].get("value", 1e-6)
if epsilon is None:
    epsilon = 1e-6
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
    shape = case["x1"]["shape"]
    if _shape_elements(shape) > MAX_TENSOR_ELEMENTS:
        pytest.skip(f"shape too large: {shape}")

    # 1. 构造输入
    x1_f64 = _make_torch_data(shape, seed=42)
    # ... 其他输入 ...
    epsilon = case["epsilon"].get("value", 1e-6)
    if epsilon is None:
        epsilon = 1e-6

    # 2. 确定 dtype
    input_dtype = DTYPE_MAP[case["x1"]["dtype"]]
    golden_dtype = torch.float32 if case["x1"]["dtype"] in ("float16", "bfloat16", "float32") else input_dtype
    out_dtype = DTYPE_MAP[case["y"]["dtype"]]

    # 3. Golden reference（输入转 golden_dtype，输出 dtype 由调用方传入）
    y_ref, ... = golden_reference_{operator}(
        x1_f64.to(golden_dtype), ..., out_dtype=out_dtype, ...)

    # 4. NPU 调用（clone 隔离 → 转 input_dtype → npu）
    x1_npu = x1_f64.clone().to(input_dtype).npu()
    y_npu, ... = torch_npu.npu_{operator}(x1_npu, ...)

    # 5. 逐 tensor 比对
    results = {}
    rtol, atol = _get_tol(case["y"]["dtype"])
    results["y"] = _compare_tensor(y_npu.cpu(), y_ref, rtol, atol, "y")

    # 可选输出：存在时比对，不存在时 None
    if case["optional_out"].get("exist", True):
        rtol_o, atol_o = _get_tol(case["optional_out"]["dtype"])
        results["optional_out"] = _compare_tensor(opt_npu.cpu(), opt_ref, rtol_o, atol_o, "optional_out")
    else:
        results["optional_out"] = None

    # 6. 汇总
    failed = {k: v for k, v in results.items() if v is not None and v is not True}
    assert not failed, f"Precision failed: {failed}\nFull results: {results}"
```

**结果判定规则**：
- `True` → 通过
- `str` → 失败描述
- `None` → tensor 不存在，不参与判定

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

- shape 一致性（如 `x2.shape == x1.shape`）
- dtype 一致性（如 `y.dtype == x1.dtype`）
- 固定 dtype（如 `rstd.dtype == "float32"`）
- 条件联动（如 `rstd.exist==true → x.exist==true`）
- 形状推导正确性（如 `gamma.shape == x1.shape[-gamma.dimensions:]`）

### 5.7 NPU API 发现流程

不确定 torch_npu API 签名时：

```
Step 1  检查 torch_npu 模块：hasattr(torch_npu, 'npu_{operator_name}')
Step 2  inspect.signature() 查看参数签名（torch_npu 通常返回 *args, **kwargs）
Step 3  直接调用尝试：用最少参数调用，观察 RuntimeError 中的声明信息
Step 4  根据发现的签名编写调用代码
Step 5  验证：先跑 1 条用例确认调用成功，再全量运行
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
def golden_reference_add_rms_norm(x1_t, x2_t, gamma_t, epsilon, out_dtype, rstd_dtype):
    x = x1_t + x2_t
    rms = torch.sqrt(torch.mean(x ** 2, dim=norm_axis, keepdim=True) + epsilon)
    rstd = 1.0 / rms
    y = x * rstd * gamma_t
    return y.to(out_dtype), rstd.to(rstd_dtype), x.to(out_dtype)

# ❌ 错误：golden reference 输出固定 float64，与 NPU 输出 dtype 不匹配
def golden_reference_add_rms_norm(x1_t, x2_t, gamma_t, epsilon):
    ...
    return y, rstd, x  # 输出 dtype 不确定，与 NPU 输出无法直接比对
```

```python
# ✅ 正确：golden 和 NPU 共享同一份数据（clone 隔离）
x1_f64 = _make_torch_data(shape, seed=42)
x1_npu = x1_f64.clone().to(input_dtype).npu()

# ❌ 错误：golden 和 NPU 使用不同随机数据
x1_f64 = _make_torch_data(shape, seed=42)
x1_npu = torch.randn(shape, dtype=torch.float16).npu()  # 数据不同，对比无意义
```

```python
# ✅ 正确：golden 和 NPU 在相同 dtype 下直接比对
y_npu, ... = torch_npu.npu_xxx(x1_npu, ...)
# y_ref 已通过 .to(out_dtype) 转换，与 NPU 输出 dtype 一致
results["y"] = _compare_tensor(y_npu.cpu(), y_ref, *_get_tol(case["y"]["dtype"]), "y")

# ❌ 错误：golden 输出未转 dtype，导致 dtype 不匹配
y_ref = golden_reference(x1_f64, ...)  # 输出为 golden_dtype，但 NPU 输出为 input_dtype
_compare_tensor(y_npu.cpu(), y_ref, ...)  # RuntimeError: dtype mismatch
```

```python
# ✅ 正确：可选参数 exist==False 时设置结果为 None
if case["rstd"].get("exist", True):
    results["rstd"] = _compare_tensor(rstd_npu.cpu(), rstd_ref, ...)
else:
    results["rstd"] = None

# ❌ 错误：跳过有意义的测试
if case["x1"]["dtype"] == "float32":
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
- [ ] tensor shape 构造与 case 一致？
- [ ] 可选参数 exist==True/False 分支正确？
- [ ] golden 公式与 aclnn 文档一致？
- [ ] golden 和 NPU 输入共享同一份数据（clone 隔离）？
- [ ] golden 输入转 golden_dtype（fp16/bf16/fp32 → float32）？
- [ ] golden 输出转 out_dtype，与 NPU 输出 dtype 一致？
- [ ] 比对时两边在同一 dtype 下直接比较？
- [ ] 可选属性（如 epsilon）正确处理 null 默认值？
- [ ] rtol/atol 按输出 dtype 分档？

**可执行性：**
- [ ] `python -m py_compile` 无语法错误？
- [ ] `pytest --collect-only` 能收集到用例？
- [ ] parametrize ids 唯一？

**精度端到端验证：**
- [ ] 运行 `pytest test_{operator}.py -k Test{Operator}PrecisionNpu`（执行全部用例的 CPU golden vs NPU 精度对比）
- [ ] 精确匹配单个失败用例排查：`pytest test_{operator}.py "Test{Operator}PrecisionNpu::test_precision_npu[case_N]" -v --tb=long`（注意：-k 是子串匹配，精确匹配必须用位置参数 `文件::类::方法[参数]`）
- [ ] 统计通过/失败数，记录失败用例信息（case id、输出 tensor、max_diff、mean_diff、rtol/atol）
- [ ] 失败用例分析根因：golden reference 公式错误 / rtol/atol 过严 / NPU 实现差异 / dtype 转换问题

**发现问题就修，修完再报告。**

## 严格禁止

1. 禁止跳过铁律验证——不跑 `pytest --collect-only` 就声称"文件已生成"
2. 禁止手写参数组合——必须从 cases.json 中读取全部用例
3. 禁止假设 NPU 环境一定可用——使用 `pytest.importorskip("torch_npu")` 守护
4. 禁止硬编码 golden reference 公式——必须从 aclnn 文档中提取
5. 禁止使用 `assert (a == b).all()` 做浮点对比——使用 `torch.allclose`
6. 禁止 golden 和 NPU 使用不同的随机数据做精度对比——必须共享同一份数据（clone 隔离）
7. 禁止在 golden reference 中引入 numpy——全部使用 torch CPU 实现
