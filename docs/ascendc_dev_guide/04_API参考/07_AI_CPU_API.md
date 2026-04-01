---
source: CANN社区版 8.5.0 Ascend C算子开发指南 01.pdf
section: 4.7 AI CPU API
pages: 2494-2498
---

## 4.7 AI CPU API


### 4.7.1 printf


4.7 AI CPU API
4.7.1 printf
产品支持情况
产品
是否支持
Atlas A3 训练系列产品/Atlas A3 推理系列产品
√
Atlas A2 训练系列产品/Atlas A2 推理系列产品
√
Atlas 200I/500 A2 推理产品
x
Atlas 推理系列产品AI Core
x
Atlas 推理系列产品Vector Core
x
Atlas 训练系列产品
x

功能说明
该接口提供AI CPU算子Kernel调试场景下的格式化输出功能，默认将输出内容解析并
打印在屏幕上。使用时需要包含头文件aicpu_api.h。
函数原型
void printf(const char* fmt, ...)
4 API 参考

参数说明
参数名
输入/输
出
描述
fmt
输入
格式控制字符串，包含两种类型的对象：普通字符和转换说
明。
●普通字符将原样不动地打印输出。
●转换说明并不直接输出而是用于控制printf中参数的转换
和打印。每个转换说明都由一个百分号字符（%）开
始，以转换说明结束，从而说明输出数据的类型 。
支持的转换类型包括：
–
%d / %i：输出十进制数，支持打印的数据类型：
bool/int8_t/int16_t/int32_t/int64_t
–
%f：输出实数，支持打印的数据类型：float/half
–
%x：输出十六进制整数，支持打印的数据类型：
int8_t/int16_t/int32_t/int64_t/uint8_t/uint16_t/
uint32_t/uint64_t
–
%s：输出字符串
–
%u：输出unsigned类型数据，支持打印的数据类
型：bool/uint8_t/uint16_t/uint32_t/uint64_t
–
%p：输出指针地址
...
输入
附加参数，个数和类型可变的参数列表：根据不同的fmt字
符串，函数可能需要一系列的附加参数，每个参数包含了一
个要被插入的值，替换了fmt参数中指定的每个%标签。参
数的个数应与%标签的个数相同。

返回值说明
无
约束说明
●
该接口仅支持通过<<<...>>>调用，并在异构编译场景使用。
●
该接口不支持打印除换行符之外的其他转义字符。
●
该接口使用Dump功能，所有使用Dump功能的接口在每个核上Dump的数据总量
不可超过1M。请开发者自行控制待打印的内容数据量，超出则不会打印。
●
使用该接口时，若采用bisheng命令行编译，开发者需要手动链接相关的静态库；
而使用CMake编译时，框架会自动处理链接问题，无需开发者额外关注。具体编
译命令如下：通过--cce-aicpu-laicpu_api为Device链接libaicpu_api.a，通过--cce-
aicpu-L指定libaicpu_api.a的库路径。
$bisheng -O2 foo.aicpu --cce-aicpu-L${INSTALL_DIR}/lib64/device/lib64 --cce-aicpu-laicpu_api -I$
{INSTALL_DIR}/include/ascendc/aicpu_api -c -o foo.aicpu.o
${INSTALL_DIR}请替换为CANN软件安装后文件存储路径。以root用户安装为
例，则安装后文件存储路径为：/usr/local/Ascend/cann。
4 API 参考

### 4.7.2 assert


调用示例
在算子Kernel侧实现代码中需要输出日志信息的地方调用printf接口打印相关内容。样
例如下：
#include "aicpu_api.h"
// 整型打印：
AscendC::printf("fmt string %d\n", 0x123);
// 浮点型打印：
float a = 3.14;
AscendC::printf("fmt string %f\n", a);
// 指针打印：
int b = 10;
int *c = &b;
AscendC::printf("TEST %p\n", c);
程序运行时打印效果如下：
fmt string 291
fmt string 3.140000
TEST 0xdfffd6fddd1c
4.7.2 assert
产品支持情况
产品
是否支持
Atlas A3 训练系列产品/Atlas A3 推理系列产品
√
Atlas A2 训练系列产品/Atlas A2 推理系列产品
√
Atlas 200I/500 A2 推理产品
x
Atlas 推理系列产品AI Core
x
Atlas 推理系列产品Vector Core
x
Atlas 训练系列产品
x

