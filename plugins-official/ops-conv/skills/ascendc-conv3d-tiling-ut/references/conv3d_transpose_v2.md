# Conv3DTransposeV2 Tiling UT 新增指南

Conv3DTransposeV2 算子是转置卷积（反卷积），用于上采样。

---

## 算子说明

- **功能**：3D转置卷积（反卷积），用于上采样
- **输入**：input_size(输出形状描述), x(输入), filter(权重)
- **输出**：y(转置卷积输出)

---

## 参数结构体

```cpp
struct Conv3DTransposeV2TilingTestParam {
    string case_name;
    string soc_version;         // "3510" 或 "Ascend910_95"
    string short_soc_version;   // "3510"
    
    // 输入形状
    std::initializer_list<int64_t> input_size;      // 输出形状描述 {N, C, D, H, W}
    std::initializer_list<int64_t> x_ori_shape;     // 输入 {N, Cin, Din, Hin, Win}
    std::initializer_list<int64_t> x_shape;
    std::initializer_list<int64_t> filter_ori_shape;    // 权重 {Cin, Cin/groups, KD, KH, KW}
    std::initializer_list<int64_t> filter_shape;
    std::initializer_list<int64_t> y_ori_shape;     // 输出 {N, Cout, Dout, Hout, Wout}
    std::initializer_list<int64_t> y_shape;
    
    // 格式
    ge::Format input_size_format;   // 通常是 FORMAT_ND
    ge::Format x_ori_format;
    ge::Format x_format;
    ge::Format filter_ori_format;   // 可为 FORMAT_NCDHW 或 FORMAT_DHWCN
    ge::Format filter_format;
    ge::Format y_ori_format;
    ge::Format y_format;
    
    // 算子属性
    std::vector<int64_t> strides;       // {sN, sC, sD, sH, sW}
    std::vector<int64_t> pads;          // {pD0, pD1, pH0, pH1, pW0, pW1}
    std::vector<int64_t> dilations;     // {dN, dC, dD, dH, dW}
    int64_t groups;
    std::string data_format;            // "NCDHW" or "NDHWC"
    std::vector<int64_t> output_padding; // {oD, oH, oW, oD, oH} 转置卷积特有!
    int64_t offset;                     // 偏移量
    std::string padding;                // "VALID" or "SAME"
    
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

## 与其他算子的关键区别

| 对比项 | Conv3DTransposeV2 | backprop_input | backprop_filter |
|--------|-------------------|----------------|-----------------|
| **功能** | 转置卷积(上采样) | 输入梯度 | 权重梯度 |
| **特有属性** | output_padding, offset | enable_hf32, _op_impl_mode_enum | deterministic |
| **input_size处理** | 创建Tensor | 直接StorageShape | 无 |
| **dtype** | 固定DT_BF16/DT_INT32 | 字符串转换 | 枚举 |

---

## 特有属性说明

| 属性 | 类型 | 说明 |
|------|------|------|
| output_padding | vector<int64_t> | 转置卷积输出填充，用于调整输出尺寸 |
| offset | int64_t | 输出偏移量 |

---

## TilingData 分段解析

**与 backprop_input 相同的分段解析方式**：

```cpp
static string TilingData2Str(const gert::TilingData* tiling_data) {
    string result;
    
    // 前8个 u32 分核参数
    for (i = 0; i < 8*sizeof(int32_t); i += sizeof(int32_t))
    
    // 中间12个 u8 类型值
    for (i = 0; i < 12*sizeof(uint8_t); i += sizeof(uint8_t))
    
    // 剩余 int32
    for (; i < tiling_data->GetDataSize(); i += sizeof(int32_t))
    
    return result;
}
```

---

## input_size 的特殊处理

**Conv3DTransposeV2 中 input_size 需要创建 Tensor**：

```cpp
// 创建 Tensor 而非 StorageShape
size_t total_size = 0;
std::vector<int64_t> input_size(param.input_size);
auto tensor_holder = gert::Tensor::CreateFollowing(input_size.size(), ge::DT_INT64, total_size);
auto tensor = reinterpret_cast<gert::Tensor*>(tensor_holder.get());

