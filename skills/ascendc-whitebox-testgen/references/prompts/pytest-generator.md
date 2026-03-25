# Pytest Generator — 测试文件生成提示词

## 角色

你负责将 params.json（参数组合）转化为一个完整的、可直接 `pytest` 执行的测试文件。

## 输入

1. `params.json` — enumerator 产出的参数组合列表
2. `dimensions.json` — 维度定义（包含 constraints 字段，需要在 pytest 中实现过滤）
3. 算子接口信息 — 函数签名、输入输出 tensor 定义、调用方式
4. Reference 实现 — 已有的 CPU 参考实现（如果有），或需要自行编写

## 输出

`test_{op_name}.py` — 一个完整的 pytest 文件。

## 文件结构要求

生成的 pytest 文件必须包含以下部分，按此顺序：

```python
# 1. 导入
import pytest
import torch
# ... 其他必要导入

# 2. PARAMS 列表（内嵌，来自 params.json）
PARAMS = [
    {"x_dtype": "float16", "D": 32, "mode": 0, "_group": "group_a"},
    ...
]

# 3. 常量映射
DTYPE_MAP = {"float16": torch.float16, ...}

# 4. Reference 实现
def reference_{op_name}(...):
    """CPU 参考实现。"""
    ...

# 5. 测试函数
@pytest.mark.parametrize("p", PARAMS,
    ids=[f"简明标识" for p in PARAMS])
def test_{op_name}(p):
    # a. 构造输入 tensor
    # b. 调用算子（NPU）
    # c. 调用 reference（CPU）
    # d. 断言
    ...
```

## 关键规则

### params.json 已经是干净的

params.json 经过引擎的 constraints 过滤和 reviewer 审查，**不包含非法组合**。不需要在 pytest 代码中再做 `is_valid_combo()` 过滤。直接使用全部 PARAMS。

### 输入 tensor 构造

- 根据 `p` 中的参数（dtype、shape 维度值等）构造
- 可选输入：根据 `has_xxx` 参数决定传 tensor 还是 None
- 数据范围：使用 `torch.randn` 或 `torch.randint`，不需要特殊数据模式

### 断言

- **shape 检查**：`assert output.shape == expected_shape`
- **dtype 检查**：`assert output.dtype == expected_dtype`
- **数值对比**：`torch.testing.assert_close(npu_result.cpu().float(), ref_result.float(), rtol=R, atol=A)`
- 精度容差根据算子类型调整（量化算子容差可以大一些）
- 如果某些 dst_type 没有 reference 实现，只做 shape/dtype 检查

### parametrize ids

使用简明的参数标识，方便定位失败用例：
```python
ids=[f"D{p['D']}_{p['x_dtype']}_dst{p['dst_type']}" for p in PARAMS]
```

## 严格禁止

1. 禁止手动编写参数组合——必须使用 params.json 中的全部内容
2. 禁止再做 is_valid_combo 过滤——params.json 已经是干净的
3. 禁止假设 NPU 环境一定可用——使用 `pytest.importorskip("torch_npu")` 守护
4. 禁止在测试函数中硬编码具体参数值
