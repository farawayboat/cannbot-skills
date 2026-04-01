---
source: CANN社区版 8.5.0 算子开发工具用户指南 01.pdf
section: 3.4 调用msOpGen算子工程
pages: 68-75
---

## 3.4 调用msOpGen算子工程


### 3.4.1 功能介绍


### 3.4.2 调用示例


使用示例
from mskpp import vtranspose, Tensor
ub_x, ub_y = Tensor("UB"), Tensor("UB")
gm_x = Tensor("GM")
ub_x.load(gm_x)
out = vtranspose(ub_x, ub_y)()
3.4 调用msOpGen 算子工程
3.4.1 功能介绍
当前，部分算子开源仓中，采用了msOpGen提供的工程模板。然而，基于此模板进行
算子调用较为复杂，且难以实现算子的轻量化调测。为了解决此类问题，我们可以利
用msKPP工具提供的3.4.3.1 mskpp.tiling_func和3.4.3.2
mskpp.get_kernel_from_binary接口，直接调用msOpGen工程中的tiling函数以及用
户自定义的Kernel函数。
说明
●
使用本功能时，算子输入输出仅支持numpy.Tensor、torch.Tensor。
●
若CANN中曾经部署过相同类型的算子（op_type），用户修改了tiling函数并重新编译，则
需要在CANN环境中重新部署该算子。
●
调用3.4.3.1 mskpp.tiling_func和3.4.3.2 mskpp.get_kernel_from_binary接口时，系统会
在当前目录下的mindstudio_mskpp_gen文件夹中生成以下中间文件，该文件仅供开发定位
使用，用户无需关注。请勿修改该文件夹及其子文件的内容，以免造成工具功能异常。
(p39) root@ubuntu:~/project/add_custom/CustomOp$ ll mindstudio_mskpp_gen/
total 388
drwxr-x---  2 root root    314 Jul 24 09:40 ./
drwxr-x--- 10 root root   4096 Jul 24 09:40 ../
-rw-------  1 root root  13042 Jul 24 09:40 _mskpp_gen_binary_launch.1.cpp
-rw-------  1 root root  13231 Jul 24 09:40 _mskpp_gen_binary_launch.2.cpp
-rw-------  1 root root  26640 Jul 24 09:40 _mskpp_gen_binary_module.1.so
-rw-------  1 root root  26640 Jul 24 09:40 _mskpp_gen_binary_module.2.so
-rw-------  1 root root   4878 Jul 24 09:40 _mskpp_gen_tiling.1.cpp
-rw-------  1 root root 141432 Jul 24 09:40 _mskpp_gen_tiling.1.so
-rw-------  1 root root   5127 Jul 24 09:40 _mskpp_gen_tiling.2.cpp
-rw-------  1 root root 141432 Jul 24 09:40 _mskpp_gen_tiling.2.so
3.4.2 调用示例
本章节以matmulleakyrelu算子工程为例，介绍如何利用msKPP工具提供的3.4.3.1
mskpp.tiling_func和3.4.3.2 mskpp.get_kernel_from_binary接口调用msOpGen工
程中的tiling函数以及用户自定义的Kernel函数，其他类型的算子操作均可参考此流程
进行操作。
环境准备
●
请参考2 环境准备，完成相关环境变量的配置。
●
单击Link获取样例工程，为进行算子检测做准备。
说明
●
${git_clone_path}为sample仓的存放路径。
●
本样例工程以Atlas A2 训练系列产品/Atlas A2 推理系列产品为例。
●
下载代码样例时，需执行以下命令指定分支版本。
git clone https://gitee.com/ascend/samples.git -b master
3 算子设计（msKPP）

具体操作
步骤1 参见环境准备中的样例工程，运行${git_clone_path}/operator/ascendc/
0_introduction/12_matmulleakyrelu_frameworklaunch目录下的install.sh脚本，生成
自定义算子工程，并进行Host侧和Kernel侧的算子实现。
bash install.sh -v Ascendxxxyy    # xxxyy为用户实际使用的具体芯片类型
步骤2 切换至自定义算子工程目录。
cd CustomOp
步骤3 编辑算子拉起脚本matmulleakyrelu.py。
import numpy as np
import mskpp
# 这个函数的入参必须和Kernel函数的入参一致
def run_kernel(input_a, input_b, input_bias, output, workspace, tiling_data):
    kernel_binary_file = "MatmulLeakyreluCustom.o"    #不同的硬件和操作系统展示的.o文件的名称稍有不同，
