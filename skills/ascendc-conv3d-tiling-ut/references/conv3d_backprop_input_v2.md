# Conv3dBackpropInputV2 Tiling UT 新增指南

Conv3dBackpropInputV2 算子用于计算卷积输入的梯度。

---

## 算子说明

- **功能**：计算 Conv3d 的输入梯度
- **输入**：input_size(输出形状描述), filter(权重), out_backprop(输出梯度)
- **输出**：y(输入梯度)

---

## 参数结构体

```cpp
struct Conv3DBpInputV2TilingTestParam {
    string case_name;
    string soc_version;         // "3510"
    string short_soc_version;   // "3510"
    string compile_info;
    string dtype;               // "bfloat16", "float16", "float32", "hifloat8" (字符串!)
    
    // 输入形状
    std::initializer_list<int64_t> input_size;          // 输出形状描述 {5} 或具体维度
    std::initializer_list<int64_t> filter_ori_shape;    // {Cout, Cin/groups, KD, KH, KW}
    std::initializer_list<int64_t> filter_shape;
    std::initializer_list<int64_t> out_backprop_ori_shape;  // {N, Cout, Dout, Hout, Wout}
    std::initializer_list<int64_t> out_backprop_shape;
    std::initializer_list<int64_t> y_ori_shape;         // {N, Cin, Din, Hin, Win} 输入梯度
    std::initializer_list<int64_t> y_shape;
    
    // 格式
    ge::Format input_size_format;       // 通常是 FORMAT_ND
    ge::Format filter_ori_format;
    ge::Format filter_format;
    ge::Format out_backprop_ori_format;
    ge::Format out_backprop_format;
    ge::Format y_ori_format;
    ge::Format y_format;
    
    // 算子属性
    std::vector<int64_t> strides;   // {sN, sC, sD, sH, sW}
    std::vector<int64_t> pads;      // {pD0, pD1, pH0, pH1, pW0, pW1}
    std::vector<int64_t> dilations; // {dN, dC, dD, dH, dW}
    int64_t groups;
    std::string data_format;        // "NCDHW" or "NDHWC"
    bool enable_hf32;               // 是否启用HF32
    std::string padding;            // "VALID" or "SAME"
    int64_t _op_impl_mode_enum;     // 实现模式
    
    // 预期结果
    bool parse_result;
    bool tiling_result;
    uint32_t block_dim;
    uint64_t tiling_key;
    std::string tiling_data;
    std::string tiling_data_in_repo;
};
```

---

## 与 backprop_filter 的关键区别

| 对比项 | backprop_input | backprop_filter |
|--------|---------------|-----------------|
| **dtype** | 字符串 "bfloat16" | 枚举 ge::DT_BF16 |
| **输入1** | input_size (形状描述) | fmap (特征图tensor) |
| **输出** | y (输入梯度) | filter (权重梯度) |
| **特有属性** | enable_hf32, _op_impl_mode_enum | deterministic |
| **TilingData解析** | 分段(u32+u8+i32) | 统一int32 |

---

## dtype 动态转换

```cpp
// 在测试代码中动态转换
auto test_dtype = ge::DT_FLOAT16;
if (param.dtype == "bfloat16") {
    test_dtype = ge::DT_BF16;
} else if (param.dtype == "float32") {
    test_dtype = ge::DT_FLOAT;
} else if (param.dtype == "hifloat8") {
    test_dtype = ge::DT_HIFLOAT8;
}
```

---

## TilingData 分段解析

**分段解析（backprop_input 特有）**：

