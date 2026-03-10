# 阶段三：构建和测试

## 1. 创建验证脚本

**先创建验证脚本** `scripts/verify_result.py`：
```python
import numpy as np

def verify_result(output_file, expected_file, rtol=1e-5, atol=1e-8):
    output = np.fromfile(output_file, dtype=np.float32)
    expected = np.fromfile(expected_file, dtype=np.float32)
    return np.allclose(output, expected, rtol=rtol, atol=atol)
```

## 2. Level 0~N 多级用例

| Level | 用例规模 | 目的 |
|-------|---------|------|
| Level 0 | 8元素 | 验证基本逻辑 |
| Level 1 | 1K元素 | 验证正常功能 |
| Level 2 | 极值（0、-inf、+inf） | 边界条件 |
| Level 3 | 大数据量 | 验证 Tiling 正确性 |

**强制要求**：
- Level 0 通过后 **必须继续** 测试 Level 1-Level 3
- 禁止在 Level 0 通过后停止测试
- 仅当 Level 0 未通过时，才允许暂停测试进行修复

详见 `/ascendc-precision-debug` 中的渐进式调试方法

## 3. 精度测试顺序（按优先级）

| 优先级 | 测试类型 | 目的 | 容差参考 |
|-------|---------|------|---------|
| 1 | 32字节对齐 + FP32 | 排除对齐和精度问题，验证算法 | rtol=1e-5, atol=1e-6 |
| 2 | 32字节对齐 + FP16 | 验证 FP16 精度 | rtol=1e-3, atol=1e-4 |
| 3 | 非对齐场景 | 测试非对齐处理 | 同上 |
| 4 | 边界值 | 边界条件（0、极大值、极小值） | 同上 |

**对齐计算参考**：
| 数据类型 | 每元素字节数 | 32 字节对齐元素数 |
|---------|-------------|-----------------|
| FP16 | 2 字节 | 16 个元素 |
| FP32 | 4 字节 | 8 个元素 |
| INT8 | 1 字节 | 32 个元素 |

## 检查清单

- [ ] 已创建验证脚本
- [ ] Level 0 测试已执行（通过/未通过）
- [ ] Level 1 测试已执行（Level 0 通过后必须）
- [ ] Level 2 测试已执行（Level 1 通过后必须）
- [ ] Level 3 测试已执行（Level 2 通过后必须）
- [ ] 按 FP32 对齐 → FP16 → 非对齐顺序测试
- [ ] 边界值已测试
- [ ] 精度在容差范围内
- [ ] 性能达到合理水平
