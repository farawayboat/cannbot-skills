<!-- @platform: ascend950 -->
<!-- @topic: dag, ttk -->
# DAG Pitfalls (ascend950 only)

Source: `docs/knowledge/common_pitfalls.md` -- section 16.
This file is ascend950-only. No ascend910b counterpart exists.

---

<!-- @agents: ttk,prec @topic: ttk_interface @platform: ascend950 -->
<!-- @keywords: DAG, TTK, 接口不匹配, op_api, InferShape, 精度测试 -->
## 16. TTK 精度测试中的算子接口不匹配

### 16.1 输出参数命名不匹配

TTK 调用算子时，按 `_def.cpp` 中注册的输入/输出名称传递位置参数。如果算子函数签名中输出参数的名称或数量与注册不一致，会报 `missing required positional argument` 错误。

```
TypeError: mish_grad() missing 1 required positional argument: 'output_grad'
```

修复：确保 `_def.cpp` 中 `AddOutputDesc` 的参数名与实际算子函数签名完全匹配。

### 16.2 整数 dtype 计算精度问题

对于 trunc 等涉及整数类型（int32、int8）的算子，如果计算逻辑对整数类型处理不当（如整数溢出、截断方向错误），精度测试会报低通过率（如 0.0% 或 29.6%）。整数类型的 trunc 应为恒等操作（整数本身已截断），需确保不做多余的浮点转换。

<!-- /§16 -->