```cpp
static string TilingData2Str(const gert::TilingData* tiling_data) {
    string result;
    
    // 前8个 u32 分核参数
    uint32_t startField = 0;
    uint32_t endField = 8 * sizeof(int32_t);
    for (size_t i = startField; i < endField; i += sizeof(int32_t)) {
        result += std::to_string((reinterpret_cast<const int32_t*>(
            tiling_data->GetData())[i / sizeof(int32_t)]));
        result += " ";
    }
    
    // 中间12个 u8 类型值
    startField = endField;
    endField += 12 * sizeof(uint8_t);
    for (size_t i = startField; i < endField; i += sizeof(uint8_t)) {
        result += std::to_string((reinterpret_cast<const uint8_t*>(
            tiling_data->GetData())[i / sizeof(uint8_t)]));
        result += " ";
    }
    
    // 剩余 int32
    startField = endField;
    endField = tiling_data->GetDataSize();
    for (size_t i = startField; i < endField; i += sizeof(int32_t)) {
        result += std::to_string((reinterpret_cast<const int32_t*>(
            tiling_data->GetData())[i / sizeof(int32_t)]));
        result += " ";
    }
    
    return result;
}
```

---

## 用例模板

```cpp
{"<用例名称>", "3510", "3510", COMPILE_INFO_STR_950, "<dtype>",
 // input_size: 形状描述
 {5},  // 或具体维度
 // filter_shape: {Cout, Cin/groups, KD, KH, KW}
 {Cout, CinG, KD, KH, KW}, {Cout, CinG, KD, KH, KW},
 // out_backprop_shape: {N, Cout, Dout, Hout, Wout}
 {N, Cout, Dout, Hout, Wout}, {N, Cout, Dout, Hout, Wout},
 // y_shape (输入梯度): {N, Cin, Din, Hin, Win}
 {N, Cin, Din, Hin, Win}, {N, Cin, Din, Hin, Win},
 // 格式
 ge::FORMAT_ND, ge::FORMAT_NCDHW, ge::FORMAT_NCDHW,
 ge::FORMAT_NCDHW, ge::FORMAT_NCDHW, ge::FORMAT_NCDHW,
 // 算子属性
 {1, 1, strideD, strideH, strideW},           // strides
 {padD0, padD1, pH0, pH1, pW0, pW1},           // pads
 {1, 1, dilationD, dilationH, dilationW},      // dilations
 groups, "NCDHW", enable_hf32, "VALID", _op_impl_mode_enum,
 // 预期结果
 true, true, 32, tiling_key, "tiling_data_string", ""}
```

---

## 完整示例

### 基本用例

```cpp
{"conv3d_dx_1", "3510", "3510", COMPILE_INFO_STR_950, "bfloat16",
 {5},                              // input_size
 {512, 512, 1, 1, 1}, {512, 512, 1, 1, 1},          // filter
 {1, 512, 5, 32, 32}, {1, 512, 5, 32, 32},          // out_backprop
 {1, 512, 5, 32, 32}, {1, 512, 5, 32, 32},          // y (输入梯度)
 ge::FORMAT_ND, ge::FORMAT_NCDHW, ge::FORMAT_NCDHW,
 ge::FORMAT_NCDHW, ge::FORMAT_NCDHW, ge::FORMAT_NCDHW,
 {1, 1, 1, 1, 1}, {0, 0, 0, 0, 0, 0}, {1, 1, 1, 1, 1},
 1, "NCDHW", false, "", 0,
 true, true, 32, 16777219, 
 "1 1 1 1 1 1 32 0 2 2 1 2 2 1 16 4 4 1 0 0 0 1 512 512 512 512 32 32 32 32 5 32 32 5 32 32 1 1 1 1 1 1 1 1 0 0 0 0 0 0 0 0 0 0 0 1 1 1 1 512 176 1 256 64 176 1 1 4 4 1 0 1 0 256 0 0 0 0 0 ", ""}
```

### NDHWC 格式用例