具体路径请参考表4-7中的-reloc参数
    kernel = mskpp.get_kernel_from_binary(kernel_binary_file, 'mix')
    return kernel(input_a, input_b, input_bias, output, workspace, tiling_data)
if __name__ == "__main__":
    # input/output tensor
    M = 1024
    N = 640
    K = 256
    input_a = np.random.randint(1, 10, [M, K]).astype(np.float16)
    input_b = np.random.randint(1, 10, [K, N]).astype(np.float16)
    input_bias = np.random.randint(1, 10, [N]).astype(np.float32)
    output = np.zeros([M, N]).astype(np.float32)
    # shape info
    inputs_info = [{"shape": [M, K], "dtype": "float16", "format": "ND"},
                   {"shape": [K, N], "dtype": "float16", "format": "ND"},
                   {"shape": [N], "dtype": "float32", "format": "ND"}]
    outputs_info = [{"shape": [M, N], "dtype": "float32", "format": "ND"}]
    attr = {}
    # 调用tiling函数
    tiling_output = mskpp.tiling_func(
        op_type="MatmulLeakyreluCustom",
        inputs_info=inputs_info, outputs_info=outputs_info, # 可选
        inputs=[input_a, input_b, input_bias], outputs=[output],
        attr=attr, # 可选
        lib_path="liboptiling.so",  # tiling代码编译产物，具体位置可参考算子编译部署中的步骤2中的目录结构
        # soc_version="", # 可选
    )
    blockdim = tiling_output.blockdim
    workspace_size = tiling_output.workspace_size
    tiling_data = tiling_output.tiling_data # numpy数组
    workspace = np.zeros(workspace_size).astype(np.uint8) # workspace需要用户自行申请
    # 调用Kernel函数
    run_kernel(input_a, input_b, input_bias, output, workspace, tiling_data)
    # 校验输出
    alpha = 0.001
    golden = (np.matmul(input_a.astype(np.float32), input_b.astype(np.float32)) + 
input_bias).astype(np.float32)
    golden = np.where(golden >= 0, golden, golden * alpha)
    is_equal = np.array_equal(output, golden)
    result = "success" if is_equal else "failed"
    print("compare {}.".format(result))
步骤4 运行脚本。
python3 matmulleakyrelu.py
----结束
3 算子设计（msKPP）

### 3.4.3 接口列表


#### 3.4.3.1 mskpp.tiling_func


3.4.3 接口列表
3.4.3.1 mskpp.tiling_func
功能说明
调用用户的tiling函数。
说明
mskpp.tiling_func不支持调用《基础数据结构和接口参考》中的。
函数原型
def tiling_func(op_type: str, inputs: list, outputs: list, lib_path: str,
                inputs_info: list = None, outputs_info: list = None, attr=None, soc_version: str = None) -> 
TilingOutput
参数说明
参数名
输入/
输出
说明
op_type
输入
需根据tiling函数的实现填写，例如AddCustom、
MatmulLeakyreluCustom等。msKPP工具查找tiling函数
的唯一依据，查找逻辑请参见lib_path参数。
数据类型：str。
必选参数。
说明
若CANN中曾经部署过相同类型的算子（op_type），用户修改了
tiling函数并重新编译，则需要在CANN环境中重新部署该算子。
inputs
输入
按Kernel函数入参顺序填入tensor信息，不使用某个参数
的情况，对应位置请传入None占位。
数据类型为list，每个元素必须是tensor或者list[tensor]，
不在inputs_info中显式指定format或者ori_format时，所
有tensor默认为ND格式。
可选参数。
outputs
输入
按Kernel函数入参顺序填入tensor信息，不使用某个参数
的情况，对应位置请传入None占位。
数据类型：list，每个元素必须是tensor或者list[tensor]，
不在inputs_info中显式指定format或者ori_format时，所
有tensor默认为ND格式。
可选参数。
3 算子设计（msKPP）

