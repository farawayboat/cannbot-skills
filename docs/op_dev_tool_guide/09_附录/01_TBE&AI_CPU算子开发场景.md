---
source: CANN社区版 8.5.0 算子开发工具用户指南 01.pdf
section: 9.1 TBE&AI CPU算子开发场景
pages: 293-343
---

## 9.1 TBE&AI CPU算子开发场景


### 9.1.1 基于msOpGen工具创建算子工程


9 附录
TBE&AI CPU算子开发场景
9.1 TBE&AI CPU 算子开发场景
9.1.1 基于msOpGen 工具创建算子工程
功能描述
CANN开发套件包中提供了自定义算子工程生成工具msOpGen，可基于算子原型定义
输出算子开发相关交付件，包括算子代码实现文件、算子适配插件、算子原型定义、
算子信息库定义以及工程编译配置文件。
说明
若开发者需要自定义多个AI CPU算子，需要在同一算子工程中进行实现，并将所有自定义算子
在同一工程中同时进行编译，将所有AI CPU自定义算子的实现文件编译成一个动态库文件。
使用前提
●
CANN组合包提供进程级环境变量设置脚本，供用户在进程中引用，以自动完成
环境变量设置。执行命令参考如下，以下示例均为root或非root用户默认安装路
径，请以实际安装路径为准。
# 以root用户安装toolkit包后配置环境变量
source /usr/local/Ascend/cann/set_env.sh 
# 以非root用户安装toolkit包后配置环境变量
source ${HOME}/Ascend/cann/set_env.sh 
●
安装依赖：
如下命令如果使用非root用户安装，需要在安装命令后加上--user。
pip3 install xlrd==1.2.0
使用方法
步骤1 确认需要的输入文件。
自定义算子工程生成工具支持输入三种类型的原型定义文件创建算子工程，分别为：
9 附录

●
适配昇腾AI处理器算子IR定义文件（.json）
●
TensorFlow的原型定义文件（.txt）
TensorFlow的原型定义文件可用于生成TensorFlow、Caffe、PyTorch框架的算子
工程。
●
适配昇腾AI处理器算子IR定义文件（.xlsx）
步骤2 请用户选择一种文件完成输入文件的准备工作。
●
适配昇腾AI处理器算子IR定义的json文件的准备工作
用户可从CANN软件安装后文件存储路径下的“python/site-packages/op_gen/
json_template”中获取模板文件IR_json.json，并进行修改，其文件参数配置说明
请参见表9-1。
表9-1 json 文件配置参数说明
配置字段
类型
含义
是
否
必
选
op
-
字符
串
算子的Operator Type。
是
input_de
sc
-
列表
输入参数描述。
否
name
字符
串
算子输入参数的名称。
param_type
字符
串
参数类型：
–
required
–
optional
–
dynamic
未配置默认为required。
format
列表
针对类型为Tensor的参数，配置为
Tensor支持的数据排布格式，具体请
参考《Ascend C算子开发指南》中
的“编程指南 > 概念原理和术语 >
神经网络和算子> 数据排布格式”章
节。
包含如下取值：
ND,NHWC,NCHW,HWCN,NC1HWC
0,FRACTAL_Z等。
format与type的数量需保持一致。
9 附录

配置字段
类型
含义
是
否
必
选
type
列表
算子参数的类型。
取值范围：float16（fp16）, float32
（fp32）, int8, int16, int32, uint8,
uint16, bfloat16（bf16）, bool等。
说明
不同计算操作支持的数据类型不同，详细
请参见《TBE&AI CPU算子开发接口》。
format与type的数量需保持一致。
output_d
esc
-
列表
输出参数描述。
是
name
字符
串
算子输出参数的名称。
param_type
字符
串
参数类型：
–
required
–
optional
–
dynamic
未配置默认为required。
format
列表
针对类型为Tensor的参数，配置为
Tensor支持的数据排布格式，具体请
参考《Ascend C算子开发指南》中
的“编程指南 > 概念原理和术语 >
神经网络和算子> 数据排布格式”章
节。包含如下取值：
ND,NHWC,NCHW,HWCN,NC1HWC
0,FRACTAL_Z等。
format与type的数量需保持一致。
type
列表
算子参数的类型。
取值范围：float16（fp16）, float32
（fp32）, int8, int16, int32, uint8,
uint16, bfloat16（bf16）, bool等。
说明
不同计算操作支持的数据类型不同，详细
请参见《TBE&AI CPU算子开发接口》。
format与type的数量需保持一致。
attr
-
列表
属性描述。
否
name
字符
串
算子属性参数的名称。
9 附录

配置字段
类型
含义
是
否
必
选
param_type
字符
串
参数类型：
–
required
–
optional
未配置默认为required。
type
字符
串
算子参数的类型。
包含如下取值：
int、bool、float、string、list_int、
list_float等。
default_valu
e
-
默认值

说明
–
json文件可以配置多个算子，json文件为列表，列表中每一个元素为一个算子。
–
若input_desc或output_desc中的name参数相同，则后一个会覆盖前一参数。
–
input_desc，output_desc中的type需按顺序一一对应匹配，format也需按顺序一一对
应匹配。
例如，第一个输入x的type配置为[“int8”,“int32”]，第二个输入y的type配置为
[“fp16”,“fp32”]，输出z的type配置为[“int32”,“int64”]，最终这个算子支持
输入(“int8”,“fp16”)生成int32，或者(“int32”,“fp32”)生成int64，即输入和输
出的type是垂直对应的，类型不能交叉。
–
input_desc，output_desc中的type与format需一一对应匹配，数量保持一致。type的
数据类型为以下取值（"numbertype"、"realnumbertype"、"quantizedtype"、
"BasicType"、"IndexNumberType"、"all"）时，需识别实际的type数量是否与format
数量保持一致，若数量不一致，创建工程会收到报错提示，同时format按照type的个数
进行补齐，继续生成算子工程。若type的取值为基本数据类型（如：“int32”），且
与format无法一一对应时，创建工程会收到报错提示，并停止运行。
●
TensorFlow的原型定义文件（.txt）的准备工作
TensorFlow的原型定义文件（.txt）中内容可从TensorFlow开源社区获取，例
如，Add算子的原型定义在TensorFlow开源社区中/tensorflow/core/ops/
math_ops.cc文件中，在文件中搜索“Add”找到Add对应的原型定义，内容如下
所示：
REGISTER_OP("Add")
    .Input("x: T")
    .Input("y: T")
    .Output("z: T")
    .Attr(
        "T: {half, float, int32}")
    .SetShapeFn(shape_inference::BroadcastBinaryOpShapeFn);
将以上内容另存为**.txt文件。
9 附录

说明
每个**.txt文件仅能包含一个算子的原型定义。
自定义算子工程生成工具只解析算子类型、Input、Output、Attr中内容，其他内容可以不
保存在**.txt中。
●
适配昇腾AI处理器算子IR定义的Excel文件准备工作
用户可从CANN软件安装后文件存储路径下的“toolkit/tools/msopgen/
template”目录下获取模板文件Ascend_IR_Template.xlsx进行修改。请基于
“Op”页签进行修改，“Op”页签可以定义多个算子，每个算子都包含如下参
数：
表9-2 IR 原型定义参数说明
列名称
含义
是否必
选
Op
算子的Operator Type。
是
Classify
算子相关参数的类别，包含：
–
输入：Input
–
动态输入：DYNAMIC_INPUT
–
输出：Output
–
动态输出：DYNAMIC_OUTPUT
–
属性：Attr
是
Name
算子参数的名称。
是
Type
算子参数的类型。
包含如下取值：
tensor、int、bool、float、ListInt、
ListFloat等。
是
TypeRange
针对类型为Tensor的参数，需要配置
Tensor支持的类型。
包含如下取值：
fp16,fp32,double,int8,int16,int32,int64,ui
nt8,uint16,uint32,uint64,bf16,bool等。
框架为MindSpore时，需要将Tensor的类型
值转换为MindSpore所支持的值：
I8_Default,I16_Default,I32_Default,I64_D
efault,U8_Default,U16_Default,U32_Defa
ult,U64_Default,BOOL_Default等。
否
Required
是否必须输入，有如下取值：
–
TRUE
–
FALSE
是
Doc
对应参数的描述。
否
Attr_Default_value
属性的默认值。
否
9 附录

列名称
含义
是否必
选
Format
针对类型为Tensor的参数，配置为Tensor
支持的数据排布格式。
包含如下取值：
ND,NHWC,NCHW,HWCN,NC1HWC0,FRA
CTAL_Z等。
否
Group
算子分类。
否

配置示例如下所示：
表9-3 IR 原型定义表示例
预留行
Op
Classif
y
Na
me
Type
TypeRange
Req
uire
d
D
oc
Attr_
Defau
lt_val
ue
For
ma
t
Resha
pe
INPUT
x
tens
or
fp16,fp32,double,
int8,int16,int32,in
t64,uint8,uint16,u
int32,uint64,bf16,
bool
TRU
E
-
-
ND
INPUT
shap
e
tens
or
int32,int64
FAL
SE
-
-
-
DYNA
MIC_O
UTPUT
y
tens
or
fp16,fp32,double,
int8,int16,int32,in
t64,uint8,uint16,u
int32,uint64,bf16,
bool
FAL
SE
-
-
ND
ATTR
axis
int
-
FAL
SE
-
-
ATTR
num
_axe
s
int
-
FAL
SE
-
-1
-
Resha
peD
INPUT
x
tens
or
fp16,fp32,double,
int8,int16,int32,in
t64,uint8,uint16,u
int32,uint64,bf16,
bool
TRU
E
-
-
ND
9 附录

预留行
OUTP
UT
y
tens
or
fp16,fp32,double,
int8,int16,int32,in
t64,uint8,uint16,u
int32,uint64,bf16,
bool
TRU
E
-
-
ND
ATTR
shap
e
list_i
nt
-
FAL
SE
-
{}
-
ATTR
axis
int
-
FAL
SE
-
-
ATTR
num
_axe
s
int
-
FAL
SE
-
-1
-

说明
–
请直接基于模板文件的第一个页签“Op”进行修改，实现算子的原型定义输入文件。
–
请不要删除“Op”页签的前三行以及列。
步骤3 创建算子工程。
执行如下命令，参数说明请参见表9-4。
msopgen gen -i {operator define file} -f {framework type} -c {Compute
Resource} -out {Output Path}
表9-4 参数说明
参数名称
参数描述
是否必
选
gen
用于生成算子开发交付件。
是
-i，
--input
算子定义文件路径，可配置为绝对路径或者相对路径。工
具执行用户需要有此路径的可读权限。
算子定义文件支持如下三种类型：
●适配昇腾AI处理器算子IR定义文件（.json）
●TensorFlow的原型定义文件（.txt）
●适配昇腾AI处理器算子IR定义文件（.xlsx）
是
9 附录

参数名称
参数描述
是否必
选
-f，
--framework
框架类型。
●TensorFlow框架，参数值：tf或者tensorflow
●Caffe框架，参数值：caffe
●PyTorch框架，参数值：pytorch
●MindSpore框架，参数值：ms或者mindspore
●ONNX框架，参数值：onnx
说明
所有参数值大小写不敏感。
否
-c，
--
compute_unit
算子使用的计算资源。
●针对TBE算子，配置格式为：ai_core-{Soc Version}，
ai_core与{Soc Version}之间用中划线“-”连接。
{Soc Version}的取值请根据实际昇腾AI处理器版本进
行选择。
说明
{Soc Version}请通过如下方式获取：
–
针对如下产品：在安装昇腾AI处理器的服务器执行npu-
smi info命令进行查询，获取Name信息。实际配置值为
AscendName，例如Name取值为xxxyy，实际配置值为
Ascendxxxyy。
Atlas A2 训练系列产品/Atlas A2 推理系列产品
Atlas 200I/500 A2 推理产品
Atlas 推理系列产品
Atlas 训练系列产品
–
针对如下产品，在安装昇腾AI处理器的服务器执行npu-
smi info -t board -i id -c chip_id命令进行查询，获取
Chip Name和NPU Name信息，实际配置值为Chip
Name_NPU Name。例如Chip Name取值为
Ascendxxx，NPU Name取值为1234，实际配置值为
Ascendxxx_1234。其中：
▪
id：设备id，通过npu-smi info -l命令查出的NPU ID
即为设备id。
▪
chip_id：芯片id，通过npu-smi info -m命令查出的
Chip ID即为芯片id。
Atlas A3 训练系列产品/Atlas A3 推理系列产品
基于同系列的AI处理器型号创建的算子工程，其基础功能
（基于该工程进行算子开发、编译和部署）通用。
●针对AI CPU算子，请配置为：aicpu。
说明
针对Atlas A3 训练系列产品/Atlas A3 推理系列产品，不支持
增加如下编译选项：
–
-march=armv8-a+lse
–
-march=armv8.1-a
–
-march=armv8.2-a
–
-march=armv8.3-a
是
9 附录

