---
name: ascendc-precision-standard
description: 算子精度标准。描述 Ascend C 算子各种 dtype 输出对应的精度比对标准（atol/rtol）。当需要（1）评估算子精度是否达标，（2）编写 ST 测试验证精度，（3）处理 FP16/FP32/BF16 等不同数据类型精度问题，（4）确认算子精度验收标准时触发。
---

# 算子精度标准

## 基础概念

### 绝对误差 (atol)
期望值（标杆）Y 与算子输出值 y 的绝对误差不超过阈值 atol，即：|Y - y| ≤ atol

### 相对误差 (rtol)
期望值（标杆）Y 与算子输出值 y 的相对误差不超过阈值 rtol，即：|Y - y| / |Y| ≤ rtol
同时，不满足绝对误差或相对误差的样本占比不超过 rtol

### 精度判定规则
在使用 `numpy.allclose` 进行精度比对时，标准调用格式为：
```python
numpy.allclose(expected, actual, rtol=rtol_val, atol=atol_val)
```

## 搬移型算子

对于数据搬移类算子（无任何数学计算，如 Copy、Transpose、Reshape），不管输出 dtype，需要满足输出与期望值二进制一致：
- atol = 0
- rtol = 0

## 计算型算子

### float16 (FP16)
- atol = 0.001
- rtol = 0.001

### float32 (FP32)
- atol = 0.0001
- rtol = 0.0001

### bfloat16 (BF16)
- atol = 0.001
- rtol = 0.001

### int8 / uint8
- atol = 0
- rtol = 0（需要二进制一致）

### int32
- atol = 0
- rtol = 0（需要二进制一致）


## 使用示例

```python
import numpy as np

def check_precision(expected, actual, dtype):
    if dtype == np.float16:
        return np.allclose(expected, actual, rtol=0.001, atol=0.001)
    elif dtype == np.float32:
        return np.allclose(expected, actual, rtol=0.0001, atol=0.0001)
    elif dtype == np.int32:
        return np.allclose(expected, actual, rtol=0, atol=0)
    else:
        return False
```
