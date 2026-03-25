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

# 4. 约束过滤函数
def is_valid_combo(p):
    """根据 dimensions.json 中的 constraints 和源码约束过滤非法组合。"""
    # 实现所有约束检查
    ...
    return True

VALID_PARAMS = [p for p in PARAMS if is_valid_combo(p)]

# 5. Reference 实现
def reference_{op_name}(...):
    """CPU 参考实现。"""
    ...

# 6. 测试函数
@pytest.mark.parametrize("p", VALID_PARAMS,
    ids=[f"简明标识" for p in VALID_PARAMS])
def test_{op_name}(p):
    # a. 构造输入 tensor
    # b. 调用算子（NPU）
    # c. 调用 reference（CPU）
    # d. 断言
    ...
```

## 关键规则

### is_valid_combo 必须实现所有约束

从 dimensions.json 的 `constraints` 字段和源码分析中收集所有约束，在 `is_valid_combo()` 中实现。常见约束类型：

- **dtype 联动**：如 `x=int32 时 quant_mode 必须是 static`
- **属性互斥**：如 `dst_type=2 时 round_mode 只能是 rint`
- **shape 合法性**：如 `dst_type 为 fp4 时 output_last 必须为偶数`
- **可选输入依赖**：如 `quant_mode=dynamic 时不能有 quant_offset`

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
ids=[f"D{p['D']}_{p['x_dtype']}_dst{p['dst_type']}" for p in VALID_PARAMS]
```

## 严格禁止

1. 禁止手动编写参数组合——必须使用 params.json 中的全部内容
2. 禁止跳过 constraints 过滤——VALID_PARAMS 必须经过 is_valid_combo
3. 禁止假设 NPU 环境一定可用——使用 `pytest.importorskip("torch_npu")` 守护
4. 禁止在测试函数中硬编码具体参数值
