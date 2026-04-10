# SoftmaxV4 用例设计文档

## 1. 算子标杆

PyTorch参考实现：
```python
import torch

def softmax_v4_reference(self, dim):
    """PyTorch 参考实现"""
    return torch.softmax(self, dim)
```

NPU 调用方式：
```python
import ascend_kernel

# 调用自定义算子
output = ascend_kernel.softmax_v4(input, dim)
```

---

## 2. 用例说明

### 2.1 测试配置

```python
# 支持的数据类型
SUPPORTED_DTYPES = [torch.float16, torch.bfloat16, torch.float32]

# 典型用例（常规 shape）
TEST_SHAPES = [
    ("1D",         "128 elements",         (128,)),
    ("1D",         "1024 elements",        (1024,)),
    ("1D",         "4096 elements",        (4096,)),
    ("2D",         "32x512",              (32, 512)),
    ("2D",         "64x768",              (64, 768)),
    ("2D",         "128x1024",            (128, 1024)),
    ("3D",         "8x16x64",             (8, 16, 64)),
    ("3D",         "4x128x256",           (4, 128, 256)),
    ("4D",         "4x8x32x16",           (4, 8, 32, 16)),
]

# 泛化用例
GENERAL_SHAPES = [
    # 小Shape场景
    ("Small", "single element",         (1,)),
    ("Small", "tiny vector 2",          (2,)),
    ("Small", "tiny vector 4",          (4,)),
    ("Small", "unaligned length 3",     (3,)),
    ("Small", "unaligned length 5",     (5,)),
    ("Small", "unaligned length 7",     (7,)),
    ("Small", "2x2 matrix",             (2, 2)),
    ("Small", "1x128 single row",       (1, 128)),
    ("Small", "1x1x1 scalar",           (1, 1, 1)),
    ("Small", "1x8x64 single batch",    (1, 8, 64)),
    
    # 大Shape场景（生产环境）
    ("Large", "BERT FFN 3072",          (3072,)),
    ("Large", "BERT FFN 4096",          (4096,)),
    ("Large", "GPT-2 5120",             (5120,)),
    ("Large", "BERT-base 512x768",      (512, 768)),
    ("Large", "BERT-large 512x1024",    (512, 1024)),
    ("Large", "GPT-2 1024x768",         (1024, 768)),
    ("Large", "GPT-2 1024x1024",        (1024, 1024)),
    ("Large", "ViT-base 8x197x768",     (8, 197, 768)),
]

# 边界值测试
BOUNDARY_VALUES = [
    ("Boundary", "all zeros",            "zeros"),
    ("Boundary", "all ones",             "ones"),
    ("Boundary", "large values",         "large"),
    ("Boundary", "small values",         "small"),
    ("Boundary", "mixed positive/negative", "mixed"),
    ("Boundary", "extreme large (100)",  "extreme_large"),
    ("Boundary", "extreme small (-100)", "extreme_small"),
]

# 归约维度测试（针对典型 shape 测试不同 dim）
DIM_TEST = [-1, 0, 1]  # 默认测试最后一维、第一维、中间维
```

### 2.2 用例覆盖统计

| 类别 | Shape数量 | 边界值数量 | dtype数量 | 总用例数 |
|------|----------|-----------|----------|---------|
| 常规形状 | 9 | - | 3 | 27 |
| 泛化形状 | 18 | - | 3 | 54 |
| 边界值 | - | 7 | 3 | 21 |
| **总计** | **27** | **7** | **3** | **102** |

> 注：每个 shape / 边界值都遍历全部 3 种 dtype，确保全覆盖。

---

## 3. 使用说明

### 生成测试数据示例

```python
import torch
import ascend_kernel

# 1D 测试
shape = (1024,)
dim = -1
for dtype in [torch.float16, torch.bfloat16, torch.float32]:
    x = torch.randn(shape, dtype=dtype, device='npu')
    
    # NPU 实现
    output_npu = ascend_kernel.softmax_v4(x, dim)
    
    # PyTorch 参考实现
    output_ref = torch.softmax(x, dim)
    
    # 精度对比
    torch.testing.assert_close(output_npu, output_ref, rtol=1e-3, atol=1e-3)

# 2D 测试
shape = (64, 768)
dim = -1
for dtype in [torch.float16, torch.bfloat16, torch.float32]:
    x = torch.randn(shape, dtype=dtype, device='npu')
    output_npu = ascend_kernel.softmax_v4(x, dim)
    output_ref = torch.softmax(x, dim)
    torch.testing.assert_close(output_npu, output_ref, rtol=1e-3, atol=1e-3)

# 边界值测试
shape = (128, 512)
dim = -1
for dtype in [torch.float16, torch.bfloat16, torch.float32]:
    # 全零输入
    x_zeros = torch.zeros(shape, dtype=dtype, device='npu')
    output_npu = ascend_kernel.softmax_v4(x_zeros, dim)
    output_ref = torch.softmax(x_zeros, dim)
    torch.testing.assert_close(output_npu, output_ref, rtol=1e-3, atol=1e-3)
    
    # 大值输入
    x_large = torch.full(shape, 100.0, dtype=dtype, device='npu')
    output_npu = ascend_kernel.softmax_v4(x_large, dim)
    output_ref = torch.softmax(x_large, dim)
    torch.testing.assert_close(output_npu, output_ref, rtol=1e-3, atol=1e-3)
```

### 注意事项

1. **归约轴 dim**：默认测试 `dim=-1`（最后一维），这是 softmax 最常见的用法，内存访问连续，性能最优
2. **精度阈值**：
   - float32: `rtol=1e-5, atol=1e-5`
   - float16/bfloat16: `rtol=1e-3, atol=1e-3`
3. **数值稳定性**：softmax 内部已实现 `x - max(x)` 的数值稳定化处理，大值输入不应产生 NaN/Inf
4. **输出约束**：softmax 输出沿归约轴的和应等于 1.0（允许浮点误差）
