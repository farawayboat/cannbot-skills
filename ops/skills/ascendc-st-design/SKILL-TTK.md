## TTK 用例CSV格式规范

### CSV表头字段规范

**必填字段：**

|字段名|说明|示例值|
|------|----|------|
|testcase_name|用例唯一标识|`aclnnAdd_00`,`aclnnConvolution_00`|
|api_name|API名称|`aclnnAdd`,`aclnnConvolution_00`,`aclnnBatchNormStats`|
|tensor_view_shapes|张量形状元组，嵌套括号表示多个张量|`"((1,2,3,4),(1,2,3,4))"`|
|tensor_dtypes|张量数据类型元组|`"('float32','float16','bfloat16','int32','int64','bool')"`|

**可选字段(按需使用)：**

|字段名|说明|示例值|
|------|----|------|
|scalar_dtypes|标量数据类型元组|`"('float32',)"`|
|attributes|API属性字典(卷积stride/padding等)|`"{'stride':[1,1,1,1],'padding':[1,1,1,1],'eps':0.1}"`|
|output_tensor_indexes|输出张量索引元组|`"(1,2)"`表示第2、3个输出|
|precision_tolerances|比较容差（相对精度）|`"((0,0),)"`表示每个输出对的容差|
|absolute_precision|绝对精度阈值|`0`|
|input_data_ranges|输入数据范围|`"((-2,2),)"`限制生成数据的取值范围|
|scalar_data_ranges|标量数据范围|`"((-8.180271129863472,),)"`|
|tensor_list_distribution|TensorList分布|`"(2,)"`指定列表中tensor数量|

### 数据类型支持

tensor_dtypes支持以下值:
-浮点：`float16`, `float32`, `bfloat16`, `float`, `double`
-整数：`int8`, `int16`, `int32`, `int64`, `uint8`, `uint16`, `uint32`, `uint64`, `int4`
-其他：`bool`

### CSV行格式示例
```csv
testcase_name,api_name,tensor_view_shapes,tensor_dtypes,scalar_dtypes,attributes,output_tensor_indexes,precision_tolerances,absolute_precision
aclnnBatchNormStats_00,aclnnBatchNormStats,"((64,10240),(10240,),(10240,))","('float16','float32','float32')","{'eps':0.1}","(1,2)",,
```

### 多用例支持

一个CSV文件可包含同类API的不同参数组合用例，每个用例独立一行：

```csv
testcase_name,api_name,tensor_view_shapes,tensor_dtypes,scalar_dtypes,attributes,output_tensor_indexes,precision_tolerances,absolute_precision
aclnnStd_00,aclnnStd,"((64,10240),(64,1))","('float16','float16')","{'dim':[1],'correction':0,'keepdim':True}","(1,)",,
aclnnStd_01,aclnnStd,"((64,10240),(64,1))","('bfloat16','bfloat16')","{'dim':[1],'correction':0,'keepdim':True}","(1,)",,
aclnnStd_02,aclnnStd,"((64,10240),(64,1))","('float32','float32')","{'dim':[1],'correction':0,'keepdim':True}","(1,)",,
```

### 生成csv脚本

generate_ttk_csv.py

生成要求：
1、避免重复生成：已有的演示文件无需重复创建
2、直接生成目标文件：不需要每次都运行整个demo脚本
3、结果文件请保存在./TTK/result/aclnn/下面，目录不存在请创建