参数名
输入/
输出
说明
inputs_info
输入
按Kernel函数入参顺序填写info信息，不使用某个参数的情
况，对应位置请传入空dict或者None占位。
数据类型为list，inputs_info参数中元素的数据类型为dict
或list[dict]，每个dict的元素说明如下：
●ori_shape：输入tensor的原始维度信息。
●shape：输入tensor运行时的维度信息。
●dtype：输入tensor的数据类型，具体请参见《TBE&AI
CPU算子开发接口》的“AI CPU API > 数据类型描述 >
DataType”。
●ori_format：输入tensor的原始数据排布格式，默认为
ND，具体请参见《TBE&AI CPU算子开发接口》的“AI
CPU API > 数据类型描述 > Format”。
●format：输入tensor的数据排布格式，默认为ND，具
体请参见《TBE&AI CPU算子开发接口》的“AI CPU
API > 数据类型描述 > Format”。
●data_path：值依赖场景下，输入tensor的bin文件路
径。
举例如下：
[{"ori_shape": [8, 2048], "shape": [8, 2048], "dtype": "float16", 
"ori_format": "ND", "format": "ND"},
 {"ori_shape": [8, 2048], "shape": [8, 2048], "dtype": "float16", 
"ori_format": "ND", "format": "ND"}]
可选参数。
说明
该输入参数和inputs存在约束关系：
●
inputs为tensor时，inputs_info必须是dict。
●
inputs为list[tensor]时，inputs_info必须是list[dict]。
●
inputs为None时，inputs_info每个元素至少包含[shape,
dtype]。
3 算子设计（msKPP）

参数名
输入/
输出
说明
outputs_info
输入
存放输出的信息，不使用某个参数的情况，对应位置请传
入空dict占位。
数据类型为list，outputs_info参数中元素的数据类型为dict
或list[dict]，每个dict的元素说明如下：
●ori_shape：输出tensor的原始维度信息。
●shape：输出tensor的维度信息。
●dtype：输出tensor的数据类型，具体请参见《TBE&AI
CPU算子开发接口》的“AI CPU API > 数据类型描述 >
DataType”。
●ori_format：输出tensor的原始数据排布格式，默认为
ND，具体请参见《TBE&AI CPU算子开发接口》的“AI
CPU API > 数据类型描述 > Format”。
●format：输出tensor的数据排布格式，默认为ND，具
体请参见《TBE&AI CPU算子开发接口》的“AI CPU
API > 数据类型描述 > Format”。
●data_path：保留参数，不生效。
举例如下：
[{"shape": [8, 2048], "dtype": "float16", "format": "ND"},
 {"shape": [8, 2048], "dtype": "float16", "format": "ND"}]
可选参数。
说明
该输入参数和inputs存在约束关系：
●
outputs为tensor时，outputs_info必须是dict。
●
outputs为list[tensor]时，outputs_info必须是list[dict]。
●
outputs为None时，outputs_info每个元素至少包含[shape,
dtype]。
3 算子设计（msKPP）

参数名
输入/
输出
说明
attr
输入
tiling函数使用到的算子属性。
数据类型：dict或者list。
说明
●
dict格式键值只能包含大小写英文字母、数字、下划线。
{
  "a1": 1,
  "a2": False,
  "a3": "ssss",
  "a4": 1.2,
  "a5": [111, 222, 333],
  "a6": [111.111, 111.222, 111.333],
  "a7": [True, False],
  "a8": ["asdf", "zxcv"],
  "a9": [[1, 2, 3, 4], [5, 6, 7, 8], [5646, 2345]],
}
●
list格式，推荐使用。若某个attr需要传空列表时，必须用这种
格式（例如下面的"a10"）。
●
"name"和"value"的值只能包含大小写英文字母、数字、下
划线。
●
"dtype"：输入tensor的数据类型。
[
  {"name": "a1", "dtype": "int", "value": 1},
  {"name": "a2", "dtype": "bool", "value": False},
  {"name": "a3", "dtype": "str", "value": "ssss"},
  {"name": "a4", "dtype": "float", "value": 1.2},
  {"name": "a5", "dtype": "list_float", "value": [111.111, 111.222, 
111.333]},
  {"name": "a6", "dtype": "list_bool", "value": [True, False]},
  {"name": "a7", "dtype": "list_str", "value": ["asdf", "zxcv"]},
  {"name": "a8", "dtype": "list_list_int", "value": [[1, 2, 3, 4], [5, 6, 
7, 8], [5646, 2345]]},
  {"name": "a9", "dtype": "list_int", "value": [111, 222, 333]},
  {"name": "a10", "dtype": "list_int", "value": []},
  {"name": "a11", "dtype": "int64", "value": 2},
  {"name": "a12", "dtype": "float32", "value": 1.3},
  {"name": "a13", "dtype": "string", "value": "ssss"},
  {"name": "a14", "dtype": "list_string", "value": ["asdf", "zxcv"]},
]
可选参数。
lib_path
输入
msOpGen工程编译生成的liboptiling.so文件的路径，可在
工程目录下通过find . -name 'liboptiling.so'进行查找。
msKPP工具会按已部署算子、.so文件的查找顺序获取用户
tiling函数。
数据类型：str。
可选参数。
3 算子设计（msKPP）