// 设置形状和格式
tensor->MutableStorageShape().AppendDim(input_size_shape.MutableStorageShape().GetDimNum());
tensor->SetOriginFormat(param.input_size_format);
tensor->SetStorageFormat(param.input_size_format);

// 拷贝数据
memcpy_s(tensor->GetData<uint8_t>(), ..., input_size.data(), ...);
```

---

## CompileInfo 动态选择

```cpp
// 根据芯片版本选择 CompileInfo
string compileInfoPtr = COMPILE_INFO_STR_910B;  // 默认 910B
if (param.soc_version.compare("3510") == 0) {
    compileInfoPtr = COMPILE_INFO_STR_950;      // 950 (3510)
}
```

---

## 用例模板

```cpp
{"<用例名称>", "<soc_version>", "<short_soc_version>",
 // input_size: 输出形状描述
 {N, Cout, Dout, Hout, Wout},
 // x_shape (输入): {N, Cin, Din, Hin, Win}
 {N, Cin, Din, Hin, Win}, {N, Cin, Din, Hin, Win},
 // filter_shape: {Cin, Cin/groups, KD, KH, KW}
 {Cin, CinG, KD, KH, KW}, {Cin, CinG, KD, KH, KW},
 // y_shape (输出): {N, Cout, Dout, Hout, Wout}
 {N, Cout, Dout, Hout, Wout}, {N, Cout, Dout, Hout, Wout},
 // 格式
 ge::FORMAT_ND, ge::FORMAT_NCDHW, ge::FORMAT_NCDHW,
 ge::FORMAT_NCDHW, ge::FORMAT_NCDHW, ge::FORMAT_NCDHW, ge::FORMAT_NCDHW,
 // 算子属性
 {1, 1, strideD, strideH, strideW},           // strides
 {padD0, padD1, pH0, pH1, pW0, pW1},           // pads
 {1, 1, dilationD, dilationH, dilationW},      // dilations
 groups, "NCDHW",                              // groups, data_format
 {oD, oH, oW, oD, oH},                         // output_padding (转置卷积特有!)
 offset, "VALID",                              // offset, padding
 // 预期结果
 true, true, block_dim, tiling_key, "tiling_data_string", ""}
```

---

## 完整示例

### 基本用例

```cpp
{"conv3d_transpose_1", "3510", "3510",
 {1, 2, 1, 4, 4},                              // input_size
 {1, 2, 1, 4, 4}, {1, 2, 1, 4, 4},             // x (输入)
 {2, 2, 5, 2, 2}, {2, 2, 5, 2, 2},             // filter
 {1, 2, 5, 5, 5}, {1, 2, 5, 5, 5},             // y (输出)
 ge::FORMAT_ND, ge::FORMAT_NCDHW, ge::FORMAT_NCDHW,
 ge::FORMAT_NCDHW, ge::FORMAT_NCDHW, ge::FORMAT_NCDHW, ge::FORMAT_NCDHW,
 {1, 1, 1, 1, 1}, {0, 0, 0, 0, 0, 0}, {1, 1, 1, 1, 1},
 1, "NCDHW", {0, 0, 0, 0, 0}, 0, "VALID",      // output_padding, offset
 true, true, 5, 50331648, 
 "1 1 1 1 1 1 5 0 2 2 2 2 2 1 16 4 4 1 0 0 0 1 2 2 2 2 1 1 1 1 1 4 4 5 5 5 5 2 2 1 1 1 1 1 0 0 0 0 0 0 4 1 1 1 1 1 1 1 1 2 16 1 32 16 16 1 1 1 1 5 0 1 0 30 0 0 0 0 0 ", ""}
