---
name: ascendc-conv3d-tiling-ut
description: Conv3d系列算子Tiling UT测试用例新增指南。覆盖算子：Conv3dBackpropInput(DX)、Conv3dBackpropFilter(DW)、Conv3DTranspose等。**触发场景**：用户提及"Conv3d UT"、"卷积反传测试"、"转置卷积测试"、"padding测试"、"stride测试"、"dilation测试"、"新增Conv测试用例"、"Conv3d Tiling"、"backprop_input"、"backprop_filter"、"conv3d_transpose"等关键词时自动触发。当需要为Conv3d系列算子新增Tiling测试用例时使用此skill。
---

# 术语

|术语|对应内容|
|---|---|
|DW|Conv3dBackpropFilterV2|
|DX|Conv3dBackpropInputV2|

# Conv3d 系列 Tiling UT 新增指南

本技能提供 Conv3d 系列算子 Tiling UT 测试用例的新增流程。

## 适用算子

| 算子 | 功能 | 详细指南 |
|------|------|---------|
| Conv3dBackpropFilterV2 | 计算权重梯度 | [conv3d_backprop_filter_v2.md](references/conv3d_backprop_filter_v2.md) |
| Conv3dBackpropInputV2 | 计算输入梯度 | [conv3d_backprop_input_v2.md](references/conv3d_backprop_input_v2.md) |
| Conv3DTransposeV2 | 转置卷积(上采样) | [conv3d_transpose_v2.md](references/conv3d_transpose_v2.md) |

---

## 通用参数格式

### 5D张量形状

```
NCDHW格式: {N, C, D, H, W}
NDHWC格式: {N, D, H, W, C}
```

### 卷积参数

| 参数 | 格式 | 示例 |
|------|------|------|
| strides | {strideN, strideC, strideD, strideH, strideW} | {1, 1, 1, 2, 2} |
| pads | {padD0, padD1, padH0, padH1, padW0, padW1} | {0, 0, 302, 302, 16, 16} |
| dilations | {dilationN, dilationC, dilationD, dilationH, dilationW} | {1, 1, 1, 1, 1} |
| filter | {Cout, Cin/groups, KD, KH, KW} | {64, 16, 4, 5, 10} |

---

## 新增流程

### Phase 1：确定算子类型

根据需求选择对应的算子指南：

- **权重梯度**：Conv3dBackpropFilterV2 → [参考文档](references/conv3d_backprop_filter_v2.md)
- **输入梯度**：Conv3dBackpropInputV2 → [参考文档](references/conv3d_backprop_input_v2.md)
- **转置卷积**：Conv3DTransposeV2 → [参考文档](references/conv3d_transpose_v2.md)

### Phase 2：确定测试场景

- 新的 padding 值（如 paddingH=302）
- 新的 stride 组合
- 新的 dilation 值
- 新的数据类型（BF16, FP16, FP32, HiFloat8）
- 新的 groups 值
- 新的 output_padding 值（转置卷积）

### Phase 3：计算形状参数

**使用形状计算脚本**（推荐）：

```bash
# 计算 Conv3d 正向输出
python scripts/conv3d_shape_calculator.py --op conv3d --input 1,16,32,224,224 --filter 64,16,3,3,3 --stride 1,1,1,2,2 --pad 1,1,1,1,1,1

# 验证 Conv3dBackpropFilter(DW) 形状
python scripts/conv3d_shape_calculator.py --op backprop_filter --fmap 1,16,32,224,224 --filter 64,16,3,3,3 --out-backprop 1,64,32,112,112 --stride 1,1,1,2,2 --pad 1,1,1,1,1,1

# 验证 Conv3dBackpropInput(DX) 形状
python scripts/conv3d_shape_calculator.py --op backprop_input --input-size 1,16,32,224,224 --filter 64,16,3,3,3 --out-backprop 1,64,32,112,112 --stride 1,1,1,2,2 --pad 1,1,1,1,1,1

# 计算 Conv3DTranspose 形状
python scripts/conv3d_shape_calculator.py --op transpose --input-size 1,2,5,5,5 --x 1,2,1,4,4 --filter 2,2,5,2,2 --stride 1,1,1,1,1 --pad 0,0,0,0,0,0 --output-padding 0,0,0,0,0

# 从正向卷积参数生成 DX 参数
python scripts/conv3d_shape_calculator.py --op backprop_input_gen --fmap 1,16,32,224,224 --filter 64,16,3,3,3 --stride 1,1,1,2,2 --pad 1,1,1,1,1,1
```

