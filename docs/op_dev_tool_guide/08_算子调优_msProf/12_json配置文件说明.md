---
source: CANN社区版 8.5.0 算子开发工具用户指南 01.pdf
section: 8.12 json配置文件说明
pages: 282-285
---

## 8.12 json配置文件说明


字段名
字段解释
running_tim
e(us)
代码行的有效执行时间，单位us。

8.11.2.2 代码指令信息文件
代码指令详细信息文件core*_instr_exe.csv。
core*.veccore* 或core*.cubecore*目录下存放各计算单元的代码指令详细信息文件，例
如core0.veccore0目录下core0.veccore0_instr_exe.csv，“core0”代表核编号，
“veccore0”代表子核编号。
图8-28 core*_instr_exe.csv 文件
关键字段说明如下。
表8-30 字段说明
字段名
字段解释
instr
代码指令名称。
addr
代码指令对应的PC地址。
pipe
PIPE类型，包括指令队列和计算单元。
call_count
该指令的调用次数。
cycles
该指令在AI Vector Core/AI Cube Core上执行的cycle总数。
running_tim
e(us)
指令的有效执行时间，单位us。
detail
指令执行的详细参数。

8.12 json 配置文件说明
编写算子的定义json文件，配置参数的具体说明请参考表8-31和表8-32。
例如，json配置文件的命名为add_test.json，开发者可基于该模板修改测试数据及其他
配置参数。
{
  "kernel_name": "add_custom",
  "kernel_path": "./add_custom.o",
  "blockdim": 8,
  "mode": "ca",
  "device_id": 0,
  "magic": "RT_DEV_BINARY_MAGIC_ELF_AIVEC",
8 算子调优（msProf）

  "test_cases": [
    {
      "case_name": "Test_AddCustom_001",
      "param_desc": [
        {
          "param_type": "input",
          "type": "float16",
          "shape": [
            8,
          ],
          "data_path": "./input_x.bin",
          "name": "x"
        },
        {
          "param_type": "input",
          "type": "float16",
          "shape": [
            8,
          ],
          "data_path": "./input_y.bin",
          "name": "y"
        },
        {
          "param_type": "output",
          "type": "float16",
          "shape": [
            8,
          ],
          "name": "z"
        },
        {
          "param_type": "workspace",
          "user_workspace_size": 4096
        },
        {
          "param_type": "tiling",
          "tiling_data_size": 8,
          "tiling_data_path": "./tiling.bin"
        }
      ]
    }
  ]
}
表8-31 json 文件配置参数说明
参数名称
参数描述
类型
是否
必选
kernel_name
核函数名称。
string
是
kernel_path
核函数二进制.o文件所在路径，可配置为绝对路
径或者相对路径。
string
是
blockdim
核函数运行所需的核数，默认值：1。
int
否
mode
测试模式。
●上板：onboard
●性能仿真：ca
string
是
device_id
运行时使用昇腾AI处理器的ID，默认值：0。
int
否
8 算子调优（msProf）

参数名称
参数描述
类型
是否
必选
tiling_key
当前动态算子的tiling key。
说明
该参数仅适用于动态算子。
uint64
否
magic
算子类型。
●Cube算子：
RT_DEV_BINARY_MAGIC_ELF_AICUBE
●Vector算子：
RT_DEV_BINARY_MAGIC_ELF_AIVEC
●Mix融合算子：RT_DEV_BINARY_MAGIC_ELF
（仅Atlas A3 训练系列产品/Atlas A3 推理系
列产品和Atlas A2 训练系列产品/Atlas A2 推
理系列产品支持配置）
说明
Atlas 推理系列产品需配置为
RT_DEV_BINARY_MAGIC_ELF。
string
是
test_cases
测试数据，支持列表，每个元素包含一个用例。
详细说明可参考表8-32。
说明
算子上板或仿真调优时仅支持配置单个用例。
map
是

表8-32 test_case 参数字段说明
参数
说明
类型
是
否
必
选
case_
nam
e
-
-
测试用例的名称，需唯一。
string
是
para
m_de
sc
-
-
用例描述，支持列表，每个
元素代表一个核函数参数。
list
是
-
param_ty
pe
input/output/
workspace/
tiling/fftsAddr
参数类型。
string
是
-
type
-
输入输出数据支持的数据类
型，例如：uint8、int16、
int32、float16、float32、
float等。
说明
当“param_type”为input、
output时必选。
string
否
8 算子调优（msProf）

参数
说明
类型
是
否
必
选
-
shape
-
输入输出Tensor支持的形
状，所有输入输出Tensor需
支持相同数量的形状。
例如：[8, 3, 256, 256]。
若输入非法的形状会报错，
例如：[0]。
说明
当“param_type”为input、
output时必选。
list
否
-
data_pat
h
-
输入数据bin文件的路径。
说明
●
当“param_type”为input
时必须输入data_path或
value_range，且data_path
优先级更高。
●
若json文件的"data_path"
字段为空，需将json文件中
设置为
"data_path":"null"。json文
件具体内容请参见8.12
json配置文件说明。
string
否
-
name
-
参数名称，需唯一。
说明
当“param_type”为input、
output时必选。
string
否
-
user_wor
kspace_si
ze
-
用户设置的workspace_size
大小。
说明
当“param_type”为
workspace时必选。
int
否
-
tiling_dat
a_size
-
tiling数据大小。
说明
当“param_type”为tiling时必
选。
int
否
-
tiling_dat
a_path
-
tiling数据bin文件所在路
径。
说明
当“param_type”为tiling时必
选。
string
否
-
data_size
-
fftsAddr的data_size大小。
说明
当“param_type”为fftsAddr
时必选。
int
否

8 算子调优（msProf）