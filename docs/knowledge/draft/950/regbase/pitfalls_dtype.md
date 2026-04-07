<!-- @platform: ascend950 -->
<!-- @topic: dtype, precision -->
# Dtype & Precision Pitfalls (ascend950 / regbase)

Source: `docs/knowledge/common_pitfalls.md` -- sections 2, 15, 24, 27.
Platform-adapted for ascend950 regbase paradigm (arch35).

---

<!-- @agents: impl,comp,prec,val @topic: dtype @platform: ascend950 -->
<!-- @keywords: dtype, DT_FLOAT, DT_FLOAT16, DT_BF16, DT_INT8, Cast, 类型转换, fp16, bf16, fp32 -->
## 2. Dtype 相关

### 2.1 半精度计算精度

半精度类型（FP16、BF16）通常需要提升到 FP32 计算：

```cpp
// 正确：先 Cast 到 float 再计算
// regbase 方式：
DataCopy<half, LoadDist::DIST_UNPACK_B16>(xFp16Reg, srcAddr + offset);
Cast<float, half, CAST_B16_TO_B32>(vregIn, xFp16Reg, mask);
Abs(vregOut, vregIn, mask);  // 在 float 域做计算

// 错误：直接在 half 上做复杂计算可能精度不够或不被硬件支持
```

### 2.2 BF16 需要特殊 TilingKey

BF16 类型的计算中间结果类型可能与其他类型不同，需要单独的 TilingKey：

```cpp
// abs 的例子：BF16 需要单独的 TilingKey
if (outputDtype == ge::DT_BF16) {
    tilingContext->SetTilingKey(TILING_KEY_BF16);  // 101
    // BF16 -> float 中间计算，模板参数可能不同
} else {
    tilingContext->SetTilingKey(TILING_KEY_OTHER);  // 102
    // FP16 / FP32 通用路径
}
```

### 2.3 Input/Output DataType 数组一致性

```cpp
// 错误：Input 和 Output 的 DataType 数组长度不匹配
this->Input("x").DataType({ge::DT_FLOAT16, ge::DT_FLOAT});          // 2 种
this->Output("y").DataType({ge::DT_FLOAT16, ge::DT_FLOAT, ge::DT_BF16}); // 3 种 -- 错误！

// 正确：长度必须一致，每个位置一一对应
this->Input("x").DataType({ge::DT_FLOAT16, ge::DT_FLOAT, ge::DT_BF16});
this->Output("y").DataType({ge::DT_FLOAT16, ge::DT_FLOAT, ge::DT_BF16});
```

### 2.4 BOOL 类型处理

BOOL 类型在计算中通常转换为 int8_t：

```cpp
// BOOL 输入需要作为 int8_t 处理
if (input0Dtype == ge::DT_BOOL) {
    BroadcastBaseTiling<AddBoolCompute<int8_t>::OpDag> tiling(context_);
}
```

### 2.5 BF16 的 UB 内存预算按计算路径估算

BF16 元素本身 2 字节（和 FP16 相同），但如果需要 Cast 到 FP32 计算，中间 buffer 全是 4 字节。UB 预算要按**计算路径中最宽的类型**估算，而非输入输出的元素大小。

```
FP16/FP32 路径（ubDataNumber=3）:
  inputQueue:  tileDataNum * sizeof(T) * 2  (double buffer)
  outputQueue: tileDataNum * sizeof(T) * 2
  tmpBuffer1:  tileDataNum * sizeof(T)
  tmpBuffer2:  tileDataNum * sizeof(T)
  总计: tileDataNum * sizeof(T) * 6

BF16 路径（ubDataNumber=5）:
  inputQueue:  tileDataNum * 2B * 2   (bf16 double buffer)
  outputQueue: tileDataNum * 2B * 2
  castBuf:     tileDataNum * 4B       (fp32)
  tmpBuf1:     tileDataNum * 4B       (fp32)
  tmpBuf2:     tileDataNum * 4B       (fp32)
  outBuf:      tileDataNum * 4B       (fp32)
  总计: tileDataNum * (8 + 16) = tileDataNum * 24B
```

在手写 tiling 中，根据 dtype 动态调整 `ubDataNumber`：
```cpp
uint32_t ubDataNumber = (dataType == ge::DT_BF16) ? 5U : 3U;
```

如果使用框架 `ElewiseBaseTiling`，框架会根据注册的 buffer 数量自动计算。但手写 tiling 必须自行保证不超出 UB 容量。

<!-- /§2 -->

---

<!-- @agents: impl,prec,ttk @topic: bf16_precision @platform: ascend950 -->
<!-- @keywords: bfloat16, bf16, binary.json, 编译配置, 精度测试失败 -->
## 15. bfloat16 精度测试失败：binary.json 缺少 bf16 编译配置

### 15.1 现象

TTK 精度测试中，bfloat16 用例出现 `STC_COMPILE_FAILURE`，而 fp16/fp32 用例正常通过。典型报告：
```
testcase_name: FastGelu_ND_bfloat16_xxx
stc_gold: STC_COMPILE_FAILURE
precision_status: FAIL
```

### 15.2 根因

`_binary.json` 中没有为 bfloat16 生成编译配置条目。TTK 在 STC 编译阶段找不到匹配的 kernel binary，直接报失败。

### 15.3 修复规则