参数名
输入/
输出
说明
soc_version
输入
配置为昇腾AI处理器的类型。
可选参数。
说明
●
非Atlas A3 训练系列产品/Atlas A3 推理系列产品：在安装昇
腾AI处理器的服务器执行npu-smi info命令进行查询，获取
Chip Name信息。实际配置值为AscendChip Name，例如
Chip Name取值为xxxyy，实际配置值为Ascendxxxyy。当
Ascendxxxyy为代码样例的路径时，需要配置为ascendxxxyy。
●
Atlas A3 训练系列产品/Atlas A3 推理系列产品：在安装昇腾
AI处理器的服务器执行npu-smi info -t board -i id -c chip_id
命令进行查询，获取Chip Name和NPU Name信息，实际配
置值为Chip Name_NPU Name。例如Chip Name取值为
Ascendxxx，NPU Name取值为1234，实际配置值为
Ascendxxx_1234。当Ascendxxx_1234为代码样例的路径时，
需要配置为ascendxxx_1234。
其中：
●
id：设备id，通过npu-smi info -l命令查出的NPU ID即为
设备id。
●
chip_id：芯片id，通过npu-smi info -m命令查出的Chip
ID即为芯片id。

返回值说明
参数名
说明
blockdim
用户tiling函数配置的核数。
数据类型：int。
workspace_siz
e
该值为用户自行申请的workspace大小加上 msKPP工具预留的
78,643,200Byte。
数据类型：int。
workspace
msKPP工具为用户申请的workspace空间，大小为
workspace_size。
数据类型：numpy.array。
tiling_data
存放tiling_data，用于调用Kernel函数。
数据类型：numpy.array。
tiling_key
用户tiling函数配置的tiling_key，若用户未设置，msKPP工具会默
认设置为0。
数据类型：int。

调用示例
M = 1024
N = 640
K = 256
3 算子设计（msKPP）

#### 3.4.3.2 mskpp.get_kernel_from_binary


input_a = np.random.randint(1, 10, [M, K]).astype(np.float16)
input_b = np.random.randint(1, 10, [K, N]).astype(np.float16)
input_bias = np.random.randint(1, 10, [N]).astype(np.float32)
output = np.zeros([M, N]).astype(np.float32)
# tiling data
tiling_output = mskpp.tiling_func(
    op_type="MatmulLeakyreluCustom",
    inputs=[input_a, input_b, input_bias], outputs=[output],
    lib_path="liboptiling.so",  # tiling代码编译产物 
)
3.4.3.2 mskpp.get_kernel_from_binary
功能说明
生成一个可以调用用户Kernel函数的实例。
函数原型
def get_kernel_from_binary(kernel_binary_file: str, kernel_type: str = None, tiling_key: int = None) -> 
CompiledKernel
参数说明
参数名
输入/
输出
说明
kernel_binar
y_file
输入
算子kernel.o路径，可以在工程目录下执行find . -name
'*.o'命令进行查找。
数据类型：str。
必选参数。
kernel_type
输入
算子类型。可设置为vec、 cube或mix。
若不配置该参数，msKPP工具可能会获取失败。因此，建
议手动赋值。
数据类型：str。
可选参数。
tiling_key
输入
调用用户Kernel函数时使用的tiling_key。若不配置该参
数，msKPP工具将会使用最近一次调用3.4.3.1
mskpp.tiling_func的结果。
数据类型：int。
可选参数。

返回值说明
可运行的Kernel对象。
3 算子设计（msKPP）