```cpp
{"conv3d_dx_7_ndhwc", "3510", "3510", COMPILE_INFO_STR_950, "bfloat16",
 {5},
 {1280, 1, 3, 3, 640}, {1280, 1, 3, 3, 640},       // filter (NDHWC: Cout, D, H, W, Cin)
 {1, 1, 32, 32, 1280}, {1, 1, 32, 32, 1280},       // out_backprop
 {1, 1, 32, 32, 640}, {1, 1, 32, 32, 640},         // y
 ge::FORMAT_ND, ge::FORMAT_NDHWC, ge::FORMAT_NDHWC,
 ge::FORMAT_NDHWC, ge::FORMAT_NDHWC, ge::FORMAT_NDHWC,
 {1, 1, 1, 1, 1}, {0, 0, 1, 1, 1, 1}, {1, 1, 1, 1, 1},
 1, "NDHWC", false, "", 0,
 true, true, 30, 16777218, 
 "1 1 1 1 1 1 30 0 2 2 2 2 2 1 16 4 4 1 0 0 0 1 640 1280 640 1280 80 40 80 40 1 32 32 1 32 32 1 3 3 1 1 1 1 1 0 0 1 1 1 1 0 1 1 1 1 1 1 1 1 1280 64 1 352 32 64 1 1 36 36 1 0 1 0 352 0 0 0 0 0 ", ""}
```

### Group 卷积用例

```cpp
{"conv3d_dx_27_general_group_bf16", "3510", "3510", COMPILE_INFO_STR_950, "bfloat16",
 {5},
 {128, 2, 1, 1, 1}, {128, 2, 1, 1, 1},             // filter (groups=64, Cin/groups=2)
 {1, 128, 9, 128, 128}, {1, 128, 9, 128, 128},     // out_backprop
 {1, 128, 9, 128, 128}, {1, 128, 9, 128, 128},     // y
 ge::FORMAT_ND, ge::FORMAT_NCDHW, ge::FORMAT_NCDHW,
 ge::FORMAT_NCDHW, ge::FORMAT_NCDHW, ge::FORMAT_NCDHW,
 {1, 1, 1, 1, 1}, {0, 0, 0, 0, 0, 0}, {1, 1, 1, 1, 1},
 64, "NCDHW", false, "", 0,                        // groups=64
 true, true, 32, 16842754, 
 "1 1 1 1 1 1 32 0 2 2 2 2 2 1 16 4 4 8 0 0 0 1 128 128 16 16 8 8 1 1 9 128 128 9 128 128 1 1 1 8 64 1 1 1 0 0 0 0 0 0 0 0 0 0 0 1 1 1 1 16 16 1 512 16 16 1 1 1 1 1 0 1 0 512 0 0 0 0 0 ", ""}
```

---

## 测试文件位置

```
conv/conv3d_backprop_input_v2/tests/ut/op_host/
├── test_conv3d_backprop_input_v2_tiling.cpp        # 通用Tiling测试
├── test_conv3d_backprop_input_v2_arch35_tiling.cpp # arch35专用
└── test_conv3d_backprop_input_v2_infershape.cpp    # InferShape测试
```

---

## 运行命令

```bash
# 清理覆盖率数据
rm -f build/conv/conv3d_backprop_input_v2/tests/ut/op_host/CMakeFiles/nn_op_tiling_ut_cases_obj.dir/*.gcda

# 运行测试
bash build.sh --ophost -u --ops=conv3d_backprop_input_v2
```

---

## 特有属性说明

| 属性 | 类型 | 说明 |
|------|------|------|
| enable_hf32 | bool | 是否启用HF32精度模式 |
| _op_impl_mode_enum | int64 | 算子实现模式枚举值 |

---

## 形状计算公式

**正向 Conv3d 输出**：
```
Dout = floor((Din + padD0 + padD1 - dilationD*(KD-1) - 1) / strideD + 1)
Hout = floor((Hin + padH0 + padH1 - dilationH*(KH-1) - 1) / strideH + 1)
Wout = floor((Win + padW0 + padW1 - dilationW*(KW-1) - 1) / strideW + 1)
```

**反向时参数关系**：
- input_size: 描述输出 y 的形状
- filter: {Cout, Cin/groups, KD, KH, KW}
- out_backprop: {N, Cout, Dout, Hout, Wout}
- y: {N, Cin, Din, Hin, Win} (输入梯度)