参数名称
参数描述
是否必
选
-out，
--output
生成文件所在路径，可配置为绝对路径或者相对路径，并
且工具执行用户具有可读写权限。
若不配置，则默认生成在执行命令的当前路径。
否
-m，
--mode
生成交付件模式。
●0：创建新的算子工程，若指定的路径下已存在算子工
程，则会报错退出。
●1：在已有的算子工程中追加算子。
默认值：0。
否
-op，
--operator
此参数针对-i为算子IR定义文件的场景。
配置算子的类型，如：Conv2DTik。
若不配置此参数，当IR定义文件中存在多个算子时，工具
会提示用户选择算子。
否
-lan，
--language
算子编码语言。
●py：基于DSL和TIK算子编程框架，使用Python编程语
言进行开发。
默认值：py。
否
-h，--help
输出帮助信息。
否

示例：
使用IR_json.json模板作为输入创建原始框架为TensorFlow的算子工程。
1.
创建算子工程。
TBE算子执行如下命令：
msopgen gen -i json_path/IR_json.json -f tf -c ai_core-{Soc Version} -out ./output_data
AI CPU算子执行如下命令：
msopgen gen -i json_path/IR_json.json -f tf -c aicpu -out ./output_data
–
-i参数请修改为IR_json.json文件的实际路径。例如："${INSTALL_DIR}/
python/site-packages/op_gen/json_template/IR_json.json"。
–
TBE算子工程的-c参数中{Soc Version}为昇腾AI处理器的型号。
2.
选择算子（可选）：
–
若输入IR_json.json文件只有一个算子原型定义或使用-op参数指定算子类型
请跳过此步骤。
–
若输入IR_json.json文件中包含多个原型定义，且没有使用-op参数指定算子
类型工具会提示输入选择的算子序号，选择算子。
工具会提示输入选择的算子序号，输入：1。
There is more than one operator in the .json file:  
1 Op_1
2 Op_2
Input the number of the op: 1
当命令行提示：Generation completed，则完成Op_1算子工程的创建。
Op_1为文件中"op"的值。
9 附录

3.
查看算子工程目录：
–
TBE算子工程目录生成在-out所指定的目录下：./output_data，目录结构如
下所示：
├── build.sh     // 编译配置入口脚本
├── cmake 
│   ├── config.cmake
│   ├── util        // 算子工程编译所需脚本及公共编译文件存放目录
├── CMakeLists.txt // 算子工程的CMakeLists.txt
├── framework      // 算子插件实现文件目录，框架为“PyTorch”的算子无需关注
│   ├── CMakeLists.txt
│   ├── tf_plugin    // 原始框架类型为TensorFlow时生成的算子适配插件代码所在目录
│       └── tensorflow_conv2_d_plugin.cc       // 算子适配插件实现文件
│       └── CMakeLists.txt
│   └── onnx_plugin   // 原始框架类型为ONNX时生成的算子适配插件代码所在目录
│       ├── CMakeLists.txt
│       └── conv2_d_plugin.cc   // 算子适配插件实现文件
├── op_proto     // 算子原型定义文件及CMakeLists文件所在目录   
│   ├── conv2_d.h
│   ├── conv2_d.cc
│   ├── CMakeLists.txt
├── tbe 
│   ├── CMakeLists.txt   
│   ├── impl    // 算子代码实现文件目录
│       └── conv2_d.py      // 算子代码实现文件
│   ├── op_info_cfg   // 算子信息库文件目录
│       └── ai_core
│                 ├── {Soc Version}         // 昇腾AI处理器类型
│                     ├── conv2_d.ini         // 算子信息库定义文件、
├── op_tiling  // 算子tiling实现文件目录，不涉及tiling实现的算子无需关注
│   ├── CMakeLists.txt   
├── scripts     // 自定义算子工程打包相关脚本所在目录
–
AI CPU算子工程目录生成在 -out 所指定的目录下：./output_data，目录结
构如下所示：
├── build.sh     // 编译配置入口脚本
├── cmake 
│   ├── config.cmake
│   ├── util        // 算子工程编译所需脚本及公共编译文件存放目录
├── CMakeLists.txt   // 算子工程的CMakeLists.txt
├── cpukernel
│   ├── CMakeLists.txt
│   ├── impl        // 算子代码实现文件目录
│   │   ├── conv2_d_kernels.cc
│   │   └── conv2_d_kernels.h
│   ├── op_info_cfg
│   │   └── aicpu_kernel
│   │       └── conv2_d.ini      // 算子信息库定义文件
│   └── toolchain.cmake
├── framework      // 算子插件实现文件目录，框架为“PyTorch”的算子无需关注
│   ├── CMakeLists.txt
│   ├── tf_plugin    // 原始框架类型为TensorFlow时生成的算子适配插件代码所在目录
│       └── tensorflow_conv2_d_plugin.cc       // 算子适配插件实现文件
│       └── CMakeLists.txt
│   └── onnx_plugin   // 原始框架类型为ONNX时生成的算子适配插件代码所在目录
│       ├── CMakeLists.txt
│       └── conv2_d_plugin.cc   // 算子适配插件实现文件
├── op_proto     // 算子原型定义文件及CMakeLists文件所在目录   
│   ├── conv2_d.h
│   ├── conv2_d.cc
│   ├── CMakeLists.txt
├── op_tiling  // 算子tiling实现文件目录，不涉及tiling实现的算子无需关注
│   ├── CMakeLists.txt
├── scripts     // 自定义算子工程打包相关脚本所在目录
步骤4 可选: 在算子工程中追加算子。
若需要在已存在的算子工程目录下追加其他自定义算子，命令行需配置“-m 1”参
数。
9 附录

### 9.1.2 算子编译部署


#### 9.1.2.1 简介


