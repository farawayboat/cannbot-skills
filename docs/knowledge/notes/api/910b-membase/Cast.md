---
type: api
platform: 910b-membase
verified: true
sdk_source: "$INCLUDE_DIR/basic_api/kernel_operator_scalar_intf.h:59"
verified_date: "2026-04-07"
tags: [api, verified]
related_apis: [Cast, DataCopy]
note_id: api_Cast
aliases: [api_Cast]
---
# Cast

数据类型转换

- **SDK 来源**: `$INCLUDE_DIR/basic_api/kernel_operator_scalar_intf.h:59`
- **验证状态**: confirmed (2026-04-07)

## 签名

```cpp
template <typename T, typename U, RoundMode roundMode>
U Cast(T valueIn);
```

## 注意事项

- 操作数地址对齐要求请参见通用地址对齐约束。
- 操作数地址重叠约束请参考通用地址重叠约束。特别地，对于长度较小的数据类型转换为长度较大的数据类型时，地址重叠可能会导致结果错误。
- 每个repeat能处理的数据量取决于数据精度、AI处理器型号，如float->half转换每次迭代操作64个源/目的元素。
- 当源操作数和目的操作数位数不同时，计算输入参数以数据类型的字节较大的为准。例如，源操作数为half类型，目的操作数为int32_t类型时，为保证输出和输入是连续的，dstRepStride应设置为8，srcRepStride应设置为4。
- 当dst或src为int4b_t时，由于一个int4b_t只占半个字节，故申请Tensor空间时，只需申请相同数量的int8_t数据空间的一半。host侧目前暂不支持int4b_t，故在申请int4b_t类型的tensor时，应先申请一个类型为int8_t的tensor，再用Reinterpretcast转化为int4b_t并调用Cast指令，详见调用示例。
- 当dst或src为int4b_t时，tensor高维切分计算接口的连续模式的mask与tensor前n个数据计算接口的count必须为偶数；对于tensor高维切分计算接口的逐bit模式，对应同一字节的相邻两个比特位的数值必须一致，即0-1位数值一致，2-3位数值一致，4-5位数值一致，以此类推。
- 产品支持：Atlas A2、Atlas A3、Atlas 训练系列

## Related

- [[kc_performance_patterns_910b]] — related_apis references Cast
- [[kc_transpose_small_c_910b]] — related_apis references Cast
- [[oc_elewise_membase_template]] — related_apis references Cast
- [[pit_p027-membase-bf16-必须使用独立-cast-类]] — related_apis references Cast
