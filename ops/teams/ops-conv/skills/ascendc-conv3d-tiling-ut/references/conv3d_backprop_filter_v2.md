# Conv3dBackpropFilterV2 Tiling UT 新增指南

Conv3dBackpropFilterV2 算子用于计算卷积权重的梯度。

---

## 算子说明

- **功能**：计算 Conv3d 的权重梯度
- **输入**：fmap(特征图), filter_sizes(权重形状), out_backprop(输出梯度)
- **输出**：filter(权重梯度)

---

## 参数结构体

```cpp
struct Conv3DBpFilterV2TilingTestParam {
    string case_name;
    string soc_version;         // "3510"
    string short_soc_version;   // "3510"
    string compile_info;
    
    // 输入形状
    std::initializer_list<int64_t> fmap_ori_shape;      // {N, Cin, Din, Hin, Win}
    std::initializer_list<int64_t> fmap_shape;
    std::initializer_list<int64_t> filter_ori_shape;    // {Cout, Cin/groups, KD, KH, KW}
    std::initializer_list<int64_t> filter_shape;
    std::initializer_list<int64_t> out_backprop_ori_shape;  // {N, Cout, Dout, Hout, Wout}
    std::initializer_list<int64_t> out_backprop_shape;
    
    // 格式
    ge::Format fmap_ori_format;
    ge::Format fmap_format;
    ge::Format filter_ori_format;
    ge::Format filter_format;
    ge::Format out_backprop_ori_format;
    ge::Format out_backprop_format;
    
    // 数据类型
    ge::DataType dtype;        // 直接用枚举: ge::DT_BF16, ge::DT_FLOAT16, ge::DT_FLOAT
    
    // 算子属性
    std::vector<int64_t> strides;   // {sN, sC, sD, sH, sW}
    std::vector<int64_t> pads;      // {pD0, pD1, pH0, pH1, pW0, pW1}
    std::vector<int64_t> dilations; // {dN, dC, dD, dH, dW}
    int64_t groups;
    std::string data_format;        // "NCDHW" or "NDHWC"
    std::string padding;            // "VALID" or "SAME"
    int32_t deterministic;         // 0 或 1
    
    // 预期结果
    bool parse_result;
    bool tiling_result;
    uint32_t block_dim;
    uint64_t tiling_key;
    std::string tiling_data;
};
```

---

## 用例模板

```cpp
{"<用例名称>", "3510", "3510", COMPILE_INFO_STR_950,
 // fmap_shape: {N, Cin, Din, Hin, Win}
 {N, Cin, Din, Hin, Win}, {N, Cin, Din, Hin, Win},
 // filter_shape: {Cout, Cin/groups, KD, KH, KW}
 {Cout, CinG, KD, KH, KW}, {Cout, CinG, KD, KH, KW},
 // out_backprop_shape: {N, Cout, Dout, Hout, Wout}
 {N, Cout, Dout, Hout, Wout}, {N, Cout, Dout, Hout, Wout},
 // 格式
 ge::FORMAT_NCDHW, ge::FORMAT_NCDHW, ge::FORMAT_NCDHW, ge::FORMAT_NCDHW,
 ge::FORMAT_NCDHW, ge::FORMAT_NCDHW,
 // 数据类型
 ge::DT_BF16,
 // 算子属性
 {1, 1, strideD, strideH, strideW},           // strides
 {padD0, padD1, pH0, pH1, pW0, pW1},           // pads
 {1, 1, dilationD, dilationH, dilationW},      // dilations
 groups, "NCDHW", "VALID", deterministic,
 // 预期结果
 true, true, 32, 1, ""}  // tiling_data 先留空
```

---

## TilingData 解析方式

**统一按 int32 解析**：

```cpp
static string TilingData2Str(const gert::TilingData* tiling_data) {
    string result;
    for (size_t i = 0; i < tiling_data->GetDataSize(); i += sizeof(int32_t)) {
        result += std::to_string((reinterpret_cast<const int32_t*>(
            tiling_data->GetData())[i / sizeof(int32_t)]));
        result += " ";
    }
    return result;
}
```

---

## 完整示例

### 新增 paddingH=302 测试

```cpp
{"aclnnConvolutionBackward_3DDW_padH302", "3510", "3510", COMPILE_INFO_STR_950,
 {64, 16, 5, 489, 518}, {64, 16, 5, 489, 518},     // fmap
 {64, 16, 4, 5, 10}, {164, 16, 4, 5, 10},          // filter
 {16, 16, 2, 22, 10}, {16, 16, 2, 22, 10},         // out_backprop
 ge::FORMAT_NCDHW, ge::FORMAT_NCDHW, ge::FORMAT_NCDHW, ge::FORMAT_NCDHW,
 ge::FORMAT_NCDHW, ge::FORMAT_NCDHW, ge::DT_BF16,
 {1, 1, 1, 50, 60},                                 // strides
 {0, 0, 302, 302, 16, 16},                         // pads (paddingH=302)
 {1, 1, 1, 1, 1}, 1, "NCDHW", "VALID", 1,
 true, true, 32, 1, 
 "1 0 1 1 1 1 1 524288 16 16 16 16 16 2 22 10 5 489 518 4 5 10 1 1 1 50 60 0 0 302 302 16 16 1 1 1 16 2 2 2 2 2 16 64 208 16 16 16 1 1 4 4 0 4320 4096 0 1 1 16 22 10 1 1 0 16 0 4 0 1 32 16 800 220 0 "}
```

---

## 测试文件位置

```
conv/conv3d_backprop_filter_v2/tests/ut/op_host/
├── test_conv3d_backprop_filter_v2_tiling.cpp        # 通用Tiling测试
├── test_conv3d_backprop_filter_v2_arch35_tiling.cpp # arch35专用
└── test_conv3d_backprop_filter_v2_infershape.cpp    # InferShape测试
```

---

## 运行命令

```bash
# 清理覆盖率数据
rm -f build/conv/conv3d_backprop_filter_v2/tests/ut/op_host/CMakeFiles/nn_op_tiling_ut_cases_obj.dir/*.gcda

# 运行测试
bash build.sh --ophost -u --ops=conv3d_backprop_filter_v2
```

---

## 特有属性说明

| 属性 | 类型 | 说明 |
|------|------|------|
| deterministic | int32 | 确定性计算标志，0=非确定性，1=确定性 |

---

## 形状计算公式

**正向 Conv3d 输出**：
```
Dout = floor((Din + padD0 + padD1 - dilationD*(KD-1) - 1) / strideD + 1)
Hout = floor((Hin + padH0 + padH1 - dilationH*(KH-1) - 1) / strideH + 1)
Wout = floor((Win + padW0 + padW1 - dilationW*(KW-1) - 1) / strideW + 1)
```

**反向时参数关系**：
- fmap: {N, Cin, Din, Hin, Win}
- filter: {Cout, Cin/groups, KD, KH, KW}
- out_backprop: {N, Cout, Dout, Hout, Wout}