执行如下命令。
TBE算子命令示例：
msopgen gen -i json_path/*.json -f tf -c ai_core-{Soc Version}  -out ./output_data -m 1
AI CPU算子命令示例：
msopgen gen -i json_path/*.json -f tf -c aicpu -out ./output_data -m 1
●
-i参数请修改为IR_json.json文件的实际路径。例如："${INSTALL_DIR}/python/
site-packages/op_gen/json_template/IR_json.json"。
●
TBE算子工程的-c参数中{Soc Version}为昇腾AI处理器的型号。
在算子工程目录下追加*.json中的算子。MindSpore AICPU算子工程不能够添加非
MindSpore框架的算子，也不能添加MindSpore TBE的算子。
----结束
9.1.2 算子编译部署
9.1.2.1 简介
自定义算子开发完成后，需要对算子工程编译出可直接安装的自定义算子run包，然后
进行run包的安装，将自定义算子部署到CANN算子库。
●
算子工程编译的具体内容为：将算子插件实现文件、算子原型定义文件、算子信
息库定义文件分别编译成算子插件、算子原型库、算子信息库，针对AI CPU算
子，还会将AI CPU算子的实现文件编译为动态库文件。
●
算子包部署指执行自定义算子包的安装，自定义算子交付件会自动部署到算子包
安装目录下。
详细的编译部署流程如下图所示：
图9-1 自定义算子编译部署流程
说明
所有的自定义算子需要在同一算子工程中进行编译，编译成唯一的自定义算子安装包进行部署。
9 附录

#### 9.1.2.2 算子工程编译


9.1.2.2 算子工程编译
简介
算子交付件开发完成后，需要对算子工程进行编译，生成自定义算子安装包*.run，详
细的编译操作包括：
●
将AI CPU算子代码实现文件*.h与*.cc编译成libcust_aicpu_kernels.so。
●
将算子信息库定义文件*.ini编译成*.json。
●
将原型定义文件*.h与*.cc编译成libcust_op_proto.so。
●
将TensorFlow/Caffe/ONNX算子的适配插件实现文件*.h与*.cc编译成libcust_{tf|
caffe|onnx}_parsers.so。
命令行环境
说明
●
不建议对样例工程或自动生成的编译配置文件进行修改，否则可能会造成自定义算子运行失
败。
●
编译生成算子包的操作系统版本与架构需要与执行算子包部署操作的操作系统版本与架构相
同。
步骤1 在自定义算子工程的“custom.proto”文件中增加原始框架为Caffe的自定义算子的定
义。
若开发其他框架的算子，此步骤无需操作，custom.proto文件如下所示：
syntax = "proto2";
package domi.caffe;
message NetParameter {
  optional string name = 1; 
  // LayerParameter定义，保持默认，用户无需修改
  repeated LayerParameter layer = 100;  // ID 100 so layers are printed last.
}
message LayerParameter {
  optional string name = 1;  // 模型解析所需要定义，保持默认，用户无需修改。
  optional string type = 2;  // 模型解析所需要定义，保持默认，用户无需修改。
  // 在LayerParameter中添加自定义算子层的定义，ID需要保持唯一，取值原则为：不与内置caffe.proto中编号
重复，且小于5000。
  // 内置的caffe.proto存储路径为CANN软件安装后文件存储路径的“include/proto/caffe.proto”。
  optional CustomTest1Parameter custom_test1_param = 1000;  
  optional CustomTest2Parameter custom_test2_param = 1001;  
}
// 增加自定义算子层的定义
message CustomTest1Parameter {
    optional bool adj_x1 = 1 [default = false];
    optional bool adj_x2 = 2 [default = false];
}
//若自定义算子中无属性进行解析映射，则message xxParameter定义保持空，如下所示：
message CustomTest2Parameter {
}
说明
Parameter的类型（粗斜体部分）建议保持唯一，不与内置caffe.proto（CANN软件安装后文件
存储路径下的“include/proto/caffe.proto”）定义重复。
步骤2 修改build.sh脚本，配置算子编译所需环境变量。
9 附录

●
ASCEND_TENSOR_COMPILER_INCLUDE：CANN软件头文件所在路径。
请取消此环境变量的注释，并修改为CANN软件头文件所在路径，例如：
export ASCEND_TENSOR_COMPILER_INCLUDE=${INSTALL_DIR}/include
${INSTALL_DIR}请替换为CANN软件安装后文件存储路径。以root用户安装为
例，则安装后文件存储路径为：/usr/local/Ascend/cann。
●
TOOLCHAIN_DIR：AI CPU算子使用的编译器路径，请取消此环境变量的注释，
并按照下述描述修改。
–
针对Ascend EP场景，请配置为HCC编译器所在路径，例如：
export TOOLCHAIN_DIR=${INSTALL_DIR}/toolkit/toolchain/hcc
${INSTALL_DIR}请替换为CANN软件安装后文件存储路径。以root用户安装
为例，则安装后文件存储路径为：/usr/local/Ascend/cann。
●
AICPU_KERNEL_TARGET：AI CPU算子实现文件编译生成的动态库文件名称。
–
建议用户取消此环境变量的注释，并在动态库文件的名称中添加自定义唯一
后缀作为标识，例如使用软件版本号作为后缀，避免后续由于AI CPU软件升
级造成自定义AI CPU动态库文件的冲突。注意，配置的动态库文件的名称长
度不能超过84个字节。例如：
export AICPU_KERNEL_TARGET=cust_aicpu_kernels_3.3.0
–
若不配置此环境变量，使用默认值：cust_aicpu_kernels。
●
AICPU_SOC_VERSION：请选择实际硬件平台对应的昇腾AI处理器的类型。
●
vendor_name：标识自定义算子所属厂商的名称，默认值为"customize"。建议开
发者自行指定所属厂商名称，避免和其他厂商提供的算子包冲突。当前TBE自定义
算子工程中算子实现代码文件所在的目录名为impl，算子包部署后，为避免多厂
商的算子实现Python包名冲突，所在的目录名会修改为${vendor_name}_impl的
格式。
步骤3 执行算子工程编译。
●
若您是基于《TBE&AI CPU算子开发指南》的“算子开发过程 > 算子原型定义”
创建的工程，编译方法如下：
–
若您只需要编译TBE算子，请在算子工程目录下执行如下命令。
chmod +x build.sh
./build.sh -t
–
若您只需要编译AI CPU算子，请在算子工程目录下执行如下命令。
chmod +x build.sh
./build.sh -c
–
若您既需要编译TBE算子，又需要编译AI CPU算子，请在算子工程目录下执
行如下命令。
chmod +x build.sh
./build.sh
●
若您是算子工程创建（msOpGen）创建的工程，编译方法如下：
在算子工程目录下执行如下命令：
chmod +x build.sh
./build.sh
编译成功后，会在当前目录下创建build_out目录，并在build_out目录下生成自定义算
子安装包custom_opp_<target_os>_<target_architecture>.run。
9 附录

#### 9.1.2.3 算子交付件独立编译


说明
若重新进行工程编译，请先执行./build.sh clean命令进行编译文件的清理。
----结束
9.1.2.3 算子交付件独立编译
简介
获取算子开发相关交付件并按照目录结构要求存放后，可进行交付件独立编译，生成
自定义算子安装包*.run，详细的编译操作包括：
●
将AI CPU算子代码实现文件*.h与*.cc编译成libcust_aicpu_kernels.so。
●
将算子信息库定义文件*.ini编译成*.json
●
将原型定义文件*.h与*.cc编译成libcust_op_proto.so。
●
将TensorFlow/Caffe/ONNX算子的适配插件实现文件*.h与*.cc编译成libcust_{tf|
caffe|onnx}_parsers.so。
●
自动新增编译相关文件，如CMakeLists.txt。
操作步骤
步骤1 独立编译前需确保算子交付件的目录结构如下所示。
●
TBE算子交付件目录结构：
├── framework      // 算子插件实现文件目录，框架为“PyTorch”的算子无需关注
│   ├── tf_plugin    // 原始框架类型为TensorFlow时生成的算子适配插件代码所在目录
│       └── tensorflow_conv2_d_plugin.cc       // 算子适配插件实现文件
│   └── onnx_plugin   // 原始框架类型为ONNX时生成的算子适配插件代码所在目录
│       └── conv2_d_plugin.cc   // 算子适配插件实现文件
├── op_proto     // 算子原型定义文件所在目录（必要交付件）   
│   ├── conv2_d.h
│   ├── conv2_d.cc
├── tbe     // 必要交付件
│   ├── impl    // 算子代码实现文件目录
│       └── conv2_d.py      // 算子代码实现文件
│   ├── op_info_cfg   // 算子信息库文件目录
│       └── ai_core
│                 ├── {Soc Version}         //昇腾AI处理器类型
│                     ├── conv2_d.ini         // 算子信息库定义文件、
├── op_tiling  // 算子tiling实现文件目录，不涉及tiling实现的算子无需关注
●
AI CPU算子交付件目录结构：
├── framework      // 算子插件实现文件目录，框架为“PyTorch”的算子无需关注
│   ├── tf_plugin    // 原始框架类型为TensorFlow时生成的算子适配插件代码所在目录
│       └── tensorflow_conv2_d_plugin.cc       // 算子适配插件实现文件
│   └── onnx_plugin   // 原始框架类型为ONNX时生成的算子适配插件代码所在目录
│       └── conv2_d_plugin.cc   // 算子适配插件实现文件
├── op_proto     // 算子原型定义文件所在目录（必要交付件） 
│   ├── conv2_d.h
│   ├── conv2_d.cc
├── cpukernel    // 必要交付件
│   ├── impl        // 算子代码实现文件目录
│   │   ├── conv2_d_kernels.cc
│   │   └── conv2_d_kernels.h
│   ├── op_info_cfg
│   │   └── aicpu_kernel
│   │       └── conv2_d.ini      // 算子信息库定义文件
├── op_tiling  // 算子tiling实现文件目录，不涉及tiling实现的算子无需关注
步骤2 编译算子交付件。
9 附录

执行如下命令，参数说明请参见表9-5。
msopgen compile -i {operator deliverables directory} -c {CANN installation
paths}
表9-5 参数说明
参数名称
参数描述
是否必选
compile
用于编译算子交付件。
是
-i，
--input
算子交付件所在路径，可配置为绝对路径或者相对路
径。工具执行用户需要有此路径的可读权限。
是
-c，
--cann
CANN软件的安装目录。
说明
CANN包安装的真实路径（非软链接）。
否
-h，
--help
帮助提示参数。
否
-q，
--quiet
是否进行交互。
否

步骤3 编译成功后，会在算子交付件所在路径下创建build_out目录，并在build_out目录下生
成自定义算子安装包custom_opp_<target_os>_<target_architecture>.run。
步骤4 查看算子交付件所在路径，新增独立编译相关文件。
●
编译后TBE算子交付件目录结构如下所示：
├── build_out    // 新增编译输出目录       
├── build.sh     // 新增编译配置入口脚本
├── cmake       // 新增编译目录
│   ├── config.cmake
│   ├── util        
├── CMakeLists.txt    // 新增CMakeLists.txt
├── framework      // 算子插件实现文件目录，框架为“PyTorch”的算子无需关注
│   ├── CMakeLists.txt    // 新增文件
│   ├── tf_plugin    // 原始框架类型为TensorFlow时生成的算子适配插件代码所在目录
│       └── tensorflow_conv2_d_plugin.cc       // 算子适配插件实现文件
│       └── CMakeLists.txt   // 新增文件
│   └── onnx_plugin   // 原始框架类型为ONNX时生成的算子适配插件代码所在目录
│       ├── CMakeLists.txt    // 新增文件
│       └── conv2_d_plugin.cc   // 算子适配插件实现文件
├── op_proto     //算子原型定义文件及CMakeLists文件所在目录   
│   ├── conv2_d.h
│   ├── conv2_d.cc
│   ├── CMakeLists.txt     // 新增文件
├── tbe 
│   ├── CMakeLists.txt     // 新增文件
│   ├── impl    //算子代码实现文件目录
│       └── conv2_d.py      // 算子代码实现文件
│   ├── op_info_cfg   // 算子信息库文件目录
│       └── ai_core
│                 ├── {Soc Version}         // 昇腾AI处理器类型
│                     ├── conv2_d.ini         // 算子信息库定义文件、
├── op_tiling  // 算子tiling实现文件目录，不涉及tiling实现的算子无需关注
│   ├── CMakeLists.txt     // 新增文件
├── scripts     // 新增自定义算子打包相关脚本所在目录
●
编译后AI CPU算子交付件目录结构如下所示：
9 附录

#### 9.1.2.4 算子包部署


├── build_out    // 新增编译输出目录   
├── build.sh     // 新增编译配置入口脚本
├── cmake    // 新增编译目录
│   ├── config.cmake
│   ├── util        
├── CMakeLists.txt    // 新增文件
├── framework      // 算子插件实现文件目录，框架为“PyTorch”的算子无需关注
│   ├── CMakeLists.txt    // 新增文件
│   ├── tf_plugin    // 原始框架类型为TensorFlow时生成的算子适配插件代码所在目录
│       └── tensorflow_conv2_d_plugin.cc       // 算子适配插件实现文件
│       └── CMakeLists.txt   // 新增文件
│   └── onnx_plugin   // 原始框架类型为ONNX时生成的算子适配插件代码所在目录
│       ├── CMakeLists.txt     // 新增文件
│       └── conv2_d_plugin.cc   // 算子适配插件实现文件
├── op_proto     // 算子原型定义文件及CMakeLists文件所在目录   
│   ├── conv2_d.h
│   ├── conv2_d.cc
│   ├── CMakeLists.txt     // 新增文件
├── cpukernel
│   ├── CMakeLists.txt     // 新增文件
│   ├── impl        // 算子代码实现文件目录
│   │   ├── conv2_d_kernels.cc
│   │   └── conv2_d_kernels.h
│   ├── op_info_cfg
│   │   └── aicpu_kernel
│   │       └── conv2_d.ini      // 算子信息库定义文件
│   └── toolchain.cmake    // 新增编译文件
├── op_tiling    // 算子tiling实现文件目录，不涉及tiling实现的算子无需关注
│   ├── CMakeLists.txt     // 新增文件
├── scripts     // 新增自定义算子打包相关脚本所在目录
----结束
9.1.2.4 算子包部署
简介
算子部署指将算子编译生成的自定义算子安装包（*.run）部署到CANN算子库中。
推理场景下，自定义算子直接部署到开发环境的CANN算子库。
训练场景下，自定义算子安装包需要部署到运行环境的CANN算子库中。
说明
编译生成算子包的操作系统版本和架构需要与执行算子包部署操作的操作系统版本和架构相同。
命令行环境
步骤1 训练场景下，以用户身份运行，将算子工程编译生成的自定义算子包
（custom_opp_<target_os>_<target_architecture>.run）拷贝到运行环境下的任一路
径，然后参照如下步骤部署自定义算子安装包，如果您的开发环境即为运行环境，此
操作可跳过。
步骤2 在自定义算子包所在路径下，执行如下命令，安装自定义算子包。
./custom_opp_<target_os>_<target_architecture>.run --install-path=<path>
●
--install-path为可选参数，用于指定自定义算子包的安装目录，运行用户需要对
指定的安装路径有可读写权限。下文描述中的<vendor_name>为算子工程编译时
build.sh脚本中字段“vendor_name”的取值，默认为"customize"。
9 附录

–
默认安装场景，不配置--install-path参数，安装成功后会将编译生成的自定
义算子相关文件部署到${INSTALL_DIR}/opp/vendors/<vendor_name>目
录。${INSTALL_DIR}请替换为CANN软件安装后文件存储路径。例如，若安
装的Ascend-cann-toolkit软件包，安装后文件存储路径示例为：$HOME/
Ascend/cann。
说明
自定义算子包默认安装路径${INSTALL_DIR}/opp/vendors的目录权限与CANN软件包
安装用户和安装配置有关。如果因权限不足导致自定义算子包安装失败，可使用--
install-path参数并配置环境变量ASCEND_CUSTOM_OPP_PATH来指定安装目录（参
考指定目录安装）或者联系CANN软件包的安装用户修改vendors目录权限来解决。
–
指定目录安装场景，配置--install-path参数，安装成功后会将编译生成的自
定义算子相关文件部署到<path>/<vendor_name>目录，并在<path>/
<vendor_name>/bin目录下新增set_env.bash，写入当前自定义算子包相关
的环境变量。
说明
▪
如果部署算子包时通过配置--install-path参数指定了算子包的安装目录，则在使
用自定义算子前，需要执行source <path>/<vendor_name>/bin/set_env.bash
命令，set_env.bash脚本中将自定义算子包的安装路径追加到环境变量
ASCEND_CUSTOM_OPP_PATH中，使自定义算子在当前环境中生效。
▪
对算子样例工程进行编译生成的算子包，支持指定绝对路径和相对路径的安装方
式。
▪
对msOpGen工具创建的算子工程进行编译生成的算子包，支持指定绝对路径的安
装方式。
▪
对MindStudio创建的算子工程进行编译生成的算子包，暂不支持指定目录安装方
式。
●
若同一安装目录下已存在相同“vendor_name”的自定义算子，会出现类似如下
提示信息（以更新framework为例）：
[ops_custom]upgrade framework
caffe onnx tensorflow [INFO]: has old version in /usr/local/xxx/vendors/customize/framework:
- Overlay Installation , please enter:[o]
- Replace directory installation , please enter: [r]
- Do not install , please enter:[n]
–
输入“o”，代表覆盖安装，即若安装包中文件与已存在文件名称相同，使用
安装包中文件替换原文件；若安装包中不包含已存在文件，则已存在文件保
留。
–
输入“r”，代表全新安装，即删除安装路径下的所有文件，然后使用安装包
全新安装。
–
输入“n”，代表退出安装。
说明：后续若存在“op proto”、“op impl”、“custom.proto”等文件的安装
模式选择，请分别根据提示信息输入相应的字符。
以默认安装场景为例，部署后目录结构示例如下所示：
├── opp    //算子库目录
│   ├── vendors    //自定义算子所在目录
│       ├── config.ini     // 自定义算子优先级配置文件
│       ├── vendor_name1   // 存储对应厂商部署的自定义算子，此名字为编译自定义算子安装包时配置的
vendor_name，若未配置，默认值为customize
│           ├── op_impl
│               ├── ai_core    // TBE自定义算子实现文件及算子信息库所在目录
│                   ├── tbe      
9 附录

### 9.1.3 基于msOpST工具进行算子ST测试


│                       ├── config
│                           ├── ${soc_version}     //昇腾AI处理器类型
│                               ├── aic-${soc_version}-ops-info.json     //TBE自定义算子信息库文件
│                       ├── vendor_name1_impl               //TBE自定义算子实现代码文件
│                           ├── xx.py
│               ├── cpu          //AI CPU自定义算子实现库及算子信息库所在目录
│                   ├── aicpu_kernel
│                       ├── impl
│                           ├── libcust_aicpu_kernels.so    //AI CPU自定义算子实现库文件
│                   ├── config   
│                       ├── cust_aicpu_kernel.json          //AI CPU自定义算子信息库文件
│               ├── vector_core   //此目录预留，无需关注
│           ├── framework
│               ├── caffe       //存放Caffe框架的自定义算子插件库
│                   ├── libcust_caffe_parsers.so      //算子插件库文件，包含了自定义算子的插件解析函数
│                   ├── custom.proto  //自定义算子的原始定义，算子编译过程中会读取此文件自动解析算子原始定
义
│               ├── onnx       //存放ONNX框架的自定义算子插件库
│                   ├── libcust_onnx_parsers.so      //算子插件库文件，包含了自定义算子的插件解析函数
│               ├── tensorflow         //存放TensorFlow框架的自定义算子插件库及npu对相关自定义算子支持度的
配置文件
│                   ├── libcust_tf_parsers.so         //算子插件库文件
│                   ├── libcust_tf_scope_fusion.so    //scope融合规则定义库文件
│                   ├── npu_supported_ops.json   //Atlas 训练系列产品使用的文件
│           ├── op_proto        //自定义算子原型库所在目录
│               ├── libcust_op_proto.so   
│       ├── vendor_name2   // 存储厂商vendor_name2部署的自定义算子
注：其他目录与文件，开发者无需关注。
步骤3 配置自定义算子优先级。
多算子包共存的情况下，若不同的算子包目录下存在相同OpType的自定义算子，则以
优先级高的算子包目录下的算子为准。下面介绍如何配置算子包优先级：
●
默认安装场景
当“opp/vendors”目录下存在多个厂商的自定义算子时，您可通过配置“opp/
vendors”目录下的“config.ini”文件，配置自定义算子包的优先级。
“config.ini”文件的配置示例如下：
load_priority=vendor_name1,vendor_name2,vendor_name3
–
“load_priority”：优先级配置序列的关键字，不允许修改。
–
“vendor_name1,vendor_name2,vendor_name3”：自定义算子厂商的优先
级序列，按照优先级从高到低的顺序进行排列。
●
指定目录安装场景
指定目录安装场景下，如果需要多个自定义算子包同时生效，分别执行各算子包
安装路径下的set_env.bash脚本即可。每次脚本执行都会将当前算子包的安装路
径追加到ASCEND_CUSTOM_OPP_PATH环境变量的最前面。因此可以按照脚本执
行顺序确定优先级：脚本执行顺序越靠后，算子包优先级越高。
比如先执行source <path>/vendor_name1/bin/set_env.bash，后执行source
<path>/vendor_name2/bin/set_env.bash，vendor_name2算子包的优先级高
于vendor_name1。ASCEND_CUSTOM_OPP_PATH示例如下：
ASCEND_CUSTOM_OPP_PATH=<path>/vendor_name2:<path>/vendor_name1
●
指定目录安装场景下安装的算子包优先级高于默认方式安装的算子包。
----结束
9.1.3 基于msOpST 工具进行算子ST 测试
9 附录

#### 9.1.3.1 简介


#### 9.1.3.2 生成测试用例定义文件


9.1.3.1 简介
功能描述
CANN开发套件包中提供了ST测试工具：msOpST，支持生成算子的ST测试用例并在硬
件环境中执行。具有如下功能：
●
根据算子信息库定义文件（*.ini）生成算子测试用例定义文件（*.json），作为算
子ST测试用例的输入。
●
根据算子测试用例定义文件生成ST测试数据及测试用例执行代码，在硬件环境上
执行算子测试用例。
●
自动生成运行报表（st_report.json）功能，报表记录了测试用例信息及各阶段运
行情况。
●
根据用户定义并配置的算子期望数据生成函数，回显期望算子输出和实际算子输
出的对比测试结果。
使用前提
●
使用此工具生成算子测试用例前，需要将要测试的算子部署到算子库中。
●
PyTorch框架的安装请参见《Ascend Extension for PyTorch 软件安装指南》。
补充说明
msOpST工具其他参数说明可参考表9-6。
表9-6 参数说明
参数名称
参数描述
说明
get_shape
获取shape。
机机接口，用户无需关
注。
change_shape
修改shape。
gen
生成acl_op.json。
gen_testcase
生成测试文件及数据。
compare
结果比对。
compare_by_path
指定路径文件结果比对。
-h，
--help
帮助提示参数。
可选参数。

9.1.3.2 生成测试用例定义文件
指导用户使用msOpST工具生成算子测试用例定义文件（*.json），作为算子ST测试用
例的输入。
9 附录

使用方法
步骤1 获取待测试算子的信息定义文件（.ini）路径。
msOpST工具根据待测算子信息库定义文件（.ini）生成算子ST测试用例定义文件，在
算子工程文件中算子信息库定义文件路径如下所示。
├── cpukernel                             //AI CPU算子文件目录
│   ├── CMakeLists.txt
│   ├── impl        //算子代码实现文件目录
│   │   ├── xx_kernels.cc
│   │   └── xx_kernels.h
│   ├── op_info_cfg
│   │   ├── xx_kernel
│   │       ├── xx.ini                //算子信息库定义文件
│   └── toolchain.cmake
├── tbe                                    //TBE算子文件目录
│   ├── CMakeLists.txt   
│   ├── impl       //算子代码实现文件目录
│       └── xx.py       //算子代码实现文件
│   ├── op_info_cfg     //算子信息库文件目录
│       └── ai_core
│                 ├── {Soc Version}       //昇腾AI处理器类型
│                     ├── xx.ini         //算子信息库定义文件
ini文件在TBE算子工程下的路径为：“tbe/op_info_cfg/ai_core/{Soc Version}/
xx.ini”，{Soc Version}为昇腾AI处理器的类型。
ini文件在AI CPU算子工程下的路径为：“cpukernel/op_info_cfg/aicpu_kernel/
xx.ini”。
说明
若进行AI CPU自定义算子ST测试，请不要改变算子工程的目录结构。因为该工具会根据算子信
息库定义文件所在算子工程的目录找到算子原型定义文件，并根据算子原型定义文件生成算子测
试用例定义文件。
步骤2 执行如下命令生成算子测试用例定义文件，参数说明请参见表9-7。
msopst create -i {operator define file} -out {output path} -m {pb file} -q
表9-7 参数说明
参数名称
参数描述
是否必选
create
用于生成算子测试用例定义文件（*.json）。
是
-i，--input
算子信息库定义文件路径（*.ini文件），可配置
为绝对路径或者相对路径。
说明：输入的算子信息库定义文件（*.ini）仅能
包含一个算子的定义。
是
-out，--output
生成文件所在路径，可配置为绝对路径或者相对
路径，并且工具执行用户具有可读写权限。
若不配置，则默认生成在执行命令的当前路径。
否
9 附录

参数名称
参数描述
是否必选
-m，--model
配置为TensorFlow模型文件的路径，可配置为绝
对路径或者相对路径。
若配置此参数，工具会从TensorFlow模型文件中
获取首层算子的shape信息，并自动dump出算子
信息库定义文件中算子的shape、dtype以及属性
的value值，如果dump出的值在算子信息库定义
文件所配置的范围内，则会自动填充到生成的算
子测试用例定义文件中；否则会报错。
说明
若配置此参数，系统中需要安装1.15或2.6.5版本的
TensorFlow。
否
-q，--quiet
当前版本仅针对-m参数生效，代表是否进行人机
交互。
若不配置-q参数，则会提示用户修改获取到的模
型中的首层shape信息。
若配置了-q参数，则不会提示用户更改首层
shape信息。
否
-h，--help
输出帮助信息。
否

示例：
以add算子为例，执行如下命令:
msopst create -i OpInfoDefine/add.ini -out ./output
请将OpInfoDefine更换为算子信息库定义文件所在路径，请参见步骤1。
命令执行成功后，会在当前路径的output目录下生成算子测试用例定义文件：
Add_case_timestamp.json。
步骤3 修改测试用例定义模板文件“OpType_case_timestamp.json”。
步骤2生成的json文件为模板文件，不满足直接作为ST测试用例生成输入的要求，所以
用户需要参考此步骤，修改算子测试用例定义文件（*.json），构造测试用例，以满足
ST测试覆盖的范围。
[
      {
        "case_name":"Test_Add_001",
        "error_threshold":[0.1,0.1],
        "st_mode":"pt_python_train", 
        "run_torch_api":"torch.square",
        "op": "Add",
        "input_desc": [ 
            { 
                "name": "x1",
                "format": [
                    "ND"
                ],
                "type": [ 
                    "int32",
                    "float",
                    "float16"
                ],
                "shape": [32,16], 
9 附录

                "data_distribute": [
                    "uniform"                 
                ],
                "value_range": [
                    [
                        0.1,
                        1.0
                    ]
                ]
            },
            { 
                "name": "x2",
                "format": [
                    "ND"
                ],
                 "type": [
                    "int32",
                    "float",
                    "float16"
                ],
                "shape": [32,16], 
                "data_distribute": [
                    "uniform"
                ],
                "value_range": [
                    [
                        0.1,
                        1.0
                    ]
                ]
            }
        ],  
        "output_desc": [
            {
                "name": "y",
                "format": [
                    "ND"
                ],
                "type": [
                    "int32",
                    "float",
                    "float16"
                ],
                "shape": [32,16] 
          }
        ]
    }
]
测试用例定义文件其他配置项及说明。
●
当TBE算子信息库定义文件（*.ini）中inputx.paramType=optional时，生成的算
子测试用例中inputx的"format"为"UNDEFINED"或"RESERVED"，"type"为
"UNDEFINED"。
●
当TBE算子信息库定义文件（*.ini）中inputx.paramType=dynamic时，生成的算
子测试用例中inputx的"name"为“算子名称+编号”，编号根据dynamic_input的
个数确定，从0开始依次递增。
●
当TBE算子信息库定义文件（*.ini）中Tensor的实现format与原始format不同时，
用户需手动添加"ori_format"和"ori_shape"字段，将origin_format与
origin_shape转成离线模型需要的format与shape。
–
"ori_format"输入为原始算子支持的数据格式，个数必须与format个数保持
一致。
–
"ori_shape"输入为shape根据format和ori_format转换的结果。
9 附录

用户可基于如上模板进行修改，“*.json”文件支持的全量字段说明如下表所示。不同
场景下的测试用例定义文件的样例可参见9.1.3.4 测试用例定义文件配置样例。
表9-8 算子测试用例定义json 文件
参数
说明
case_name
-
必选。
String类型。
测试用例的名称。
op
-
必选。
String类型。
算子的类型。不允许为空。
error_thres
hold
-
可选。
配置自定义精度标准，取值为含两个元素的列表：
"[threshold1，threshold2]"
●threshold1：算子输出结果与标杆数据误差阈值，若
误差大于该值则记为误差数据。
●threshold2：误差数据在全部数据占比阈值。若误差
数据在全部数据占比小于该值，则精度达标，否则精
度不达标。
取值范围为："[0.0,1.0]"。
说明
若测试用例json文件和执行msopst命令时均配置该参数，以执
行msopst命令时配置的精度标准进行比对。若均未配置，则以
执行msopst命令时默认精度标准[0.01,0.05]进行比对。
st_mode
-
可选。
String类型。
ST测试模式，其值为："ms_python_train"，表示
Mindspore的算子工程（仅Atlas 训练系列产品支持）；
"pt_python_train"，表示PyTorch框架下的算子工程。
run_torch_
api
-
可选。
配置torch_api调用算子的接口，其值为：
"torch.square"，“square”为接口名称，请根据实际情
况配置。
9 附录

参数
说明
expect
-
可选。
用户期望的测试结果状态。属性支持以下两种类型，默
认值为“success”。
●success：表示期望测试用例运行成功。若模型转换
失败，流程将提前终止，用户可查看ATC工具相关日
志定位问题。
●failed：表示期望测试用例运行失败。若用户需要运
行异常用例，可修改expect字段为failed。若模型转
换失败，流程将继续执行。
在统计结果中，依据STCaseReport中的status和expect
是否一致统计，一致则统计至“success count”，不一
致则统计至“failed count”。
fuzz_impl
-
可选，String类型。
若用户需要生成大量测试用例，可利用fuzz测试参数生
成脚本辅助生成。此种场景下，用户需要手工添加此字
段，配置fuzz测试参数生成脚本的绝对路径或者相对路
径：函数名，fuzz测试参数生成脚本的实现方法请参见
步骤4。
说明
不建议用户调用其它用户目录下的fuzz测试参数生成脚本，以
避免提权风险。
fuzz_case_
num
-
可选。
int类型。
在添加了“fuzz_impl”参数的情况下，需要手工添加此
字段，配置利用fuzz测试参数生成脚本生成测试用例数
量，范围为1~2000。
input_desc
-
必选。
算子输入描述。
说明
所有input_desc中参数取值的个数都要一致，否则测试用例生
成会失败。
例如：input1的format支持的类型个数2，则input2的format支
持的类型个数也需要为2。
同理，所有inputx中的type、shape、data_distribute和
value_range的取值个数也需要保持一致。
9 附录

参数
说明
-
name
可选。
算子为动态多输入场景时，“name”为必选配置，请配
置为算子信息库中“inputx.name”参数的名称+编号，
编号从“0”开始，根据输入的个数按照0，1，2......，
依次递增。
例如，算子信息文件中指定的输入个数为4个，则
input_desc中需要配置4个输入描述，name分别为
“xxx0”、"xxx1"、“xxx2”、“xxx3”，其中xxx为输
入参数的名称。
动态多输入场景的配置示例可参见•若算子的输入个数不
确定（动态多输入场景）。
9 附录

参数
说明
-
format
必选。
String或者String的一维数组。
输入Tensor数据的排布格式，不允许为空。
常见的数据排布格式如下：
●NCHW
●NHWC
●ND：表示支持任意格式。
●NC1HWC0：5维数据格式。其中，C0与微架构强相
关，该值等于Cube单元的size，例如16；C1是将C维
度按照C0切分：C1=C/C0，若结果不整除，最后一份
数据需要padding到C0。
●FRACTAL_Z：卷积的权重的格式。
●FRACTAL_NZ：分形格式，在Cube单元计算时，输出
矩阵的数据格式为NW1H1H0W0。整个矩阵被分为
（H1*W1）个分形，按照column major排布，形状
如N字形；每个分形内部有（H0*W0）个元素，按照
row major排布，形状如z字形。考虑到数据排布格
式，将NW1H1H0W0数据格式称为Nz格式。其中，
H0,W0表示一个分形的大小，示意图如下所示：
●RESERVED：预留，当format配置为该值，则type必
须配置为“UNDEFINED”，代表算子的此输入可
选。
●fuzz：使用fuzz测试参数生成脚本自动批量生成值。
9 附录

参数
说明
-
ori_format
可选。
String或者String的一维数组，支持以下两种取值：
●配置为输入数据的原始format。
当算子实现的format与原始format不同时，需要配置
此字段；若不配置此字段，默认算子实现的format与
原始format相同。
●配置为“fuzz”，表示使用fuzz测试参数生成脚本自
动批量生成值。
-
type
必选。
String或者String的一维数组。
输入数据支持的数据类型。
●bool
●int8
●uint8
●int16
●uint16
●int32
●int64
●uint32
●uint64
●float16
●float32
●float
●bfloat16（仅Atlas A2 训练系列产品/Atlas A2 推理
系列产品支持该数据类型）
●double（仅AI CPU算子支持该数据类型）
●complex64（仅AI CPU算子支持该数据类型）
●complex128（仅AI CPU算子支持该数据类型）
●UNDEFINED：表示算子的输入类型为可选。
●fuzz：使用fuzz测试参数生成脚本自动批量生成值。
输入数据类型为复数场景的配置示例可参见•若算子的输
入输出类型为复数，测试用例定义文件如...。
9 附录

参数
说明
-
shape
必选。
●int类型。一维或者二维数组。
输入Tensor支持的形状。
–
支持静态shape输入的场景：
shape维度以及取值都为固定值，该场景下不需要
配置shape_range参数。
–
支持动态shape输入的场景：
shape中包含-1，例如：(200, -1)表示第二个轴长
度未知。该场景下需要与shape_range参数配合使
用，用于给出“-1”维度的取值范围。
●String类型，“fuzz”。
支持fuzz，使用fuzz测试参数生成脚本自动批量生成
值。
●空
如果format和type为UNDEFINED时shape允许为
空。
需要注意，配置的shape需要与format相匹配。
-
ori_shape
可选。
●int类型。一维或者二维数组。
输入数据的原始shape。当算子实现的shape与原始
shape不同时，需要配置此字段。
●String类型，“fuzz”。
支持fuzz，使用fuzz测试参数生成脚本自动批量生成
值。
若不配置此字段，默认算子实现的shape与原始shape一
致。
-
typical_sh
ape
可选。
●int类型。一维或者二维数组。
实际用于测试的shape。
若配置的“shape”字段中含有-1时，用户需要在算
子测试用例定义文件中新增“typical_shape”字段，
给定出固定shape值，用于实际测试。
●String类型，“fuzz”。
支持fuzz，使用fuzz测试参数生成脚本自动批量生成
值。
9 附录

参数
说明
-
shape_ran
ge
可选。
●int类型。一维或者二维数组。
当算子支持动态shape时，此字段表示支持的shape
范围。
默认值为：[[1,-1]]。表示shape可以取1到无穷。
例如：shape配置为(200, -1)，shape_range配置为
[[1,-1]]时，则代表shape第二个维度的取值为1到无
穷。
●String类型，“fuzz”。
支持fuzz，使用fuzz测试参数生成脚本自动批量生成
值。
-
is_const
可选。
bool类型。
●true：若用户需要配置常量输入的用例，则配置该字
段，其值为true。
●false：若该字段值为false，则需要配置张量输入用
例。
输入为常量的配置示例可参见•若算子的某个输入为常
量，测试用例定义文件如下所...。
-
data_distri
bute
必选。
String或者String的一维数组。
使用哪种数据分布方式生成测试数据，支持的分布方式
有：
●uniform：返回均匀分布随机值
●normal：返回正态分布（高斯分布）随机值
●beta：返回Beta分布随机值
●laplace：返回拉普拉斯分布随机值
●triangular：返回三角形分布随机值
●relu：返回均匀分布+Relu激活后的随机值
●sigmoid：返回均匀分布 + sigmoid激活后的随机值
●softmax：返回均匀分布 + softmax激活后的随机值
●tanh：返回均匀分布 + tanh激活后的随机值
●fuzz：使用fuzz测试参数生成脚本自动批量生成值
9 附录

参数
说明
-
value_rang
e
必选。
●int类型或者float类型。一维或者二维数组。
取值范围，不能为空。
为[min_value, max_value]且min_value
<=max_value。
●String类型，“fuzz”。
支持fuzz，使用fuzz测试参数生成脚本自动批量生成
值
-
value
可选。
String或者Tensor数组。
若用户需要指定输入数据时，可通过增加“value”字段
进行配置。有如下两种配置方式：
●直接输入Tensor数据，如Tensor的值为[1,2,3,4]。
"value": [1,2,3,4]
●输入二进制数据文件的路径，如数据文件为test.bin
时。
"value": "../test.bin"
二进制数据bin文件需用户自行准备。可以输入绝对
路径，也可以输入测试用例定义文件的相对路径。
●配置为“fuzz”，使用fuzz测试参数生成脚本自动批
量生成值。
说明
若用户添加了“value”字段，“data_distribute”和
“value_range”字段将会被忽略。同时需要保证
“format”,"type"，"shape"字段的值与“value”数据对
应，且每个用例只能测试一种数据类型。配置示例可参见•
若指定固定输入，例如ReduceSum的axe...。
output_des
c
-
必选。
算子输出描述。
说明
output_desc中参数取值的个数都要与input_desc一致，否则测
试用例生成会失败。
例如：inputx的format支持的类型个数2，则output的format支
持的类型个数也需要为2。
-
name
可选。String类型。
输出参数名称。
算子为动态多输出场景时，“name”为必选配置，请配
置为算子信息库中“outputx.name”参数的名称+编
号，编号从“0”开始，根据输出的个数按照0，1，
2......，依次递增。
例如，算子信息文件中指定的输出个数为4个，则
output_desc中需要配置4个输出描述，name分别为
“xxx0”、"xxx1"、“xxx2”、“xxx3”，其中xxx为输
出参数的名称。
9 附录

参数
说明
-
format
必选。
String或者String的一维数组。
输出Tensor数据的排布格式，不允许为空。
支持如下数据排布格式：
●NCHW
●NHWC
●ND：表示支持任意格式。
●NC1HWC0：5维数据格式。其中，C0与微架构强相
关，该值等于Cube单元的size，例如16；C1是将C维
度按照C0切分：C1=C/C0，若结果不整除，最后一份
数据需要padding到C0。
●FRACTAL_Z：卷积的权重的格式。
●FRACTAL_NZ：分形格式，在Cube单元计算时，输出
矩阵的数据格式为NW1H1H0W0。整个矩阵被分为
（H1*W1）个分形，按照column major排布，形状
如N字形；每个分形内部有（H0*W0）个元素，按照
row major排布，形状如z字形。考虑到数据排布格
式，将NW1H1H0W0数据格式称为Nz格式。其中，
H0,W0表示一个分形的大小，示意图如下所示：
●fuzz：使用fuzz测试参数生成脚本自动批量生成值。
9 附录

参数
说明
-
ori_format
可选。
String或者String的一维数组。
●当算子实现的format与原始format不同时，需要配置
此字段，配置为数据的原始format。
●配置为“fuzz”，表示使用fuzz测试参数生成脚本自
动批量生成值。
若不配置此字段，默认算子实现的format与原始format
相同。
-
type
必选。
String或者String的一维数组或“fuzz”。
输出数据支持的数据类型。
●bool
●int8
●uint8
●int16
●uint16
●int32
●int64
●uint32
●uint64
●float16
●float32
●float
●bfloat16（仅Atlas A2 训练系列产品/Atlas A2 推理
系列产品支持该数据类型）
●double（仅AI CPU算子支持该数据类型）
●complex64（仅AI CPU算子支持该数据类型）
●complex128（仅AI CPU算子支持该数据类型）
●fuzz：使用fuzz测试参数生成脚本自动批量生成值。
-
shape
必选。
●int类型。一维或者二维数组。
输入Tensor支持的形状。
●String类型，“fuzz”。
支持fuzz，使用fuzz测试参数生成脚本自动批量生成
值。
9 附录

参数
说明
-
ori_shape
可选。
●int类型。一维或者二维数组。
输入数据的原始shape。当算子实现的shape与原始
shape不同时，需要配置此字段。
●String类型，“fuzz”。
支持fuzz，使用fuzz测试参数生成脚本自动批量生成
值。
若不配置此字段，默认算子实现的shape与原始shape一
致。
attr
-
可选。
-
name
若配置attr，则为必选。
String类型。
属性的名称，不为空。
-
type
若配置attr，则为必选。
String类型。
属性支持的类型。
●bool
●int
●float
●string
●list_bool
●list_int
●list_float
●list_string
●list_list_int
●data_type：如果attr中的value值为数据类型时，
type值必须为data_type
9 附录

参数
说明
-
value
若配置attr，则为必选。
属性值，根据type的不同，属性值不同。
●如果“type”配置为“bool”，“value”取值为true
或者false。
●如果“type”配置为“int”，“value”取值为整形
数据。
●如果“type”配置为“float”，“value”取值为浮
点型数据。
●如果“type”配置为“string”，“value”取值为字
符串，例如“NCHW”。
●如果“type”配置为“list_bool”，“value”取值示
例：[false, true]。
●如果“type”配置为“list_int”，“value”取值示
例：[1, 224, 224, 3]。
●如果“type”配置为“list_float”，“value”取值
示例：[1.0, 0.0]。
●如果“type”配置为“list_string”，“value”取值
示例：["str1", "str2"]
●如果“type”配置为“list_list_int”，“value”取值
示例：[[1, 3, 5, 7], [2, 4, 6, 8]]
●如果“type”配置为“data_type”，“value”支持
如下取值：int8、int32、int16、int64、uint8、
uint16、uint32、uint64、float、float16、
float32、bool、double、complex64、
complex128、bfloat16
●“value”值配置为“fuzz”时，表示使用fuzz测试参
数生成脚本自动批量生成值。
calc_expect
_func_file
-
可选。
String类型。
算子期望数据生成函数对应的文件路径及算子函数名
称，如："/home/test/test_*.py:function"
其中，/home/test/test_*.py为算子期望数据生成函数的
实现文件，function为对应的函数名称。
须知
不建议用户调用其它用户目录下的期望数据生成脚本，以避免
提权风险。

步骤4 若用户需要自动生成大量测试用例，请参考此步骤用实现fuzz测试参数生成脚本
（.py）并配置测试用例定义文件（.json）。
1.
实现fuzz测试参数生成脚本。该脚本可以自动生成测试用例定义文件中
input_desc、output_desc、attr内除了name的任何参数。
9 附录

下面以随机生成shape和value参数为例，创建一个fuzz_shape.py供用户参考。该
示例会随机生成一个1-4维，每个维度取值范围在1-64的shape参数，用于ST测
试。
a.
导入脚本所需依赖。
import numpy as np
b.
实现fuzz_branch()方法，若用户自定义随机生成待测试参数的方法名，需要
在算子测试用例定义文件中配置fuzz_impl字段。
def fuzz_branch():
    # 生成测试参数shape值
    dim = random.randint(1, 4)
    x_shape_0 = random.randint(1, 64)
    x_shape_1 = random.randint(1, 64)
    x_shape_2 = random.randint(1, 64)
    x_shape_3 = random.randint(1, 64)
    if dim == 1:
        shape = [x_shape_0]
    if dim == 2:
        shape = [x_shape_0, x_shape_1]
    if dim == 3:
        shape = [x_shape_0, x_shape_1, x_shape_2]
    if dim == 4:
        shape = [x_shape_0, x_shape_1, x_shape_2, x_shape_3]
    # 根据shape随机生成x1、x2的value
    fuzz_value_x1 = np.random.randint(1, 10, size=shape)
    fuzz_value_x2 = np.random.randint(1, 10, size=shape)
    # 用字典数据结构返回shape值，将生成的shape值返回给input_desc的x1、x2和output_desc的y
的shape参数。其中x1、x2、y测试用例定义文件输入、输出的name。
    return {"input_desc": {"x1": {"shape": shape,"value": fuzz_value_x1}, 
                           "x2": {"shape": shape,"value": fuzz_value_x2}},
            "output_desc": {"y": {"shape": shape}}}
▪
该方法生成测试用例定义文件input_desc、output_desc、attr内除了
name的任何参数，用户可自定义实现参数的生成方法，以满足算子测试
的需求。
▪
该方法的返回值为字典格式，将该方法生成的参数值以字典的方式赋值
给算子进行st测试。返回的字典结构与测试用例定义文件中参数结构相
同。
2.
配置测试用例定义文件。
a.
添加“fuzz_impl”字段，值为“fuzz生成测试参数的脚本的相对路径或绝对
路径：函数名”，如：“conv2d_fuzz.py:fuzz_branch”若自定义的随机生成
待测试参数的方法，请将fuzz_branch配置为自定义方法名，若不配置默认使
用fuzz_branch方法。
b.
添加“fuzz_case_num”字段，值为利用fuzz脚本生成多少条测试用例，如：
2000。
c.
将需要自动生成的参数的值设为"fuzz"。
详细的参数说明可参见表9-8。
算子测试用例定义文件的示例如下所示：
[
    {
        "case_name":"Test_Add_001",         
        "op": "Add",                             
        "fuzz_impl": "./fuzz_shape.py:fuzz_branch",   //配置fuzz测试参数生成脚本路径:函数名
        "fuzz_case_num": 2000,   //配置生成测试用例数量
         "input_desc": [            // 算子的输入描述
              {                     //算子的第一个输入
                "name": "x1",
                "format": [
9 附录

                    "ND"       //删除多余值，保留一个与自动生成shape参数相匹配的值
                ],
                "type": [
                    "float16"  //删除多余值，保留一个与自动生成shape参数相匹配的值
                ],
                "shape":"fuzz",     // 修改自动生成参数的值为“fuzz”
                "data_distribute": [
                    "uniform"
                ],
                "value_range": [
                    [
                        0.1,
                        1.0
                    ]
                ],    
                "value": "fuzz"    
             {                     //算子的第二个输入
                "name": "x2",
                 "format": [
                    "ND"          //删除多余值，保留一个与自动生成shape参数相匹配的值
                ],
                "type": [
                    "float16"     //删除多余值，保留一个与自动生成shape参数相匹配的值 
                ],
                "shape":"fuzz",  //  修改自动生成参数的值为“fuzz”
                "data_distribute": [
                    "uniform"
                ],
                "value_range": [
                    [
                        0.1,
                        1.0
                    ]
                ],       
                "value": "fuzz" 
            }
        ],  
        "output_desc": [                       //算子的输出描述，必选，含义同输入Tensor描述
            {
                "name": "y",
                "format": [
                    "ND"                     //删除多余值，保留一个与自动生成shape参数相匹配的值
                ],
                "type": [
                    "float16"         //删除多余值，保留一个与自动生成shape参数相匹配的值
                ],
                "shape":"fuzz"       //  修改自动生成参数的值为“fuzz”
    }
]
说明
–
测试用例定义文件中参数为“fuzz”的输入、输出或属性需要有“name”参数，若没
有请手动添加“name”参数，如： "name": "y"。
–
若测试用例定义文件中存在参数值为“fuzz”的情况下，其他各参数取值需唯一，并且
与fuzz测试参数生成脚本生成的参数不矛盾，如：shape参数为“fuzz”，且生成的
shape为[1, 3, 16, 16]，对应的format也应该是支持4维的。
步骤5 若用户需要得到实际算子输出与期望输出的比对结果，需要参考此步骤自定义期望数
据生成函数。
1.
自定义实现add算子期望数据生成函数。
在Python文件中实现算子期望数据生成函数，文件目录和文件名称可自定义，如
“/home/test/test_add_st.py”。
例如Add算子的期望数据生成函数实现如下：
9 附录

#### 9.1.3.3 生成/执行测试用例


def calc_expect_func(x1, x2, y):    
    res = x1["value"] + x2["value"]
    return [res, ]
说明
用户需根据开发的自定义算子完成算子期望数据生成函数。测试用例定义文件中的全部
Input、Output、Attr的name作为算子期望数据生成函数的输入参数，若Input是可选输
入，请将该输入指定默认值传参。
例如，某算子输入中的x3为可选输入时，定义该算子的期望数据生成函数如下。
def calc_expect_func(x1, x2, x3=None, y=None)
2.
在ST测试用例定义文件“OpType_xx.json”中增加比对函数。配置算子测试用例
定义文件。
在步骤1中的算子测试用例定义文件Add_case_timestamp.json增加
"calc_expect_func_file"参数，参数值为"/home/test/
test_add_st.py:calc_expect_func"。
[
    {
        "case_name":"Test_Add_001",         
        "op": "Add",                             
        "calc_expect_func_file": "/home/test/test_add_st.py:calc_expect_func",   //配置生成算子期望
输出数据的实现文件
        "input_desc": [...]
        ...
        ...
    }
]
----结束
9.1.3.3 生成/执行测试用例
指导用户根据算子测试用例定义文件生成ST测试数据及测试用例执行代码，在硬件环
境上执行算子测试用例。
开发环境与运行环境合设场景
步骤1 请参见2 环境准备，配置CANN软件所需基本环境变量。
步骤2 ST测试用例执行时，会使用AscendCL接口加载单算子模型文件并执行，所以需要配置
AscendCL应用编译所需其他环境变量，如下所示。
export DDK_PATH=${INSTALL_DIR}
export NPU_HOST_LIB=${INSTALL_DIR}/{arch-os}/devlib
说明
●
${INSTALL_DIR}请替换为CANN软件安装后文件存储路径。以root用户安装为例，则安装后
文件存储路径为：/usr/local/Ascend/cann。
●
{arch-os}中arch表示操作系统架构，os表示操作系统。
步骤3 执行如下命令生成/执行测试用例。
msopst run -i {*.json}  -soc {soc version}  -out {output path} -c {case name} -d {device id} -conf {msopst.ini 
path} -err_thr "[threshold1,threshold2]"
9 附录

表9-9 参数说明
参数名称
参数描述
是否必选
run
用于执行算子的ST测试用例。
是
-i，--input
算子测试用例定义文件（*.json）的路径，可配置
为绝对路径或者相对路径。
此处的json文件为执行msopst create命令后的输
出，算子测试用例定义文件的详细说明请参见表
9-8。
是
-soc, --soc_version
配置为昇腾AI处理器的类型。
说明
如果无法确定具体的<soc_version>，则在安装昇腾AI处
理器的服务器执行npu-smi info命令进行查询，在查询
到的“Name”前增加Ascend信息，例如“Name”对
应取值为xxxyy，实际配置的<soc_version>值为
Ascendxxxyy。
是
-out，--output
生成文件所在路径，可配置为绝对路径或者相对
路径，并且工具执行用户具有可读写权限。若不
配置该参数，则默认生成在执行命令的当前路
径。
否
-c，--case_name
●配置为需要执行的case的名字，若需要同时运
行多个case，多个case之间使用逗号分隔。
●若配置为“all”，或者不配置此参数，代表执
行所有case。
否
-d，--device_id
NPU设备ID，设置运行ST测试用例的昇腾AI处理
器的ID。
若未设置此参数，默认为：0。
否
-err_thr，--
error_threshold
配置自定义精度标准，取值为含两个元素的列
表："[threshold1，threshold2]"
●threshold1：算子输出结果与标杆数据误差阈
值，若误差大于该值则记为误差数据。
●threshold2：误差数据在全部数据占比阈值。
若误差数据在全部数据占比小于该值，则精度
达标，否则精度不达标。
默认值为："[0.01,0.05]"。
取值范围为："[0.0,1.0]"。
说明
●
配置的列表需加引号以避免一些问题。例如配置
为：-err_thr "[0.01,0.05]"。
●
若测试用例json文件和执行msopst命令时均配置该
参数，以执行msopst命令时配置的精度标准进行比
对。若均未配置，则以执行msopst命令时默认精度
标准[0.01,0.05]进行比对。
否
9 附录

参数名称
参数描述
是否必选
-conf，--
config_file
ST测试高级功能配置文件（msopst.ini）存储路
径，可配置为绝对路径或者相对路径。
msopst.ini配置文件的详细说明请参见表9-10。
用户可通过修改msopst.ini配置文件，实现如下高
级功能：
●ST测试源码可编辑
●已编辑的ST测试源码可执行
●设置Host日志级别环境变量
●设置日志是否在控制台显示
●设置atc模型转换的日志级别
●设置atc模型转换运行环境的操作系统类型及
架构
●设置模型精度
●读取算子在昇腾AI处理器上运行的性能数据
否
-err_report，--
error_report
针对比对失败的用例，获取算子期望数据与实际
用例执行结果不一致的数据。若未设置此参数，
默认为：“false”。
●true：针对比对失败的用例，将算子期望数据
与实际用例执行结果不一致的数据保存在
{case.name}_error_report.csv文件中。
●false：不保存比对失败的数据结果。
说明
–
设置此参数为“true”时，获取的比对数据会根
据每个case_name生成独立的csv文件，
{case.name}_error_report.csv文件所在目录为
{output_path}/{time_stamp}/
{op_type}/run/out/test_data/data/
st_error_reports。
–
单个csv文件保存数据的上限为5万行，超过则依
次生成新的.csv文件，文件命名如：
{case.name}_error_report0.csv。
否
-h，--help
输出帮助信息。
否

●
msopst.ini文件获取路径为：${INSTALL_DIR}/python/site-packages/bin/。
${INSTALL_DIR}请替换为CANN软件安装后文件存储路径。以root用户安装为
例，则安装后文件存储路径为：/usr/local/Ascend/cann。
●
msopst.ini文件参数说明如下表所示。
9 附录

表9-10 msopst.ini 文件参数说明
参数
值
说明
only_gen_without_ru
n
–
True
–
False（默认）
msOpST工具运行模
式。
详情请参见表9-11。
only_run_without_ge
n
–
True
–
False（默认）
performance_mode
–
True
–
False
获取算子性能模式。
若设置为True，运行
成功后在run/out/
prof/JOBxxx/
summary目录下生成
一系列性能结果文
件，用户只需查看
op_summary_0_1.cs
v即可。
该功能需要配置
CANN包安装环境变
量，请根据实际安装
路径修改。
export install_path=/
home/HwHiAiUser/
Ascend/cann
ASCEND_GLOBAL_L
OG_LEVEL
–
0：DEBUG级别
–
1：INFO级别
–
2：WARNING级别
–
3：ERROR级别（默认）
–
4：NULL级别，不输出日志
设置Host日志级别环
境变量。
ASCEND_SLOG_PRIN
T_TO_STDOUT
–
0：屏幕不打印输出（默
认）
–
1：屏幕打印输出
日志屏幕打印控制。
9 附录

参数
值
说明
atc_singleop_advanc
e_option
--log参数取值:
–
debug：输出debug/info/
warning/error/event级别的
运行信息
–
info：输出info/warning/
error/event级别的运行信息
–
warning：输出warning/
error/event级别的运行信息
–
error：输出error/event级别
的运行信息（默认）
–
null：不输出日志信息
--precision_mode参数取值:
–
force_fp16：表示算子支持
fp16和fp32时，强制选择
fp16（默认）
–
force_fp32：表示算子支持
fp16和fp32时，强制选择
fp32
–
allow_fp32_to_fp16：表示
如果算子支持fp32，则保留
原始精度fp32；如果不支持
fp32，则选择fp16
–
must_keep_origin_dtype：
表示保持原图精度
–
allow_mix_precision：表示
混合精度模式
--host_env_os参数取值：
linux：表示设置操作系统类型
为linux
--host_env_cpu参数取值:
–
x86_64：表示设置操作系统
架构为x86_64
–
aarch64：表示设置操作系
统架构为aarch64
示例：
atc_singleop_advance_option = "--
log=info --host_env_os=linux --
host_env_cpu=aarch64 --
precision_mode=force_fp16"
设置单算子模型转换
高级选项。
若模型编译环境的操
作系统及其架构与模
型运行环境不一致
时，则需使用--
host_env_os和--
host_env_cpu参数设
置模型运行环境的操
作系统类型。如果不
设置，则默认取模型
编译环境的操作系统
架构，即atc所在环境
的操作系统架构。
HOST_ARCH
–
X86_64：X86_64架构
–
aarch64：arm64架构
示例：
HOST_ARCH="aarch64"
执行机器的架构。
一般在分设场景下配
置该参数。
9 附录

参数
值
说明
TOOL_CHAIN
g++ path：g++工具链路径
示例：
TOOL_CHAIN="/usr/bin/g++"
c++编译器路径，配
置时以g++结尾。
一般在分设场景下配
置该参数。

表9-11 msOpST 的运行模式
模
式
only_gen_without_
run
only_run_without
_gen
运行模式
False
False
既生成ST测试代码，又运行
ST测试代码。
True
True/False
只生成ST测试代码，不运行
ST测试代码。
False
True
不生成ST测试代码，只运行
ST测试代码。

●
命令行执行示例：
–
不启用msOpST工具的高级功能，执行如下命令生成ST测试用例并执行。
msopst run -i xx/Add_case_timestamp.json -soc {soc version} -out ./output
–
启动msOpST工具的高级功能，仅生成ST测试用例，用户修改ST测试用例
后，再执行ST测试用例。
i.
执行命令，编辑msopst.ini文件
vim ${INSTALL_DIR}/python/site-packages/bin/msopst.ini
${INSTALL_DIR}请替换为CANN软件安装后文件存储路径。以root用户
安装为例，则安装后文件存储路径为：/usr/local/Ascend/cann。
将msOpST工具的运行模式修改为模式2，按照表9-11修改
“only_gen_without_run”和“only_run_without_gen”参数的取值。
只生成ST测试代码，不运行ST测试代码。
ii.
执行如下命令生成ST测试源码。
msopst run -i xx/Add_case_timestamp.json -soc {soc version} -out ./output -conf xx/
msopst.ini
-conf参数请修改为msopst.ini配置文件的实际路径。
ST测试用例生成后，用户可根据需要自行修改ST测试用例代码。
iii.
修改msopst.ini文件，修改运行模式为仅执行ST测试用例。
执行命令，编辑msopst.ini文件
vim ${INSTALL_DIR}/python/site-packages/bin/msopst.ini
将msOpST工具的运行模式修改为模式3，按照表9-11修改
“only_gen_without_run”和“only_run_without_gen”参数的取值。
不生成ST测试代码，只运行ST测试代码。
iv.
执行如下命令运行已修改的ST测试源码。
msopst run -i xx/Add_case_timestamp.json -soc {soc version} -out ./output -conf xx/
msopst.ini
9 附录

步骤4 查看执行结果。
●
若运行模式为仅生成ST测试用例代码，不执行ST测试用例，会在-out指定的目录
下生成时间戳目录，时间戳目录下将生成以算子的OpType命名的存储测试用例代
码的文件夹，目录结构如下所示：
 {time_stamp}
│   ├── OpType
│   │   ├── CMakeLists.txt            // 编译规则文件
│   │   ├── inc                       // 测试用例代码所用头文件
│   │   │   └── common.h
│   │   │   └── op_execute.h
│   │   │   └── op_runner.h
│   │   │   └── op_test_desc.h
│   │   │   └── op_test.h
│   │   ├── run                       // 测试用例执行相关文件存储目录
│   │   │   └── out
│   │   │       └── test_data
│   │   │          └── config
│   │   │             └── acl.json      //用于进行acl初始化，请勿修改此文件
│   │   │             └── acl_op.json   // 用于构造单算子模型文件的算子描述文件
│   │   │          └── data
│   │   │             └── expect
│   │   │             └── Test_xxx.bin
│   │   ├── src
│   │   │   └── CMakeLists.txt    // 编译规则文件
│   │   │   └── common.cpp         // 公共函数，读取二进制文件函数的实现文件 
│   │   │   └── main.cpp            // 初始化算子测试用例并执行用例
│   │   │   └── op_execute.cpp        //针对单算子调用的AscendCL接口进行了封装
│   │   │   └── op_runner.cpp         //加载单算子模型文件进行执行的接口进行了封装
│   │   │   └── op_test.cpp          //定义了算子的测试类
│   │   │   └── op_test_desc.cpp      //对算子测试用例信息的加载和读入
│   │   │   └── testcase.cpp             //测试用例的定义文件
●
若运行模式为既生成ST测试代码，又运行ST测试代码，命令执行完成后，会打印
测试用例执行结果，并会在-out指定的目录下生成时间戳目录，时间戳目录下将
生成以算子的OpType命名的存储测试用例及测试结果的文件夹，目录结构如下所
示：
 {time_stamp}
│   ├── OpType
│   │   ├── build
│   │   │   └── intermediates             //编译产生中间文件
│   │   │       └── xxx
│   │   ├── CMakeLists.txt    // 编译规则文件
│   │   ├── inc
│   │   │   ├── common.h
│   │   │   ├── op_execute.h
│   │   │   ├── op_runner.h
│   │   │   ├── op_test_desc.h
│   │   │   └── op_test.h
│   │   ├── run                           // 测试用例执行相关文件存储目录
│   │   │   └── out
│   │   │       ├── fusion_result.json
│   │   │       ├── main           // 算子测试用例执行的可执行文件
│   │   │       ├── op_models         // 单算子的离线模型文件
│   │   │          ├── xx.om
│   │   │       ├── result_files
│   │   │          ├── result.txt
│   │   │          ├── Test_xxx_output_x.bin   // 运行测试用例生成的结果数据的二进制文件
│   │   │       └── test_data         //测试数据相关文件存储目录
│   │   │          ├── config
│   │   │             ├── acl_op.json    // 用于构造单算子模型文件的算子描述文件
│   │   │             ├── acl.json       //用于进行acl初始化，请勿修改此文件
│   │   │          ├── data                //构造的测试数据
│   │   │             ├──expect
│   │   │                 ├──Test_xxxx.bin      //期望的输出结果的二进制文件
│   │   │             ├──st_error_reports
│   │   │                 ├──Test_xxxx.csv       //用于保存比对结果不一致的数据
│   │   │             ├──Test_xxxx.bin      //测试数据的二进制文件
9 附录

│   │   └── src
│   │       ├── CMakeLists.txt    // 编译规则文件
│   │       ├── common.cpp         // 公共函数，读取二进制文件函数的实现文件
│   │       ├── main.cpp            // 初始化算子测试用例并执行用例
│   │       ├── op_execute.cpp        //针对单算子调用的AscendCL接口进行了封装
│   │       ├── op_runner.cpp         //加载单算子模型文件进行执行的接口进行了封装
│   │       ├── op_test.cpp          //定义了算子的测试类
│   │       ├── op_test_desc.cpp      //对算子测试用例信息的加载和读入
│   │       └── testcase.cpp             //测试用例的定义文件
│   └── st_report.json        //运行报表
命令运行成功后会生成报表st_report.json，保存在“The st_report saved in”路
径下，记录了测试的信息以及各阶段运行情况。
同时，st_report.json报表可以对比测试结果，如果用户运行出问题，也可基于报
表查询运行信息，以便问题定位。
表9-12 st_report.json 报表主要字段及含义
字段
说明
run_cmd
-
-
命令行命令。
report_list
-
-
报告列表，该列表中可包含多个
测试用例的报告。
trace_detail
-
运行细节。
st_case_info
测试信息，包含如下内容。
–
expect_data_path：期望计
算结果路径。
–
case_name：测试用例名
称。
–
input_data_path：输入数据
路径。
–
planned_output_data_paths
：实际计算结果输出路径。
–
op_params：算子参数信
息。
stage_result
运行各阶段结果信息，包含如下
内容。
–
status：阶段运行状态，表示
运行成功或者失败。
–
result：输出结果
–
stage_name：阶段名称。
–
cmd：运行命令。
case_name
-
测试名称。
status
-
测试结果状态，表示运行成功或
者失败。
expect
-
期望的测试结果状态，表示期望
运行成功或者失败。
9 附录

字段
说明
summary
-
-
统计测试用例的结果状态与期望
结果状态对比的结果。
test case
count
-
测试用例的个数。
success
count
-
测试用例的结果状态与期望结果
状态一致的个数。
failed count
-
测试用例的结果状态与期望结果
状态不一致的个数。

----结束
开发环境和运行环境分设场景
步骤1 根据运行环境的架构在开发环境上搭建环境。
1.
请参见2 环境准备，根据运行环境架构安装对应的CANN开发套件包（开发环境和
运行环境架构相同时，无需重复安装CANN开发套件包）。
2.
ST测试用例执行时，会使用AscendCL接口加载单算子模型文件并执行，需要在开
发环境上根据运行环境的架构配置AscendCL应用编译所需其他环境变量。
–
当开发环境和运行环境架构相同时，环境变量如下所示。
export DDK_PATH=${INSTALL_DIR}
export NPU_HOST_LIB=${INSTALL_DIR}/{arch-os}/devlib
–
当开发环境和运行环境架构不同时，环境变量如下所示。
export DDK_PATH=${INSTALL_DIR}/{arch-os}
export NPU_HOST_LIB=${INSTALL_DIR}/{arch-os}/devlib
说明
–
${INSTALL_DIR}请替换为CANN软件安装后文件存储路径。以root用户安装为例，则安
装后文件存储路径为：/usr/local/Ascend/cann。
–
{arch-os}中arch表示操作系统架构（需根据运行环境的架构选择），os表示操作系统
（需根据运行环境的操作系统选择）。
步骤2 在开发环境启动msOpST工具的高级功能，仅生成ST测试用例。
1.
执行命令，编辑msopst.ini文件。
vim ${INSTALL_DIR}/python/site-packages/bin/msopst.ini
${INSTALL_DIR}请替换为CANN软件安装后文件存储路径。以root用户安装为
例，则安装后文件存储路径为：/usr/local/Ascend/cann。
2.
将msOpST工具的运行模式修改为模式2，按照表9-11修改
“only_gen_without_run”和“only_run_without_gen”参数的取值。只生成ST
测试代码，不运行ST测试代码。
3.
若开发环境和运行环境架构不同，按照表9-10修改“HOST_ARCH”和
“TOOL_CHAIN”参数的取值。
4.
执行如下命令生成ST测试源码。
msopst run -i {*.json} -soc {soc version} -out {output path} -conf xx/msopst.ini
-conf参数请修改为msopst.ini配置文件的实际路径。ST测试用例生成后，用户可
根据需要自行修改ST测试用例代码。
9 附录

#### 9.1.3.4 测试用例定义文件配置样例


5.
执行完成后，将在{output path}下生成ST测试用例，并使用g++编译器生成可执
行文件main。同时，屏幕打印信息中展示此次一共运行几个用例，测试用例运行
的情况，并生成报表st_report.json，保存在打印信息中“The st report saved
in”所示路径下，报表具体信息请参见表9-12。
步骤3 请参见2 环境准备，在运行环境上安装CANN软件并配置所需基本环境变量。
步骤4 执行测试用例。
1.
将开发环境的算子工程目录的run目录下的out文件夹拷贝至运行环境任一目录，
例如上传到/home/HwHiAiUser/Ascend_project/run_add/目录下。
2.
在运行环境中执行out文件夹下的可执行文件。
进入out文件夹所在目录，执行如下命令：
chmod +x main
./main
步骤5 查看运行结果。
执行完成后，打印信息会显示此次用例运行的情况，如图9-2所示。
图9-2 运行结果
----结束
9.1.3.4 测试用例定义文件配置样例
●
Less算子的测试用例定义文件“Less_case.json”如下所示。
[
    {
        "case_name": "Test_Less_001",       //测试用例名称
        "op": "Less",                       //算子的类型
        "input_desc": [                     //算子输入描述
            {                               //第一个输入
                "format": ["ND"],            
                "type": ["int32","float"],
                "shape": [12,32],
                "data_distribute": [       //生成测试数据时选择的分布方式
                    "uniform"
                ],
                "value_range": [      //输入数据的取值范围
                    [
                        1.0,
                        384.0
                    ]
                ]
            },
            {                                //第二个输入
                "format": ["ND"],
                "type": ["int32","float"],
                "shape": [12,32],
                "data_distribute": [
                    "uniform"
                ],
                "value_range": [
                    [
                        1.0,
                        384.0
                    ]
                ]
            }
9 附录

        ],
        "output_desc": [                    //算子的输出
            {
                "format": ["ND"],
                "type": ["bool","bool"],
                "shape": [12,32]
            }
        ]
    },
    {
        "case_name": "Test_Less_002",
        "op": "Less",
        "input_desc": [
            {                               
             ...
            },
            {                   
             ... 
            }
        ],
        "output_desc": [
            {
              ...
            }
        ]
    }
]
●
若算子包含属性，测试用例定义文件如下所示。
[
    {
        "case_name":"Test_Conv2D_001",        //测试用例名称
        "op": "Conv2D",                      // 算子的Type，唯一
        "input_desc": [            // 算子的输入描述
            {                     //算子的第一个输入
                "format": [      //用户在此处配置待测试的输入Tensor的排布格式
                    "ND",
                    "NCHW"
                ],
                "type": [         // 输入数据支持的数据类型
                    "float",
                    "float16"
                ],
                "shape": [8,512,7,7],     // 输入Tensor的shape，用户需要自行修改
                "data_distribute": [            //生成测试数据时选择的分布方式
                    "uniform"                 
                ],
                "value_range": [      // 输入数据值的取值范围
                    [
                        0.1,
                        200000.0
                    ]
                ]
            },
            {                     //算子的第二个输入
                "format": [
                    "ND",
                    "NCHW"
                ],
                "type": [
                    "float",
                    "float16"
                ],
                "shape": [512,512,3,3],
                "data_distribute": [
                    "uniform"
                ],
                "value_range": [
9 附录

                    [
                        0.1,
                        200000.0
                    ]
                ]
            }
        ],  
        "output_desc": [                       //必选，含义同输入Tensor描述
            {
                "format": [
                    "ND",
                    "NCHW"
                ],
                "type": [
                    "float",
                    "float16"
                ],
                "shape": [8,512,7,7]
            }
        ],
        "attr": [                           // 算子的属性
            {
                "name": "strides",          //属性的名称
                "type": "list_int",         // 属性的支持的类型
                "value": [1,1,1,1]          // 属性值，跟type的类型对应
            },
           {
                "name": "pads",
                "type": "list_int",
                "value": [1,1,1,1]
            },
            {
                "name": "dilations",
                "type": "list_int",
                "value": [1,1,1,1]
            }
        ]
    }
]
●
若指定固定输入，例如ReduceSum的axes参数，测试用例定义文件如下所示。
[
    {
    "case_name": "Test_ReduceSum_001",
        "op": "ReduceSum",
        "input_desc": [
            {
                "format": ["ND"],
                "type": ["int32"],         //若需要设置value,则每个用例只能测试一种数据类型
                "shape": [3,6,3,4],
                "data_distribute": [
                    "uniform"
                ],
                "value_range": [
                    [
                        -384,
                    ]
                ]
            },
        {
        "format": ["ND"],
                "type": ["int32"],
                "shape": [2],
                "data_distribute": [
                    "uniform"
                ],
                "value_range": [
                    [
9 附录

                        -3,
                    ]
                ],
        "value":[0,2]            //设置具体值，需要与shape对应
            }
    ],
    "output_desc": [
            {
                "format": ["ND"],
                "type": ["int32"],
                "shape": [6,4]
            }
        ],
    "attr":[
        {
        "name":"keep_dims",
        "type":"bool",
        "value":false
        }
    ]
    }
]
●
若算子属性的type为类型，测试用例定义文件如下所示。
[
    {
    "case_name": "Test_ArgMin_001",
        "op": "ArgMin",
        "input_desc": [
            {
            ...
            },
        {
            ...
            }
    ],
    "output_desc": [
            {
            ...
            }
        ],
    "attr":[
        {
        "name":"dtype",
        "type":"data_type",
        "value":"int64"
        }
    ]
    }
]
●
若算子的输入个数不确定（动态多输入场景）。
以AddN算子为例，属性“N”的取值为3，则需要配置3个输入描述，name分别
为x0、x1、x2，即输入个数需要与属性“N”的取值匹配。
[
    {
        "op": "AddN",
        "input_desc": [
            {
        "name":"x0",
                "format": "NCHW",
                "shape": [1,3,166,166],
                "type": "float32"
            },
            {
        "name":"x1",
                "format": "NCHW",
                "shape": [1,3,166,166],
9 附录

                "type": "int32"
            },
            {
        "name":"x2"
                "format": "NCHW",
                "shape": [1,3,166,166],
                "type": "float32",
            }
        ],
        "output_desc": [
            {
                "format": "NCHW",
                "shape": [1,3,166,166],
                "type": "float32"
            }
        ],
        "attr": [
            {
                "name": "N",
                "type": "int",
                "value": 3
            }
        ]
    }
]
●
若算子的某个输入为常量，测试用例定义文件如下所示。
[
    {
        "case_name":"Test_OpType_001", 
        "op": "OpType", 
        "input_desc": [            
            {                     
                "format": ["ND"],
                "type": ["int32"],
                "shape": [1], 
                "is_const":true,           // 标识此输入为常量
                "data_distribute": [            
                    "uniform"                 
                ],
                "value":[11],              //常量的值
                "value_range": [           //min_value与max_value都配置为常量的值
                    [
                        11,
                    ]
                ]
            },
            {                     
                  ...
            }
        ],  
        "output_desc": [                     
            {
                ...
            }
        ],
    }
]
●
若算子的输入输出类型为复数，测试用例定义文件如下所示。
[
   {
        "case_name": "Test_ReduceSum_001",
        "op": "ReduceSum",
        "input_desc": [
            {
                "format": ["ND"],
                "type": [
9 附录

                    "complex64",    //输入类型为复数
                    "complex128"    //输入类型为复数
                        ],
                "shape": [3,6],
                "data_distribute": [
                    "uniform"
                ],
                "value_range": [ //实部取值范围
                    [
                        1,
                    ]
                ]
            },
         {
             "format": ["ND"],
             "type": [
                     "int32",
                     "int64"],
             "shape": [1],
             "data_distribute": [
                    "uniform"
                ],
             "value_range": [
                    [
                        1,
                    ]
                ]
            }
        ],
         "output_desc": [
            {
                "format": ["ND"],
                "type": [
                    "complex64",    //输入类型为复数
                    "complex128"    //输入类型为复数
                        ],
                "shape": [3]
            }
        ],
        "attr":[
          {
               "name":"keep_dims",
               "type":"bool",
               "value":false
          }
       ]
    }
]
9 附录