**binary.json 必须为每个声明支持的 dtype 都包含独立的编译配置条目**。如果 `_def.cpp` 中通过 `.AddInputDesc("x", {ge::DT_FLOAT16, ge::DT_BF16, ge::DT_FLOAT})` 声明支持 bf16，则 binary.json 必须包含 bf16 条目：

```json
{
    "binaries": [
        {"inputs": [{"dtype": "float16", ...}], "outputs": [{"dtype": "float16", ...}]},
        {"inputs": [{"dtype": "bfloat16", ...}], "outputs": [{"dtype": "bfloat16", ...}]},
        {"inputs": [{"dtype": "float32", ...}], "outputs": [{"dtype": "float32", ...}]}
    ]
}
```

统计数据：此问题导致 7/9 个精度测试失败（fast_gelu、neg、gelu_grad、sinh、reciprocal、log1p、hardtanh_grad）。

<!-- /§15 -->

---

<!-- @agents: impl,comp,prec @topic: roundmode @platform: ascend950 -->
<!-- @keywords: vcvt, RoundMode, CAST_NONE, CAST_ROUND, Cast, 精度, ascend950 -->
## 24. Ascend950 vcvt 指令的 RoundMode 限制

### 24.1 FP8 Cast 仅支持 ROUND_R

Ascend950 的 `vcvt f32->f8e4m3` 和 `vcvt f32->f8e5m2` 指令**仅支持 `ROUND_R`（rint）**。使用 `CAST_FLOOR` 或 `CAST_ROUND` 会触发编译器 `static_assert`：

```
static assertion failed: The 4th argument of this vcvt (f322e4m3) can only be: ROUND_R
```

而 `vcvt bf16->fp4`（E2M1/E1M2）支持 rint、floor、round 三种模式。

**CastTrait 可用性总结**：

| Cast 路径 | CAST_RINT | CAST_FLOOR | CAST_ROUND |
|-----------|-----------|------------|------------|
| f32 -> f8e4m3 | 支持 | 不支持 | 不支持 |
| f32 -> f8e5m2 | 支持 | 不支持 | 不支持 |
| bf16 -> fp4x2_e2m1 | 支持 | 支持 | 支持 |
| bf16 -> fp4x2_e1m2 | 支持 | 支持 | 支持 |

**处理方式**：在 host tiling 阶段校验，FP8 输出 + round_mode 非 "rint" 时返回 `GRAPH_FAILED`，不要在 kernel 侧静默忽略。

### 24.2 不能假设所有 Cast 路径支持相同 RoundMode

设计 round_mode 属性时，必须查阅编译器头文件 `__clang_cce_vector_intrinsics.h` 中各 vcvt 变体的约束。不同源/目标 dtype 组合的 RoundMode 支持集合可能不同。

<!-- /§24 -->

---

<!-- @agents: impl,prec,ttk,val @topic: dtype_enum @platform: ascend950 -->
<!-- @keywords: ge::DataType, ACL, 枚举值, FP8, float8, E5M2, E4M3, E8M0, 37, 35, 36, mxfp8 -->
## 27. ge::DataType 枚举值与 ACL 枚举值不一致（致命陷阱）

### 27.1 FP8/FP4 的 ge DataType 真实枚举值

在 example 测试代码和 tiling 代码中使用 `dst_type` 属性时，必须使用 **ge::DataType 枚举值**，不能凭直觉猜测。以下是实测确认的值（从 binary.json 的 `simplifiedKey` 中提取）：

| ge 枚举值 | dtype 字符串 | 说明 |
|-----------|-------------|------|
| 0 | float | fp32 |
| 1 | float16 | fp16 |
| 27 | bfloat16 | bf16 |
| **35** | **float8_e5m2** | FP8 E5M2 |
| 36 | float8_e4m3fn | FP8 E4M3 |
| **37** | **float8_e8m0** | FP8 E8M0（mxscale 专用） |
| 40 | float4_e2m1 | FP4 E2M1 |
| 41 | float4_e1m2 | FP4 E1M2 |

### 27.2 常见错误：把 37 当成 FP8_E5M2

**错误假设**：FP8_E4M3FN=36，所以 FP8_E5M2 应该是 37。

**实际情况**：37 是 `float8_e8m0`（MX scale 的 dtype），FP8_E5M2 是 35。

这会导致：
- `aclnnXxxGetWorkspaceSize` 返回 **161002** 错误（找不到匹配的 kernel binary）
- 因为框架用 output tensor 的 dtype 匹配 binary.json 的 `simplifiedKey`，dtype 值错误则无法匹配

### 27.3 验证方法

从已编译的 binary.json 中提取真实 dtype 映射：

```python
import json, glob
pattern = '${ASCEND_HOME_PATH}/opp/vendors/<vendor>/op_impl/ai_core/tbe/kernel/ascend950/<op_name>/*.json'
for f in sorted(glob.glob(pattern)):
    with open(f) as fp:
        d = json.load(fp)
    si = d.get('supportInfo', {})
    for item in si.get('outputs', []):
        print(f"{item['name']}: {item['dtype']}")
    keys = si.get('simplifiedKey', [])
    if keys:
        print(f"  key: {keys[0]}")
    break
```

`simplifiedKey` 格式为 `OpName/attrs/in0_dtype,fmt/in1_dtype,fmt/.../out0_dtype,fmt/...`，其中数字即为 ge::DataType 枚举值。

<!-- /§27 -->