### Phase 4：参考已有用例

```bash
# 搜索相似测试用例
grep -n "padH\|stride" test_conv3d_*_arch35_tiling.cpp

# 搜索特定数据类型
grep -n "DT_BF16\|\"bfloat16\"" test_conv3d_*_arch35_tiling.cpp
```

### Phase 5：编写测试用例

根据算子类型，使用对应的用例模板（详见各算子文档）。

**关键点**：
- tiling_data 先设为空字符串 `""`
- 运行后从输出中获取实际值填入

### Phase 6：运行获取预期结果

```bash
# 清理覆盖率数据（重要！）
rm -f build/conv/conv3d_*/tests/ut/op_host/CMakeFiles/nn_op_tiling_ut_cases_obj.dir/*.gcda

# 运行测试
bash build.sh --ophost -u --ops=conv3d_backprop_filter_v2
# 或
bash build.sh --ophost -u --ops=conv3d_backprop_input_v2
# 或
bash build.sh --ophost -u --ops=conv3d_transpose_v2
```

### Phase 7：更新并验证

将实际 tiling_data 填入用例，重新运行验证通过。

---

## 算子对比速查

| 对比项 | backprop_input | backprop_filter | transpose_v2 |
|--------|---------------|-----------------|--------------|
| **功能** | 输入梯度 | 权重梯度 | 转置卷积(上采样) |
| **dtype** | 字符串 `"bfloat16"` | 枚举 `ge::DT_BF16` | 固定 DT_BF16 |
| **输入1** | input_size (形状描述) | fmap (特征图tensor) | input_size (Tensor) |
| **输出** | y (输入梯度) | filter (权重梯度) | y (转置卷积输出) |
| **特有属性** | enable_hf32, _op_impl_mode_enum | deterministic | output_padding, offset |
| **TilingData解析** | 分段(u32+u8+i32) | 统一int32 | 分段(u32+u8+i32) |

---

## 常用 CompileInfo

### 32核芯片 (950/3510)

```cpp
const string COMPILE_INFO_STR_950 = R"({
    "_pattern": "Conv3d_backprop_filter_v2",
    "tiling_type": "binary",
    "hardware_info": {
        "UB_SIZE": 245760,
        "L2_SIZE": 134217728,
        "L1_SIZE": 524288,
        "CORE_NUM": 32,
        "cube_core_cnt": 32,
        "vector_core_cnt": 64
    }
})";
```

### 24核芯片 (910B)

```cpp
const string COMPILE_INFO_STR_910B = R"({
    "hardware_info": {
        "UB_SIZE": 196352,
        "L2_SIZE": 33554432,
        "L1_SIZE": 524032,
        "CORE_NUM": 24,
        "cube_core_cnt": 24,
        "vector_core_cnt": 48
    }
})";
```

---

## 常见问题

### gcov覆盖率数据冲突

```
libgcov profiling error: overwriting an existing profile data with a different checksum
```

**解决**：运行前清理 `.gcda` 文件

```bash
rm -f build/conv/conv3d_*/tests/ut/op_host/CMakeFiles/*.gcda
```

### 形状参数不匹配

**排查**：
1. 检查正向Conv输出形状计算
2. 验证反向时输入输出对应关系
3. 确认 padding/stride/dilation 参数是否正确
4. 打开debug日志查看
    ```
    export ASCEND_GLOBAL_LOG_LEVEL=1            # 这是日志级别 0 debug  1 info 2 warning 3 error
    export ASCEND_SLOG_PRINT_TO_STDOUT=1        # 日志打印在屏幕
    ```
---

## 详细文档

- [Conv3dBackpropFilterV2 详细指南](references/conv3d_backprop_filter_v2.md)
- [Conv3dBackpropInputV2 详细指南](references/conv3d_backprop_input_v2.md)
- [Conv3DTransposeV2 详细指南](references/conv3d_transpose_v2.md)