功能说明
该接口实现AI CPU算子Kernel调试场景下的assert断言功能。使用时需要包含头文件
aicpu_api.h。
算子执行中，如果assert内部条件判断不为真，则输出assert条件、触发文件名、行号
等信息。
函数原型
assert(expr)
4 API 参考

### 4.7.3 DataStoreBarrier


参数说明
参数名
输入/输
出
描述
expr
输入
assert断言是否终止程序的条件。为true则程序继续执行，
为false则终止程序。

返回值说明
无
约束说明
●
该接口仅支持通过<<<...>>>调用，并在异构编译场景使用。
●
kernel开发不要包含系统的assert.h，会导致宏定义冲突。
●
assert接口调用形式与C语言一致，不需要使用AscendC命名空间。
●
该接口使用Dump功能，所有使用Dump功能的接口在每个核上Dump的数据总量
不可超过1M。请开发者自行控制待打印的内容数据量，超出则不会打印。
●
使用该接口时，若采用bisheng命令行编译，开发者需要手动链接相关的静态库；
而使用CMake编译时，框架会自动处理链接问题，无需开发者额外关注。具体编
译命令如下：通过--cce-aicpu-laicpu_api为Device链接libaicpu_api.a，通过--cce-
aicpu-L指定libaicpu_api.a的库路径。
$bisheng -O2 foo.aicpu --cce-aicpu-L${INSTALL_DIR}/lib64/device/lib64 --cce-aicpu-laicpu_api -I$
{INSTALL_DIR}/include/ascendc/aicpu_api -c -o foo.aicpu.o
${INSTALL_DIR}请替换为CANN软件安装后文件存储路径。以root用户安装为
例，则安装后文件存储路径为：/usr/local/Ascend/cann。
调用示例
在算子kernel侧实现代码中需要增加断言的地方使用assert检查代码示例如下：
int assertFlag = 10;
// 断言条件
assert(assertFlag == 12);
程序运行时会触发assert，打印效果如下：
[ASSERT]` assertFlag == 12 ' at /home/.../test.cpp:36
4.7.3 DataStoreBarrier
产品支持情况
产品
是否支持
Atlas A3 训练系列产品/Atlas A3 推理系列产品
√
Atlas A2 训练系列产品/Atlas A2 推理系列产品
√
Atlas 200I/500 A2 推理产品
x
4 API 参考

产品
是否支持
Atlas 推理系列产品AI Core
x
Atlas 推理系列产品Vector Core
x
Atlas 训练系列产品
x

功能说明
数据同步屏障指令，该指令会阻塞当前线程执行，确保所有先前的写内存操作完成并
对其它硬件单元可见后，才继续执行后续指令。用于AI CPU与AI Core多核之间的数据
一致性。
函数原型
DataStoreBarrier(void)
参数说明
无
返回值说明
无
约束说明
●
该接口仅支持通过<<<...>>>调用，并在异构编译场景使用。
调用示例
在AI CPU算子Kernel侧实现代码中调用AscendC::DataStoreBarrier()，确保AI CPU算
子对Tiling数据的修改写入内存，使得AI Core算子能够正确读取Tiling数据：
struct TilingInfo {
    uint64_t lock; // AI CPU/AI Core之间同步的锁
    int8_t type;
    int8_t mode;
    int8_t len;
};
struct KernelArgs {
    uint32_t *xDevice;
    uint32_t *yDevice;
    uint32_t *zDevice;
    TilingInfo *ti; // 与AI Core共享的参数，用于同步tiling选择
};
template<typename T, int8_t mode, int8_t len>
__aicore__ void hello_world_impl(GM_ADDR m)
{
    if constexpr (std::is_same_v<T, float>) {
       AscendC::printf("Hello World: float mode %u len %u.\n", mode, len);
    } else if constexpr (std::is_same_v<T, int>) {
       AscendC::printf("Hello World: int mode %u len %u.\n", mode, len);
    }
}
// AI Core算子总入口
4 API 参考