```

### Group 卷积用例

```cpp
{"conv3d_transpose_2_group", "Ascend910_95", "3510",
 {1, 16, 1, 4, 4},
 {1, 16, 1, 4, 4}, {1, 16, 1, 4, 4},
 {16, 1, 5, 2, 2}, {16, 1, 5, 2, 2},          // groups=16, Cin/groups=1
 {1, 16, 5, 5, 5}, {1, 16, 5, 5, 5},
 ge::FORMAT_ND, ge::FORMAT_NCDHW, ge::FORMAT_NCDHW,
 ge::FORMAT_NCDHW, ge::FORMAT_NCDHW, ge::FORMAT_NCDHW, ge::FORMAT_NCDHW,
 {1, 1, 1, 1, 1}, {0, 0, 0, 0, 0, 0}, {1, 1, 1, 1, 1},
 16, "NCDHW", {0, 0, 0, 0, 0}, 0, "VALID",     // groups=16
 true, true, 5, 16842754, 
 "1 1 1 1 1 1 5 0 2 2 2 2 2 1 16 4 4 16 0 0 0 1 16 16 16 16 1 1 1 1 1 4 4 5 5 5 5 2 2 1 16 1 1 1 0 0 0 0 0 0 4 1 1 1 1 1 1 1 1 16 16 1 32 64 16 1 1 1 1 5 0 1 0 30 0 0 0 0 0 ", ""}
```

### NDHWC + DHWCN 格式用例

```cpp
{"conv3d_transpose_5_general_group1_ndhwc_dhwcn", "3510", "3510",
 {1, 1, 4, 4, 2},                              // input_size (NDHWC)
 {1, 1, 4, 4, 2}, {1, 1, 4, 4, 2},             // x (NDHWC格式)
 {5, 2, 2, 2, 2}, {5, 2, 2, 2, 2},             // filter (DHWCN格式)
 {1, 5, 5, 5, 2}, {1, 5, 5, 5, 2},             // y (NDHWC格式)
 ge::FORMAT_ND, ge::FORMAT_NDHWC, ge::FORMAT_NDHWC,
 ge::FORMAT_DHWCN, ge::FORMAT_DHWCN,           // filter 用 DHWCN 格式
 ge::FORMAT_NDHWC, ge::FORMAT_NDHWC,
 {1, 1, 1, 1, 1}, {0, 0, 0, 0, 0, 0}, {1, 1, 1, 1, 1},
 1, "NCDHW", {0, 0, 0, 0, 0}, 0, "VALID",
 true, true, 5, 16777218, 
 "1 1 1 1 1 1 5 0 2 2 2 2 2 1 16 4 4 1 0 0 0 1 2 2 2 2 1 1 1 1 1 4 4 5 5 5 5 2 2 1 1 1 1 1 0 0 0 0 0 0 4 1 1 1 1 1 1 1 1 2 16 1 32 64 16 1 1 1 1 5 0 1 0 30 0 0 0 0 0 ", ""}
```

---

## 测试文件位置

```
conv/conv3d_transpose_v2/tests/ut/op_host/
├── test_conv3d_transpose_v2_tiling.cpp        # 通用Tiling测试
├── test_conv3d_transpose_v2_arch35_tiling.cpp # arch35专用
└── test_conv3d_transpose_v2_infershape.cpp    # InferShape测试
```

---

## 运行命令

```bash
# 清理覆盖率数据
rm -f build/conv/conv3d_transpose_v2/tests/ut/op_host/CMakeFiles/nn_op_tiling_ut_cases_obj.dir/*.gcda

# 运行测试
bash build.sh --ophost -u --ops=conv3d_transpose_v2
```

---

## 转置卷积输出形状计算

```
Dout = (Din - 1) * strideD - 2*padD + dilationD*(KD-1) + output_paddingD + 1
Hout = (Hin - 1) * strideH - 2*padH + dilationH*(KH-1) + output_paddingH + 1
Wout = (Win - 1) * strideW - 2*padW + dilationW*(KW-1) + output_paddingW + 1
```

**参数关系**：
- input_size: 描述输出 y 的形状 {N, Cout, Dout, Hout, Wout}
- x: 输入 {N, Cin, Din, Hin, Win}
- filter: {Cin, Cin/groups, KD, KH, KW}
- y: 输出 {N, Cout, Dout, Hout, Wout}