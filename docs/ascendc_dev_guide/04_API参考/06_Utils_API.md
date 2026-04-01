---
source: CANN社区版 8.5.0 Ascend C算子开发指南 01.pdf
section: 4.6 Utils API
pages: 2362-2493
---

## 4.6 Utils API


### 4.6.1 C++标准库


约束说明
无
调用示例
optiling::Conv3DBackpropFilterTilingData tilingData;
auto ascendcPlatform = platform_ascendc::PlatformAscendCManager::GetInstance();
ConvBackpropApi::Conv3dBpFilterTiling conv3dBpDwTiling(*ascendcPlatform);
conv3dBpDwTiling.SetStride(strideD, strideH, strideW);
4.5.12.3.2.13 SetDilation
功能说明
设置Dilation信息，即卷积核Depth/Height/Width方向的扩张大小。
函数原型
void SetDilation(int64_t dilationD, int64_t dilationH, int64_t dilationW)
参数说明
表4-988 参数说明
参数名
输入/输
出
描述
dilationD
输入
卷积核Weight的Depth方向扩张大小。
dilationH
输入
卷积核Weight的Height方向扩张大小。
dilationW
输入
卷积核Weight的Width方向扩张大小。

返回值说明
无
约束说明
无
调用示例
optiling::Conv3DBackpropFilterTilingData tilingData;
auto ascendcPlatform = platform_ascendc::PlatformAscendCManager::GetInstance();
ConvBackpropApi::Conv3dBpFilterTiling conv3dBpDwTiling(*ascendcPlatform);
conv3dBpDwTiling.SetDilation(dilationD, dilationH, dilationW);
4.6 Utils API
4.6.1 C++标准库
4 API 参考

#### 4.6.1.1 算法


##### 4.6.1.1.1 max


4.6.1.1 算法
4.6.1.1.1 max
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
√
Atlas 推理系列产品Vector Core
x
Atlas 训练系列产品
x

功能说明
比较相同数据类型的两个数，返回最大值。
函数原型
template <typename T, typename U>
__aicore__ inline T max(const T src0, const U src1)
参数说明
表4-989 模板参数说明
参数名
含义
T
输入数据src0的数据类型。当前支持的数据类型为bool、int8_t、
uint8_t、int16_t、uint16_t、int32_t、uint32_t、float、int64_t、
uint64_t。
U
输入数据src1的数据类型。当前支持的数据类型为bool、int8_t、
uint8_t、int16_t、uint16_t、int32_t、uint32_t、float、int64_t、
uint64_t。
预留类型，当前必须与T保持一致。

表4-990 接口参数说明
参数名
输入/
输出
含义
src0
输入
源操作数。参与比较的输入。
4 API 参考

##### 4.6.1.1.2 min


参数名
输入/
输出
含义
src1
输入
源操作数。参与比较的输入。

约束说明
两个源操作数的数据类型必须相同。
返回值说明
两个输入数据中的最大值。
调用示例
int64_t src0 = 1;
int64_t src1 = 2;

int64_t result = AscendC::Std::max(src0, src1); 
// result: 2
4.6.1.1.2 min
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
√
Atlas 推理系列产品Vector Core
x
Atlas 训练系列产品
x

功能说明
比较相同数据类型的两个数，返回最小值。
函数原型
template <typename T, typename U>
__aicore__ inline T min(const T src0, const U src1)
4 API 参考

#### 4.6.1.2 容器函数


##### 4.6.1.2.1 tuple


参数说明
表4-991 模板参数说明
参数名
含义
T
输入数据src0的数据类型。当前支持的数据类型为
bool、int8_t、uint8_t、int16_t、uint16_t、int32_t、uint32_t、
float、int64_t、uint64_t。
U
输入数据src1的数据类型。当前支持的数据类型为
bool、int8_t、uint8_t、int16_t、uint16_t、int32_t、uint32_t、
float、int64_t、uint64_t。
预留类型，当前必须与T保持一致。

表4-992 接口参数说明
参数名
输入/
输出
含义
src0
输入
源操作数。参与比较的输入。
src1
输入
源操作数。参与比较的输入。

约束说明
两个源操作数的数据类型必须相同。
返回值说明
两个输入数据中的最小值。
调用示例
int64_t src0 = 1;
int64_t src1 = 2;

int64_t result = AscendC::Std::min(src0, src1); 
// result: 1
4.6.1.2 容器函数
4.6.1.2.1 tuple
产品支持情况
产品
是否支持
Atlas A3 训练系列产品/Atlas A3 推理系列产品
√
4 API 参考

产品
是否支持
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
在C++中，tuple是一个功能强大的容器，它允许存储多个不同类型的元素。具体使用
场景如下：
●
当一个函数需要返回多个不同类型的值时，使用tuple是一个很好的选择。它避免
了创建结构体或类来封装多个返回值，尤其是在不需要为这些返回值创建单独的
类型时。
●
当需要存储不同类型的数据，可以使用tuple来存储异构元素。例如，存储数据的
查询结果，其中包含不同类型的字段。
●
在函数调用中，当需要传递多个不同类型的参数，但又不想为它们创建结构体
时，可以使用tuple对这些参数分组。
●
在模板元编程中，tuple可以作为类型列表，存储多个类型信息。
●
当程序需要在不同阶段存储和传递多个状态信息时，可以使用tuple将这些状态统
一存储，便于管理。
●
在一些泛型算法中，可以使用tuple存储计算结果或中间结果。
●
在模板元编程中，可以使用tuple存储和展开参数包。
以下是tuple的构造函数说明：
●
默认构造函数：创建一个空的元组。
●
初始化列表构造函数：直接在创建对象时提供元素的值。
●
复制构造函数：用来复制一个已有的元组。
另外，Ascend C提供辅助函数make_tuple，用于创建元组，它可以自动推断元素的类
型，使代码更简洁，也可以使用make_tuple来构造元素列表。
函数原型
template <typename Tp, typename ...Tps>
class tuple<Tp, Tps...> : public tuple<Tps...> 
{
public:
    __aicore__ inline tuple();
    __aicore__ inline tuple(const Tp& val, const Tps& ...params);
    __aicore__ inline tuple(Tp&& val, Tps&& ...params);
    template <typename Head, typename ...Args>
    __aicore__ inline tuple<Tp, Tps...>& operator=(const tuple<Head, Args...>& t);
}
4 API 参考

参数说明
表4-993 模板参数说明
参数名
含义
Tps...
表示输入类型的形参包，参数个数范围为[0，64]。
Atlas A3 训练系列产品/Atlas A3 推理系列产品，支持的数据类型
为：bool、int4b_t、int8_t、uint8_t、int16_t、uint16_t、half、
bfloat16_t、int32_t、uint32_t、float、int64_t、uint64_t、
LocalTensor、GlobalTensor。
Atlas A2 训练系列产品/Atlas A2 推理系列产品，支持的数据类型
为：bool、int4b_t、int8_t、uint8_t、int16_t、uint16_t、half、
bfloat16_t、int32_t、uint32_t、float、int64_t、uint64_t、
LocalTensor、GlobalTensor。

约束说明
●
tuple实例化深度为64，即支持64个元素以内的数据类型的聚合。
●
构造函数为初始化列表时，列表中的数据应同为左值或右值，不可混用，初始化
列表中的元素个数和类型，必须与tuple定义的元素个数和类型严格匹配。
●
不支持数组等可变长度的数据类型。
●
不支持隐式转换构造函数。
●
由于当前基于继承实现tuple，对于如tuple<int, int> a =make_tuple(1, 2, 3)的写
法，会触发隐式转换，同时因为C++ object slice数据切片的特性，会导致多余的
部分数据被丢弃，因此，应避免使用上述写法。
返回值说明
无
调用示例
AscendC::LocalTensor<T> src0Local = inQueueX.AllocTensor<T>();
AscendC::LocalTensor<T> src1Local = inQueueX2.AllocTensor<T>();
// make_tuple聚合Tensor类结构
auto testMakeTensor = AscendC::Std::make_tuple(src0Local, src1Local, src0_global, src1_global);
AscendC::PRINTF("tuple size is --> %d\n", AscendC::Std::tuple_size<decltype(testMakeTensor)>::value);
//初始化列表构造聚合
AscendC::Std::tuple<AscendC::LocalTensor<T>, AscendC::LocalTensor<T>, AscendC::GlobalTensor<T>, 
AscendC::GlobalTensor<T>> testTensor{src0Local, src1Local, src0_global, src1_global};
// 复制构造方式
AscendC::Std::tuple<AscendC::LocalTensor<T>, AscendC::LocalTensor<T>, AscendC::GlobalTensor<T>, 
AscendC::GlobalTensor<T>> test2Tensor = testTensor;
AscendC::Std::tuple<AscendC::LocalTensor<T>, AscendC::LocalTensor<T>, AscendC::GlobalTensor<T>, 
AscendC::GlobalTensor<T>> test3Tensor;
// 运算符重载
test3Tensor = test2Tensor;
4 API 参考

AscendC::PRINTF("tuple size is --> %d\n", AscendC::Std::tuple_size<decltype(test3Tensor)>::value);
// get方法获取对应元素
AscendC::LocalTensor<T> src0LocalTuple = AscendC::Std::get<0>(test3Tensor);
AscendC::LocalTensor<T> src1LocalTuple = AscendC::Std::get<1>(test3Tensor);
AscendC::GlobalTensor<T> src0_globalTuple = AscendC::Std::get<2>(test3Tensor);
AscendC::GlobalTensor<T> src1_globalTuple = AscendC::Std::get<3>(test3Tensor);        
// 多种数据类型初始化列表聚合
AscendC::Std::tuple<AscendC::int4b_t, int8_t, uint8_t, int16_t, uint16_t, int32_t, uint32_t, uint64_t, int64_t, 
half, float, \
bfloat16_t, fp8_e8m0_t, bool> test1 = {1, 2, 3, 4, 5, 6, 7, 8, 9, 10.0, 11.0, 12.0, 13.0, true};
AscendC::PRINTF("tuple size is --> %d\n", AscendC::Std::tuple_size<decltype(test1)>::value);
// get方法获取多种数据类型元素
AscendC::int4b_t        number_int4b_t =        AscendC::Std::get<0>(test1);
int8_t                  number_int8_t =         AscendC::Std::get<1>(test1);
uint8_t                 number_uint8_t =        AscendC::Std::get<2>(test1);
int16_t                 number_int16_t =        AscendC::Std::get<3>(test1);
uint16_t                number_uint16_t =       AscendC::Std::get<4>(test1);
int32_t                 number_int32_t =        AscendC::Std::get<5>(test1);
uint32_t                number_uint32_t =       AscendC::Std::get<6>(test1);
uint64_t                number_uint64_t =       AscendC::Std::get<7>(test1);
int64_t                 number_int64_t =        AscendC::Std::get<8>(test1);
half                    number_half =           AscendC::Std::get<9>(test1);
float                   number_float =          AscendC::Std::get<10>(test1);
bfloat16_t              number_bfloat16_t =     AscendC::Std::get<11>(test1);
fp8_e8m0_t              number_fp8_e8m0_t =     AscendC::Std::get<12>(test1);
bool                    number_bool =           AscendC::Std::get<13>(test1);
// get方法获取元素引用接续运算
AscendC::Std::get<1>(test1)+= 1 ;
AscendC::Std::get<2>(test1)+= 1 ;
AscendC::Std::get<3>(test1)+= 1 ;
AscendC::Std::get<4>(test1)+= 1 ;
AscendC::Std::get<5>(test1)+= 1 ;
AscendC::Std::get<6>(test1)+= 1 ;
AscendC::Std::get<7>(test1)+= 1 ;
AscendC::Std::get<8>(test1)+= 1 ;
AscendC::Std::get<10>(test1) += (float)1.0 ;
// make_tuple初始化列表固定元素数据类型
auto test2 = AscendC::Std::make_tuple(AscendC::int4b_t (1) ,int8_t (2) ,uint8_t (3) ,int16_t (4) ,uint16_t 
(5) ,int32_t (6) , \
    uint32_t (7) ,uint64_t (8) ,int64_t (9) ,half (10) ,float (11) ,bfloat16_t (12) ,fp8_e8m0_t (13) , bool (true));
AscendC::PRINTF("tuple size is --> %d\n", AscendC::Std::tuple_size<decltype(test2)>::value);
// get方法获取多种数据类型元素
number_int4b_t =        AscendC::Std::get<0>(test2);
number_int8_t =         AscendC::Std::get<1>(test2);
number_uint8_t =        AscendC::Std::get<2>(test2);
number_int16_t =        AscendC::Std::get<3>(test2);
number_uint16_t =       AscendC::Std::get<4>(test2);
number_int32_t =        AscendC::Std::get<5>(test2);
number_uint32_t =       AscendC::Std::get<6>(test2);
number_uint64_t =       AscendC::Std::get<7>(test2);
number_int64_t =        AscendC::Std::get<8>(test2);
number_half =           AscendC::Std::get<9>(test2);
number_float =          AscendC::Std::get<10>(test2);
number_bfloat16_t =     AscendC::Std::get<11>(test2);
number_fp8_e8m0_t =     AscendC::Std::get<12>(test2);
number_bool =           AscendC::Std::get<13>(test2);
// get方法获取元素引用接续运算
AscendC::Std::get<1>(test2)+= 1 ;
AscendC::Std::get<2>(test2)+= 1 ;
4 API 参考

AscendC::Std::get<3>(test2)+= 1 ;
AscendC::Std::get<4>(test2)+= 1 ;
AscendC::Std::get<5>(test2)+= 1 ;
AscendC::Std::get<6>(test2)+= 1 ;
AscendC::Std::get<7>(test2)+= 1 ;
AscendC::Std::get<8>(test2)+= 1 ;
AscendC::Std::get<10>(test2) += (float)1.0 ;
// 变量初始化列表聚合
AscendC::Std::tuple<AscendC::int4b_t, int8_t, uint8_t, int16_t, uint16_t, int32_t, uint32_t, uint64_t, int64_t, 
half, float, \
bfloat16_t, fp8_e8m0_t, bool> test3 = {
    number_int4b_t, number_int8_t, number_uint8_t, number_int16_t, number_uint16_t, number_int32_t, 
number_uint32_t, \
    number_uint64_t, number_int64_t, number_half, number_float, number_bfloat16_t, number_fp8_e8m0_t, 
number_bool, 
};
AscendC::PRINTF("tuple size is --> %d\n", AscendC::Std::tuple_size<decltype(test3)>::value);
uint32_t const_uint32_t = 0;
float const_float = 0.0;
bool const_bool = false;
// const常量类型
const AscendC::Std::tuple<uint32_t, float, bool> test4{11, 2.2, true};
// get方法获取const常量类型
const_uint32_t = AscendC::Std::get<0>(test4);
const_float = AscendC::Std::get<1>(test4);
const_bool = AscendC::Std::get<2>(test4);
AscendC::Std::tuple_element<0,decltype(test4)>::type first = 77;
AscendC::Std::tuple_element<1,decltype(test4)>::type second = 7.7;
AscendC::Std::tuple_element<2,decltype(test4)>::type third = false;
AscendC::PRINTF("The value of the test element is: %d, %f, %d\n", first, second, third);
AscendC::Std::tie(const_uint32_t, const_float, const_bool) = test4;
AscendC::PRINTF("The value of the test element is: %d, %f, %d\n", const_uint32_t, const_float, const_bool);
// const元素聚合
AscendC::Std::tuple<const uint32_t, const float, const bool> test5{33, 4.4, true};
// get方法获取const元素
const_uint32_t = AscendC::Std::get<0>(test5);
const_float = AscendC::Std::get<1>(test5);
const_bool = AscendC::Std::get<2>(test5);
const AscendC::Std::tuple<const uint32_t, const float, const bool> test6{33, 4.4, true};
const_uint32_t = AscendC::Std::get<0>(test6);
const_float = AscendC::Std::get<1>(test6);
const_bool = AscendC::Std::get<2>(test6);
// 默认构造初始化
AscendC::Std::tuple<\
uint32_t, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t, \
uint32_t, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t, \
uint32_t, uint32_t, uint32_t, uint8_t, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t,\
uint32_t, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t, \
uint32_t, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t, \
uint32_t, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t, \
uint32_t, uint32_t, uint32_t, uint32_t> test7;
// 默认元素初始化聚合
auto test8 = AscendC::Std::make_tuple(\
    1, 2, 3, 4, 5, 6, 7, 8, 9, 10, \
4 API 参考

##### 4.6.1.2.2 get


11, 12, 13, 14, 15, 16, 17, 18, 19, 20, \
    21, 22, 23, 24, 25, 26, 27, 28, 29, 30, \
    31, 32, 33, 34, 35, 36, 37, 38, 39, 40, \
    41, 42, 43, 44, 45, 46, 47, 48, 49, 50, \
    51, 52, 53, 54, 55, 56, 57, 58, 59, 60, \
    61, 62, 63, 64);
// 运算符重载赋值
test7 = test8;
AscendC::PRINTF("tuple size is --> %d\n", AscendC::Std::tuple_size<decltype(test7)>::value);
AscendC::PRINTF("tuple size is --> %d\n", AscendC::Std::tuple_size<decltype(test8)>::value);
// make_tuple聚合初始化
AscendC::Std::tuple<uint32_t, float, bool> test9 = AscendC::Std::make_tuple(const_uint32_t, const_float, 
const_bool);
const_uint32_t = AscendC::Std::get<0>(test9);
const_float = AscendC::Std::get<1>(test9);
const_bool = AscendC::Std::get<2>(test9);
AscendC::PRINTF("tuple size is --> %d\n", AscendC::Std::tuple_size<decltype(test9)>::value);
using Element0Type = AscendC::Std::tuple_element<0, decltype(test9)>::type;
Element0Type element0 = 88;
using Element1Type = AscendC::Std::tuple_element<1, decltype(test9)>::type;
Element1Type element1 = 8.8;
using Element2Type = AscendC::Std::tuple_element<2, decltype(test9)>::type;
Element2Type element2 = true;
AscendC::PRINTF("The value of the test element is: %d, %f, %d\n", element0, element1, element2);
AscendC::Std::tie(const_uint32_t, const_float, const_bool) = test9;
AscendC::PRINTF("The value of the test element is: %d, %f, %d\n", const_uint32_t, const_float, const_bool);
// 执行结果：
(testMakeTensor) tuple size is --> 4
(test3Tensor) tuple size is --> 4
(test1) tuple size is --> 14
(test2) tuple size is --> 14
(test3) tuple size is --> 14
(test4 tuple_element) The value of the test element is: 77, 7.700000, 0
(test4 tie) The value of the test element is: 11, 2.200000, 1
(test7) tuple size is --> 64
(test8) tuple size is --> 64
(test9) tuple size is --> 3
(test9 tuple_element) The value of the test element is: 88, 8.800000, 1
(test9 tie) The value of the test element is: 33, 4.400000, 1
4.6.1.2.2 get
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
4 API 参考

产品
是否支持
Atlas 训练系列产品
x

功能说明
get的作用是从tuple容器中提取指定位置的元素。
函数原型
template <size_t N, typename ...Tps>
__aicore__ inline typename tuple_element<N, tuple<Tps...> >::type& get(tuple<Tps...>& t) noexcept
template <size_t N, typename ...Tps>
__aicore__ inline const typename tuple_element<N, tuple<Tps...> >::type& get(const tuple<Tps...>& t) 
noexcept
template <size_t N, typename ...Tps>
__aicore__ inline typename tuple_element<N, tuple<Tps...> >::type&& get(tuple<Tps...>&& t) noexcept
template <size_t N, typename ...Tps>
__aicore__ inline const typename tuple_element<N, tuple<Tps...> >::type&& get(const tuple<Tps...>&& t) 
noexcept
参数说明
表4-994 模板参数说明
参数名
含义
N
N是一个编译时常量，代表要提取元素的索引。索引从0开始，取值
范围为[0, 64)。
Tps...
Tps...为传入tuple的模板参数包，tuple参数个数范围为(0, 64]。
Atlas A3 训练系列产品/Atlas A3 推理系列产品，支持的数据类型
为：bool、int4b_t、int8_t、uint8_t、int16_t、uint16_t、half、
bfloat16_t、int32_t、uint32_t、float、int64_t、uint64_t、
LocalTensor、GlobalTensor。
Atlas A2 训练系列产品/Atlas A2 推理系列产品，支持的数据类型
为：bool、int4b_t、int8_t、uint8_t、int16_t、uint16_t、half、
bfloat16_t、int32_t、uint32_t、float、int64_t、uint64_t、
LocalTensor、GlobalTensor。
t
t是tuple对象，可以是左值引用、常量左值引用或右值引用。

约束说明
get函数仅支持const和constexpr常量索引，索引的取值范围为[0, 64)。
返回值说明
tuple对象中对应位置的元素。
4 API 参考

##### 4.6.1.2.3 make_tuple


调用示例
AscendC::Std::tuple<uint32_t, float, bool> test{11, 2.2, true};
uint32_t const_uint32_t = AscendC::Std::get<0>(test);
更多调用示例请参见示例。
4.6.1.2.3 make_tuple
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
make_tuple是一个实用的函数模板，其作用在于便捷地创建tuple对象。它可以自动推
断元素的类型，使代码更简洁，也可以构造元素列表。
函数原型
template <typename ...Tps>
__aicore__ inline constexpr tuple<unwrap_decay_t<Tps>...> make_tuple(Tps&& ...args)
参数说明
表4-995 模板参数说明
参数名
含义
Tps...
Tps...为传入tuple的模板参数包，代表传递给make_tuple的参数类
型，参数个数范围为[0, 64]。
Atlas A3 训练系列产品/Atlas A3 推理系列产品，支持的数据类型
为：bool、int4b_t、int8_t、uint8_t、int16_t、uint16_t、half、
bfloat16_t、int32_t、uint32_t、float、int64_t、uint64_t、
LocalTensor、GlobalTensor。
Atlas A2 训练系列产品/Atlas A2 推理系列产品，支持的数据类型
为：bool、int4b_t、int8_t、uint8_t、int16_t、uint16_t、half、
bfloat16_t、int32_t、uint32_t、float、int64_t、uint64_t、
LocalTensor、GlobalTensor。
args
args...是函数参数包，代表传递给make_tuple的实际参数，参数个
数范围为[0, 64]。
4 API 参考

#### 4.6.1.3 类型特性


##### 4.6.1.3.1 is_convertible


约束说明
●
tuple实例化深度为64，即支持64个元素以内的基础数据类型的聚合。
●
make_tuple中需要特别指定数据类型的元素，必须对该元素的数据类型增加强
转，否则由编译器自行推断，可能与预期不符。
●
不支持数组等可变长度的数据类型。
●
不支持隐式转换构造函数。
返回值说明
一个tuple对象，此对象包含传递的参数副本。
调用示例
AscendC::Std::tuple<uint32_t, float, bool> test = AscendC::Std::make_tuple(22, 3.3, true);
更多调用示例请参见示例。
4.6.1.3 类型特性
type_traits是Ascend C标准库中的一个头文件（<type_traits>），它提供了一系列用于
在编译时进行类型检查、类型转换和类型操作的模板元编程工具。这些工具可以帮助
开发者在程序编译时进行类型相关的决策，从而提高代码的安全性和性能。
4.6.1.3.1 is_convertible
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
is_convertible是定义于<type_traits>头文件的一个类型转换检查工具，它提供了一种
在程序编译时进行类型转换检查的机制：判断两个类型之间是否可以进行隐式转换并
返回结果布尔值。本接口可应用在模板元编程、函数重载决议以及静态断言等场景，
用于在程序编译阶段捕获潜在的类型转换错误，避免发生运行时错误。
4 API 参考

函数原型
template <typename From, typename To>
struct is_convertible;
参数说明
表4-996 模板参数说明
参数名
含义
From
源类型，即需要进行转换的原始类型。
To
目标类型，即需要转换到的目标类型。

约束说明
源类型和目标类型均不支持抽象类和多态类型。
返回值说明
is_convertible的静态常量成员value用于获取返回的布尔值，is_convertible<From,
To>::value取值如下：
●
true：From类型的对象可以隐式转换为To类型。
●
false：From类型的对象不能隐式转换为To类型。
调用示例
class Base {};
class Derived : public Base {};
class Unrelated {};
// 检查 int 是否可以隐式转换为 double
AscendC::PRINTF("Is int convertible to double? %d\n", AscendC::Std::is_convertible<int, double>::value);
// 检查 double 是否可以隐式转换为 int
AscendC::PRINTF("Is double convertible to int? %d\n", AscendC::Std::is_convertible<double, int>::value);
// 检查 Derived 是否可以转换为 Base
AscendC::PRINTF("Is Derived callable with Base? %d\n", AscendC::Std::is_convertible<Derived, Base>::value);
// 检查 Base 是否可以转换为 Derived
AscendC::PRINTF("Is Base callable with Derived? %d\n", AscendC::Std::is_convertible<Base, Derived>::value);
// 检查 Derived 是否可以转换为 Unrelated
AscendC::PRINTF("Is Derived callable with Unrelated? %d\n", AscendC::Std::is_convertible<Derived, 
Unrelated>::value);
// 执行结果：
Is int convertible to double? 1
Is double convertible to int? 1
Is Derived callable with Base? 1
Is Base callable with Derived? 0
Is Derived callable with Unrelated? 0
4 API 参考

##### 4.6.1.3.2 is_base_of


4.6.1.3.2 is_base_of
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
is_base_of是定义于<type_traits>头文件的一个类型特征工具，它能够在程序编译时检
查一个类型是否为另一个类型的基类。本接口可应用在模板元编程、类型检查和条件
编译等场景，用于在编译阶段捕获潜在的类型错误，提高代码的鲁棒性。
函数原型
template <typename Base, typename Derived>
struct is_base_of;
参数说明
表4-997 模板参数说明
参数名
含义
Base
待检查的基类类型，即Base类型是否为Derived类型的基类。
Derived
待检查的派生类类型，即Base类型是否为Derived类型的基类。

约束说明
无
返回值说明
is_base_of的静态常量成员value用于获取返回的布尔值，is_base_of<Base,
Derived>::value取值如下：
●
true：Base类型是Derived类型的基类（包括Base类型和Derived类型为同一类型
的情况）。
●
false：Base类型不是Derived类型的基类。
4 API 参考

##### 4.6.1.3.3 is_same


调用示例
class Base {};
class Derived : public Base {};
class Unrelated {};
// 虚继承的派生类
class Derived2 : virtual public Base {};
// 定义虚继承的派生类
class VirtualDerived : virtual public Base {};
// 定义多重继承的派生类
class MultiDerived : public Base, public VirtualDerived {};
// 模板基类
template <typename T>
class BaseTemplate {
public:
    T value;
};
// 模板派生类
template <typename T>
class DerivedTemplate : public BaseTemplate<T> {};
// 检查 Base 是否是 Derived 的基类
AscendC::PRINTF("Is Base a base of Derived? %d\n" , AscendC::Std::is_base_of<Base, Derived>::value);
// 检查 Derived 是否是 Base 的基类（应该为 false）
AscendC::PRINTF("Is Derived a base of Base? %d\n" , AscendC::Std::is_base_of<Derived, Base>::value);
// 检查 Base 是否是 Unrelated 的基类（应该为 false）
AscendC::PRINTF("Is Base a base of Unrelated? %d\n" , AscendC::Std::is_base_of<Base, Unrelated>::value);
AscendC::PRINTF("Is Base a base of Derived (virtual inheritance)? %d\n", AscendC::Std::is_base_of<Base, 
Derived2>::value);
AscendC::PRINTF("Is BaseTemplate<int> a base of DerivedTemplate<int>? %d\n", 
AscendC::Std::is_base_of<BaseTemplate<int>, DerivedTemplate<int>>::value);
// 测试 Base 是否为 VirtualDerived 的基类（虚继承情况）
AscendC::PRINTF("Is Base a base of VirtualDerived? %d\n" , AscendC::Std::is_base_of<Base, 
VirtualDerived>::value);
// 测试 Base 是否为 MultiDerived 的基类（多重继承情况）
AscendC::PRINTF("Is Base a base of MultiDerived? %d\n" , AscendC::Std::is_base_of<Base, 
MultiDerived>::value);
// 执行结果：
Is Base a base of Derived? 1
Is Derived a base of Base? 0
Is Base a base of Unrelated? 0
Is Base a base of Derived (virtual inheritance)? 1
Is BaseTemplate<int> a base of DerivedTemplate<int>? 1
Is Base a base of VirtualDerived? 1
Is Base a base of MultiDerived? 1
4.6.1.3.3 is_same
产品支持情况
产品
是否支持
Atlas A3 训练系列产品/Atlas A3 推理系列产品
√
Atlas A2 训练系列产品/Atlas A2 推理系列产品
√
4 API 参考

产品
是否支持
Atlas 200I/500 A2 推理产品
x
Atlas 推理系列产品AI Core
x
Atlas 推理系列产品Vector Core
x
Atlas 训练系列产品
x

功能说明
is_same是定义在<type_traits>头文件里的一个类型特征工具，它能够在程序编译时判
断两个类型是否完全相同。本接口可应用在模板元编程、类型检查、条件编译等场
景，用于在编译阶段确定类型信息，避免运行时可能出现的类型不匹配问题。
函数原型
template <typename Tp, typename Up>
struct is_same;
参数说明
表4-998 模板参数说明
参数名
含义
Tp
需要比较两个类型是否完全相同的第一个类型。
Up
需要比较两个类型是否完全相同的第二个类型。

约束说明
无
返回值说明
is_same的静态常量成员value用于获取返回的布尔值，is_same<Tp, Up>::value取值如
下：
●
true：Tp和Up是完全相同的类型。
●
false：Tp和Up不是相同的类型。
调用示例
// 定义两个不同的类
class ClassA {};
class ClassB {};
// 定义相同的类两次
class ClassC {};
using ClassC_alias = ClassC;
4 API 参考

##### 4.6.1.3.4 enable_if


// 定义一个简单的模板类
template <typename T>
class TemplateClass {};
// 比较相同的基本类型
AscendC::PRINTF("Is int the same as int? %d\n", AscendC::Std::is_same<int, int>::value);
// 比较不同的基本类型
AscendC::PRINTF("Is int the same as double? %d\n", AscendC::Std::is_same<int, double>::value);
// 比较不同的类类型
AscendC::PRINTF("Is ClassA the same as ClassB? %d\n", AscendC::Std::is_same<ClassA, ClassB>::value);
// 比较相同的类类型
AscendC::PRINTF("Is ClassC the same as ClassC_alias? %d\n", AscendC::Std::is_same<ClassC, 
ClassC_alias>::value);
// 比较相同模板实例化类型
AscendC::PRINTF("Is TemplateClass<int> the same as TemplateClass<int>? %d\n", 
AscendC::Std::is_same<TemplateClass<int>, TemplateClass<int>>::value);
// 比较不同模板实例化类型
AscendC::PRINTF("Is TemplateClass<int> the same as TemplateClass<double>? %d\n", 
AscendC::Std::is_same<TemplateClass<int>, TemplateClass<double>>::value);
// 执行结果：
Is int the same as int? 1
Is int the same as double? 0
Is ClassA the same as ClassB? 0
Is ClassC the same as ClassC_alias? 1
Is TemplateClass<int> the same as TemplateClass<int>? 1
Is TemplateClass<int> the same as TemplateClass<double>? 0
4.6.1.3.4 enable_if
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
enable_if是定义于<type_traits>头文件的一个模板元编程工具，它能够在程序编译时
根据某个条件启用或禁用特定的函数模板、类模板或模板特化，以此实现更精细的模
板重载和类型选择，增强代码的灵活性和安全性。
enable_if是一个模板结构体，有两个模板参数：模板参数Bp是一个布尔值，表示条
件；模板参数Tp是一个类型，默认值为void。当Bp为false时，enable_if没有嵌套的
type成员。当Bp为true时，enable_if有一个嵌套的type成员，其类型为Tp。
4 API 参考

函数原型
template <bool Bp, typename Tp>
struct enable_if;
参数说明
表4-999 模板参数说明
参数名
含义
Bp
布尔值，表示条件。
Tp
类型，默认值为void。

约束说明
无
返回值说明
enable_if的静态常量成员type用于获取返回值，enable_if<Bp, Tp>::type取值如下：
●
Tp：Bp为true。
●
void：Bp为false。
调用示例
template <typename T>
class Calculator {
public:
    // 当 T 是整数类型时启用此成员函数
    template <typename U = T>
    typename AscendC::Std::enable_if<AscendC::Std::is_integral<U>::value, U>::type
    __aicore__ inline multiply(U a, U b) {
        AscendC::PRINTF("Integral type multiplication");
        return a * b;
    }
    // 当 T 不是整数类型时启用此成员函数
    template <typename U = T>
    typename AscendC::Std::enable_if<!AscendC::Std::is_integral<U>::value, U>::type
    __aicore__ inline multiply(U a, U b) {
        AscendC::PRINTF("Non-integral type multiplication");
        return a * b;
    }
};
// 通用模板类
template <typename T, typename Enable = void>
class Container {
public:
    __aicore__ inline Container() {
        AscendC::PRINTF("Generic container.\n");
    }
};
// 特化版本，当 T 是整数类型时启用
template <typename T>
class Container<T, typename AscendC::Std::enable_if<AscendC::Std::is_integral<T>::value>::type> {
4 API 参考

##### 4.6.1.3.5 conditional


public:
    __aicore__ inline Container() {
        AscendC::PRINTF("Integral container.\n");
    }
};
// 当 T 是整数类型时启用该函数
template <typename T> 
__aicore__ inline typename AscendC::Std::enable_if<AscendC::Std::is_integral<T>::value, T>::type add(T a, T b) 
{
    AscendC::PRINTF("Integral type addition.");
    return a + b;
}
// 当 T 不是整数类型时启用该函数
template <typename T> 
__aicore__ inline typename AscendC::Std::enable_if<!AscendC::Std::is_integral<T>::value, T>::type add(T a, T 
b) {
    AscendC::PRINTF("Non-integral type addition.");
    return a + (-b);
}
Calculator<int> intCalculator;
int intResult = intCalculator.multiply((int)2, (int)3);
AscendC::PRINTF("Result of integral multiplication: %d\n", intResult);
Calculator<float> doubleCalculator;
float doubleResult = doubleCalculator.multiply((float)2.5, (float)3.5);
AscendC::PRINTF("Result of non-integral multiplication: %f\n", doubleResult);
Container<float> genericContainer;
Container<int> integralContainer;
intResult = add(1, 2);
AscendC::PRINTF("Integer result: %d\n", intResult);
doubleResult = add((float)1.5, (float)2.5);
AscendC::PRINTF("float result: %f\n", doubleResult);
// 执行结果：
Integral type multiplicationResult of integral multiplication: 6
Non-integral type multiplicationResult of non-integral multiplication: 8.750000
Generic container.
Integral container.
Integral type addition.Integer result: 3
Non-integral type addition.float result: -1.000000
4.6.1.3.5 conditional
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

4 API 参考

功能说明
conditional是定义在<type_traits>头文件里的一个类型特征工具，它在程序编译时根
据一个布尔条件从两个类型中选择一个类型。本接口可应用在模板元编程中，用于根
据不同的条件来灵活选择合适的类型，增强代码的通用性和灵活性。
conditional有一个嵌套的type成员，它的值取决于Bp的值：如果Bp为true，则
conditional<Bp, If, Then>::type为If。如果Bp为false，则conditional<Bp, If,
Then>::type为Then。
函数原型
template <bool Bp, typename If, typename Then>
struct conditional;
参数说明
表4-1000 模板参数说明
参数名
含义
Bp
一个布尔常量表达式，作为选择类型的条件。
If
当Bp为true时选择的类型。
Then
当Bp为false时选择的类型。

约束说明
无
返回值说明
conditional的静态常量成员type用于获取返回值，conditional<Bp, If, Then>::type取值
如下：
●
If：Bp为true。
●
Then：Bp为false。
调用示例
// 定义两个不同的类型
struct TypeA {
    __aicore__ inline static void print() {
        AscendC::PRINTF("This is TypeA..\n");
    }
};
struct TypeB {
    __aicore__ inline static void print() {
        AscendC::PRINTF("This is TypeB..\n");
    }
};
// 根据条件选择类型
template <bool Condition>
__aicore__ inline void selectType() {
4 API 参考

##### 4.6.1.3.6 integral_constant


using SelectedType = typename AscendC::Std::conditional<Condition, TypeA, TypeB>::type;
    SelectedType::print();
}
// 定义一个模板函数，根据条件选择不同的类型
template <bool Condition>
__aicore__ inline void selectOtherType() {
    using SelectedType = typename std::conditional<Condition, int, float>::type;
    if constexpr (std::is_same_v<SelectedType, int>) {
        AscendC::PRINTF("Selected type is int.\n");
    } else {
        AscendC::PRINTF("Selected type is float.\n");
    }
}
// 条件为 true，选择 TypeA
selectType<true>();
// 条件为 false，选择 TypeB
selectType<false>();
// 测试条件为 true 的情况
selectOtherType<true>();
// 测试条件为 false 的情况
selectOtherType<false>();
// 执行结果：
This is TypeA..
This is TypeB..
Selected type is int.
Selected type is float.
4.6.1.3.6 integral_constant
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
integral_constant是一个带有模板参数的结构体，定义在<type_traits>头文件中，用于
封装一个编译时常量整数值，是标准库中许多类型特性和编译时计算的基础组件。
integral_constant的功能如下：
1.
封装编译时常量，将一个int或bool类型的值封装为特定类型，以便该值可以在编
译时被操作和传递。
2.
类型标识，每个不同的integral_constant实例都是唯一的类型，可用于模板特化
或重载决议。
4 API 参考

3.
隐式转换时支持转换为其封装的值类型，便于在需要该值的上下文中直接使用。
4.
函数调用运算符允许像调用函数一样调用实例，以获取其值。
integral_constant提供了多个常用的特化版本，具体如下：
●
Std::true_type：integral_constant<bool, true>的别名。
●
Std::false_type：integral_constant<bool, false>的别名。
●
数值常量：如Std::integral_constant<int, 42>。
●
数值常量的简化写法，Std::Int，数值类型为size_t：如Std::Int<42>。
函数原型
template <typename Tp, Tp v>
struct integral_constant
{
    static constexpr const Tp value = v;
    using value_type = Tp;
    using type = integral_constant;
    inline constexpr operator value_type() const noexcept;
    inline constexpr value_type operator()() const noexcept;
};
template <size_t v>
using Int = integral_constant<size_t, v>;
参数说明
表4-1001 模板参数说明
参数名
含义
Tp
数值的数据类型。
v
常量数值。

约束说明
●
Int类型是integral_constant数值结构的别名简写，数值类型必须是size_t类型。
●
模板参数Tp不支持float等浮点数类型，因为模板参数需在编译期确定，而浮点数
的精度问题可能导致编译期无法准确表示。
返回值说明
无
调用示例
●
数值类型封装
// 以下示例为基于googletest的UT示例
using IntTrue = AscendC::Std::integral_constant<int, 1>;
using IntFalse = AscendC::Std::integral_constant<int, 0>;
// 测试 value 静态常量
EXPECT_EQ(IntTrue::value, 1);
EXPECT_EQ(IntFalse::value, 0);
// 测试()操作符重载
EXPECT_EQ(IntTrue()(), 1);
4 API 参考

#### 4.6.1.4 通用工具


##### 4.6.1.4.1 integer_sequence


EXPECT_EQ(IntFalse()(), 0);
// 测试类型定义
EXPECT_TRUE((AscendC::Std::is_same<typename IntTrue::value_type, int>::value));
EXPECT_TRUE((AscendC::Std::is_same<typename IntTrue::type, IntTrue>::value));
●
特化类型——bool
// 以下示例为基于googletest的UT示例
using TrueType = AscendC::Std::true_type;
using FalseType = AscendC::Std::false_type;
// 测试 value 静态常量
EXPECT_TRUE(TrueType::value);
EXPECT_FALSE(FalseType::value);
// 测试()操作符重载
EXPECT_TRUE(TrueType()());
EXPECT_FALSE(FalseType()());
// 测试类型定义
EXPECT_TRUE((AscendC::Std::is_same<typename TrueType::value_type, bool>::value));
EXPECT_TRUE((AscendC::Std::is_same<typename TrueType::type, TrueType>::value));
EXPECT_TRUE((AscendC::Std::is_same<typename FalseType::type, FalseType>::value));
●
特化类型——Int
// 以下示例为基于googletest的UT示例
using Zero = AscendC::Std::Int<0>;
using One = AscendC::Std::Int<1>;
using Large = AscendC::Std::Int<0xFFFFFFFF>;
// 验证 value 静态常量
EXPECT_EQ(Zero::value, 0);
EXPECT_EQ(One::value, 1);
EXPECT_EQ(Large::value, 0xFFFFFFFF);
// 验证类型定义
EXPECT_TRUE((AscendC::Std::is_same<typename Zero::value_type, size_t>::value));
EXPECT_TRUE((AscendC::Std::is_same<typename Zero::type, Zero>::value));
EXPECT_TRUE((AscendC::Std::is_same<Zero, AscendC::Std::integral_constant<size_t, 0>>::value));
// 验证()操作符重载
EXPECT_EQ(Zero()(), 0);
EXPECT_EQ(One()(), 1);
EXPECT_EQ(Large()(), 0xFFFFFFFF);
●
Int特化类型的运算
// 加法
static_assert((AscendC::Std::Int<5>::value + AscendC::Std::Int<3>::value) == 8, "Addition failed");
// 乘法
static_assert((AscendC::Std::Int<4>::value * AscendC::Std::Int<6>::value) == 24, "Multiplication failed");
// 比较
static_assert(AscendC::Std::Int<10>::value > AscendC::Std::Int<5>::value, "Comparison failed");
static_assert(AscendC::Std::Int<7>::value != AscendC::Std::Int<77>::value, "Equality check failed");
4.6.1.4 通用工具
4.6.1.4.1 integer_sequence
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
√
Atlas 推理系列产品Vector Core
x
4 API 参考

产品
是否支持
Atlas 训练系列产品
x

功能说明
index_sequence是Ascend C提供的一个类模板，用于生成一个编译时的整数序列，适
用于模板元编程。
make_index_sequence是Ascend C提供的一个模板，通常使用make_index_sequence
创建一个index_sequence类型的对象，用于生成一个从0到N-1的整数序列。
函数原型
template<size_t... Idx>
using index_sequence = IntegerSequence<size_t, Idx...>;
template<size_t N>
using make_index_sequence = MakeIntegerSequence<size_t, N>;
参数说明
表4-1002 模板参数说明
参数名
含义
...Idx
表示序列的形参包。
size_t，在64位系统中为long unsigned int，非64位系统中为
unsigned int。
N
生成的整数序列的大小。
size_t，在64位系统中为long unsigned int，非64位系统中为
unsigned int。

约束说明
●
N的范围为[0, 64]。
●
index_sequence作为序列，长度最大为64。
返回值说明
无
调用示例
生成并打印一个长度为5的整数序列。
template<size_t... Is> 
__aicore__  inline void PrintIndexSequence(AscendC::Std::index_sequence<Is...>) {
   ((AscendC::printf(" Is:%lu", Is)), ...);
}
__aicore__ inline void Process()
4 API 参考

### 4.6.2 平台信息获取


#### 4.6.2.1 PlatformAscendC


##### 4.6.2.1.1 PlatformAscendC简介


##### 4.6.2.1.2 构造及析构函数


{
    PrintIndexSequence(AscendC::Std::make_index_sequence<5>{}); // 打印结果: 0，1，2，3，4
    PrintIndexSequence(AscendC::Std::index_sequence<0,1,2,10,8000>{}); // 打印结果: 0，1，2，10, 8000
}
4.6.2 平台信息获取
4.6.2.1 PlatformAscendC
4.6.2.1.1 PlatformAscendC 简介
在实现Host侧的Tiling函数时，可能需要获取一些硬件平台的信息，来支撑Tiling的计
算，比如获取硬件平台的核数等信息。PlatformAscendC类提供获取这些平台信息的功
能。
需要包含的头文件
使用该功能需要包含"tiling/platform/platform_ascendc.h"头文件。样例如下：
#include "tiling/platform/platform_ascendc.h"
Public 成员函数
PlatformAscendC() = delete
~PlatformAscendC() = default
explicit PlatformAscendC(fe::PlatFormInfos *platformInfo): platformInfo_(platformInfo) {}
uint32_t GetCoreNum(void) const
SocVersion GetSocVersion(void) const
uint32_t GetCoreNumAic(void) const
uint32_t GetCoreNumAiv(void) const
uint32_t GetCoreNumVector(void) const
uint32_t CalcTschBlockDim(uint32_t sliceNum, uint32_t aicCoreNum, uint32_t aivCoreNum) const
void GetCoreMemSize(const CoreMemType &memType, uint64_t &size) const
void GetCoreMemBw(const CoreMemType &memType, uint64_t &bwSize) const
uint32_t GetLibApiWorkSpaceSize(void) const
uint32_t GetResGroupBarrierWorkSpaceSize(void) const
uint32_t GetResCubeGroupWorkSpaceSize(void) const
4.6.2.1.2 构造及析构函数
功能说明
在实现Host侧的Tiling函数时，可能需要获取一些硬件平台的信息，来支撑Tiling的计
算，比如获取硬件平台的核数等信息。PlatformAscendC类提供获取这些平台信息的功
能。
函数原型
PlatformAscendC() = delete
~PlatformAscendC() = default
explicit PlatformAscendC(fe::PlatFormInfos *platformInfo): platformInfo_(platformInfo) {}
4 API 参考

##### 4.6.2.1.3 GetCoreNum


参数说明
参数
输入/输出
说明
platformlnf
o
输入
platformInfo结构体，通过GetPlatformInfo接口可以获
取。

返回值说明
无
约束说明
无
调用示例
ge::graphStatus TilingXXX(gert::TilingContext* context) {
    auto ascendcPlatform = platform_ascendc::PlatformAscendC(context->GetPlatformInfo());
    uint64_t ub_size, l1_size;
    ascendcPlatform.GetCoreMemSize(platform_ascendc::CoreMemType::UB, ub_size);
    ascendcPlatform.GetCoreMemSize(platform_ascendc::CoreMemType::L1, l1_size);
    auto aicNum = ascendcPlatform.GetCoreNumAic();
    auto aivNum = ascendcPlatform.GetCoreNumAiv();
    // ... 按照aivNum切分
    context->SetBlockDim(ascendcPlatform.CalcTschBlockDim(aivNum, aicNum, aivNum));
    return ret;
}
4.6.2.1.3 GetCoreNum
功能说明
获取当前硬件平台的核数。若AI Core的架构为Cube、Vector分离模式，返回Vector
Core的核数；耦合模式返回AI Core的核数。
函数原型
uint32_t GetCoreNum(void) const
参数说明
无
返回值说明
Atlas 训练系列产品，耦合模式，返回AI Core的核数
Atlas 推理系列产品，耦合模式，返回AI Core的核数
Atlas A2 训练系列产品/Atlas A2 推理系列产品，分离模式，返回Vector Core的核数
Atlas A3 训练系列产品/Atlas A3 推理系列产品，分离模式，返回Vector Core的核数
4 API 参考

##### 4.6.2.1.4 GetSocVersion


约束说明
无
调用示例
ge::graphStatus TilingXXX(gert::TilingContext* context) {
    auto ascendcPlatform = platform_ascendc::PlatformAscendC(context->GetPlatformInfo());
    auto coreNum = ascendcPlatform.GetCoreNum();
    // ... 根据核数自行设计Tiling策略
    context->SetBlockDim(coreNum);
    return ret;
}
4.6.2.1.4 GetSocVersion
功能说明
获取当前硬件平台版本型号。
函数原型
SocVersion GetSocVersion(void) const
参数说明
无
返回值
当前硬件平台版本型号的枚举类。该枚举类和AI处理器型号的对应关系请通过CANN软
件安装后文件存储路径下include/tiling/platform/platform_ascendc.h头文件获取。
AI处理器的型号请通过如下方式获取：
●
针对如下产品：在安装昇腾AI处理器的服务器执行npu-smi info命令进行查询，
获取Name信息。实际配置值为AscendName，例如Name取值为xxxyy，实际配
置值为Ascendxxxyy。
Atlas A2 训练系列产品/Atlas A2 推理系列产品
Atlas 200I/500 A2 推理产品
Atlas 推理系列产品
Atlas 训练系列产品
●
针对如下产品，在安装昇腾AI处理器的服务器执行npu-smi info -t board -i id -c
chip_id命令进行查询，获取Chip Name和NPU Name信息，实际配置值为Chip
Name_NPU Name。例如Chip Name取值为Ascendxxx，NPU Name取值为
1234，实际配置值为Ascendxxx_1234。其中：
–
id：设备id，通过npu-smi info -l命令查出的NPU ID即为设备id。
–
chip_id：芯片id，通过npu-smi info -m命令查出的Chip ID即为芯片id。
Atlas A3 训练系列产品/Atlas A3 推理系列产品
约束说明
无
4 API 参考

##### 4.6.2.1.5 GetCoreNumAic


##### 4.6.2.1.6 GetCoreNumAiv


调用示例
ge::graphStatus TilingXXX(gert::TilingContext* context) {
    auto ascendcPlatform = platform_ascendc::PlatformAscendC(context->GetPlatformInfo());
    auto socVersion = ascendcPlatform.GetSocVersion();
    // 根据所获得的版本型号自行设计Tiling策略
    // ASCENDXXX请替换为实际的版本型号
    if (socVersion == platform_ascendc::SocVersion::ASCENDXXX) {
        // ...
    }
    return ret;
}
4.6.2.1.5 GetCoreNumAic
功能说明
获取当前硬件平台AI Core中Cube核数。若AI Core的架构为Cube、Vector分离模式，
返回Cube Core的核数；耦合模式返回AI Core的核数。
函数原型
uint32_t GetCoreNumAic(void) const
参数说明
无
返回值说明
Atlas 训练系列产品，耦合模式，返回AI Core的核数
Atlas 推理系列产品，耦合模式，返回AI Core的核数
Atlas A2 训练系列产品/Atlas A2 推理系列产品，分离模式，返回Cube Core的核数
Atlas A3 训练系列产品/Atlas A3 推理系列产品，分离模式，返回Cube Core的核数
约束说明
无
调用示例
ge::graphStatus TilingXXX(gert::TilingContext* context) {
    auto ascendcPlatform = platform_ascendc::PlatformAscendC(context->GetPlatformInfo());
    auto aicNum = ascendcPlatform.GetCoreNumAic();
    auto aivNum = ascendcPlatform.GetCoreNumAiv();
    // ...按照aivNum切分
    context->SetBlockDim(ascendcPlatform.CalcTschBlockDim(aivNum, aicNum, aivNum));
    return ret;
}
4.6.2.1.6 GetCoreNumAiv
功能说明
获取当前硬件平台AI Core中Vector核数。若AI Core的架构为Cube、Vector分离模式，
返回Vector Core的核数；耦合模式返回AI Core的核数。
4 API 参考

##### 4.6.2.1.7 GetCoreNumVector


函数原型
uint32_t GetCoreNumAiv(void) const
参数说明
无
返回值说明
Atlas 训练系列产品，耦合模式，返回AI Core的核数
Atlas 推理系列产品，耦合模式，返回AI Core的核数
Atlas A2 训练系列产品/Atlas A2 推理系列产品，分离模式，返回Vector Core的核数
Atlas A3 训练系列产品/Atlas A3 推理系列产品，分离模式，返回Vector Core的核数
约束说明
无
调用示例
ge::graphStatus TilingXXX(gert::TilingContext* context) {
    auto ascendcPlatform = platform_ascendc::PlatformAscendC(context->GetPlatformInfo());
    auto aicNum = ascendcPlatform.GetCoreNumAic();
    auto aivNum = ascendcPlatform.GetCoreNumAiv();
    // ...按照aivNum切分
    context->SetBlockDim(ascendcPlatform.CalcTschBlockDim(aivNum, aicNum, aivNum));
    return ret;
}
4.6.2.1.7 GetCoreNumVector
功能说明
用于获取硬件平台独立的Vector Core的核数。
该接口仅在Atlas 推理系列产品有效，其他硬件平台型号均返回0。
函数原型
uint32_t GetCoreNumVector(void) const
参数说明
无
返回值说明
返回硬件平台Vector Core的核数。
约束说明
Atlas 训练系列产品，不支持该接口，返回0
Atlas 推理系列产品，支持该接口，返回硬件平台Vector Core的核数
4 API 参考

##### 4.6.2.1.8 CalcTschBlockDim


Atlas A2 训练系列产品/Atlas A2 推理系列产品不支持该接口，返回0
Atlas A3 训练系列产品/Atlas A3 推理系列产品不支持该接口，返回0
Atlas 200I/500 A2 推理产品不支持该接口，返回0
调用示例
ge::graphStatus TilingXXX(gert::TilingContext* context) {
    auto ascendcPlatform = platform_ascendc::PlatformAscendC(context->GetPlatformInfo());
    auto aivCoreNum = ascendcPlatform.GetCoreNumAiv();
    auto vectorCoreNum = ascendcPlatform.GetCoreNumVector();
    auto allVecCoreNums = aivCoreNum + vectorCoreNum;
    // ...按照allVecCoreNums切分
    return ret;
}
4.6.2.1.8 CalcTschBlockDim
功能说明
针对Cube、Vector分离模式，用于计算Cube、Vector融合算子的blockDim。针对
Vector/Cube融合计算的算子，启动时，按照AIV和AIC组合启动，blockDim用于设置
启动多少个组合执行，比如某款AI处理器上有40个Vector核+20个Cube核，一个组合
是2个Vector和1个Cube核，建议设置为20，此时会启动20个组合，即40个Vector和20
个Cube核。使用该接口可以自动获取合适的blockDim值。
获取该值后，使用SetBlockDim进行blockDim的设置。
函数原型
uint32_t CalcTschBlockDim(uint32_t sliceNum, uint32_t aicCoreNum, uint32_t aivCoreNum) const
参数说明
参数
输入/输
出
说明
sliceNum
输入
数据切分的份数。
aicCoreNu
m
输入
如果算子实现使用了矩阵计算API，请传入
GetCoreNumAic返回的数量，否则传入0。
aivCoreNu
m
输入
如果算子实现使用了矢量计算API，请传入
GetCoreNumAiv返回的数量，否则传入0。

返回值说明
返回用于底层任务调度的核数。
约束说明
无
4 API 参考

##### 4.6.2.1.9 GetCoreMemSize


调用示例
ge::graphStatus TilingXXX(gert::TilingContext* context) {
    auto ascendcPlatform = platform_ascendc::PlatformAscendC(context->GetPlatformInfo());
    auto aicNum = ascendcPlatform.GetCoreNumAic();
    auto aivNum = ascendcPlatform.GetCoreNumAiv();
    // ..按照aivNum切分数据，并进行计算
    uint32_t sliceNum = aivNum;
    context->SetBlockDim(ascendcPlatform.CalcTschBlockDim(sliceNum, aicNum, aivNum));
    return ret;
}
4.6.2.1.9 GetCoreMemSize
功能说明
获取硬件平台存储空间的内存大小，例如L1、L0_A、L0_B、L2等，支持的存储空间类
型定义如下：
enum class CoreMemType {
L0_A = 0, // L0A Buffer
L0_B = 1, // L0B Buffer
L0_C = 2, // L0C Buffer
L1 = 3,   // L1 Buffer
L2 = 4,   // L2 Cache
UB = 5,   // Unified Buffer
HBM = 6,  // GM
FB = 7,   // Fixpipe Buffer
BT = 8,   // BiasTable Buffer
RESERVED
};
函数原型
void GetCoreMemSize(const CoreMemType &memType, uint64_t &size) const
参数说明
参数
输入/输出
说明
memType
输入
硬件存储空间类型。
size
输出
对应类型的存储空间大小，单位：字节。

返回值说明
无
约束说明
无
调用示例
ge::graphStatus TilingXXX(gert::TilingContext* context) {
    auto ascendcPlatform = platform_ascendc::PlatformAscendC(context->GetPlatformInfo());
    uint64_t ub_size, l1_size;
    ascendcPlatform.GetCoreMemSize(platform_ascendc::CoreMemType::UB, ub_size);
    ascendcPlatform.GetCoreMemSize(platform_ascendc::CoreMemType::L1, l1_size);
4 API 参考

##### 4.6.2.1.10 GetCoreMemBw


##### 4.6.2.1.11 GetLibApiWorkSpaceSize


// ...
    return ret;
}
4.6.2.1.10 GetCoreMemBw
功能说明
获取硬件平台存储空间的带宽大小。硬件存储空间类型定义如下：
enum class CoreMemType {
    L0_A = 0, // 预留参数，暂不支持
    L0_B = 1, // 预留参数，暂不支持
    L0_C = 2, // 预留参数，暂不支持
    L1 = 3,   // 预留参数，暂不支持
    L2 = 4,
    UB = 5,   // 预留参数，暂不支持
    HBM = 6,
    RESERVED
};
函数原型
void GetCoreMemBw(const CoreMemType &memType, uint64_t &bwSize) const
参数说明
参数
输入/输出
说明
memType
输入
硬件存储空间类型。
bwSize
输出
对应硬件的存储空间的带宽大小。单位是Byte/cycle，
cycle代表时钟周期。

返回值说明
无
约束说明
无
调用示例
ge::graphStatus TilingXXX(gert::TilingContext* context) {
    auto ascendcPlatform = platform_ascendc::PlatformAscendC(context->GetPlatformInfo());
    uint64_t l2_bw;
    ascendcPlatform.GetCoreMemBw(platform_ascendc::CoreMemType::L2, l2_bw);
    // ...
    return ret;
}
4.6.2.1.11 GetLibApiWorkSpaceSize
功能说明
获取AscendC API需要的workspace空间大小。
4 API 参考

##### 4.6.2.1.12 GetResGroupBarrierWorkSpaceSize


函数原型
uint32_t GetLibApiWorkSpaceSize(void) const
参数说明
无
返回值说明
返回uint32_t数据类型的结果，该结果代表当前系统workspace的大小，单位为字节。
约束说明
无
调用示例
// 用户自定义的tiling函数
static ge::graphStatus TilingFunc(gert::TilingContext* context)
{
    AddApiTiling tiling;
    ...
    size_t usrSize = 256; // 设置用户需要使用的workspace大小。
    // 如需要使用系统workspace需要调用GetLibApiWorkSpaceSize获取系统workspace的大小。
    auto ascendcPlatform = platform_ascendc:: PlatformAscendC(context->GetPlatformInfo());
    uint32_t sysWorkspaceSize = ascendcPlatform.GetLibApiWorkSpaceSize();
    size_t *currentWorkspace = context->GetWorkspaceSizes(1); // 通过框架获取workspace的指针，
GetWorkspaceSizes入参为所需workspace的块数。当前限制使用一块。
    currentWorkspace[0] = usrSize + sysWorkspaceSize; // 设置总的workspace的数值大小，总的workspace空
间由框架来申请并管理。
    ...
}
4.6.2.1.12 GetResGroupBarrierWorkSpaceSize
功能说明
获取4.4.11.2 GroupBarrier所需要的workspace空间大小。
函数原型
uint32_t GetResGroupBarrierWorkSpaceSize(void) const
参数说明
无
返回值说明
当前GroupBarrier所需要的workspace大小。
约束说明
无。
4 API 参考

##### 4.6.2.1.13 GetResCubeGroupWorkSpaceSize


调用示例
// 用户自定义的tiling函数
static ge::graphStatus TilingFunc(gert::TilingContext* context)
{
    AddApiTiling tiling;
    ...
    // 如需要使用系统workspace需要调用GetLibApiWorkSpaceSize获取系统workspace的大小。
    auto ascendcPlatform = platform_ascendc:: PlatformAscendC(context->GetPlatformInfo());
    uint32_t sysWorkspaceSize = ascendcPlatform.GetLibApiWorkSpaceSize();
    // 设置用户需要使用的workspace和GroupBarrier需要的大小作为usrWorkspace的总大小。
    size_t usrSize = 256 + ascendcPlatform.GetResGroupBarrierWorkSpaceSize(); // 设置用户需要使用的
workspace大小。
    size_t *currentWorkspace = context->GetWorkspaceSizes(1); // 通过框架获取workspace的指针，
GetWorkspaceSizes入参为所需workspace的块数。当前限制使用一块。
    currentWorkspace[0] = usrSize + sysWorkspaceSize; // 设置总的workspace的数值大小，总的workspace空
间由框架来申请并管理。
    ...
}
4.6.2.1.13 GetResCubeGroupWorkSpaceSize
功能说明
基于4.4.11.1.3 CreateCubeResGroup进行AI Core分组计算需要传入workspace用于
消息通信，在Host侧提供本接口用于获取CreateCubeResGroup所需要的workspace空
间大小。
函数原型
uint32_t GetResCubeGroupWorkSpaceSize(void) const
参数说明
无
返回值说明
当前CreateCubeResGroup所需要的workspace空间大小。
约束说明
无。
调用示例
// 用户自定义的tiling函数
static ge::graphStatus TilingFunc(gert::TilingContext* context)
{
    AddApiTiling tiling;
    ...
    // 如需要使用系统workspace需要调用GetLibApiWorkSpaceSize获取系统workspace的大小。
    auto ascendcPlatform = platform_ascendc:: PlatformAscendC(context->GetPlatformInfo());
    uint32_t sysWorkspaceSize = ascendcPlatform.GetLibApiWorkSpaceSize();
    // 设置用户需要使用的workspace和CreateCubeResGroup需要的大小作为usrWorkspace的总大小。
    size_t usrSize = 256 + ascendcPlatform.GetResCubeGroupWorkSpaceSize(); 
    size_t *currentWorkspace = context->GetWorkspaceSizes(1); // 通过框架获取workspace的指针，
GetWorkspaceSizes入参为所需workspace的块数。当前限制使用一块。
    currentWorkspace[0] = usrSize + sysWorkspaceSize; // 设置总的workspace的数值大小，总的workspace空
间由框架来申请并管理。
    ...
}
4 API 参考

##### 4.6.2.1.14 ReserveLocalMemory


#### 4.6.2.2 PlatformAscendCManager


4.6.2.1.14 ReserveLocalMemory
功能说明
该函数用于在Unified Buffer中预留指定大小的内存空间。调用该接口后，使用
GetCoreMemSize可以获取实际可用的剩余Unified Buffer空间大小。
函数原型
void ReserveLocalMemory(ReservedSize size)
参数说明
参数名
输入/输出
说明
ReservedSiz
e
输入
需要预留的空间大小。
enum class ReservedSize {
    RESERVED_SIZE_8K,  // 预留8 * 1024B空间
    RESERVED_SIZE_16K, // 预留16 * 1024B空间
    RESERVED_SIZE_32K, // 预留32 * 1024B空间
};

返回值说明
无
约束说明
多次调用该函数时，仅保留最后一次调用的结果。
调用示例
ge::graphStatus TilingXXX(gert::TilingContext* context) {
    auto ascendcPlatform = platform_ascendc::PlatformAscendC(context->GetPlatformInfo());
    uint64_t ub_size, l1_size;
    // 预留8KB的Unified Buffer内存空间
    ascendcPlatform.ReserveLocalMemory(platform_ascendc::ReservedSize::RESERVED_SIZE_8K);
    // 获取Unified Buffer和L1的实际可用内存大小
    ascendcPlatform.GetCoreMemSize(platform_ascendc::CoreMemType::UB, ub_size);
    ascendcPlatform.GetCoreMemSize(platform_ascendc::CoreMemType::L1, l1_size);
    // ...
    return ret;
}
完整样例可参考与数学库高阶API配合使用的样例。
4.6.2.2 PlatformAscendCManager
功能说明
基于Kernel Launch算子工程，通过Kernel直调（Kernel Launch）方式调用算子的场
景下，可能需要获取硬件平台相关信息，比如获取硬件平台的核数。
PlatformAscendCManager类提供获取平台信息的功能：通过该类的GetInstance方法
可以获取一个PlatformAscendC类的指针，再通过该指针获取硬件平台相关信息，支持
获取的信息可参考4.6.2.1 PlatformAscendC。
4 API 参考

须知
●使用该功能需要包含"tiling/platform/platform_ascendc.h"头文件，并在编译脚本
中链接tiling_api、platform动态库。
●
包含头文件的样例如下：
#include "tiling/platform/platform_ascendc.h"
●
链接动态库的样例如下:
add_executable(main main.cpp)
target_link_libraries(main PRIVATE
  kernels
  tiling_api
  platform
)
●当前该类仅支持如下型号：
●
Atlas 推理系列产品
●
Atlas 训练系列产品
●
Atlas A2 训练系列产品/Atlas A2 推理系列产品
●
Atlas A3 训练系列产品/Atlas A3 推理系列产品
函数原型
class PlatformAscendCManager {
public:
    static PlatformAscendC* GetInstance();
    // 在仅有CPU环境、无对应的NPU硬件环境时，需要传入customSocVersion来指定对应的AI处理器型号。注
意：因为GetInstance实现属于单例模式，仅在第一次调用时传入的customSocVersion生效。
    static PlatformAscendC* GetInstance(const char *customSocVersion);
private:
...
}
4 API 参考

### 4.6.3 原型注册与管理


#### 4.6.3.1 原型注册接口（OP_ADD）


参数说明
参数
输入/输出
说明
customSoc
Version
输入
AI处理器型号。
●针对如下产品：在安装昇腾AI处理器的服务器执行
npu-smi info命令进行查询，获取Name信息。实际
配置值为AscendName，例如Name取值为xxxyy，
实际配置值为Ascendxxxyy。
Atlas A2 训练系列产品/Atlas A2 推理系列产品
Atlas 200I/500 A2 推理产品
Atlas 推理系列产品
Atlas 训练系列产品
●针对如下产品，在安装昇腾AI处理器的服务器执行
npu-smi info -t board -i id -c chip_id命令进行查
询，获取Chip Name和NPU Name信息，实际配置
值为Chip Name_NPU Name。例如Chip Name取值
为Ascendxxx，NPU Name取值为1234，实际配置
值为Ascendxxx_1234。其中：
–
id：设备id，通过npu-smi info -l命令查出的
NPU ID即为设备id。
–
chip_id：芯片id，通过npu-smi info -m命令查出
的Chip ID即为芯片id。
Atlas A3 训练系列产品/Atlas A3 推理系列产品

返回值说明
无
约束说明
无
调用示例
GetInfoFun() {
    ...
    auto coreNum = platform_ascendc::PlatformAscendCManager::GetInstance()->GetCoreNum();
    ...
    return;
}
4.6.3 原型注册与管理
4.6.3.1 原型注册接口（OP_ADD）
功能说明
注册算子的原型定义，从而确保算子能够被框架正确识别、编译和执行。
4 API 参考

#### 4.6.3.2 OpAICoreConfig注册接口（REGISTER_OP_AICORE_CONFIG）


算子原型主要描述了算子的输入输出、属性等信息以及算子在AI处理器上相关实现信
息，并关联tiling实现等函数。算子原型通过自定义的算子类来承载，该算子类继承自
OpDef类。完成算子的原型定义等操作后，需要调用OP_ADD接口，传入算子类型
（自定义算子类的类名），进行算子原型注册。详细内容请参考2.9.2.3 算子原型定
义。
函数原型
OP_ADD(opType)
参数说明
参数
输入/输出
说明
opType
输入
算子类型名称

返回值说明
无
约束说明
无
4.6.3.2 OpAICoreConfig 注册接口（REGISTER_OP_AICORE_CONFIG）
功能说明
不同的硬件形态算子原型定义不同的情况，可以通过新增OpAICoreConfig的方式，针
对不同的AI处理器型号注册差异化的算子原型。REGISTER_OP_AICORE_CONFIG宏在
不改变原有注册的基础上，允许单独新增文件来注册算子在不同硬件形态上的差异化
信息。
使用该注册宏需要包含以下头文件：
#include "register/op_config_registry.h"
函数原型
REGISTER_OP_AICORE_CONFIG(opType, socVersion, opFunc)
参数说明
参数
输入/输出
说明
opType
输入
算子类型。
socVersion
输入
支持的AI处理器型号。
opFunc
输入
返回OpAICoreConfig的回调函数指针，回调函数原型定
义为：
OpAICoreConfig (*)()

4 API 参考

#### 4.6.3.3 OpDef


##### 4.6.3.3.1 Input


返回值说明
无
约束说明
若算子同时使用4.6.3.6.4 AddConfig注册算子支持的AI处理器型号以及
OpAICoreConfig信息，且AI处理器型号相同时，通过AddConfig方式注册的配置优先
级更高，会覆盖REGISTER_OP_AICORE_CONFIG宏注册的OpAICoreConfig信息。
调用示例
假设，已有原型注册文件op_host/add_custom.cpp实现如下，配置了算子支持的AI处
理器型号ascendxxx1及算子输入输出原型信息：
...
namespace ops {
class AddCustom : public OpDef {
public:
    AddCustom(const char* name) : OpDef(name)
    {
        this->Input("x")
            .ParamType(REQUIRED)
            .DataType({ge::DT_FLOAT16, ge::DT_FLOAT, ge::DT_INT32})
            .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND});
        this->Input("y")
            .ParamType(REQUIRED)
            .DataType({ge::DT_FLOAT16, ge::DT_FLOAT, ge::DT_INT32})
            .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND});
        this->Output("z")
            .ParamType(REQUIRED)
            .DataType({ge::DT_FLOAT16, ge::DT_FLOAT, ge::DT_INT32})
            .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND});
        this->AICore()
            .SetTiling(optiling::TilingFunc);
        // 请替换为实际的AI处理器型号
        this->AICore().AddConfig("ascendxxx1");
    }
};
OP_ADD(AddCustom);
} // namespace ops
可新增文件op_host/add_custom_xxx.cpp，使用REGISTER_OP_AICORE_CONFIG单独
注册算子支持的AI处理器型号ascendxxx2，示例如下：
#include "register/op_config_registry.h"
namespace ops {
REGISTER_OP_AICORE_CONFIG(AddCustom, ascendxxx2, []() {
    ops::OpAICoreConfig config("ascendxxx2");
    return config;
});
}
4.6.3.3 OpDef
4.6.3.3.1 Input
功能说明
注册算子输入，调用该接口后会返回一个OpParamDef结构，后续可通过该结构配置
算子输入信息。
4 API 参考

##### 4.6.3.3.2 Output


##### 4.6.3.3.3 Attr


函数原型
OpParamDef &Input(const char *name)
参数说明
参数
输入/输出
说明
name
输入
算子输入名称。

返回值说明
算子参数定义，OpParamDef实例，具体请参考4.6.3.4 OpParamDef。
约束说明
参数注册的顺序需要和算子kernel入口函数一致。
4.6.3.3.2 Output
功能说明
注册算子输出，调用该接口后会返回一个OpParamDef结构，后续可通过该结构配置
算子输出信息。
函数原型
OpParamDef &Output(const char *name)
参数说明
参数
输入/输出
说明
name
输入
算子输出名称。

返回值说明
算子参数定义，OpParamDef实例，具体请参考4.6.3.4 OpParamDef。
约束说明
参数注册的顺序需要和算子kernel入口函数一致。
4.6.3.3.3 Attr
功能说明
注册算子属性参数。
当需要设置的参数不参与kernel侧计算时，可以将该参数注册为算子属性参数。
4 API 参考

##### 4.6.3.3.4 SetInferShape


函数原型
OpAttrDef &Attr(const char *name)
参数说明
参数
输入/输出
说明
name
输入
算子属性名称。

返回值说明
算子属性定义，OpAttrDef请参考4.6.3.5.1 OpAttrDef。
约束说明
Attr属性名不能与以下python关键字及内置变量名相同，否则会导致未定义错误。
●
常见python关键字参考
and、 as、 assert、 break、 class、 continue、 def、 del、 elif、 else、
except、 finally、 for、 from、 global、 if、 import、 in、 is、 lambda、
not、 or、 pass、 raise、 return、 try、 while、 with、 yield、 False、
None、 True、 nonlocal、 arg。
●
内置变量名
__inputs__、 __outputs__、 __attrs__、 options、 bisheng、 bisheng_path、
tikcpp_path、 impl_mode、 custom_compile_options、
custom_all_compile_options、 soc_version、 soc_short、
custom_compile_options_soc、 custom_all_compile_options_soc、
origin_func_name、 ascendc_src_dir_ex、 ascendc_src_dir、 ascendc_src_file、
src、 op_type、 code_channel、 op_info、 compile_op、 get_code_channel、
result、 isinstance、 attr、 get_current_build_config、 _build_args、
get_dtype_fmt_options、 shutil、 os、 get_kernel_source、
ascendc_api_version_header_path、ascendc_api_version_file、
ascendc_api_version、re。
4.6.3.3.4 SetInferShape
功能说明
使用图模式时，需要调用该接口注册Shape推导函数。
函数原型
OpDef &SetInferShape(gert::OpImplRegisterV2::InferShapeKernelFunc func)
4 API 参考

##### 4.6.3.3.5 SetInferShapeRange


##### 4.6.3.3.6 SetInferDataType


参数说明
参数
输入/输出
说明
func
输入
Shape推导函数。InferShapeKernelFunc类型定义如
下：
using InferShapeKernelFunc = UINT32 (*)(InferShapeContext *);

返回值说明
OpDef算子定义，OpDef请参考4.6.3.3 OpDef。
约束说明
无
4.6.3.3.5 SetInferShapeRange
功能说明
使用图模式时，需要调用该接口注册ShapeRange推导函数。
函数原型
OpDef &SetInferShapeRange(gert::OpImplRegisterV2::InferShapeRangeKernelFunc func)
参数说明
参数
输入/输出
说明
func
输入
ShapeRange推导函数。InferShapeRangeKernelFunc类
型定义如下：
using InferShapeRangeKernelFunc = UINT32 (*)
(InferShapeRangeContext *);

返回值说明
OpDef算子定义，OpDef请参考4.6.3.3 OpDef。
约束说明
无
4.6.3.3.6 SetInferDataType
功能说明
使用图模式时，需要调用该接口注册DataType推导函数。
4 API 参考

##### 4.6.3.3.7 AICore


##### 4.6.3.3.8 MC2


函数原型
OpDef &SetInferDataType(gert::OpImplRegisterV2::InferDataTypeKernelFunc func)
参数说明
参数
输入/输出
说明
func
输入
DataType推导函数。InferDataTypeKernelFunc类型
定义如下：
using InferDataTypeKernelFunc = UINT32 (*)(InferDataTypeContext *);

返回值说明
OpDef算子定义，OpDef请参考4.6.3.3 OpDef。
约束说明
无
4.6.3.3.7 AICore
功能说明
设置AICore的配置信息：包括Tiling处理回调函数、能力检查回调函数、基础的配置信
息等。
函数原型
OpAICoreDef &AICore(void)
参数说明
无
返回值说明
OpAICoreDef请参考4.6.3.6 OpAICoreDef。
约束说明
无
4.6.3.3.8 MC2
功能说明
注册该算子是通算融合算子，调用该接口后会返回一个OpMC2Def结构，后续可通过
该结构配置通信域名称。
函数原型
OpMC2Def &MC2(void)
4 API 参考

##### 4.6.3.3.9 EnableFallBack


参数说明
无
返回值说明
OpMC2Def结构，后续可通过该结构配置通信域名称。
约束说明
基于旧版本CANN包（不支持MC2特性）生成的自定义算子工程，无法兼容MC2接
口。在使用非当前版本CANN包生成的自定义算子工程时，需特别注意兼容性问题。您
可以通过查看自定义算子工程下cmake/util/ascendc_impl_build.py中有无
_build_mc2_ctx字段来确认当前工程是否支持该特性，如果未找到该字段，则需要重
新生成自定义算子工程以启用MC2特性。
4.6.3.3.9 EnableFallBack
功能说明
通过本接口启用fallback配置，启用后将自动生成一个fallback函数并注册给GE。
fallback函数的核心逻辑是将GE的输入、输出及属性转换为aclnn单算子API所需的参数
格式，随后调用aclnn接口。动态图场景下，GE可直接调用fallback函数（函数中调用
了aclnn接口），从而简化调度流程。关于fallback下发算子的详细介绍请参考《图模
式开发指南》中的“自定义算子入图开发 > 基于fallback形式下发算子”章节。
函数原型
OpDef &EnableFallBack(void)
参数说明
无
返回值说明
OpDef算子定义，OpDef请参考4.6.3.3 OpDef。
约束说明
●
算子需要注册并实现InferShape函数。
●
算子需要注册并实现InferDataType函数。
调用示例
class AddCustom : public OpDef {
public:
    AddCustom(const char* name) : OpDef(name)
    {
        this->Input("x").ParamType(REQUIRED).DataType({ge::DT_FLOAT}).Format({ge::FORMAT_ND});
        this->Input("y").ParamType(REQUIRED).DataType({ge::DT_FLOAT}).Format({ge::FORMAT_ND});
        this->Output("z").ParamType(REQUIRED).DataType({ge::DT_FLOAT}).Format({ge::FORMAT_ND})
        this->AICore().AddConfig("ascendxxx");
        this->SetInferShape(ge::InferShapeFunc);
        this->SetInferDataType(ge::InferDataTypeFunc);
        this->EnableFallBack();
4 API 参考

##### 4.6.3.3.10 Comment


}
};
OP_ADD(AddCustom);
4.6.3.3.10 Comment
功能说明
设置算子分组信息以及算子原型注释，包括算子简述，算子约束等内容。用于在自动
生成算子原型头文件时，同步生成算子原型注释。
函数原型
OpDef &Comment(CommentSection section, const char *comment)
参数说明
参数
输入/输出
说明
section
输入
通过CommentSection类去指定该接口的功能，支持以
下几种取值：
●CATEGORY：表示comment内容设置的是算子分组
名称；
●BRIEF：表示comment内容设置的是算子@brief注释
内容，即算子功能的简述；
●CONSTRAINTS：表示comment内容设置的是算子
@Attention Constraints注释内容，即该算子的约
束；
●RESTRICTIONS：表示comment内容设置的是算子
@Restrictions注释内容，该选项当前属于试验参
数，不推荐使用；
●SEE：表示comment内容设置的是算子@see注释内
容，可以表示该算子的相关算子；
●THIRDPARTYFWKCOMPAT：表示comment内容设
置的是算子参考的第三方算子。
comment
输入
增加comment注释。

返回值说明
OpDef算子定义，OpDef请参考4.6.3.3 OpDef。
约束说明
当用户使用CATEGORY参数设置算子分组名称时，会对应生成同名的代码文件。若文
件名过长在编译时可能超过tar的打包文件名称长度限制，导致报错。
具体参考2.9.10.7 算子工程编译时出现文件名过长报错。
4 API 参考

##### 4.6.3.3.11 FormatMatchMode


调用示例
 AddCustomComment(const char* name) : OpDef(name)
{
    this->Comment(CommentSection::CATEGORY, "catg"); // 算子分组
    this->Comment(CommentSection::BRIEF, "Brief cmt") // BRIEF注释
            .Comment(CommentSection::CONSTRAINTS, "Constraints cmt1") // CONSTRAINTS注释
            .Comment(CommentSection::CONSTRAINTS, "Constraints cmt2");
    this->Comment(CommentSection::RESTRICTIONS, "Restrictions cmt1") // RESTRICTIONS注释
        .Comment(CommentSection::RESTRICTIONS, "Restrictions cmt2")
        .Comment(CommentSection::THIRDPARTYFWKCOMPAT, "Third-party framework compatibility 
cmt1") // THIRDPARTYFWKCOMPAT注释
        .Comment(CommentSection::THIRDPARTYFWKCOMPAT, "Third-party framework compatibility cmt2")
        .Comment(CommentSection::SEE, "See cmt1")// SEE注释
        .Comment(CommentSection::SEE, "See cmt2");
    this->Input("x")
        .ParamType(REQUIRED)
        .DataType({ge::DT_FLOAT, ge::DT_INT32})
        .FormatList({ge::FORMAT_ND});
    this->Input("y")
        .ParamType(REQUIRED)
        .DataType({ge::DT_FLOAT, ge::DT_INT32})
        .FormatList({ge::FORMAT_ND});
    this->Output("z")
        .ParamType(REQUIRED)
        .DataType({ge::DT_FLOAT, ge::DT_INT32})
        .FormatList({ge::FORMAT_ND});
    this->AICore()
        .SetTiling(optiling::TilingFunc);
    this->AICore().AddConfig("ascendxxx");
}
4.6.3.3.11 FormatMatchMode
功能说明
设置输入输出tensor的format匹配模式。
函数原型
OpDef &FormatMatchMode(FormatCheckOption option)
参数说明
参数
输入/输出
说明
option
输入
匹配模式配置参数，类型为FormatCheckOption枚举
类。支持以下几种取值：
●DEFAULT：对NCHW/NHWC/DHWCN/
NCDHW/NCL格式的输入输出转成ND格式进行处
理；
●STRICT：对数据格式需要严格区分，针对NCHW/
NHWC/DHWCN/NCDHW/NCL格式，aclnn框架侧
不做转换处理。

返回值说明
OpDef算子定义，OpDef请参考4.6.3.3 OpDef。
4 API 参考

#### 4.6.3.4 OpParamDef


##### 4.6.3.4.1 ParamType


约束说明
不调用该接口的情况下，默认将NCHW/NHWC/DHWCN/NCDHW/NCL格式的输入输
出转成ND格式进行处理。
调用示例
下面示例中，算子AddCustom输入x只支持format为NCHW，输入y只支持format为
NHWC，需要配置FormatMatchMode(FormatCheckOption::STRICT)，如果不配置
aclnn框架会转成ND格式传给算子tiling。
AddCustom(const char* name) : OpDef(name)
{
    this->Input("x")
        .ParamType(REQUIRED)
        .DataType({ge::DT_FLOAT})
        .FormatList({ge::FORMAT_NCHW});
    this->Input("y")
        .ParamType(REQUIRED)
        .DataType({ge::DT_FLOAT})
        .FormatList({ge::FORMAT_NHWC});
    this->Output("z")
        .ParamType(REQUIRED)
        .DataType({ge::DT_FLOAT})
        .FormatList({ge::FORMAT_ND});
    this->AICore().SetTiling(optiling::TilingFunc);
    this->AICore().AddConfig("ascendxxx");
        this->FormatMatchMode(FormatCheckOption::STRICT);
}
4.6.3.4 OpParamDef
4.6.3.4.1 ParamType
功能说明
定义算子参数类型。
函数原型
OpParamDef &ParamType(Option param_type)
参数说明
参数
输入/输出
说明
param_typ
e
输入
参数类型，Option取值为：OPTIONAL（可选）、
REQUIRED（必选）、DYNAMIC（动态输入）。

返回值说明
OpParamDef算子定义，OpParamDef请参考4.6.3.4 OpParamDef。
约束说明
无
4 API 参考

##### 4.6.3.4.2 DataType


##### 4.6.3.4.3 DataTypeForBinQuery


4.6.3.4.2 DataType
功能说明
定义算子参数数据类型。
函数原型
OpParamDef &DataType(std::vector<ge::DataType> types)
参数说明
参数
输入/输出
说明
types
输入
算子参数数据类型。

返回值说明
OpParamDef算子定义，OpParamDef请参考4.6.3.4 OpParamDef。
约束说明
无
4.6.3.4.3 DataTypeForBinQuery
功能说明
设置Input/Output用于运行时算子二进制查找的数据类型，和DataType/
DataTypeList的数量一致，且一一对应。
算子编译过程中，会根据数据类型生成多个.o，并通过这些数据类型在运行时索引算
子二进制。某些算子支持多种数据类型，且对数据类型不敏感，这时可以使用该接
口，将多种数据类型映射到同一个算子二进制，多个数据类型可以复用一个.o，从而
减少二进制文件的生成。
例如，如果一个算子的输入支持多种数据类型（ge::DT_INT16 和ge::DT_INT32），并
且使用ge::DT_INT16 输入时可以复用ge::DT_INT32 的二进制文件而不影响最终结果，
那么可以采用如下配置：
this->Input("x")
    .ParamType(REQUIRED)
    .DataType({ge::DT_INT16, ge::DT_INT32})
    .DataTypeForBinQuery({ge::DT_INT32, ge::DT_INT32})
    .Format({ge::FORMAT_ND, ge::FORMAT_ND});
这样，只需生成一个目标文件（.o），就能实现对多种数据类型的支持。
函数原型
OpParamDef &DataTypeForBinQuery(std::vector<ge::DataType> types)
4 API 参考

参数说明
参数
输入/输出
说明
types
输入
算子参数数据类型。

返回值说明
OpParamDef算子定义，OpParamDef请参考4.6.3.4 OpParamDef。
约束说明
●
DataTypeForBinQuery的参数个数需要和当前算子参数的DataType或者
DataTypeList的参数个数保持一致。
●
不支持与To（指定数据类型）的接口同时使用。
●
需要保证使用DataTypeForBinQuery后，产生新的算子参数属性集合（使用
DataTypeForBinQuery替换原本DataType序列）存在于原本支持的参数属性集合
中。
参数属性集合的定义为，算子所支持的所有参数的属性的集合，相当于一列参数
的集合。
例如示例一中。算子支持四种原集合，没有重复。
1、x : DT_FLOAT16, FORMAT_ND y : DT_INT16, FORMAT_ND
2、x : DT_FLOAT, FORMAT_ND y : DT_INT16, FORMAT_ND
3、x : DT_INT16, FORMAT_ND y : DT_INT16, FORMAT_ND
4、x : DT_INT32, FORMAT_ND y : DT_INT16, FORMAT_NC
使用DataTypeForBinQuery替换原本DataType序列后，新集合为
1、x : DT_INT16, FORMAT_ND y : DT_INT16, FORMAT_ND
2、x : DT_FLOAT16, FORMAT_ND y : DT_INT16, FORMAT_ND
3、x : DT_FLOAT16, FORMAT_ND y : DT_INT16, FORMAT_ND
4、x : DT_INT16, FORMAT_ND y : DT_INT16, FORMAT_NC
此时发现，新集合1与原集合3一致，新集合2、新集合3与原集合1一致。设置生
效。新集合4不属于原集合，设置失效。此时会按照原本的集合4进行编译。
调用示例
●
示例一
        this->Input("x")
            .ParamType(REQUIRED)
            .DataType({ge::DT_FLOAT16, ge::DT_FLOAT, ge::DT_INT16, ge::DT_INT32})
            .DataTypeForBinQuery({ge::DT_INT16, ge::DT_FLOAT16, ge::DT_FLOAT16, ge::DT_INT16})
            .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND});
        this->Output("y")
            .ParamType(REQUIRED)
            .DataType({ge::DT_INT16, ge::DT_INT16, ge::DT_INT16, ge::DT_INT16})
            .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_NC});
如下图所示，没有设置DataTypeForBinQuery之前，会生成4个二进制。通过上述
代码设置DataTypeForBinQuery后：
–
替换后第1列使用原来第3列的二进制，第2列和第3列使用原来第1列的二进
制。第4列仍使用第4列的二进制。
4 API 参考

–
替换后，第2列和第3列完全一致，达成二进制复用的效果，算子总二进制会
由原来的四个（bin1，bin2，bin3，bin4）缩减至现在的三个（bin1，
bin3、bin4）。
●
示例二
// 简单用例，此时会有两对复用，1、2列->1列，3、4列->4列。总共生成1、4两个二进制。所有支持的
DataType会传入这两个二进制运行。
        this->Input("x")
            .ParamType(REQUIRED)
            .DataType({ge::DT_FLOAT16, ge::DT_FLOAT, ge::DT_INT16, ge::DT_INT32})
            .DataTypeForBinQuery({ge::DT_FLOAT16, ge::DT_FLOAT16, ge::DT_INT32, ge::DT_INT32})
            .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND});
        this->Output("y")
            .ParamType(REQUIRED)
            .DataType({ge::DT_FLOAT, ge::DT_FLOAT, ge::DT_FLOAT, ge::DT_FLOAT})
            .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND});
●
示例三
// 复杂用例，可以多个Input/Output同时使用DataTypeForBinQuery，此时也会产生两对复用。1、2列->2
列，3、4列->1列。总共生成1、2两个二进制。所有支持的DataType会传入这两个二进制运行。
        this->Input("x")
            .ParamType(REQUIRED)
            .DataType({ge::DT_FLOAT16, ge::DT_FLOAT, ge::DT_INT16, ge::DT_INT32})
            .DataTypeForBinQuery({ge::DT_FLOAT, ge::DT_FLOAT, ge::DT_FLOAT16, ge::DT_FLOAT16})
            .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND});
        this->Input("y")
            .ParamType(REQUIRED)
            .DataType({ge::DT_FLOAT16, ge::DT_FLOAT, ge::DT_INT32, ge::DT_INT16})
            .DataTypeForBinQuery({ge::DT_FLOAT, ge::DT_FLOAT, ge::DT_FLOAT16, ge::DT_FLOAT16})
4 API 参考

##### 4.6.3.4.4 DataTypeList


.Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND});
        this->Output("z")
            .ParamType(REQUIRED)
            .DataType({ge::DT_FLOAT16, ge::DT_FLOAT, ge::DT_INT32, ge::DT_INT16})
            .DataTypeForBinQuery({ge::DT_FLOAT, ge::DT_FLOAT, ge::DT_FLOAT16, ge::DT_FLOAT16})
            .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND});
4.6.3.4.4 DataTypeList
功能说明
定义算子参数数据类型。如果某个输入/输出支持的数据类型支持和其他所有输入/输出
支持的数据类型、数据格式组合使用，可以使用该接口定义数据类型。
使用DataType配置数据类型时，算子参数的数据类型和格式必须通过显式组合配置，
每个组合包含完整的输入/输出数据类型与数据格式的对应关系。如下的示例中表示：
当输入x和y数据类型为DT_FLOAT16时，对应的输出z数据类型也为DT_FLOAT16，支
持的数据格式要求为FORMAT_ND。
class AddCustom : public OpDef {
public:
    AddCustom(const char* name) : OpDef(name)
    {
        this->Input("x")
            .ParamType(REQUIRED)
            .DataType({ge::DT_FLOAT16, ge::DT_FLOAT, ge::DT_INT32})
            .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND});
        this->Input("y")
            .ParamType(REQUIRED)
            .DataType({ge::DT_FLOAT16, ge::DT_FLOAT, ge::DT_INT32})
            .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND});
        this->Output("z")
            .ParamType(REQUIRED)
            .DataType({ge::DT_FLOAT16, ge::DT_FLOAT, ge::DT_INT32})
            .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND});
        ...
    }
};
如果某个输入/输出支持的数据类型支持和其他所有输入/输出支持的数据类型、数据格
式组合使用，使用DataType接口需要写成如下的格式，表示当输入x为DT_FLOAT16
时，支持输入y和输入z的所有数据类型、数据格式组合。
class XxxCustom : public OpDef {
public:
    XxxCustom(const char* name) : OpDef(name)
    {
        this->Input("x")
            .ParamType(REQUIRED)
            .DataType({ge::DT_FLOAT16, ge::DT_FLOAT16, ge::DT_FLOAT16})
            .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND});
        this->Input("y")
            .ParamType(REQUIRED)
            .DataType({ge::DT_FLOAT16, ge::DT_FLOAT, ge::DT_INT32})
            .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND});
        this->Output("z")
            .ParamType(REQUIRED)
            .DataType({ge::DT_FLOAT16, ge::DT_FLOAT, ge::DT_INT32})
            .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND});
        ...
    }
};
此时可以通过DataTypeList指定数据类型，无需重复列出，例如：
4 API 参考

##### 4.6.3.4.5 Format


class XxxCustom : public OpDef {
public:
    XxxCustom(const char* name) : OpDef(name)
    {
        this->Input("x")
            .ParamType(REQUIRED)
            .DataTypeList({ge::DT_FLOAT16})
            .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND});
        this->Input("y")
            .ParamType(REQUIRED)
            .DataType({ge::DT_FLOAT16, ge::DT_FLOAT, ge::DT_INT32})
            .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND});
        this->Output("z")
            .ParamType(REQUIRED)
            .DataType({ge::DT_FLOAT16, ge::DT_FLOAT, ge::DT_INT32})
            .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND});
        ...
    }
};
函数原型
OpParamDef &DataTypeList(std::vector<ge::DataType> types)
参数说明
参数
输入/输出
说明
types
输入
算子参数数据类型。

返回值说明
OpParamDef算子定义，OpParamDef请参考4.6.3.4 OpParamDef。
约束说明
●
同一输入/输出不能同时设置DataType和DataTypeList。
●
本接口不支持和UnknownShapeFormat同时使用。
调用示例
class AddCustom : public OpDef {
public:
    AddCustom(const char* name) : OpDef(name)
    {
        this->Input("x")
            .ParamType(REQUIRED)
            .DataTypeList({ge::DT_FLOAT})
            .Format({ge::FORMAT_ND, ge::FORMAT_NCHW});
        this->Input("x1")
             ......
    }
};
4.6.3.4.5 Format
功能说明
定义算子参数数据格式。
4 API 参考

##### 4.6.3.4.6 FormatForBinQuery


函数原型
OpParamDef &Format(std::vector<ge::Format> formats)
参数说明
参数
输入/输出
说明
formats
输入
算子参数数据格式。

返回值说明
OpParamDef算子定义，OpParamDef请参考4.6.3.4 OpParamDef。
约束说明
无
4.6.3.4.6 FormatForBinQuery
功能说明
设置Input/Output用于运行时算子二进制查找的数据格式，和Format/FormatList的
数量一致，且一一对应。
算子编译过程中，会根据数据格式生成多个.o，并通过这些数据格式在运行时索引算
子二进制。某些算子支持多种数据格式，且对数据格式不敏感，这时可以使用该接
口，将多种数据格式映射到同一个算子二进制，多个数据格式可以复用一个.o，从而
减少二进制文件的生成。
例如，如果一个算子的输入支持多种数据格式（ge::FORMAT_NC和
ge::FORMAT_ND），并且使用ge::FORMAT_NC输入时可以复用ge::FORMAT_ND的二
进制文件而不影响最终结果，那么可以采用如下配置：
this->Input("x")
            .ParamType(REQUIRED)
            .DataType({ge::DT_INT16, ge::DT_INT16})
            .Format({ge::FORMAT_NC, ge::FORMAT_ND})
            .FormatForBinQuery({ge::FORMAT_ND,ge::FORMAT_ND});
这样，只需生成一个目标文件（.o），就能实现对多种数据格式的支持。
函数原型
OpParamDef &FormatForBinQuery(std::vector<ge::Format> formats)
参数说明
参数
输入/输出
说明
formats
输入
算子参数数据格式。

4 API 参考

返回值说明
OpParamDef算子定义，OpParamDef请参考4.6.3.4 OpParamDef。
约束说明
●
FormatForBinQuery的参数个数需要和当前算子参数的Format或者FormatList的
参数个数保持一致。
●
不支持与Scalar/ScalarList同时使用。
●
不支持与ValueDepend同时使用。
●
设置FormatForBinQuery后，会用FormatForBinQuery的数据格式替换当前Input/
Output的数据格式，并检查新组合在替换前是否存在。如果存在，则指向对应的
二进制，如果不存在，该参数失效，按照原来的数据格式生成。具体请参考示例
一。
调用示例
●
示例一
        this->Input("x")
            .ParamType(REQUIRED)
            .DataType({ge::DT_FLOAT16, ge::DT_FLOAT16, ge::DT_FLOAT16, ge::DT_FLOAT16})
            .Format({ge::FORMAT_NC, ge::FORMAT_NCHW, ge::FORMAT_NHWC, ge::FORMAT_ND})
            .FormatForBinQuery({ge::FORMAT_NC, ge::FORMAT_NC, ge::FORMAT_ND, 
ge::FORMAT_NCHW});
        this->Output("y")
            .ParamType(REQUIRED)
            .DataType({ge::DT_FLOAT, ge::DT_FLOAT, ge::DT_FLOAT, ge::DT_FLOAT})
            .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_NC, ge::FORMAT_ND});
如下图所示，没有设置FormatForBinQuery之前，会生成4个二进制。通过上述代
码设置FormatForBinQuery后：
–
替换后第4列使用原来第2列的二进制，第1列和第2列使用原来第1列的二进
制。第3列仍使用第3列的二进制。
–
替换后，第1列和第2列完全一致，达成二进制复用的效果，算子总二进制会
由原来的四个（bin1，bin2，bin3，bin4）缩减至现在的三个（bin1，
bin2、bin3）。
4 API 参考

●
示例二
        // 简单用例，此时会有两对复用，1、2列->1列，3、4列->4列。总共生成1、4两个二进制。所有支
持的Format会传入这两个二进制运行。
        this->Input("x")
            .ParamType(REQUIRED)
            .DataType({ge::DT_FLOAT16, ge::DT_FLOAT16, ge::DT_FLOAT16, ge::DT_FLOAT16})
            .Format({ge::FORMAT_NC, ge::FORMAT_NCHW, ge::FORMAT_NHWC, ge::FORMAT_ND})
            .FormatForBinQuery({ge::FORMAT_NC, ge::FORMAT_NC, ge::FORMAT_ND, ge::FORMAT_ND});
        this->Output("y")
            .ParamType(REQUIRED)
            .DataType({ge::DT_FLOAT, ge::DT_FLOAT, ge::DT_FLOAT, ge::DT_FLOAT})
            .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND});
●
示例三
        // 复杂用例，可以多个Input/Output同时使用FormatBinQuery，此时也会产生两对复用。1、2列->1
列，3、4列->3列。总共生成1、3两个二进制。所有支持的Format会传入这两个二进制运行。
        this->Input("x")
            .ParamType(REQUIRED)
            .DataType({ge::DT_FLOAT16, ge::DT_FLOAT16, ge::DT_FLOAT16, ge::DT_FLOAT16})
            .Format({ge::FORMAT_NC, ge::FORMAT_NCHW, ge::FORMAT_NHWC, ge::FORMAT_ND})
            .FormatForBinQuery({ge::FORMAT_NC, ge::FORMAT_NC, ge::FORMAT_NHWC, 
ge::FORMAT_NHWC});
        this->Input("y")
            .ParamType(REQUIRED)
            .DataType({ge::DT_FLOAT16, ge::DT_FLOAT16, ge::DT_FLOAT16, ge::DT_FLOAT16})
            .Format({ge::FORMAT_NC, ge::FORMAT_NCHW, ge::FORMAT_NHWC, ge::FORMAT_ND})
            .FormatForBinQuery({ge::FORMAT_NC, ge::FORMAT_NC, ge::FORMAT_NHWC, 
ge::FORMAT_NHWC});
4 API 参考

##### 4.6.3.4.7 FormatList


this->Output("z")
            .ParamType(REQUIRED)
            .DataType({ge::DT_FLOAT16, ge::DT_FLOAT16, ge::DT_FLOAT16, ge::DT_FLOAT16})
            .Format({ge::FORMAT_NC, ge::FORMAT_NCHW, ge::FORMAT_NHWC, ge::FORMAT_ND})
            .FormatForBinQuery({ge::FORMAT_NC, ge::FORMAT_NC, ge::FORMAT_NHWC, 
ge::FORMAT_NHWC});
4.6.3.4.7 FormatList
功能说明
定义算子参数数据格式。如果某个输入/输出支持的数据格式支持和其他所有输入/输出
支持的数据类型、数据格式组合使用，可以使用该接口定义数据格式。
使用Format配置数据格式时，这些数据格式和其他输入输出的数据类型和数据格式是
一一对应的，如下的示例中表示：当输入x和y数据格式为FORMAT_NHWC时，对应的
输出z数据格式也为FORMAT_NHWC，且此时x、y、z的数据类型要求为
ge::DT_FLOAT。
class AddCustom : public OpDef {
public:
    AddCustom(const char* name) : OpDef(name)
    {
        this->Input("x")
            .ParamType(REQUIRED)
            .DataType({ge::DT_FLOAT16, ge::DT_FLOAT, ge::DT_INT32})
            .Format({ge::FORMAT_ND, ge::FORMAT_NHWC, ge::FORMAT_ND});
        this->Input("y")
            .ParamType(REQUIRED)
            .DataType({ge::DT_FLOAT16, ge::DT_FLOAT, ge::DT_INT32})
            .Format({ge::FORMAT_ND, ge::FORMAT_NHWC, ge::FORMAT_ND});
        this->Output("z")
            .ParamType(REQUIRED)
            .DataType({ge::DT_FLOAT16, ge::DT_FLOAT, ge::DT_INT32})
            .Format({ge::FORMAT_ND, ge::FORMAT_NHWC, ge::FORMAT_ND});
        ...
    }
};
如果某个输入/输出支持的数据格式支持和其他所有输入/输出支持的数据类型、数据格
式组合使用，使用Format接口需要写成如下的格式，表示当输入x为FORMAT_ND时，
支持输入y和输入z的所有数据类型、数据格式组合。
class XxxCustom : public OpDef {
public:
    XxxCustom(const char* name) : OpDef(name)
    {
        this->Input("x")
            .ParamType(REQUIRED)
            .DataType({ge::DT_FLOAT16, ge::DT_FLOAT16, ge::DT_FLOAT16})
            .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND});
        this->Input("y")
            .ParamType(REQUIRED)
            .DataType({ge::DT_FLOAT16, ge::DT_FLOAT, ge::DT_INT32})
            .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND});
        this->Output("z")
            .ParamType(REQUIRED)
            .DataType({ge::DT_FLOAT16, ge::DT_FLOAT, ge::DT_INT32})
            .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND});
        ...
    }
};
此时可以通过FormatList指定数据类型，无需重复列出，例如：
4 API 参考

class XxxCustom : public OpDef {
public:
    XxxCustom(const char* name) : OpDef(name)
    {
        this->Input("x")
            .ParamType(REQUIRED)
            .DataTypeList({ge::DT_FLOAT16})
            .FormatList({ge::FORMAT_ND});
        this->Input("y")
            .ParamType(REQUIRED)
            .DataType({ge::DT_FLOAT16, ge::DT_FLOAT, ge::DT_INT32})
            .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND});
        this->Output("z")
            .ParamType(REQUIRED)
            .DataType({ge::DT_FLOAT16, ge::DT_FLOAT, ge::DT_INT32})
            .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND});
        ...
    }
};
函数原型
OpParamDef &FormatList(std::vector<ge::Format> formats)
参数说明
参数
输入/输出
说明
formats
输入
算子参数数据格式。

返回值说明
OpParamDef算子定义，OpParamDef请参考4.6.3.4 OpParamDef。
约束说明
●
同一输入/输出不能同时设置Format和FormatList。
●
本接口不支持和UnknownShapeFormat同时使用。
调用示例
class AddCustom : public OpDef {
public:
    AddCustom(const char* name) : OpDef(name)
    {
        this->Input("x")
            .ParamType(REQUIRED)
            .DataType({ge::DT_FLOAT16, ge::DT_FLOAT, ge::DT_INT32})
            .FormatList({ge::FORMAT_ND});
        this->Input("x1")
        ......
    }
};
4 API 参考

##### 4.6.3.4.8 UnknownShapeFormat（废弃）


##### 4.6.3.4.9 ValueDepend


4.6.3.4.8 UnknownShapeFormat（废弃）
功能说明
须知
●该接口废弃，并将在后续版本移除，请不要使用该接口。无需针对动态/静态shape
单独设置format，统一使用Format接口来设置即可。
●如果开发者使用了该接口，并开启-Werror -Wall编译选项开启所有警告当做错误处
理，会有编译报错。此时可以通过添加-Wno-deprecated编译选项来消除，但是存
在后续接口在版本中移除后编译报错的风险，建议不要使用该接口，统一使用
Format接口来设置。
编译选项加在自定义算子工程目录下op_host/CMakeLists.txt中的cust_optiling、
cust_opproto编译target上，样例如下：
target_compile_options(cust_optiling PRIVATE
        -Wno-deprecated
)
未知Shape情况下的Format的默认值。
函数原型
OpParamDef &UnknownShapeFormat(std::vector<ge::Format> formats)
参数说明
参数
输入/输出
说明
formats
输入
算子参数数据格式。

返回值说明
OpDef算子定义，OpDef请参考4.6.3.3 OpDef。
约束说明
无
4.6.3.4.9 ValueDepend
功能说明
标识该输入是否为“数据依赖输入”，数据依赖输入是指在Tiling/InferShape等函数实
现时依赖该输入的具体数据。该输入数据为host侧数据，开发者在Tiling函数/
InferShape函数中可以通过TilingContext类的GetInputTensor/InferShapeContext类的
GetInputTensor获取这个输入数据。
4 API 参考

##### 4.6.3.4.10 IgnoreContiguous


函数原型
OpParamDef &ValueDepend(Option value_depend)
OpParamDef &ValueDepend(Option value_depend, DependScope scope)
参数说明
参数
输入/输出
说明
value_depe
nd
输入
value_depend有以下两种取值：
●REQUIRED：表示算子的输入必须是Const类型。
在调用算子的4.6.3.6.2 SetCheckSupport时，会校
验算子的输入是否是Const类型。若校验通过，则将
此输入的值下发到算子；否则报错。
●OPTIONAL：表示算子的输入可以是Const类型，也
可以不是Const类型。如果输入是Const类型，则将输
入的值下发到算子，否则不下发。
scope
输入
scope类型为枚举类型DependScope，支持的取值为：
●ALL：指在Tiling/InferShape等函数实现时都依赖该
输入的具体数据，行为与调用单参数ValueDepend重
载接口一致。
●TILING：指仅在Tiling时依赖Tensor的值，可以支持
Tiling下沉。

返回值说明
OpParamDef算子定义，OpParamDef请参考4.6.3.4 OpParamDef。
约束说明
仅支持对算子输入配置，且仅支持输入的参数数据类型配置为DT_INT64/DT_FLOAT/
DT_BOOL，对应生成的输出类型分别为aclIntArray、aclFloatArray和aclBoolArray
（aclnn数据类型）。
4.6.3.4.10 IgnoreContiguous
功能说明
某些算子支持非连续的tensor，在算子的实现中对非连续的tensor做了转换处理。配置
该参数后，框架会忽略对非连续的校验。
函数原型
OpParamDef &IgnoreContiguous(void)
参数说明
无
4 API 参考

##### 4.6.3.4.11 AutoContiguous


##### 4.6.3.4.12 Scalar


返回值说明
OpParamDef算子定义，OpParamDef请参考4.6.3.4 OpParamDef。
约束说明
无
4.6.3.4.11 AutoContiguous
功能说明
配置该参数，当单算子API（aclnnxxx）接口中的输入（aclTensor类型）是非连续
tensor时，框架会自动将其转换为连续tensor。
该接口仅在如下场景支持：
●
通过单算子API执行的方式开发单算子调用应用。
●
间接调用单算子API(aclnnxxx)接口：Pytorch框架单算子直调的场景。
函数原型
OpParamDef &AutoContiguous()
参数说明
无
返回值说明
OpParamDef算子定义，OpParamDef请参考4.6.3.4 OpParamDef。
约束说明
无
4.6.3.4.12 Scalar
功能说明
配置该参数后，自动生成的单算子API（aclnnxxx）接口中，输入类型为aclScalar类
型。
函数原型
OpParamDef &Scalar()
参数说明
无
返回值说明
OpParamDef算子定义，OpParamDef请参考4.6.3.4 OpParamDef。
4 API 参考

##### 4.6.3.4.13 ScalarList


##### 4.6.3.4.14 To


约束说明
●
仅支持对算子输入做该参数配置，如果对算子输出配置该参数，则配置无效。
●
该接口仅在如下场景支持：
–
通过单算子API执行的方式开发单算子调用应用。
–
间接调用单算子API(aclnnxxx)接口：Pytorch框架单算子直调的场景。
调用示例
this->Input("x")
    .Scalar()
4.6.3.4.13 ScalarList
功能说明
配置该参数后，自动生成的单算子API（aclnnxxx）接口中，输入类型为aclScalarList
类型。
函数原型
OpParamDef &ScalarList()
参数说明
无
返回值说明
OpParamDef算子定义，OpParamDef请参考4.6.3.4 OpParamDef。
约束说明
●
仅支持对算子输入做该参数配置，如果对算子输出配置该参数，则配置无效。
●
该接口仅在如下场景支持：
–
通过单算子API执行的方式开发单算子调用应用。
–
间接调用单算子API(aclnnxxx)接口：Pytorch框架单算子直调的场景。
调用示例
this->Input("x")
    .ScalarList()
4.6.3.4.14 To
功能说明
配置该参数后，在调用单算子API(aclnnxxx)接口时，会将aclScalar/aclScalarList的数
据类型转换为该参数指定的数据类型。
指定的数据类型可以通过两种方式传入：
●
直接传入datatype；
4 API 参考

##### 4.6.3.4.15 Version


●
传入输入的名称，表示数据类型和该输入的datatype保持一致。
该接口仅在如下场景支持：
●
通过单算子API执行的方式开发单算子调用应用。
●
间接调用单算子API(aclnnxxx)接口：Pytorch框架单算子直调的场景。
函数原型
OpParamDef &To(const ge::DataType type)
OpParamDef &To(const char *name)
参数说明
参数
输入/输出
说明
type
输入
指定的数据类型。
name
输入
算子输入的名称，表示指定的数据类型和该输入的数据
类型一致。

返回值说明
OpParamDef算子定义，OpParamDef请参考4.6.3.4 OpParamDef。
约束说明
无
调用示例
this->Input("x")
    .ParamType(REQUIRED)
    .DataType({ge::DT_FLOAT, ge::DT_FLOAT})
    .Format({ge::FORMAT_ND, ge::FORMAT_ND})
    .ScalarList()
    .To(ge::DT_FLOAT);
this->Input("x1")
    .ParamType(REQUIRED)
    .DataType({ge::DT_FLOAT, ge::DT_FLOAT})
    .Format({ge::FORMAT_ND, ge::FORMAT_ND});
this->Input("x2")
    .ParamType(REQUIRED)
    .DataType({ge::DT_FLOAT, ge::DT_FLOAT})
    .Format({ge::FORMAT_ND, ge::FORMAT_ND})
    .ScalarList()
    .To("x1");
4.6.3.4.15 Version
功能说明
算子编译部署后，会自动生成单算子API(aclnnxxx)接口，接口中的输入输出参数和算
子原型定义中保持一致。
新增可选输入时，为了保持原有单算子API(aclnnxxx)接口的兼容性，可以通过Version
接口配置aclnn接口的版本号，版本号需要从1开始配，且应该连续配置（和可选属性
4 API 参考

统一编号）。配置后，自动生成的aclnn接口会携带版本号。高版本号的接口会包含低
版本号接口的所有参数。如下样例所示的原型定义：
class AddCustom : public OpDef {
   public:
    explicit AddCustom(const char* name) : OpDef(name) {
        this->Input("x")
            .ParamType(DYNAMIC)
            .DataType({ge::DT_FLOAT16, ge::DT_FLOAT})
            .Format({ge::FORMAT_ND, ge::FORMAT_ND});
        this->Input("x1")
            .ParamType(OPTIONAL)
            .Version(1)
            .DataType({ge::DT_FLOAT16, ge::DT_FLOAT})
            .Format({ge::FORMAT_ND, ge::FORMAT_ND});
        this->Input("x2")
            .ParamType(OPTIONAL)
            .Version(2)
            .DataType({ge::DT_FLOAT16, ge::DT_FLOAT})
            .Format({ge::FORMAT_ND, ge::FORMAT_ND});
        this->Output("y")
            .ParamType(DYNAMIC)
            .DataType({ge::DT_FLOAT16, ge::DT_FLOAT})
            .Format({ge::FORMAT_ND, ge::FORMAT_ND});
        this->AICore().AddConfig("xxx");
    }
};
OP_ADD(AddCustom);
会自动生成3个版本的aclnn接口，定义如下：
aclnnStatus aclnnAddCustomGetWorkspaceSize(
    const aclTensorList *x,
    const aclTensorList *out,
    uint64_t *workspaceSize,
    aclOpExecutor **executor);
aclnnStatus aclnnAddCustom(
    void *workspace,
    uint64_t workspaceSize,
    aclOpExecutor *executor,
    const aclrtStream stream);
aclnnStatus aclnnAddCustomV1GetWorkspaceSize(
    const aclTensorList *x,
    const aclTensor *x1Optional,
    const aclTensorList *out,
    uint64_t *workspaceSize,
    aclOpExecutor **executor);
aclnnStatus aclnnAddCustomV1(
    void *workspace,
    uint64_t workspaceSize,
    aclOpExecutor *executor,
    const aclrtStream stream);
aclnnStatus aclnnAddCustomV2GetWorkspaceSize(
    const aclTensorList *x,
    const aclTensor *x1Optional,
    const aclTensor *x2Optional,
    const aclTensorList *out,
    uint64_t *workspaceSize,
    aclOpExecutor **executor);
aclnnStatus aclnnAddCustomV2(
    void *workspace,
    uint64_t workspaceSize,
    aclOpExecutor *executor,
    const aclrtStream stream);
4 API 参考

##### 4.6.3.4.16 InitValue


函数原型
OpParamDef &Version(uint32_t version)
参数说明
参数
输入/输出
说明
version
输入
指定的版本号。

返回值说明
OpParamDef算子定义，OpParamDef请参考4.6.3.4 OpParamDef。
约束说明
无
4.6.3.4.16 InitValue
功能说明
通过该host侧接口设置算子输出的初始值，设置后会在算子执行前对算子输出的GM空
间进行清零操作或者插入memset类算子进行初始值设置。
InitValue和SetNeedAtomic接口配合使用，SetNeedAtomic接口需要配置为true。
函数原型
●
在算子执行前，对输出参数对应GM空间进行清零。
OpParamDef &InitValue(uint64_t value)
●
指定输出参数初值的类型和值，输出参数调用该接口，会在算子执行前，对输出
参数对应GM空间插入对应类型和值的memset类算子。
OpParamDef &InitValue(const ScalarVar &value)
●
指定输出参数初值类型和值的列表，依次对应输出参数的数据类型和数据格式组
合，会在算子执行前，对输出参数对应GM空间插入对应类型和值的memset类算
子。
OpParamDef &InitValue(const std::vector<ScalarVar> &value)
4 API 参考

参数说明
参数
输入/输出
说明
value
输入
●uint64_t类型参数
仅支持输入0，输出参数调用该接口，会在算子执行
前，对输出参数对应GM空间进行清零。
●ScalarVar类型参数
ScalarVar用于指定输出参数初值的类型ScalarType
和值ScalarNum，具体定义如下：
enum class ScalarType : uint32_t {
  UINT64 = 0,
  INT64 = 1,
  UINT32 = 2,
  INT32 = 3,
  UINT16 = 4,
  INT16 = 5,
  UINT8 = 6,
  INT8 = 7,
  FLOAT32 = 8,
  FLOAT16 = 9,
  INVALID_DTYPE = static_cast<uint32_t>(-1),
};
union ScalarNum {
  uint64_t value_u64;
  int64_t value_i64;
  float value_f32;
  ScalarNum() : value_u64(0) {}
  explicit ScalarNum(uint64_t value) : value_u64(value) {}
  explicit ScalarNum(int64_t value) : value_i64(value) {}
  explicit ScalarNum(float value) : value_f32(value) {}
};
struct ScalarVar {
  ScalarType scalar_type;
  ScalarNum scalar_num;
  ScalarVar();
  ScalarVar(ScalarType type, uint64_t num);
  ScalarVar(ScalarType type, int64_t num);
  ScalarVar(ScalarType type, int num);
  ScalarVar(ScalarType type, unsigned int num);
  ScalarVar(ScalarType type, float num);
  ScalarVar(ScalarType type, double num);
  bool operator==(const ScalarVar& other) const;
};
ScalarType当前仅支持UINT64/INT64/UINT32/
INT32/UINT16/INT16/UINT8/INT8/FLOAT32/
FLOAT16;
ScalarNum支持uint64_t/int64_t/float类型。
为方便使用，ScalarVar也支持立即数初始化，示例
如下：
InitValue({ScalarType::INT16, 1});
●const std::vector<ScalarVar> &value类型
指定输出参数初值类型和值的列表，依次对应输出参
数的数据类型和数据格式组合。

返回值说明
OpParamDef算子定义，OpParamDef请参考4.6.3.4 OpParamDef。
4 API 参考

约束说明
●
InitValue和SetNeedAtomic接口配合使用，否则会出现初始化不生效的情况。
●
针对如下产品型号：
Atlas A3 训练系列产品/Atlas A3 推理系列产品
Atlas A2 训练系列产品/Atlas A2 推理系列产品
Atlas 200I/500 A2 推理产品
Atlas 推理系列产品
Atlas 训练系列产品
插入memset类算子时，仅在入图场景下支持初始值设置任意值，单算子API执行
的场景下仅支持清零。
●
针对OpParamDef &InitValue(uint64_t value)接口，算子输出参数的数据类型支
持范围如下：UINT64/INT64/UINT32/INT32/UINT16/INT16/UINT8/INT8/
FLOAT32/FLOAT16，超出该范围为未定义行为。
●
针对OpParamDef &InitValue(const std::vector<ScalarVar> &value)接口输入
value的size需要与输出参数配置的DataType或DataTypeList接口参数的size一
致。同时，相同数据类型需保证设置的类型和值相同，否则将会报错。
●
对于同一个输出参数仅支持调用一种接口设置初值，调用多种InitValue接口为未
定义行为；多次调用同一种接口以最后一次调用设置的初值为准。
●
基于旧版本CANN包（不支持InitValue特性）生成的自定义算子工程，无法兼容
InitValue接口。在使用非当前版本CANN包生成的自定义算子工程时，需特别注
意兼容性问题。您可以通过查看自定义算子工程下cmake/util/
ascendc_impl_build.py中有无output_init_value字段来确认当前工程是否支持该
特性，如果未找到该字段，则需要重新生成自定义算子工程以启用InitValue特
性。
调用示例
// OpParamDef &InitValue(uint64_t value)示例
this->Output("z")
     .ParamType(REQUIRED)
     .DataType({ge::DT_FLOAT16, ge::DT_FLOAT, ge::DT_INT32})
     .FormatList({ ge::FORMAT_ND})
     .InitValue(0);
// OpParamDef &InitValue(const ScalarVar &value)示例
this->Output("z")
     .ParamType(REQUIRED)
     .DataType({ge::DT_FLOAT16, ge::DT_FLOAT, ge::DT_INT32})
     .FormatList({ ge::FORMAT_ND})
     .InitValue({ScalarType::INT16, 1});
// OpParamDef &InitValue(const std::vector<ScalarVar> &value)示例
this->Output("z")
     .ParamType(REQUIRED)
     .DataType({ge::DT_FLOAT16, ge::DT_FLOAT, ge::DT_INT32})
     .FormatList({ ge::FORMAT_ND})
     .InitValue({{ScalarType::INT16, 1}, {ScalarType::FLOAT32, 3.2}, {ScalarType::INT64, 7}});
this->Output("z")
     .ParamType(REQUIRED)
     .DataType({ge::DT_INT32, ge::DT_FLOAT, ge::DT_INT32})  // 第一个和第三个DataType相同
     .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_NHWC})
     .InitValue({{ScalarType::INT16, 1}, {ScalarType::FLOAT32, 3.2}, {ScalarType::INT16, 1}}); // InitValue对应的
数据类型和数值也需相同
4 API 参考

##### 4.6.3.4.17 OutputShapeDependOnCompute


##### 4.6.3.4.18 Follow


4.6.3.4.17 OutputShapeDependOnCompute
功能说明
标识算子输出的shape是否依赖于计算得到。某些算子，比如NonZero（统计tensor中
非零值的个数），计算完成前无法得知算子输出的shape信息，算子计算完成后才能获
取。该类算子在原型定义时，需要使用OutputShapeDependOnCompute接口进行标
识，同时在算子核函数中将实际输出shape写入到出参中，便于框架侧基于该信息进行
输出内存的管理。对应的kernel侧实现请参考输出shape依赖计算的算子kernel实现。
函数原型
OpParamDef &OutputShapeDependOnCompute()
参数说明
无
返回值说明
OpParamDef算子定义，OpParamDef请参考4.6.3.4 OpParamDef。
约束说明
●
只能用于标识算子输出。
●
基于旧版本CANN包（不支持OutputShapeDependOnCompute特性）生成的自
定义算子工程，无法兼容OutputShapeDependOnCompute接口。在使用非当前
版本CANN包生成的自定义算子工程时，需特别注意兼容性问题。您可以通过查
看自定义算子工程下cmake/util/ascendc_impl_build.py中有无
output_shape_depend_on_compute字段来确认当前工程是否支持该特性，如果
未找到该字段，则需要重新生成自定义算子工程以启用
OutputShapeDependOnCompute特性。
调用示例
this->Input("x1")
    .ParamType(REQUIRED)
    .DataType({ge::DT_FLOAT, ge::DT_FLOAT})
    .Format({ge::FORMAT_ND, ge::FORMAT_ND});
this->Input("x2")
    .ParamType(REQUIRED)
    .DataType({ge::DT_FLOAT, ge::DT_FLOAT})
    .Format({ge::FORMAT_ND, ge::FORMAT_ND});
this->Output("y1")
    .ParamType(REQUIRED)
    .DataType({ge::DT_FLOAT, ge::DT_FLOAT})
    .Format({ge::FORMAT_ND, ge::FORMAT_ND})
    .OutputShapeDependOnCompute();
4.6.3.4.18 Follow
功能说明
用于指定当前输入/输出的datatype/format/shape信息与之前定义过的某个输入一
致。
4 API 参考

函数原型
●
datatype/format/shape全部信息保持一致
OpParamDef &Follow(const char *paramName)
●
datatype/format/shape指定信息保持一致
OpParamDef &Follow(const char *paramName, FollowType ftype)
参数说明
参数
输入/输出
说明
paramNam
e
输入
之前定义过的输入名。
ftype
输入
ftype类型为枚举类FollowType，表示Follow的模式，取
值如下：
●ALL，datatype/format/shape与paramName均保持
一致；
●DTYPE，datatype与paramName保持一致；
●FORMAT，format与paramName保持一致；
●SHAPE，shape与paramName保持一致。

返回值说明
OpParamDef算子定义，OpParamDef请参考4.6.3.4 OpParamDef。
约束说明
●
所有Follow的数据源头仅支持为Input。
●
针对shape推导，仅支持输出参数Follow输入参数，不支持输入参数Follow另一个
输入参数。
●
可以支持链式Follow，例如C Follow B，B Follow A，但此时Follow的模式不可中
途变更（ftype需要保持一致）。
●
使用Follow接口通常比InferShape函数逻辑更加简单，能用Follow表达的逻辑，
建议使用Follow接口，则无需再编写注册InferShape函数。
●
InferShape推导函数和使用Follow接口去Follow shape不能混用，即不支持部分
输出采用Infershape推导、部分输出采用Follow推导的情况。若用户同时使用了
InferShape函数和Follow接口，以用户的InferShape函数为准，需要保证在
InferShape函数中能够推导出所有的输出shape。
●
datatype/format同时支持Follow输入的参数类型为DataTypeList/FormatList ，
调用Follow后，当前输入/输出的datatype/format与paramName组合后的
datatype/format一致。
调用示例
●
输出“y1”Follow输入“x1”场景，此时“y1”的datatype、format以及shape
都将会和“x1”保持一致。
this->Input("x1")
    .ParamType(REQUIRED)
    .DataType({ge::DT_FLOAT, ge::DT_FLOAT})
4 API 参考

##### 4.6.3.4.19 Comment


.Format({ge::FORMAT_ND, ge::FORMAT_ND});
this->Input("x2")
    .ParamType(REQUIRED)
    .DataType({ge::DT_FLOAT, ge::DT_FLOAT})
    .Format({ge::FORMAT_ND, ge::FORMAT_ND});
this->Output("y1")
    .ParamType(REQUIRED)
    .Follow("x1");
●
链式follow场景，y1 -> x2 -> x1。此时“y1”的datatype、format以及shape都
将会和“x1”保持一致，“x2”的datatype、format和“x1”保持一致。
this->Input("x1")
    .ParamType(REQUIRED)
    .DataType({ge::DT_FLOAT, ge::DT_FLOAT})
    .Format({ge::FORMAT_ND, ge::FORMAT_ND});
this->Input("x2")
    .ParamType(REQUIRED)
    .Follow("x1");
this->Output("y1")
    .ParamType(REQUIRED)
    .Follow("x2");
4.6.3.4.19 Comment
功能说明
设置input/output参数的注释。
函数原型
OpParamDef &Comment(const char *comment)
参数说明
参数
输入/输出
说明
comment
输入
注释内容。

返回值说明
算子参数定义，OpParamDef请参考4.6.3.4 OpParamDef。
约束说明
无
调用示例
class AddCustom : public OpDef {
public:
    explicit AddCustom(const char* name) : OpDef(name)
    {
        this->Input("x")
            .ParamType(REQUIRED)
            .DataType({ge::DT_FLOAT, ge::DT_INT32})
            .FormatList({ge::FORMAT_ND})
            .Comment("Input cmt 1"); // 注释内容
        this->Input("y")
            .ParamType(REQUIRED)
            .Comment("Input cmt 2") // 注释内容
4 API 参考

#### 4.6.3.5 OpAttrDef


##### 4.6.3.5.1 OpAttrDef


.DataType({ge::DT_FLOAT, ge::DT_INT32})
            .FormatList({ge::FORMAT_ND});
        this->Output("z")
            .Comment("Output cmt 1") // 注释内容
            .ParamType(REQUIRED)
            .DataType({ge::DT_FLOAT, ge::DT_INT32})
            .FormatList({ge::FORMAT_ND});
        this->SetInferShape(ge::InferShape).SetInferDataType(ge::InferDataType);
        this->AICore()
            .SetTiling(optiling::TilingFunc);
        this->AICore().AddConfig("ascendxxx");
    }
};
4.6.3.5 OpAttrDef
4.6.3.5.1 OpAttrDef
功能说明
定义算子属性。
函数原型
class OpAttrDef {
public:
  explicit OpAttrDef(const char *name);
  OpAttrDef(const OpAttrDef &attr_def);
  ~OpAttrDef();
  OpAttrDef &operator=(const OpAttrDef &attr_def);
  OpAttrDef &AttrType(Option attr_type);
  OpAttrDef &Bool(void);
  OpAttrDef &Bool(bool value);
  OpAttrDef &Float(void);
  OpAttrDef &Float(float value);
  OpAttrDef &Int(void);
  OpAttrDef &Int(int64_t value);
  OpAttrDef &String(void);
  OpAttrDef &String(const char *value);
  OpAttrDef &ListBool(void);
  OpAttrDef &ListBool(std::vector<bool> value);
  OpAttrDef &ListFloat(void);
  OpAttrDef &ListFloat(std::vector<float> value);
  OpAttrDef &ListInt(void);
  OpAttrDef &ListInt(std::vector<int64_t> value);
  OpAttrDef &ListListInt(void);
  OpAttrDef &ListListInt(std::vector<std::vector<int64_t>> value);
  OpAttrDef &Version(uint32_t version);
  ge::AscendString &GetName(void) const;
  bool IsRequired(void);
private:
  ...
};
4 API 参考

函数说明
表4-1003 OpAttrDef 类成员函数说明
函数名称
入参说明
功能说明
AttrType
attr_type: 属
性类型
设置算子属性类型，取值为：OPTIONAL（可
选）、REQUIRED（必选）。
Bool
无
设置算子属性数据类型为Bool
Bool
value
设置算子属性数据类型为Bool，并设置属性默认值
为value。属性类型设置为OPTIONAL时必须调用该
类接口设置默认值。
Float
无
设置算子属性数据类型为Float
Float
value
设置算子属性数据类型为Float，并设置属性默认值
为value。属性类型设置为OPTIONAL时必须调用该
类接口设置默认值。
Int
无
设置算子属性数据类型为Int
Int
value
设置算子属性数据类型为Int，并设置属性默认值为
value。属性类型设置为OPTIONAL时必须调用该类
接口设置默认值。
String
无
设置算子属性数据类型为String
String
value
设置算子属性数据类型为String，并设置属性默认值
为value。属性类型设置为OPTIONAL时必须调用该
类接口设置默认值。
ListBool
无
设置算子属性数据类型为ListBool
ListBool
value
设置算子属性数据类型为ListBool，并设置属性默认
值为value。属性类型设置为OPTIONAL时必须调用
该类接口设置默认值。
ListFloat
无
设置算子属性数据类型为ListFloat
ListFloat
value
设置算子属性数据类型为ListFloat，并设置属性默认
值为value。属性类型设置为OPTIONAL时必须调用
该类接口设置默认值。
ListInt
无
设置算子属性数据类型为ListInt
ListInt
value
设置算子属性数据类型为ListInt，并设置属性默认值
为value。属性类型设置为OPTIONAL时必须调用该
类接口设置默认值。
ListListInt
无
设置算子属性数据类型为ListListInt
ListListInt
value
设置算子属性数据类型为ListListInt，并设置属性默
认值为value。属性类型设置为OPTIONAL时必须调
用该类接口设置默认值。
4 API 参考

##### 4.6.3.5.2 Comment


#### 4.6.3.6 OpAICoreDef


函数名称
入参说明
功能说明
Version
version：配置
的版本号
新增可选属性时，为了保持原有单算子
API(aclnnxxx)接口的兼容性，可以通过Version接口
配置aclnn接口的版本号，版本号需要从1开始配，
且应该连续配置（和可选输入统一编号）。配置
后，自动生成的aclnn接口会携带版本号。高版本号
的接口会包含低版本号接口的所有参数。
GetName
无
获取属性名称。
IsRequired
无
判断算子属性是否为必选，必选返回true，可选返回
false。

4.6.3.5.2 Comment
功能说明
设置算子属性的注释。
函数原型
OpAttrDef &Comment(const char *comment)
参数说明
参数
输入/输出
说明
comment
输入
注释内容。

返回值说明
算子属性定义，OpAttrDef请参考4.6.3.5.1 OpAttrDef。
约束说明
无
调用示例
this->Attr("attrname").Comment("Attr cmt 1");
4.6.3.6 OpAICoreDef
4 API 参考

##### 4.6.3.6.1 SetTiling


##### 4.6.3.6.2 SetCheckSupport


4.6.3.6.1 SetTiling
功能说明
注册Tiling函数。Tiling函数的原型是固定的，接受一个TilingContext作为输入，在此
context上可以获取到输入、输出的Shape指针等内容。注册的Tiling函数由框架调用，
调用时会传入TilingContext参数。
函数原型
OpAICoreDef &SetTiling(gert::OpImplRegisterV2::TilingKernelFunc func)
参数说明
参数
输入/输出
说明
func
输入
Tiling函数。TilingKernelFunc类型定义如下：
using TilingKernelFunc = UINT32 (*)(TilingContext *);

返回值说明
OpAICoreDef算子定义，OpAICoreDef请参考4.6.3.6 OpAICoreDef。
约束说明
无
4.6.3.6.2 SetCheckSupport
功能说明
如果您需要在算子融合阶段进行算子参数校验，则可实现算子参数校验回调函数，并
通过该接口进行注册。同时，需要将4.6.3.7.8 NeedCheckSupportFlag参数配置为
true，则算子编译和融合阶段会调用注册的算子参数校验函数进行相关信息的校验。
若算子参数校验函数校验通过，则代表AI Core支持此算子参数，会选择AI Core上相应
的算子执行；否则，会继续查询AI CPU算子库然后执行。
函数原型
OpAICoreDef &SetCheckSupport(optiling::OP_CHECK_FUNC func)
4 API 参考

参数说明
参数
输入/输出
说明
func
输入
参数校验函数。OP_CHECK_FUNC类型定义如下：
using OP_CHECK_FUNC = ge::graphStatus (*)(const ge::Operator &op, 
ge::AscendString &result);
该函数的入参是算子的描述，包括算子的输入、输出、
属性等信息，出参为包含了校验返回码和原因的字符
串，字符串的格式如下：
{"ret_code": "1","reason": "your reason"}
若校验成功，则函数返回ge::GRAPH_SUCCESS；若校验
失败，则返回ge::GRAPH_FAILED。

返回值说明
OpAICoreDef请参考4.6.3.6 OpAICoreDef。
约束说明
无
调用示例
下文展示了自定义Add算子参数校验函数实现和注册的样例。
●
参数校验函数实现如下：对第一个输入参数的shape进行校验，仅支持输入x
shape的第一个维度为8，否则不支持。
static ge::graphStatus CheckSupported(const ge::Operator &op, ge::AscendString &result)
{
    std::string resultJsonStr;
    // 仅支持第一个输入参数shape的第一个维度为8，其他shape不支持
    if (op.GetInputDesc(0).GetShape().GetDim(0) == 8) {
        resultJsonStr = R"({"ret_code": "1","reason": "x.dim[0] is 8"})";
        result = ge::AscendString(resultJsonStr.c_str());
        return ge::GRAPH_SUCCESS;
    }
    resultJsonStr = R"({"ret_code": "0","reason": "xxx"})";
    result = ge::AscendString(resultJsonStr.c_str());
    return ge::GRAPH_FAILED;
}
●
参数校验函数注册的样例如下：
class AddCustom : public OpDef {
public:
    AddCustom(const char* name) : OpDef(name)
    {
        this->Input("x")
            .ParamType(REQUIRED);
        this->Input("y")
            .ParamType(REQUIRED);
        this->Output("z")
            .ParamType(REQUIRED);
        this->SetInferShape(ge::InferShape);
        this->AICore()
            .SetTiling(optiling::TilingFunc)
            .SetTilingParse(optiling::TilingPrepare)
            .SetOpSelectFormat(optiling::OpSelectFormat)
            .SetCheckSupport(optiling::CheckSupported);
4 API 参考

##### 4.6.3.6.3 SetOpSelectFormat


OpAICoreConfig aicConfig;
        aicConfig.DynamicCompileStaticFlag(true)
            .DynamicFormatFlag(true)
            .DynamicRankSupportFlag(true)
            .DynamicShapeSupportFlag(true)
            .NeedCheckSupportFlag(true)
            .PrecisionReduceFlag(true);
        // 注意：soc_version请替换成实际的AI处理器型号
        this->AICore().AddConfig("soc_version", aicConfig);
    }
};
4.6.3.6.3 SetOpSelectFormat
功能说明
如果您需要自行推导算子输入输出所支持的数据类型与格式，则可实现推导回调函
数，并通过该接口进行注册。同时需要将4.6.3.7.5 DynamicFormatFlag配置为
true，则算子融合时会自动调用推导函数进行数据类型与格式的设置，算子原型注册
时无需配置输入输出支持的数据类型与格式。
注意，如果算子原型已经注册过数据类型与格式，则以算子原型注册的数据类型与格
式为准，即使注册了推导函数也不会执行。
函数原型
OpAICoreDef &SetOpSelectFormat(optiling::OP_CHECK_FUNC func)
参数说明
参数
输入/输出
说明
func
输入
推导算子输入输出所支持数据类型与格式的函数。
OP_CHECK_FUNC类型定义如下：
using OP_CHECK_FUNC = ge::graphStatus (*)(const ge::Operator &op, 
ge::AscendString &result);
该函数的入参是算子的描述，包括算子的输入、输出、
属性等信息，出参为包含了当前算子输入输出支持的数
据类型与格式列表的字符串，字符串的格式样例如下：
{
    "input0": {"name": "x","dtype": "float16,float32,int32","format": 
"ND,ND,ND"},
    "input1": {"name": "y","dtype": "float16,float32,int32","format": 
"ND,ND,ND"},
    "output0": {"name": "z","dtype": "float16,float32,int32","format": 
"ND,ND,ND"}
}

返回值说明
OpAICoreDef算子定义，OpAICoreDef请参考4.6.3.6 OpAICoreDef。
约束说明
无
4 API 参考

##### 4.6.3.6.4 AddConfig


调用示例
如下展示了自定义Add算子推导函数实现和注册的样例。
static ge::graphStatus OpSelectFormat(const ge::Operator &op, ge::AscendString &result)
{
    std::string resultJsonStr;
    // 如果本次执行第一个输入参数shape的第一个维度<=8，则支持更多的格式，否则仅支持int32
    if (op.GetInputDesc(0).GetShape().GetDim(0) <= 8) {
        resultJsonStr = R"({
        "input0": {"name": "x","dtype": "float16,float32,int32","format": "ND,ND,ND","unknownshape_format": 
"ND,ND,ND"},
        "input1": {"name": "y","dtype": "float16,float32,int32","format": "ND,ND,ND","unknownshape_format": 
"ND,ND,ND"},
        "output0": {"name": "z","dtype": "float16,float32,int32","format": 
"ND,ND,ND","unknownshape_format": "ND,ND,ND"}
        })";
    } else {
        resultJsonStr = R"({
        "input0": {"name": "x","dtype": "int32","format": "ND","unknownshape_format": "ND"},
        "input1": {"name": "y","dtype": "int32","format": "ND","unknownshape_format": "ND"},
        "output0": {"name": "z","dtype": "int32","format": "ND","unknownshape_format": "ND"}
        })";
    }
    result = ge::AscendString(resultJsonStr.c_str());
    return ge::GRAPH_SUCCESS;
}
推导函数的注册样例如下：
class AddCustom : public OpDef {
public:
    AddCustom(const char* name) : OpDef(name)
    {
        this->Input("x")
            .ParamType(REQUIRED);
        this->Input("y")
            .ParamType(REQUIRED);
        this->Output("z")
            .ParamType(REQUIRED);
        this->SetInferShape(ge::InferShape);
        this->AICore()
            .SetTiling(optiling::TilingFunc)
            .SetTilingParse(optiling::TilingPrepare)
            .SetOpSelectFormat(optiling::OpSelectFormat);
        OpAICoreConfig aicConfig;
        aicConfig.DynamicCompileStaticFlag(true)
            .DynamicFormatFlag(true)
            .DynamicRankSupportFlag(true)
            .DynamicShapeSupportFlag(true)
            .NeedCheckSupportFlag(false)
            .PrecisionReduceFlag(true);
        // 注意：soc_version请替换成实际的AI处理器型号
        this->AICore().AddConfig("soc_version", aicConfig);
    }
};
4.6.3.6.4 AddConfig
功能说明
注册算子支持的AI处理器型号以及4.6.3.7 OpAICoreConfig信息。
4 API 参考

函数原型
void AddConfig(const char *soc)
void AddConfig(const char *soc, OpAICoreConfig &aicore_config)
参数说明
参数
输入/输出
说明
soc
输入
支持的AI处理器型号。填写规则请参考算子工程目录下
编译配置项文件CMakePresets.json中的
ASCEND_COMPUTE_UNIT字段，该字段取值在使用
msOpGen创建工程时自动生成。
aicore_confi
g
输入
AI Core配置信息请参考4.6.3.7 OpAICoreConfig定义。

返回值说明
无
约束说明
不传入aicore_config参数时，对OpAICoreConfig结构中的部分参数会配置成默认值，
具体的参数和默认值如下表所示：
表4-1004 不传入aicore_config 参数时，OpAICoreConfig 默认配置
配置参数
说明
默认值
DynamicCo
mpileStatic
Flag
用于标识该算子实现是否支持入图时的静态Shape
编译。
true
DynamicFor
matFlag
标识是否根据4.6.3.6.3 SetOpSelectFormat设置
的函数自动推导算子输入输出支持的dtype和
format。
true
DynamicRa
nkSupportF
lag
标识算子是否支持dynamicRanK（动态维度）。
true
DynamicSh
apeSupport
Flag
用于标识该算子是否支持入图时的动态Shape场
景。
true
NeedCheck
SupportFla
g
标识是否在算子融合阶段调用算子参数校验函数
进行data type与Shape的校验。
false
PrecisionRe
duceFlag
此字段用于进行ATC模型转换或者进行网络调测
时，控制算子的精度模式。
true

4 API 参考

##### 4.6.3.6.5 LaunchWithZeroEleOutputTensors


4.6.3.6.5 LaunchWithZeroEleOutputTensors
功能说明
在算子输出为全空Tensor时，用户可以配置该算子依旧会进行NPU上板执行。
函数原型
OpAICoreDef &OpAICoreDef::LaunchWithZeroEleOutputTensors(bool launchFlag)
参数说明
参数
输入/输出
说明
launchFlag
输入
用户开发的自定义算子，在所有输出都为空Tensor时，
如果需要该算子进行NPU上板执行时，需要配置为
true，否则不会执行该算子。

返回值说明
OpAICoreDef算子定义，OpAICoreDef请参考4.6.3.6 OpAICoreDef。
约束说明
无
调用示例
class AddCustom : public OpDef {
public:
    AddCustom(const char* name) : OpDef(name)
    {
        this->Input("x")
            .ParamType(REQUIRED);
        this->Input("y")
            .ParamType(REQUIRED);
        this->Output("z")
            .ParamType(REQUIRED);
        this->SetInferShape(ge::InferShape);
        this->AICore()
            .SetTiling(optiling::TilingFunc)
            .SetTilingParse(optiling::TilingPrepare)
            .SetOpSelectFormat(optiling::OpSelectFormat)
            .SetCheckSupport(optiling::CheckSupported)
            .LaunchWithZeroEleOutputTensors(true);
        OpAICoreConfig aicConfig;
        aicConfig.DynamicCompileStaticFlag(true)
            .DynamicFormatFlag(true)
            .DynamicRankSupportFlag(true)
            .DynamicShapeSupportFlag(true)
            .NeedCheckSupportFlag(true)
            .PrecisionReduceFlag(true);
        // 注意：soc_version请替换成实际的AI处理器型号
        this->AICore().AddConfig("soc_version", aicConfig);
    }
};
4 API 参考

#### 4.6.3.7 OpAICoreConfig


##### 4.6.3.7.1 OpAICoreConfig构造函数


4.6.3.7 OpAICoreConfig
4.6.3.7.1 OpAICoreConfig 构造函数
功能说明
OpAICoreConfig构造函数。
函数原型
OpAICoreConfig()
OpAICoreConfig(const char *soc)
参数说明
参数名
输入/输出
描述
soc
输入
AI处理器型号。

返回值说明
无
约束说明
传入soc入参的构造函数会对OpAICoreConfig结构中的部分参数进行初始化，具体的参
数和初始化值如下表所示：
配置参数
说明
初始化值
DynamicCo
mpileStatic
Flag
用于标识该算子实现是否支持入图时的静态Shape
编译。
true
DynamicFor
matFlag
标识是否根据4.6.3.6.3 SetOpSelectFormat设置
的函数自动推导算子输入输出支持的dtype和
format。
true
DynamicRa
nkSupportF
lag
标识算子是否支持dynamicRank（动态维度）。
true
DynamicSh
apeSupport
Flag
用于标识该算子是否支持入图时的动态Shape场
景。
true
NeedCheck
SupportFla
g
标识是否在算子融合阶段调用算子参数校验函数
进行data type与Shape的校验。
false
PrecisionRe
duceFlag
此字段用于进行ATC模型转换或者进行网络调测
时，控制算子的精度模式。
true

4 API 参考

##### 4.6.3.7.2 Input


无入参的默认构造函数不会初始化上述参数。
调用示例
class AddCustom : public OpDef {
public:
    AddCustom(const char* name) : OpDef(name)
    {
        this->Input("x").DataType({ ge::DT_FLOAT16 }).ParamType(OPTIONAL);
        this->Output("y").DataType({ ge::DT_FLOAT16 });
        // 使用soc入参构造函数
        OpAICoreConfig aicConfig1("ascendxxx1");
        OpAICoreConfig aicConfig2("ascendxxx2");
        aicConfig1.Input("x")
            .ParamType(OPTIONAL)
            .DataType({ ge::DT_FLOAT })
            .Format({ ge::FORMAT_ND });
        aicConfig2.Input("x")
            .ParamType(REQUIRED)
            .DataType({ ge::DT_INT32 })
            .Format({ ge::FORMAT_ND });
        this->AICore().AddConfig("ascendxxx1", aicConfig1);
        this->AICore().AddConfig("ascendxxx2", aicConfig2);
    }
};
4.6.3.7.2 Input
功能说明
某些场景下，同一个算子在不同的AI处理器型号上，其支持的原型输入不同。
通过该接口，可针对不同的AI处理器型号注册差异化的算子输入。调用该接口后会返
回一个OpParamDef结构，后续可通过该结构配置算子输入信息。
函数原型
OpParamDef &Input(const char *name)
参数说明
参数
输入/输出
说明
name
输入
算子输入名称。

返回值说明
算子参数定义，OpParamDef请参考4.6.3.4 OpParamDef。
约束说明
无
调用示例
class AddCustom : public OpDef {
public:
    AddCustom(const char* name) : OpDef(name)
4 API 参考

##### 4.6.3.7.3 Output


{
        this->Input("x").DataType({ ge::DT_FLOAT16 }).ParamType(OPTIONAL);
        this->Output("y").DataType({ ge::DT_FLOAT16 });
        OpAICoreConfig aicConfig1;
        OpAICoreConfig aicConfig2;
        aicConfig1.Input("x")
            .ParamType(OPTIONAL)
            .DataType({ ge::DT_FLOAT })
            .Format({ ge::FORMAT_ND });
        aicConfig2.Input("x")
            .ParamType(REQUIRED)
            .DataType({ ge::DT_INT32 })
            .Format({ ge::FORMAT_ND });
        this->AICore().AddConfig("ascendxxx1", aicConfig1);
        this->AICore().AddConfig("ascendxxx2", aicConfig2);
    }
};
4.6.3.7.3 Output
功能说明
某些场景下，同一个算子在不同的AI处理器型号上，其支持的原型输出不同。
通过该接口，可针对不同的AI处理器型号注册差异化的算子输出。调用该接口后会返
回一个OpParamDef结构，后续可通过该结构配置算子输出信息。
函数原型
OpParamDef &Output(const char *name)
参数说明
参数
输入/输出
说明
name
输入
算子输出名称。

返回值说明
算子参数定义，OpParamDef请参考4.6.3.4 OpParamDef。
约束说明
无
调用示例
class AddCustom : public OpDef {
public:
    AddCustom(const char* name) : OpDef(name)
    {
        this->Input("x").DataType({ ge::DT_FLOAT16 }).ParamType(OPTIONAL);
        this->Output("y").DataType({ ge::DT_FLOAT16 });
        OpAICoreConfig aicConfig1;
        OpAICoreConfig aicConfig2;
        aicConfig1.Output("y")
            .ParamType(OPTIONAL)
            .DataType({ ge::DT_FLOAT })
            .Format({ ge::FORMAT_ND });
4 API 参考

##### 4.6.3.7.4 DynamicCompileStaticFlag


##### 4.6.3.7.5 DynamicFormatFlag


aicConfig2.Output("y")
            .ParamType(REQUIRED)
            .DataType({ ge::DT_INT32 })
            .Format({ ge::FORMAT_ND });
        this->AICore().AddConfig("ascendxxx1", aicConfig1);
        this->AICore().AddConfig("ascendxxx2", aicConfig2);
    }
};
4.6.3.7.4 DynamicCompileStaticFlag
功能说明
用于标识该算子实现是否支持入图时的静态Shape编译。
函数原型
OpAICoreConfig &DynamicCompileStaticFlag(bool flag)
参数说明
参数
输入/输出
说明
flag
输入
用户开发的自定义算子，如果需要支持入图时静态
Shape场景下的编译，需要配置该选项为true，否则配
置为false。

返回值说明
OpAICoreConfig类，请参考4.6.3.7 OpAICoreConfig。
约束说明
无
4.6.3.7.5 DynamicFormatFlag
功能说明
标识是否根据4.6.3.6.3 SetOpSelectFormat设置的函数自动推导算子输入输出支持的
dtype和format。设置为“true”，则无需在原型注册时配置固定的dtype与format，
会调用推导函数来推导算子输入输出支持的dtype和format。
函数原型
OpAICoreConfig &DynamicFormatFlag(bool flag)
参数说明
参数
输入/输出
说明
flag
输入
标记是否自动推导算子输入输出的dtype和format。

4 API 参考

##### 4.6.3.7.6 DynamicRankSupportFlag


##### 4.6.3.7.7 DynamicShapeSupportFlag


返回值说明
OpAICoreConfig类，请参考4.6.3.7 OpAICoreConfig。
约束说明
无
调用示例
请参考4.6.3.6.3 SetOpSelectFormat节调用示例。
4.6.3.7.6 DynamicRankSupportFlag
功能说明
标识算子是否支持dynamicRank（动态维度）。
函数原型
OpAICoreConfig &DynamicRankSupportFlag(bool flag)
参数说明
参数
输入/输出
说明
flag
输入
●true：表示算子支持dynamic rank，算子支持shape
包含（-2），用于判断是否进行动态编译；
●false：表示算子不支持dynamic rank。

返回值说明
OpAICoreConfig类，请参考4.6.3.7 OpAICoreConfig。
约束说明
无
4.6.3.7.7 DynamicShapeSupportFlag
功能说明
用于标识该算子是否支持入图时的动态Shape场景。
函数原型
OpAICoreConfig &DynamicShapeSupportFlag(bool flag)
4 API 参考

##### 4.6.3.7.8 NeedCheckSupportFlag


参数说明
参数
输入/输出
说明
flag
输入
●true：表示算子支持入图时的动态Shape场景。
●false：表示算子不支持入图时的动态Shape场景。

返回值说明
OpAICoreConfig类，请参考4.6.3.7 OpAICoreConfig。
约束说明
无
4.6.3.7.8 NeedCheckSupportFlag
功能说明
标识是否在算子融合阶段调用算子参数校验函数进行data type与shape的校验。
●
若配置为"true"，框架会调用通过4.6.3.6.2 SetCheckSupport设置的算子参数校
验函数，检查算子是否支持指定输入，此场景下需要自行实现算子参数校验的回
调函数。
●
若配置为"false"，表示不需要进行校验。
函数原型
OpAICoreConfig &NeedCheckSupportFlag(bool flag)
参数说明
参数
输入/输出
说明
flag
输入
标识是否在算子融合阶段调用算子参数校验函数进行
data type与shape的校验。

返回值说明
OpAICoreConfig类，请参考4.6.3.7 OpAICoreConfig。
约束说明
无
调用示例
请参考4.6.3.6.2 SetCheckSupport节调用示例。
4 API 参考

##### 4.6.3.7.9 PrecisionReduceFlag


##### 4.6.3.7.10 ExtendCfgInfo


4.6.3.7.9 PrecisionReduceFlag
功能说明
此字段用于进行ATC模型转换或者进行网络调测时，控制算子的精度模式。只有当精
度模式("precision_mode")配置为混合精度("allow_mix_precision")前提下生效。
函数原型
OpAICoreConfig& PrecisionReduceFlag(bool flag)
参数说明
参数
输入/输出
说明
flag
输入
●若配置为"false"，则认为是黑名单，算子必须保持算
子本身的原始数据类型。
●若配置为"true"，则认为是白名单，如果算子既支持
float32又支持float16数据类型，同时算子的原图格
式是float32或者float16的情况下，优先为算子选择
float16数据类型。
●若未配置这个字段，则认为是灰名单，在有上一个算
子的情况下， 选择和上一个算子相同的数据类型，
否则选择当前算子的原始数据类型。

返回值说明
OpAICoreConfig类，请参考4.6.3.7 OpAICoreConfig。
约束说明
无
4.6.3.7.10 ExtendCfgInfo
功能说明
用于扩展算子相关参数配置，提供更灵活的参数配置能力。
函数原型
OpAICoreConfig &OpAICoreConfig::ExtendCfgInfo(const char *key, const char *value) 
参数说明
表4-1005 参数说明
参数
输入/输出
说明
key
输入
配置项，如“aclnnSupport.value”。
4 API 参考

#### 4.6.3.8 OpMC2Def


参数
输入/输出
说明
value
输入
配置项key对应的取值，如“aclnnSupport.value”，可
以填充“support_aclnn”或者“aclnn_only”。

ExtendCfgInfo支持的参数如下表：
表4-1006 ExtendCfgInfo 支持配置的参数
参数
功能介绍
aclnnSuppo
rt.value
●support_aclnn：此模式下，静态Shape场景中该算子通过模型下
沉执行，动态Shape场景则在Host侧调用fallback函数下发算子。
如果调用了EnableFallBack则默认采用该模式。
// 如下为动态Shape场景的示例
OpAICoreConfig aicore_config;
aicore_config.DynamicShapeSupportFlag(true)   // 动态Shape场景需要设置
DynamicShapeSupportFlag为true
             .ExtendCfgInfo("aclnnSupport.value", "support_aclnn");
this->AICore().AddConfig("ascendxxx", aicore_config);
// 如下为静态Shape场景的示例
OpAICoreConfig aicore_config;
aicore_config.DynamicCompileStaticFlag(true)  // 静态Shape场景需要设置
DynamicCompileStaticFlag为true
             .ExtendCfgInfo("aclnnSupport.value", "support_aclnn");
this->AICore().AddConfig("ascendxxx", aicore_config);
●aclnn_only：此模式下，动静态Shape场景中该算子均以fallback
形式下发。不建议用户使用该模式，后续版本待废弃。
// 如下为动态Shape场景的示例
OpAICoreConfig aicore_config;
aicore_config.DynamicShapeSupportFlag(true) // 动态Shape场景需要设置
DynamicShapeSupportFlag为true
             .ExtendCfgInfo("aclnnSupport.value", "aclnn_only");
this->AICore().AddConfig("ascendxxx", aicore_config);
// 如下为静态Shape场景的示例
OpAICoreConfig aicore_config;              // 无需配置DynamicCompileStaticFlag/
DynamicShapeSupportFlag，算子均以fallback形式下发，即动态Shape模型的下发方
式
aicore_config.ExtendCfgInfo("aclnnSupport.value", "aclnn_only");
this->AICore().AddConfig("ascendxxx", aicore_config);
关于fallback下发算子的详细介绍请参考《图模式开发指南》中的
“自定义算子入图开发 > 基于fallback形式下发算子”章节。

返回值说明
OpAICoreConfig算子定义，请参考4.6.3.7 OpAICoreConfig。
约束说明
无
4.6.3.8 OpMC2Def
4 API 参考

##### 4.6.3.8.1 OpMC2Def简介


##### 4.6.3.8.2 OpMC2Def构造函数


##### 4.6.3.8.3 HcclGroup


4.6.3.8.1 OpMC2Def 简介
该类用于在host侧配置通算融合算子的通信域名称。配置后在kernel侧可以获取通信域
对应的context（消息区）地址。
4.6.3.8.2 OpMC2Def 构造函数
功能说明
创建OpMC2Def对象时，初始化数据成员。
函数原型
OpMC2Def()
OpMC2Def(const OpMC2Def &mc2_def)
参数说明
参数
输入/输出
说明
mc2_def
输入
创建的OpMC2Def类对象。

约束说明
无。
4.6.3.8.3 HcclGroup
功能说明
配置通信域名称，每个名称对应一个通信域。配置后在Kernel侧调用GetHcclContext
接口可获取通信域对应的context（消息区）地址。
函数原型
OpMC2Def &HcclGroup(const char *value)
OpMC2Def &HcclGroup(std::vector<const char *> value)
参数说明
参数
输入/输出
说明
value
输入
配置的通信域名称。单个通信域使用const char *，多通
信域使用std::vector<const char *>。

约束说明
使用该接口前，算子需要先通过4.6.3.3.8 MC2接口注册该算子是通算融合算子，注册
后即返回一个OpMC2Def结构。
通信域名称必须先配置为REQUIRED String类型的属性，属性名即为通信域名称。
4 API 参考

##### 4.6.3.8.4 HcclServerType


调用示例
class MC2Custom : public OpDef {
public:
    MC2Custom(const char* name) : OpDef(name)
    {
        this->Input("x").ParamType(REQUIRED).DataType({ge::DT_FLOAT}).Format({ge::FORMAT_ND});
        this->Input("y").ParamType(REQUIRED).DataType({ge::DT_FLOAT}).Format({ge::FORMAT_ND});
        this->Output("z").ParamType(REQUIRED).DataType({ge::DT_FLOAT}).Format({ge::FORMAT_ND});
        this->Attr("group").AttrType(REQUIRED).String();
        this->AICore().AddConfig("ascendxxx");
        this->MC2().HcclGroup("group"); // 配置通信域名称为group
    }
};
OP_ADD(MC2Custom);
4.6.3.8.4 HcclServerType
功能说明
配置HCCL的服务端类型。
函数原型
void HcclServerType(enum HcclServerType type, const char *soc=nullptr)
参数说明
参数
输入/输出
说明
type
输入
HCCL的服务端类型，类型为HcclServerType枚举类，定
义如下：
namespace ops{
enum HcclServerType : uint32_t {
    AICPU = 0,  // AI CPU服务端
    AICORE, // AI Core服务端
    CCU,    // CCU服务端，仅在昇腾AI处理器包含CCU单元时支持
    MAX     // 预留参数，不支持使用
};
}
soc
输入
昇腾AI处理器型号。为该型号配置服务端类型。
可选参数，nullptr或者""表示为算子支持的所有型号配
置服务端类型。
soc取值需确保在算子支持的昇腾AI处理器型号范围内，
即已经调用AddConfig接口注册。
填写规则请参考算子工程目录下编译配置项文件
CMakePresets.json中的ASCEND_COMPUTE_UNIT字
段，该字段取值在使用msOpGen创建工程时自动生
成。

约束说明
●
使用该接口前，算子需要先通过4.6.3.3.8 MC2接口注册该算子是通算融合算子，
注册后即返回一个OpMC2Def结构。
●
同时为特定昇腾AI处理器型号和所有昇腾AI处理器型号配置服务端类型时，特定
昇腾AI处理器型号配置的优先级更高。
4 API 参考

##### 4.6.3.8.5 operator=


### 4.6.4 Tiling数据结构注册


#### 4.6.4.1 TilingData结构定义


调用示例
class MC2Custom : public OpDef {
public:
    MC2Custom(const char* name) : OpDef(name)
    {
        this->Input("x").ParamType(REQUIRED).DataType({ge::DT_FLOAT}).Format({ge::FORMAT_ND});
        this->Input("y").ParamType(REQUIRED).DataType({ge::DT_FLOAT}).Format({ge::FORMAT_ND});
        this->Output("z").ParamType(REQUIRED).DataType({ge::DT_FLOAT}).Format({ge::FORMAT_ND});
        this->Attr("group").AttrType(REQUIRED).String();
        this->AICore().AddConfig("ascendxxx1");
        this->AICore().AddConfig("ascendxxx2");
        this->MC2().HcclGroup("group"); // 配置通信域名称为group
        this->MC2().HcclServerType(HcclServerType::AICPU, "ascendxxx1"); // 配置ascendxxx1型号的通信模式为
AI CPU
        this->MC2().HcclServerType(HcclServerType::AICORE); // 配置其他型号即ascendxxx2的通信模式为AI 
Core
    }
};
OP_ADD(MC2Custom);
4.6.3.8.5 operator=
功能说明
赋值运算符重载，实现OpMC2Def类对象的深拷贝。
函数原型
OpMC2Def &operator=(const OpMC2Def &def)
参数说明
参数
输入/输出
说明
def
输入
被拷贝的OpMC2Def类对象。

返回值说明
拷贝后的结果对象的引用。
约束说明
无。
4.6.4 Tiling 数据结构注册
4.6.4.1 TilingData 结构定义
功能说明
定义一个TilingData的类，添加所需的成员变量（TilingData字段），用于保存所需
TilingData参数。完成该TilingData类的定义后，该类通过继承TilingDef类（用来存
放、处理用户自定义Tiling结构体成员变量的基类）提供以下接口：
4 API 参考

●
set_{field_name}接口：用于设置TilingData类的字段值，field_name为定义
TilingData类时添加的字段名。
●
get_{field_name}接口：用于获取字段名为field_name的字段值。
●
SaveToBuffer接口：完成TilingData的序列化和保存。
●
GetDataSize接口：获取TilingData的长度。
●
CheckAlignAndGenPlaceHolder：该接口是内部关联接口，用于框架侧检查Tiling
结构体中成员变量是否满足字节对齐要求，并对不对齐的变量进行补齐，开发者
无需关注。
●
SetDataPtr接口：该接口为预留接口，开发者无需关注。
函数原型
●
定义一个TilingData类
BEGIN_TILING_DATA_DEF(class_name)
●
添加通用数据类型的TilingData字段
TILING_DATA_FIELD_DEF(data_type, field_name)
●
添加数组类型的TilingData字段，数组的元素数据类型为通用数据类型
TILING_DATA_FIELD_DEF_ARR(arr_type, arr_size, field_name)
●
添加结构体类型的TilingData字段
TILING_DATA_FIELD_DEF_STRUCT(struct_type, field_name)
●
定义结束
END_TILING_DATA_DEF
参数说明
表4-1007 BEGIN_TILING_DATA_DEF 参数说明
参数
输入/输出
说明
class_name
输入
用户定义tiling结构体名，与c++变量命名要求一致

表4-1008 TILING_DATA_FIELD_DEF 参数说明
参数
输入/输出
说明
data_type
输入
字段的数据类型
field_name
输入
字段名，与c++变量命名要求一致

表4-1009 TILING_DATA_FIELD_DEF_ARR 参数说明
参数
输入/输出
说明
arr_type
输入
数组元素数据类型
arr_size
输入
数组元素个数
field_name
输入
字段名，与c++变量命名要求一致

4 API 参考

表4-1010 TILING_DATA_FIELD_DEF_STRUCT 参数说明
参数
输入/输出
说明
struct_type
输入
结构体类型
field_name
输入
字段名，与c++变量命名要求一致

约束说明
●
使用时需要包含头文件register/tilingdata_base.h。
●
TILING_DATA_FIELD_DEF和TILING_DATA_FIELD_DEF_ARR中定义的变量，仅支
持int8_t, uint8_t, int16_t, uint16_t, int32_t, uint32_t, int64_t, uint64_t, float数
据类型。
●
TILING_DATA_FIELD_DEF_STRUCT中struct_type仅支持用
BEGIN_TILING_DATA_DEF等定义的tiling结构体，不支持直接使用c++语法定义的
结构体类型。
●
用户在host侧设置参数值和使用tiling数据需要使用set_xxx和get_xxx接口（xxx请
替换为字段名），具体使用方法见调用示例。
●
tiling数据成员需要满足字节对齐要求，即：当前数据成员dataVar位于结构体的
偏移offset满足， offset % sizeof(dataVar) == 0。
●
tiling结构体是全局属性，需注意应通过结构体名作为全局唯一标记，不同算子若
注册同名不同结构tiling结构体则会发生未定义行为。
●
注册中间结构体时，若中间结构体名为struct_name，则第一个参数固定为
struct_name#Op。
●
设置TILING_DATA_FIELD_DEF_ARR定义的字段值时，需注意set_{field_name}仅
传入数组指针并按照宏中定义的数组长度进行赋值，因此，需用户自行保证传入
数组指针指向的数组长度不小于宏中定义的数组长度，避免越界访问的问题。
调用示例
#include "register/tilingdata_base.h"
// 定义tilingdata类
namespace optiling {
BEGIN_TILING_DATA_DEF(Matmul)
  TILING_DATA_FIELD_DEF(uint16_t, mmVar);
  TILING_DATA_FIELD_DEF_ARR(uint16_t, 3, mmArr);
END_TILING_DATA_DEF;
//注册中间结构体，第一个参数固定为struct_name#Op，第二个参数即struct_name, 如struct_name为
Matmul，第一个参数为MatmulOp，第二个参数为Matmul
REGISTER_TILING_DATA_CLASS(MatmulOp, Matmul)      //注册中间结构体
BEGIN_TILING_DATA_DEF(AddCustomTilingData)        // 注册一个tiling类，以tiling的名字作为入参
  TILING_DATA_FIELD_DEF(uint32_t, blkDim);        // 添加tiling变量类型字段，参与计算核数
  TILING_DATA_FIELD_DEF(uint32_t, totalSize);     // 添加tiling变量类型字段，总计算数据量
  TILING_DATA_FIELD_DEF(uint32_t, splitTile);     // 添加tiling变量类型字段，每个core处理的数据分块计算
  TILING_DATA_FIELD_DEF_ARR(uint16_t, 3, arrSample);    // 添加tiling数组类型字段
  TILING_DATA_FIELD_DEF_STRUCT(Matmul, mm);             // 添加tiling结构体类型字段
END_TILING_DATA_DEF;                                    // 定义结束
// 注册算子tilingdata类到对应的AddCustom算子
REGISTER_TILING_DATA_CLASS(AddCustom, AddCustomTilingData) 
}
// host侧设置参数值和使用tiling参数
static void TilingAddInit(AddCustomTilingData *tiling, uint32_t blockDim)
4 API 参考

#### 4.6.4.2 TilingData结构注册


{
  // 设置参数值
  tiling->set_blkDim(blockDim);                  // 置值通用数据类型变量blockDim
  uint16_t arr[] = {10,2,8,2,3,4,5,2,1,2,4,4,5,};
  tiling->set_arrSample(arr);                    // 置值通用数据类型数组变量arrSample，仅会复制arr数据的前三个
数据，与TILING_DATA_FIELD_DEF_ARR中arr_size一致
  tiling->mm.set_mmVar(1);                       // 置值嵌套结构体通用数据类型变量mmVar
  tiling->mm.set_mmArr(arr);                     // 置值嵌套结构体通用数据类型数组mmArr

  // 使用参数值
  uint32_t useBlockDim = tiling->get_blkDim();    // 获取通用数据类型变量blockDim
  uint32_t* arrPoint = tiling->get_arrSample();   // 获取通用数据类型数组变量arrSample
  useBlockDim = tiling->mm.get_mmVar();           // 获取嵌套结构体通用数据类型变量mmVar
  arrPoint = tiling->mm.get_mmArr();              // 获取嵌套结构体通用数据类型数组mmArr
}
4.6.4.2 TilingData 结构注册
功能说明
注册定义的TilingData结构体并和自定义算子绑定。具体使用说明请参考调用示例。
函数原型
#define REGISTER_TILING_DATA_CLASS(op_type, class_name)
  class op_type##class_name##Helper {
  public:
    op_type##class_name##Helper() {
      CTilingDataClassFactory::RegisterTilingData(#op_type, 
op_type##class_name##Helper::CreateTilingDataInstance);
    }
    static std::shared_ptr<TilingDef> CreateTilingDataInstance() {
      return std::make_shared<class_name>();
    }
  };
  op_type##class_name##Helper g_tilingdata_##op_type##class_name##helper;
参数说明
表4-1011 参数说明
参数
输入/输出
说明
op_type
输入
注册的算子名
struct_nam
e
输入
tiling结构体名，与c++变量命名要求一致

约束说明
●
使用时需要包含头文件register/tilingdata_base.h。
●
中间结构体和定制tilingkey结构体需注意op_type命名规则，具体见调用示例。
●
算子定制tilingkey结构体需保证必须注册op_type默认结构体。
●
tiling结构体是全局属性，需注意应通过结构体名作为全局唯一标记，不同算子若
注册同名不同结构tiling结构体则会发生未定义行为。
4 API 参考

### 4.6.5 Tiling调测


#### 4.6.5.1 OpTilingRegistry


##### 4.6.5.1.1 简介


调用示例
●
注册算子Tiling结构体
#include "register/tilingdata_base.h"
// 定义tilingdata类
namespace optiling {
BEGIN_TILING_DATA_DEF(AddCustomTilingData)    // 注册一个tiling的类，以tiling的名字作为入参
  TILING_DATA_FIELD_DEF(uint32_t, blkDim);    // 添加tiling字段，参与计算核数
  TILING_DATA_FIELD_DEF(uint32_t, totalSize); // 添加tiling字段，总计算数据量-输入shape大小
  TILING_DATA_FIELD_DEF(uint32_t, splitTile); // 添加tiling字段，每个core处理的数据分块计算
END_TILING_DATA_DEF;                          // 定义结束
// 注册算子tilingdata类到对应的AddCustom算子
REGISTER_TILING_DATA_CLASS(AddCustom, AddCustomTilingData) 
}
●
注册中间结构体。当用户有结构体嵌套场景时，嵌套的结构体称为中间结构体。
因为一个算子名只能注册一个Tiling结构体，为使得框架能够检测中间结构体信
息，需要构造“虚拟算子名”（结构体名+Op）并通过
REGISTER_TILING_DATA_CLASS接口注册中间结构体，注册方式如下：
BEGIN_TILING_DATA_DEF(Matmul)
  TILING_DATA_FIELD_DEF(uint16_t, mmVar);
  TILING_DATA_FIELD_DEF_ARR(uint16_t, 3, mmArr);
END_TILING_DATA_DEF;
//注册中间结构体，第一个参数固定为struct_name#Op，第二个参数即struct_name, 如struct_name为
Matmul，第一参数为MatmulOp，第二个参数为Matmul
REGISTER_TILING_DATA_CLASS(MatmulOp, Matmul)      //注册中间结构体
●
定制tiling_key注册不同Tiling结构体
/*REGISTER_TILING_DATA_CLASS中第一个参数为${op_type} + ‘_’ + tiling_key。若tiling_key未注册匹
配的tiling结构体，则会使用默认的结构体。如下面两种方式，tiling_key不指定或者非1情况，tiling结构体
为AddStruct；tiling_key等于1的时候，tiling结构体为AddStructSample1*/
// 以op_type为Add为例，默认tiling结构体注册如下
BEGIN_TILING_DATA_DEF(AddStruct)   
  TILING_DATA_FIELD_DEF(uint16_t, mmVar);   
  TILING_DATA_FIELD_DEF_ARR(uint16_t, 3, mmArr); 
END_TILING_DATA_DEF; 
REGISTER_TILING_DATA_CLASS(Add, AddStruct) 
// TilingKey等于1时注册结构体如下
BEGIN_TILING_DATA_DEF(AddStructSample1) 
  TILING_DATA_FIELD_DEF(uint16_t, mmVar);   
  TILING_DATA_FIELD_DEF_ARR(uint16_t, 3, mmArr); 
END_TILING_DATA_DEF; 
REGISTER_TILING_DATA_CLASS(Add_1, AddStructSample1) 
4.6.5 Tiling 调测
4.6.5.1 OpTilingRegistry
4.6.5.1.1 简介
OpTilingRegistry类属于context_ascendc命名空间，主要用于加载Tiling实现的动态
库，并获取算子的Tiling函数指针以进行调试和验证。该类通常与ContextBuilder类配
合使用，后者用于构造Tiling函数所需的输入参数。使用OpTilingRegistry类需要链接
libtiling_api.so，具体用法可参考2.9.9.4 如何进行Tiling调测。
需要包含的头文件
#include "tiling/context/context_builder.h"
4 API 参考

##### 4.6.5.1.2 构造和析构函数


##### 4.6.5.1.3 GetTilingFunc


Public 成员函数
OpTilingRegistry()
~OpTilingRegistry()
TilingFunc GetTilingFunc(const char *opType) const
bool LoadTilingLibrary(const char *tilingSoPath) const
4.6.5.1.2 构造和析构函数
功能说明
创建与释放OpTilingRegistry对象。
函数原型
OpTilingRegistry()
~OpTilingRegistry()
参数说明
无
返回值说明
无
约束说明
无
调用示例
context_ascendc::OpTilingRegistry tmpIns;
// ... ...
4.6.5.1.3 GetTilingFunc
功能说明
根据算子类型OpType获取对应的Tiling函数。
函数原型
TilingFunc GetTilingFunc(const char *opType) const
参数说明
参数名
输入/输出
描述
opType
输入
算子类型，与原型定义时的算子类型保持一致。

返回值说明
获取成功，则返回对应的Tiling函数指针；失败则返回空指针。Tiling函数指针定义如
下：
4 API 参考

##### 4.6.5.1.4 LoadTilingLibrary


using TilingFunc = uint32_t(*)(gert::TilingContext*)
约束说明
无
调用示例
context_ascendc::OpTilingRegistry tmpIns;
bool flag = tmpIns.LoadTilingLibrary("/your/path/to/so_path/liboptiling.so");
if (flag == false) {
    std::cout << "Load tiling so failed" << std::endl;
    return -1;        
}
context_ascendc::TilingFunc tilingFunc = tmpIns.GetTilingFunc("AddCustom");
if (tilingFunc != nullptr) {
    //  use tiling func
    ...
} else {
    std::cout << "get tiling func failed." << std::endl;
    return -1;
}
// ...
4.6.5.1.4 LoadTilingLibrary
功能说明
根据输入的路径，加载对应的Tiling动态库。开发者基于工程化算子开发开发方式完成
算子实现后，可通过算子包编译或算子动态库编译获取对应的Tiling动态库文件。
●
算子包编译：Tiling实现对应的动态库为算子包部署目录下的liboptiling.so。具体
路径可参考2.9.2.6.2 算子包部署。
●
动态库编译：Tiling实现集成在算子动态库libcust_opapi.so中。具体路径可参考
2.9.2.7 算子动态库和静态库编译。
函数原型
bool LoadTilingLibrary(const char *tilingSoPath) const
参数说明
参数名
输入/输出
描述
tilingSoPath
输入
Tiling动态库的路径，支持相对路径与绝对路径。

返回值说明
true：Tiling动态库加载成功；false：Tiling动态库加载失败。具体错误可参考Log信
息。
关于日志配置和查看，请参考《环境变量参考》中“辅助功能 > 日志”章节。
约束说明
无
4 API 参考

#### 4.6.5.2 ContextBuilder


##### 4.6.5.2.1 简介


##### 4.6.5.2.2 ContextBuilder构造函数


调用示例
context_ascendc::OpTilingRegistry tmpIns;
bool flag = tmpIns.LoadTilingLibrary("/your/path/to/so_path/liboptiling.so");
if (flag == false) {
    std::cout << "Load tiling so failed" << std::endl;
    ...        
}
// ...
4.6.5.2 ContextBuilder
4.6.5.2.1 简介
ContextBuilder类提供一系列的API接口，支持手动构造TilingContext类来验证Tiling函
数以及KernelContext类用于TilingParse函数的验证。
调用示例
// 构造KernelContext
auto kernelContextHolder = context_ascendc::ContextBuilder()
    .Inputs(...)
    .Outputs(...)
    .BuildKernelRunContext();
gert::KernelContext* tilingParseContext = kernelContextHolder->GetContext<gert::KernelContext>();
// 构造TilingContext
auto tilingContextHolder = context_ascendc::ContextBuilder()
    .SetOpNameType(...,...)
    .NodeIoNum(...)
    .IrInstanceNum(...)
    .AddInputTd(...)
    .AddOutputTd(...)
    .AddAttr(...)
    .BuildTilingContext(...);
gert::TilingContext* tilingContext = tilingContextHolder->GetContext<gert::TilingContext>();
4.6.5.2.2 ContextBuilder 构造函数
功能说明
创建ContextBuilder对象时，初始化数据成员。
函数原型
ContextBuilder()
参数说明
无。
约束说明
无。
4 API 参考

##### 4.6.5.2.3 KernelRunContextHolder结构定义


4.6.5.2.3 KernelRunContextHolder 结构定义
功能说明
该结构体为ContextBuilder类最终的构造结果，可通过指定的接口获取内部算子信息或
获取KernelContext类的对象。
函数原型
struct KernelRunContextHolder {
    KernelRunContextHolder();
    ~KernelRunContextHolder();
    template<typename T>
    T *GetContext() const
    {
        return reinterpret_cast<T*>(context);
    }
    gert::ComputeNodeInfo *MutableComputeNodeInfo()
    {
        return reinterpret_cast<gert::ComputeNodeInfo *>(computeNodeExtendHolder.get());
    }
    std::unique_ptr<ValueHolderImpl> valueHolder;
    std::unique_ptr<uint8_t[]> computeNodeExtendHolder;
    KernelRunContext *context {nullptr};
};
函数说明
表4-1012 函数说明
函数名称
入参说明
含义
GetContex
t
无
获取context成员变量转化为模板T的指针，T可选值
为KernelContext以及它的子类如TilingContext
MutableC
omputeN
odeInfo
无
返回构造的gert::ComputeNodeInfo类指针

表4-1013 变量说明
变量名称
变量含义
valueHolder
保证KernelRunContextHolder内部值不
析构的智能指针
computeNodeExtendHolder
可转化成ComputeNodeInfo类的智能指
针
context
指向KernelRunContext类的指针

约束说明
无
4 API 参考

##### 4.6.5.2.4 Inputs


##### 4.6.5.2.5 Outputs


调用示例
auto holder = context_ascendc::ContextBuilder().Inputs().Outputs().BuildKernelRunContext();
if (holder != nullptr) {
    gert::KernelContext* tilingParseContext = holder->GetContext<gert::KernelContext>();
    gert::ComputeNodeInfo* info = holder->MutableComputeNodeInfo();
}
4.6.5.2.4 Inputs
功能说明
将void* 指针的vector设置为KernelContext的inputs
函数原型
ContextBuilder &Inputs(std::vector<void *> inputs)
参数说明
参数
输入/输出
说明
inputs
输入
保存输入的void*指针vector

返回值说明
当前ContextBuilder的对象。
约束说明
无
调用示例
PlatformInfo platformInfo;
auto contextBuilder = context_ascendc::ContextBuilder().Inputs({nullptr, reinterpret_cast<void 
*>(&platformInfo)});
4.6.5.2.5 Outputs
功能说明
将void* 指针的vector设置为KernelContext的output。
函数原型
ContextBuilder &Outputs(std::vector<void *> outputs)
参数说明
参数
输入/输出
说明
outputs
输入
保存输出的void*指针vector

4 API 参考

##### 4.6.5.2.6 BuildKernelRunContext


##### 4.6.5.2.7 NodeIoNum


返回值说明
当前ContextBuilder的对象
约束说明
无
调用示例
PlatformInfo platformInfo;
auto contextBuilder = context_ascendc::ContextBuilder().Outputs({nullptr, reinterpret_cast<void 
*>(&platformInfo)});
4.6.5.2.6 BuildKernelRunContext
功能说明
构造KernelRunContext并返回KernelRunContextHolder的智能指针，该对象可通过
GetContext接口获取KernelContext类型的对象。
函数原型
std::shared_ptr<KernelRunContextHolder> BuildKernelRunContext()
参数说明
无
返回值说明
KernelRunContextHolder的共享指针，可通过GetContext<gert::KernelContext>()函
数获取KernelContext对象。
约束说明
无
调用示例
auto kernelContextHolder = context_ascendc::ContextBuilder().Inputs().Outputs().BuildKernelRunContext();
gert::KernelContext* tilingParseContext = kernelContextHolder->GetContext<gert::KernelContext>();
4.6.5.2.7 NodeIoNum
功能说明
声明算子定义的输入与输出个数
函数原型
ContextBuilder &NodeIoNum(size_t inputNum, size_t outputNum)
4 API 参考

##### 4.6.5.2.8 SetOpNameType


参数说明
参数
输入/输出
说明
inputNum
输入
算子IR原型定义中的输入个数
outputNum
输入
算子IR原型定义中的输出个数

返回值说明
当前ContextBuilder的对象
约束说明
必须配合IrInstanceNum一同使用。
调用示例
auto builder = ContextBuilder().NodeIoNum(5, 3); // 该算子有5个输入，3个输出
4.6.5.2.8 SetOpNameType
功能说明
设置算子的名字与类型
函数原型
ContextBuilder &SetOpNameType(const std::string& opName, const std::string& opType)
参数说明
参数
输入/输出
说明
opName
输入
算子名字
opType
输入
算子类型

返回值说明
当前ContextBuilder的对象。
约束说明
无
调用示例
std::string opName = "tmpNode";
std::string opType = "FlashAttentionScore";
context_ascendc::ContextBuilder builder;
(void)builder.SetOpNameType(opName, opType);
4 API 参考

##### 4.6.5.2.9 IrInstanceNum


##### 4.6.5.2.10 AddInputTd


4.6.5.2.9 IrInstanceNum
功能说明
基于算子的IR定义，声明实例化时每种输入的实际个数。
函数原型
ContextBuilder &IrInstanceNum(std::vector<uint32_t> instanceNum)
参数说明
参数
输入/输出
说明
instanceNu
m
输入
基于算子IR原型定义，按照输入的index顺序声明实例化
个数。

返回值说明
当前ContextBuilder的对象
约束说明
必须配合NodeIoNum一同使用。
调用示例
context_ascendc::ContextBuilder builder;
(void)builder.NodeIoNum(5,3)   // 算子有5种输入，3种输出
             .IrInstanceNum({1, 1, 3, 1, 1});  // 算子实例化时，index为2的动态类型输入tensor有3个实例
4.6.5.2.10 AddInputTd
功能说明
为算子增加输入Tensor的描述
函数原型
ContextBuilder &AddInputTd(int32_t index, ge::DataType dtype, ge::Format originFormat,
ge::Format storageFormat, gert::StorageShape storageShape)
ContextBuilder &AddInputTd(int32_t index, ge::DataType dtype, ge::Format originFormat,
ge::Format storageFormat, gert::StorageShape storageShape, void* constValues)
ContextBuilder &AddInputTd(int32_t index, ge::DataType dtype, ge::Format originFormat,
ge::Format storageFormat, gert::StorageShape storageShape, const std::string &filePath)
参数说明
参数
输入/输出
说明
index
输入
算子输入索引，从0开始计数。
dtype
输入
算子输入tensor的数据类型
4 API 参考

##### 4.6.5.2.11 AddOutputTd


参数
输入/输出
说明
originForm
at
输入
算子输入tensor原始格式
storageFor
mat
输入
算子输入tensor运行时格式
storageSha
pe
输入
算子输入tensor的shape
constValues
输入
值依赖场景下该输入tensor需要设置的数据指针。
bfloat16与float16的数据依赖场景，请传入float格式的
数据，接口内部自行转换成bfloat16或float16。
filePath
输入
值依赖场景下该输入tensor的bin格式数据文件路径

返回值说明
当前ContextBuilder的对象。
约束说明
输入的index需要基于算子IR定义，按照IrInstanceNum声明顺序来排布；
调用AddInputTd前需要调用NodeIoNum与IrInstanceNum接口
调用示例
gert::StorageShape x_shape = {{1024, 5120}, {1024, 5120}};
gert::StorageShape expert_tokens_shape = {{16}, {16}};
gert::StorageShape weight1_shape = {{16, 5120, 0}, {16, 5120, 0}};
gert::StorageShape bias1_shape = {{16, 0}, {16, 0}};
std::vector<float> x_const_value (1024 * 5120, 2.f);
std::vector<float> bias_value (16 * 5120, 3.f);
context_ascendc::ContextBuilder builder
(void)builder.NodeIoNum(5, 1) // 声明算子有5个输入，1个输出
    .IrInstanceNum({1, 1, 2, 1, 1}) // 声明index 2的算子tensor有两个dynamic实例
    .SetOpNameType("tmpName", "tmpType")
    .AddInputTd(0, ge::DT_FLOAT16, ge::FORMAT_ND, ge::FORMAT_ND, x_shape, reinterpret_cast<void 
*>(x_const_value.data()))  // 内部会将该指针指向的数据转为float16类型
    .AddInputTd(1, ge::DT_FLOAT16, ge::FORMAT_ND, ge::FORMAT_ND, weight1_shape)
    .AddInputTd(2, ge::DT_INT64, ge::FORMAT_ND, ge::FORMAT_ND, expert_tokens_shape, "./
expert_tokens_data.bin")   // index2 的 第一个dynamic tensor，值依赖场景传入数据路径
    .AddInputTd(3, ge::DT_INT64, ge::FORMAT_ND, ge::FORMAT_ND, expert_tokens_shape, "./
expert_tokens_data.bin")   // index2 的 第二个dynamic tensor， 值依赖场景传入数据路径
    .AddInputTd(4, ge::DT_FLOAT16, ge::FORMAT_ND, ge::FORMAT_ND, bias1_shape)
    .AddInputTd(5, ge::DT_BF16, ge::FORMAT_ND, ge::FORMAT_ND, bias2_shape, 
reinterpret_cast<void*>(bias_value.data()))  // 内部会将该指针指向的数据转为Bf16类型
4.6.5.2.11 AddOutputTd
功能说明
为算子增加输入Tensor的描述。
4 API 参考

##### 4.6.5.2.12 AddAttr


函数原型
ContextBuilder &AddOutputTd(int32_t index, ge::DataType dtype, ge::Format originFormat, ge::Format 
storageFormat, gert::StorageShape storageShape)
参数说明
参数
输入/输出
说明
index
输入
算子输出索引，从0开始计数。
dtype
输入
算子输出tensor的数据类型
originForm
at
输入
算子输出tensor原始格式
storageFor
mat
输入
算子输出tensor运行时格式
storageSha
pe
输入
算子输出tensor的shape

返回值说明
当前ContextBuilder的对象
约束说明
调用AddOutputTd前需要调用NodeIoNum与IrInstanceNum接口
调用示例
gert::StorageShape x_shape = {{1024, 5120}, {1024, 5120}};
gert::StorageShape output_shape = {{1024, 5210}, {1024, 5210}};
context_ascendc::ContextBuilder builder;
(void)builder
    .NodeIoNum(1, 1)
    .IrInstanceNum({1})
    .SetOpNameType("tmpName", "tmpType")
    .AddInputTd(0, ge::DT_FLOAT16, ge::FORMAT_ND, ge::FORMAT_ND, x_shape)
    .AddOutputTd(0, ge::DT_FLOAT16, ge::FORMAT_ND, ge::FORMAT_ND, output_shape)
4.6.5.2.12 AddAttr
功能说明
设置算子的属性以及对应值
函数原型
ContextBuilder &AddAttr(const std::string& attrName, int64_t attrValue)
ContextBuilder &AddAttr(const std::string& attrName, bool attrValue)
ContextBuilder &AddAttr(const std::string& attrName, const std::string& attrValue)
ContextBuilder &AddAttr(const std::string& attrName, float attrValue)
ContextBuilder &AddAttr(const std::string& attrName, const std::vector<float>& attrValue)
ContextBuilder &AddAttr(const std::string& attrName, const std::vector<bool>& attrValue)
ContextBuilder &AddAttr(const std::string& attrName, const std::vector<int64_t>& attrValue)
4 API 参考

##### 4.6.5.2.13 CompileInfo


ContextBuilder &AddAttr(const std::string& attrName, const std::vector<std::string>& attrValue)
ContextBuilder &AddAttr(const std::string& attrName, const std::vector<std::vector<int64_t>>& attrValue)
参数说明
参数
输入/输出
说明
attrName
输入
算子的属性名称
attrValue
输入
算子属性值，支持int64_t、bool、std::string、float、
std::vector<float>、std::vector<int64_t>、
std::vector<std::string>、std::vector<bool>、
std::vector<std::vector<int64_t>>类型的指定。

返回值说明
当前ContextBuilder的对象。
约束说明
AddAttr不支持重复添加同名的属性
调用示例
context_ascendc::ContextBuilder builder;
auto builder
    .NodeIoNum(1,1)
    .IrInstanceNum({1})
    .AddAttr("attr_1", 1)
    .AddAttr("attr_2", true)
    .AddAttr("attr_3", "stringValue")
    .AddAttr("attr_4", 1.f)
    .AddAttr("attr_5", {1})
    .AddAttr("attr_6", {false})
    .AddAttr("attr_7", {"stringValue"})
    .AddAttr("attr_8", {1.f})
    .AddAttr("attr_9", {{1, 2}, {3, 4}})
4.6.5.2.13 CompileInfo
功能说明
将指向CompileInfo的指针传入TilingContext
函数原型
ContextBuilder &CompileInfo(void *compileInfo)
参数说明
参数
输入/输出
说明
compileInfo
输入
指向CompileInfo的void指针

4 API 参考

##### 4.6.5.2.14 PlatformInfo


返回值说明
当前ContextBuilder的对象。
约束说明
由于TilingContext与KernelContext、TilingParseContext内部数据排序不同，
CompileInfo()只支持以调用BuildTilingContext()为前提来使用；其他场景建议用
Outputs接口，否则发生未定义行为。
调用示例
void AddCompileInfo(TilingParseContext *tilingParseContext)
{
    ......
    void *compilerInfo = *tilingParseContext->GetOutputPointer<void **>(0);
    auto kernelContextHolder = context_ascendc::ContextBuilder()
                                    ...... // 增加算子输入输出接口的调用
                                    .CompileInfo(compileInfo)
                                    .BuildTilingContext();
    ......
}
4.6.5.2.14 PlatformInfo
功能说明
将指向fe::PlatFormInfos的指针传入TilingContext。
函数原型
ContextBuilder &PlatformInfo(void *platformInfo)
参数说明
参数
输入/输出
说明
platformInf
o
输入
指向fe::PlatFormInfos类型数据的void指针

返回值说明
当前ContextBuilder的对象。
约束说明
由于TilingContext与KernelContext、TilingParseContext内部数据排序不同，
Platform()只支持以调用BuildTilingContext()为前提来使用；其他场景建议用Outputs
接口，否则发生未定义行为。
调用示例
void AddPlatformInfo(fe::PlatFormInfos *platformInfo)
{
    ......
    auto kernelContextHolder = context_ascendc::ContextBuilder()
4 API 参考

##### 4.6.5.2.15 AddPlatformInfo


...... // 增加算子输入输出接口的调用
                                     .PlatformInfo(reinterpret_cast<void*>(platformInfo));
                                     .BuildTilingContext();
    ......
}
4.6.5.2.15 AddPlatformInfo
功能说明
设置硬件平台信息便于用户在算子Tiling函数调测中使用。支持以下两种设置方式：
●
自动获取当前硬件平台信息：传入空指针，自动获取当前硬件信息并添加到
ContextBuilder类中。
●
指定硬件平台信息：传入具体的昇腾AI处理器型号，添加对应硬件信息至
ContextBuilder类中。
若设置失败，会打印报错信息。关于日志配置和查看，请参考《环境变量参考》中
“辅助功能 > 日志”章节。
函数原型
ContextBuilder &AddPlatformInfo(const char* customSocVersion)
参数说明
参数名
输入/输出
描述
customSoc
Version
输入
昇腾AI处理器型号。配置方式如下：
●针对如下产品：在安装昇腾AI处理器的服务器执行
npu-smi info命令进行查询，获取Name信息。实际
配置值为AscendName，例如Name取值为xxxyy，
实际配置值为Ascendxxxyy。
Atlas A2 训练系列产品/Atlas A2 推理系列产品
Atlas 200I/500 A2 推理产品
Atlas 推理系列产品
Atlas 训练系列产品
●针对如下产品，在安装昇腾AI处理器的服务器执行
npu-smi info -t board -i id -c chip_id命令进行查
询，获取Chip Name和NPU Name信息，实际配置
值为Chip Name_NPU Name。例如Chip Name取值
为Ascendxxx，NPU Name取值为1234，实际配置
值为Ascendxxx_1234。其中：
–
id：设备id，通过npu-smi info -l命令查出的
NPU ID即为设备id。
–
chip_id：芯片id，通过npu-smi info -m命令查出
的Chip ID即为芯片id。
Atlas A3 训练系列产品/Atlas A3 推理系列产品

4 API 参考

##### 4.6.5.2.16 TilingData


返回值说明
当前ContextBuilder对象。
约束说明
AddPlatformInfo调用后需要通过BuildTilingContext来构建Tiling的上下文，并传递
给Tiling函数来使用。
调用示例
void AddPlatformInfoDemo(......)
{
    auto holder = context_ascendc::ContextBuilder()
    // ... ... // 增加算子输入输出接口的调用
    .AddPlatformInfo("Ascendxxxyy")
    .BuildTilingContext();
    auto tilingContext = holder->GetContext<gert::TilingContext>();
    // ... ...
}
4.6.5.2.16 TilingData
功能说明
传入指向TilingData的void* 指针
函数原型
ContextBuilder &TilingData(void *tilingData)
参数说明
参数
输入/输出
说明
tilingData
输入
指向TilingData类的void*指针

返回值说明
当前ContextBuilder的对象。
约束说明
由于TilingContext与KernelContext、TilingParseContext内部数据排序不同，
TilingData()只支持以调用BuildTilingContext()为前提来使用；其他场景建议用
Outputs接口，否则发生未定义行为。
调用示例
void AddTilingData(void *tilingData)
{
    ......
    auto kernelContextHolder = context_ascendc::ContextBuilder()
                                    .TilingData(tilingData)
                                    .BuildTilingContext();
    ......
}
4 API 参考

##### 4.6.5.2.17 Workspace


##### 4.6.5.2.18 BuildTilingContext


4.6.5.2.17 Workspace
功能说明
传入指向gert::ContinuousVector的指针。
函数原型
ContextBuilder &Workspace(gert::ContinuousVector *workspace)
参数说明
参数
输入/输出
说明
workspace
输入
指向gert::ContinuousVector类的void*指针

返回值说明
当前ContextBuilder的对象。
约束说明
由于TilingContext与KernelContext、TilingParseContext内部数据排序不同，
Workspace()只支持以调用BuildTilingContext()为前提来使用；其他场景建议用
Outputs接口，否则发生未定义行为。
调用示例
void AddWorkspaceData(gert::ContinuousVector *ws)
{
    ......
    auto builder = context_ascendc::ContextBuilder()
                                    .Workspace(ws);
                                    .BuildTilingContext();
    ......
}
4.6.5.2.18 BuildTilingContext
功能说明
构造KernelRunContextHolder的对象，该对象可通过GetContext接口获取
TilingContext类型的对象。
函数原型
std::shared_ptr<KernelRunContextHolder> BuildTilingContext()
参数说明
无
4 API 参考

### 4.6.6 Tiling模板编程


#### 4.6.6.1 模板参数定义


返回值说明
指向KernelRunContextHolder的共享指针。
约束说明
无
调用示例
auto tilingContextHolder = context_ascendc::ContextBuilder().
  .SetOpNameType(...,...)
  .NodeIoNum(...)
  .IrInstanceNum(...)
  .AddInputTd(...)
  .AddOutputTd(...)
  .AddAttr(...)
  .BuildTilingContext(...);
gert::TilingContext *tilingContext = tilingContextHolder->GetContext<gert::TilingContext>();
4.6.6 Tiling 模板编程
4.6.6.1 模板参数定义
功能说明
通过以下函数原型进行模板参数ASCENDC_TPL_ARGS_DECL和模板参数组合
ASCENDC_TPL_ARGS_SEL（即可使用的模板）的定义。详细内容请参考Tiling模板编
程。
函数原型
// ParamStruct是存放用户设置的模板参数ASCENDC_TPL_ARGS_DECL和模板参数组合ASCENDC_TPL_ARGS_SEL
的结构体，用作后续的Tilingkey与模板参数之间的编解码，用户无需关注
struct ParamStruct {
    const char* name;
    uint32_t paramType;
    uint8_t bitWidth;
    std::vector<uint64_t> vals;
    const char* macroType;
    ParamStruct(const char* inName, uint32_t inParamType, uint8_t inBitWidth, std::vector<uint64_t> inVals,
        const char* inMacroType):
        name(inName), paramType(inParamType), bitWidth(inBitWidth), vals(std::move(inVals)),
        macroType(inMacroType) {}
};
using TilingDeclareParams = std::vector<ParamStruct>;
using TilingSelectParams = std::vector<std::vector<ParamStruct>>;
// 模板参数定义相关接口
#define ASCENDC_TPL_DTYPE_DECL(x, ...) ParamStruct{#x, ASCENDC_TPL_DTYPE, ASCENDC_TPL_8_BW, 
{__VA_ARGS__}, "DECL"}
#define ASCENDC_TPL_DATATYPE_DECL(x, ...) ParamStruct{#x, ASCENDC_TPL_DTYPE, ASCENDC_TPL_8_BW, 
{__VA_ARGS__}, "DECL"}
#define ASCENDC_TPL_FORMAT_DECL(x, ...) ParamStruct{#x, ASCENDC_TPL_FORMAT, 
ASCENDC_TPL_8_BW, {__VA_ARGS__}, "DECL"}
#define ASCENDC_TPL_UINT_DECL(x, bw, ...) ParamStruct{#x, ASCENDC_TPL_UINT, bw, {__VA_ARGS__}, 
"DECL"}
#define ASCENDC_TPL_BOOL_DECL(x, ...) ParamStruct{#x, ASCENDC_TPL_BOOL, ASCENDC_TPL_1_BW, 
{__VA_ARGS__}, "DECL"}
#define ASCENDC_TPL_KERNEL_TYPE_DECL(x, ...) ParamStruct{#x, ASCENDC_TPL_SHARED_KERNEL_TYPE, 
ASCENDC_TPL_8_BW, {__VA_ARGS__}, "DECL"}
4 API 参考

#define ASCENDC_TPL_DTYPE_SEL(x, ...) ParamStruct{#x, ASCENDC_TPL_DTYPE, ASCENDC_TPL_8_BW, 
{__VA_ARGS__}, "SEL"}
#define ASCENDC_TPL_DATATYPE_SEL(x, ...) ParamStruct{#x, ASCENDC_TPL_DTYPE, ASCENDC_TPL_8_BW, 
{__VA_ARGS__}, "SEL"}
#define ASCENDC_TPL_FORMAT_SEL(x, ...) ParamStruct{#x, ASCENDC_TPL_FORMAT, ASCENDC_TPL_8_BW, 
{__VA_ARGS__}, "SEL"}
#define ASCENDC_TPL_UINT_SEL(x, ...) ParamStruct{#x, ASCENDC_TPL_UINT, 0, {__VA_ARGS__}, "SEL"}
#define ASCENDC_TPL_BOOL_SEL(x, ...) ParamStruct{#x, ASCENDC_TPL_BOOL, ASCENDC_TPL_1_BW, 
{__VA_ARGS__}, "SEL"}
#define ASCENDC_TPL_KERNEL_TYPE_SEL(...) ParamStruct{"kernel_type", ASCENDC_TPL_KERNEL_TYPE, 
ASCENDC_TPL_8_BW, {__VA_ARGS__}, "SEL"}
#define ASCENDC_TPL_DETERMINISTIC_SEL(...) ParamStruct{"deterministic", 
ASCENDC_TPL_DETERMINISTIC, ASCENDC_TPL_1_BW, {__VA_ARGS__}, "SEL"}
#define ASCENDC_TPL_SHARED_KERNEL_TYPE_SEL(x, ...) ParamStruct{#x, 
ASCENDC_TPL_SHARED_KERNEL_TYPE, ASCENDC_TPL_8_BW, {__VA_ARGS__}, "SEL"}
#define ASCENDC_TPL_ARGS_DECL(x, ...) static TilingDeclareParams g_tilingDeclareParams{ __VA_ARGS__ }
#define ASCENDC_TPL_ARGS_SEL(...) { __VA_ARGS__}
#define ASCENDC_TPL_SEL(...) static TilingSelectParams g_tilingSelectParams{ __VA_ARGS__ }
参数说明
表4-1014 Tiling 模板参数定义说明
宏
功能描述
参数解释
ASCENDC_TPL_ARGS_D
ECL(args0, ...)
用于定义算子
的模板参数。
●args0：表示算子Optype。
●args1-argsn：后续为若干个
DTYPE、FORMAT、UINT、
BOOL、KERNEL_TYPE的模板参数
定义，分别通过
ASCENDC_TPL_DTYPE_DECL、
ASCENDC_TPL_DATATYPE_DECL、
ASCENDC_TPL_FORMAT_DECL、
ASCENDC_TPL_UINT_DECL、
ASCENDC_TPL_BOOL_DECL，
ASCENDC_TPL_KERNEL_TYPE_DEC
L进行定义。
ASCENDC_TPL_DTYPE_
DECL(args0, ...)
自定义
DataType类型
的模板参数定
义。
●args0：参数名。
●args1-argsn：后续若干个参数为穷
举的自定义DataType枚举值。
4 API 参考

宏
功能描述
参数解释
ASCENDC_TPL_DATATY
PE_DECL(args0, ...)
原生DataType
类型的模板参
数定义。
●args0：参数名。
●args1-argsn：存在两种情况，后续
若干个参数为穷举的原生DataType
选项；或者为对应的输入参数的索
引值（使用
ASCENDC_TPL_INPUT(x)进行指
定，其中x为对应数值）或对应输出
参数的索引值（使用
ASCENDC_TPL_OUTPUT(x)进行指
定，其中x为对应数值），注意：存
在多个时，仅第一个生效。
●支持设置的原生DataType取值如
下。
C_DT_FLOAT
C_DT_FLOAT16
C_DT_INT8
C_DT_INT32
C_DT_UINT8
C_DT_INT16
C_DT_UINT16
C_DT_UINT32
C_DT_INT64
C_DT_UINT64
C_DT_DOUBLE
C_DT_BOOL
C_DT_COMPLEX64
C_DT_BF16
C_DT_INT4
C_DT_UINT1
C_DT_INT2
C_DT_COMPLEX32
C_DT_HIFLOAT8
C_DT_FLOAT8_E5M2
C_DT_FLOAT8_E4M3FN
C_DT_FLOAT4_E2M1
C_DT_FLOAT4_E1M2
4 API 参考

宏
功能描述
参数解释
ASCENDC_TPL_FORMA
T_DECL(args0, ...)
支持两种模
式：
1. 均为自定义
Format类型的
模板参数定
义。
2. 均为原生
Format类型的
模板参数定
义。
●args0：参数名。
●args1-argsn：存在两种模式
–
1. 后续若干个参数为穷举的自定
义Format枚举值。
–
2. 该模式存在两种情况：后续若
干个参数为穷举的原生Format选
项；或者对应的输入参数的索引
值（使用
ASCENDC_TPL_INPUT(x)进行指
定，其中x为对应数值）或对应
输出参数的索引值（使用
ASCENDC_TPL_OUTPUT(x)进行
指定，其中x为对应数值），注
意：存在多个时，仅第一个生
效。
●支持设置的原生Format选项如下。
C_FORMAT_NCHW
C_FORMAT_NHWC
C_FORMAT_ND
C_FORMAT_NC1HWC0
C_FORMAT_FRACTAL_Z
C_FORMAT_NC1C0HWPAD
C_FORMAT_NHWC1C0
C_FORMAT_FSR_NCHW
C_FORMAT_FRACTAL_DECONV
C_FORMAT_C1HWNC0
C_FORMAT_FRACTAL_DECONV_TRANSPOSE
C_FORMAT_FRACTAL_DECONV_SP_STRIDE_T
RANS
C_FORMAT_NC1HWC0_C04
C_FORMAT_FRACTAL_Z_C04
C_FORMAT_CHWN
C_FORMAT_FRACTAL_DECONV_SP_STRIDE8_
TRANS
C_FORMAT_HWCN
C_FORMAT_NC1KHKWHWC0
C_FORMAT_BN_WEIGHT
C_FORMAT_FILTER_HWCK
C_FORMAT_HASHTABLE_LOOKUP_LOOKUPS
C_FORMAT_HASHTABLE_LOOKUP_KEYS
C_FORMAT_HASHTABLE_LOOKUP_VALUE
C_FORMAT_HASHTABLE_LOOKUP_OUTPUT
C_FORMAT_HASHTABLE_LOOKUP_HITS
C_FORMAT_C1HWNCoC0
C_FORMAT_MD
C_FORMAT_NDHWC
C_FORMAT_FRACTAL_ZZ
C_FORMAT_FRACTAL_NZ
C_FORMAT_NCDHW
C_FORMAT_DHWCN
C_FORMAT_NDC1HWC0
C_FORMAT_FRACTAL_Z_3D
C_FORMAT_CN
C_FORMAT_NC
C_FORMAT_DHWNC
C_FORMAT_FRACTAL_Z_3D_TRANSPOSE
C_FORMAT_FRACTAL_ZN_LSTM
C_FORMAT_FRACTAL_Z_G
C_FORMAT_RESERVED
4 API 参考

宏
功能描述
参数解释
C_FORMAT_ALL
C_FORMAT_NULL
C_FORMAT_ND_RNN_BIAS
C_FORMAT_FRACTAL_ZN_RNN
C_FORMAT_NYUV
C_FORMAT_NYUV_A
C_FORMAT_NCL
C_FORMAT_FRACTAL_Z_WINO
C_FORMAT_C1HWC0
C_FORMAT_FRACTAL_NZ_C0_16
C_FORMAT_FRACTAL_NZ_C0_32
C_FORMAT_FRACTAL_NZ_C0_2
C_FORMAT_FRACTAL_NZ_C0_4
C_FORMAT_FRACTAL_NZ_C0_8
4 API 参考

宏
功能描述
参数解释
ASCENDC_TPL_UINT_D
ECL(args0, args1,
args2, ...)
自定义UINT类
型（无符号整
形）的模板参
数定义。
●args0：参数名。
●args1：最大位宽，模板参数的个数
不能超过最大位宽。
●args2：参数定义的模式。支持以下
三种模式：
–
ASCENDC_TPL_UI_RANGE：范
围模式，设置该模式，后续紧跟
着第一个值表示范围个数，第一
个值后面的每两个数值为一组分
别表示该范围的起、终位置；注
意定义的范围个数要和后续的组
数保持一致。
举例：
ASCENDC_TPL_UINT_DECL(arg
s0,
args1,ASCENDC_TPL_UI_RANG
E,2,0,2,3,5)表示2组参数，这2组
参数范围为{0, 2}，{3, 5}，因此
该参数定义的UINT参数合法值为
{0, 1, 2, 3, 4, 5}。
–
ASCENDC_TPL_UI_LIST：穷举
模式，设置该模式，则表示后续
将穷举出所有的参数值。
举例：
ASCENDC_TPL_UINT_DECL(arg
s0,
args1,ASCENDC_TPL_UI_LIST,10
,12,13,9,8,7,6)表示1组穷举参
数，[10, 12, 13, 9, 8, 7, 6]为穷
举值，因此该参数定义的UINT参
数合法值为{10, 12, 13, 9, 8, 7,
6}。
–
ASCENDC_TPL_UI_MIX：混合模
式，设置该模式，则表示前n个
数值为范围模式的参数定义，后
m个数值为穷举模式的参数定
义。
举例：
ASCENDC_TPL_UINT_DECL(arg
s0,
args1,ASCENDC_TPL_UI_MIX,2,
0,2,3, 5, 10, 12, 13, 9, 8)表示2
组穷举参数，这2组范围为{0, 2},
{3, 5}，[10, 12, 13, 9, 8]为穷举
值，因此该参数定义的UINT参数
合法值为{0, 1, 2, 3, 4, 5, 10, 12,
13, 9, 8}。
4 API 参考

宏
功能描述
参数解释
●args3-argsn：对应不同范围模式的
参数数值。
ASCENDC_TPL_BOOL_D
ECL(args0, ...)
自定义bool类
型的模板参数
定义。
args0：参数名。
args1-args2：取值范围0，1。
ASCENDC_TPL_KERNEL
_TYPE_DECL(args0, ...)
定义算子模板
参数的kernel
类型
args0：参数名
args1-argsn：后续为若干kernel类
型。
当前支持的Kernel类型如下：
●ASCENDC_TPL_AIV_ONLY // 算子
执行时仅启动AI Core上的Vector核
●ASCENDC_TPL_AIC_ONLY // 算子
执行时仅启动AI Core上的Cube核
●ASCENDC_TPL_MIX_AIV_1_0 //
AIC、AIV混合场景下，算子执行时
仅会启动AI Core上的Vector核
●ASCENDC_TPL_MIX_AIC_1_0 //
AIC、AIV混合场景下，算子执行时
仅会启动AI Core上的Cube核
●ASCENDC_TPL_MIX_AIC_1_1 //
AIC、AIV混合场景下，算子执行时
会同时启动AI Core上的Cube核和
Vector核，比例为1：1
●ASCENDC_TPL_MIX_AIC_1_2 //
AIC、AIV混合场景下，算子执行时
会同时启动AI Core上的Cube核和
Vector核，比例为1：2
●ASCENDC_TPL_AICORE // 算子执
行时仅会启动AI Core
●ASCENDC_TPL_VECTORCORE // 该
参数为预留参数，当前版本暂不支
持
●ASCENDC_TPL_MIX_AICORE // 该
参数为预留参数，当前版本暂不支
持
●ASCENDC_TPL_MIX_VECTOR_COR
E // 算子执行时会同时启动AI Core
和Vector Core
本接口只允许与
ASCENDC_TPL_SHARED_KERNEL_TYP
E_SEL(args0, ...)配合使用。

4 API 参考

表4-1015 Tiling 模板参数组合定义
宏
功能描述
参数解释
ASCENDC_TPL_SEL(...
)
算子的模板参数整体组
合。
包含多个算子的模板参数组合。
ASCENDC_TPL_ARGS
_SEL(...)
算子的模板参数组合。
一个算子的模板参数组合。
ASCENDC_TPL_KERN
EL_TYPE_SEL(args0)
用于设置算子模板参数组
合的Kernel类型，但该参数
并不能作为核函数的模板
参数传入。
args0：该模板参数组合下，算子的Kernel类
型。如不选择将走自动推导流程，
ASCENDC_TPL_SEL下的所有算子对于是否选择
Kernel类型需要保持一致。
当前支持的Kernel类型如下：
●ASCENDC_TPL_AIV_ONLY // 算子执行时仅
启动AI Core上的Vector核
●ASCENDC_TPL_AIC_ONLY // 算子执行时仅
启动AI Core上的Cube核
●ASCENDC_TPL_MIX_AIV_1_0 // AIC、AIV混
合场景下，算子执行时仅会启动AI Core上的
Vector核
●ASCENDC_TPL_MIX_AIC_1_0 // AIC、AIV混
合场景下，算子执行时仅会启动AI Core上的
Cube核
●ASCENDC_TPL_MIX_AIC_1_1 // AIC、AIV混
合场景下，算子执行时会同时启动AI Core上
的Cube核和Vector核，比例为1：1
●ASCENDC_TPL_MIX_AIC_1_2 // AIC、AIV混
合场景下，算子执行时会同时启动AI Core上
的Cube核和Vector核，比例为1：2
●ASCENDC_TPL_AICORE // 算子执行时仅会
启动AI Core
●ASCENDC_TPL_VECTORCORE // 该参数为预
留参数，当前版本暂不支持
●ASCENDC_TPL_MIX_AICORE // 该参数为预
留参数，当前版本暂不支持
●ASCENDC_TPL_MIX_VECTOR_CORE // 算子
执行时会同时启动AI Core和Vector Core
通过本接口配置Kernel类型，Kernel类型的
取值范围同KERNEL_TASK_TYPE_DEFAULT接
口一致，详见4.4.13.12 设置Kernel类型。
ASCENDC_TPL_DTYP
E_SEL(args0, ...)
自定义DataType类型的模
板参数组合。
●args0：表示参数名。
●args1-argsn ：后续若干个参数为
ASCENDC_TPL_DTYPE_DECL中定义的参数
范围子集。
4 API 参考

宏
功能描述
参数解释
ASCENDC_TPL_DATA
TYPE_SEL(args0, ...)
原生DataType类型的模板
参数组合
●args0：表示参数名。
●args1-argsn ：后续若干个参数为
ASCENDC_TPL_DATATYPE_DECL中定义的参
数选项范围的子集。
ASCENDC_TPL_FORM
AT_SEL(args0, ...)
Format类型的模板参数组
合。
●args0：表示参数名。
●args1-argsn：后续若干个参数为
ASCENDC_TPL_FORMAT_DECL中定义的参
数选项范围子集。
ASCENDC_TPL_UINT_
SEL(args0, args1,
args2, ...)
UINT类型的模板参数组
合。
●args0：表示参数名。
●args1：参数定义的模式。支持如下取值：
–
ASCENDC_TPL_UI_RANGE：范围模式。
–
ASCENDC_TPL_UI_LIST：穷举模式。
–
ASCENDC_TPL_UI_MIX：混合模式。
●args2-argsn：后续若干个参数为
ASCENDC_TPL_UINT_DECL中定义的参数范
围子集。
模式和参数的配置方式参考
ASCENDC_TPL_UINT_DECL(args0, args1,
args2, ...)。
ASCENDC_TPL_BOOL
_SEL(args0, ...)
bool类型的模板参数组
合。
args0：表示参数名。
args1-args2 ：后续若干个参数为
ASCENDC_TPL_BOOL_DECL定义的参数范围子
集。
4 API 参考

#### 4.6.6.2 GET_TPL_TILING_KEY


宏
功能描述
参数解释
ASCENDC_TPL_DETE
RMINISTIC_SEL(args0
)
该组模板参数组合用于配
置是否使能确定性计算。
args0: 表示参数名， 可选值范围[true, false, 1,
0]，其中[true/1]表示该组模板参数组合使能确
定性计算，[false/0]表示不使能确定性计算。需
要注意，该值不作为算子的模板参数入参，在使
能该值编译时，会添加"-
DDETERMINISTIC_MODE=1", 同时会生成以
"_deterministic"结尾的json与.o文件，例如：
"AddCustomTemplate_816f04e052850554f4b
3cacb35f8e8c6_deterministic.json"/"AddCusto
mTemplate_816f04e052850554f4b3cacb35f8e
8c6_deterministic.o"。
备注：若通过
ASCENDC_TPL_DETERMINISTIC_SEL(true)接口
编译出了确定性计算的版本，在算子调用时，通
常需要打开确定性计算的的开关，例如通过
aclnn单算子调用时，需要使用
aclrtCtxSetSysParamOpt接口进行相关配置。
该参数仅支持如下型号：
●Atlas A3 训练系列产品/Atlas A3 推理系列产
品
●Atlas A2 训练系列产品/Atlas A2 推理系列产
品
ASCENDC_TPL_SHAR
ED_KERNEL_TYPE_SE
L(args0, ...)
设置算子模板参数组合的
Kernel类型，该参数可以作
为核函数的模板参数传
入。
args0: 参数名
args1-argsn: 该模板参数组合下，算子的Kernel
类型，后续参数为若干Kernel类型。该接口不能
与ASCENDC_TPL_KERNEL_TYPE_SEL接口同时
使用。
若同时使用
KERNEL_TASK_TYPE_DEFAULT(value)接口，本
接口优先级更高。

返回值说明
无。
约束说明
对模板参数定义的取值进行修改或新增后，需要重新编译自定义算子包，不能再继续
使用之前的算子二进制。
4.6.6.2 GET_TPL_TILING_KEY
功能说明
Tiling模板编程时，开发者通过调用此接口自动生成TilingKey。该接口将传入的模板参
数通过定义的位宽，转成二进制，按照顺序组合后转成uint64数值，即TilingKey。
4 API 参考

使用该接口需要包含定义模板参数和模板参数组合的头文件。详细内容请参考Tiling模
板编程。
函数原型
namespace AscendC {
    uint64_t EncodeTilingKey(TilingDeclareParams declareParams,
                             TilingSelectParams selectParamsVec,
                             std::vector<uint64_t> tilingParams);
}
#define GET_TPL_TILING_KEY(...) \
    AscendC::EncodeTilingKey(g_tilingDeclareParams, g_tilingSelectParams, {__VA_ARGS__}) // 
GET_TPL_TILING_KEY通过调用EncodeTilingKey接口生成TilingKey， EncodeTilingKey属于内部关联接口，开发
者无需关注
参数说明
参数
输入/输出
说明
...
输入
可变长参数，模板参数的具体值，传入时需要与定义模
板参数和模板参数组合的头文件中的模板参数顺序保持
一致。

返回值说明
TilingKey数值。
约束说明
无。
调用示例
#include "tiling_key_add_custom.h"
static ge::graphStatus TilingFunc(gert::TilingContext *context)
{
    TilingDataTemplate tiling;
    uint32_t totalLength = context->GetInputShape(0)->GetOriginShape().GetShapeSize();
    ge::DataType dtype_x = context->GetInputDesc(0)->GetDataType();
    ge::DataType dtype_y = context->GetInputDesc(1)->GetDataType();
    ge::DataType dtype_z = context->GetOutputDesc(0)->GetDataType();
    uint32_t D_T_X = static_cast<int>(dtype_x), D_T_Y = static_cast<int>(dtype_y), D_T_Z = 
static_cast<int>(dtype_z), TILE_NUM = 1, IS_SPLIT = 0;
    if (totalLength < MIN_LENGTH_FOR_SPLIT) {
        IS_SPLIT = 0;
        TILE_NUM = 1;
    } else {
        IS_SPLIT = 1;
        TILE_NUM = DEFAULT_TILE_NUM;
    }
    context->SetBlockDim(BLOCK_DIM);
    tiling.set_totalLength(totalLength);
    tiling.SaveToBuffer(context->GetRawTilingData()->GetData(), context->GetRawTilingData()-
>GetCapacity());
    context->GetRawTilingData()->SetDataSize(tiling.GetDataSize());
    const uint64_t tilingKey = GET_TPL_TILING_KEY(D_T_X, D_T_Y, D_T_Z, TILE_NUM, IS_SPLIT);  // 模板参数
tilingkey配置
    context->SetTilingKey(tilingKey);
    size_t *currentWorkspace = context->GetWorkspaceSizes(1);
    currentWorkspace[0] = 0;
4 API 参考

#### 4.6.6.3 ASCENDC_TPL_SEL_PARAM


return ge::GRAPH_SUCCESS;
}
4.6.6.3 ASCENDC_TPL_SEL_PARAM
功能说明
Tiling模板编程时，开发者通过调用此接口自动生成并配置TilingKey。
使用该接口需要包含定义模板参数和模板参数组合的头文件。详细内容请参考Tiling模
板编程。
函数原型
#define ASCENDC_TPL_SEL_PARAM(context, ...)           \
do {                                                  \
    uint64_t key = GET_TPL_TILING_KEY({__VA_ARGS__}); \
    context->SetTilingKey(key);                       \
} while(0)
// context指代TilingFunc(gert::TilingContext *context)中的context
参数说明
参数
输入/输出
说明
context
输入
TilingFunc注册上下文。
...
输入
可变长参数，模板参数的具体值，传入时需要与定义模
板参数和模板参数组合的头文件中的模板参数顺序保持
一致。

返回值说明
无
约束说明
无
调用示例
#include "tiling_key_add_custom.h"
static ge::graphStatus TilingFunc(gert::TilingContext *context)
{
    TilingDataTemplate tiling;
    uint32_t totalLength = context->GetInputShape(0)->GetOriginShape().GetShapeSize();
    ge::DataType dtype_x = context->GetInputDesc(0)->GetDataType();
    ge::DataType dtype_y = context->GetInputDesc(1)->GetDataType();
    ge::DataType dtype_z = context->GetOutputDesc(0)->GetDataType();
    uint32_t D_T_X = static_cast<int>(dtype_x), D_T_Y = static_cast<int>(dtype_y), D_T_Z = 
static_cast<int>(dtype_z), TILE_NUM = 1, IS_SPLIT = 0;
    if (totalLength < MIN_LENGTH_FOR_SPLIT) {
        IS_SPLIT = 0;
        TILE_NUM = 1;
    } else {
        IS_SPLIT = 1;
        TILE_NUM = DEFAULT_TILE_NUM;
    }
4 API 参考

### 4.6.7 Tiling下沉


#### 4.6.7.1 DEVICE_IMPL_OP_OPTILING


context->SetBlockDim(BLOCK_DIM);
    tiling.set_totalLength(totalLength);
    tiling.SaveToBuffer(context->GetRawTilingData()->GetData(), context->GetRawTilingData()-
>GetCapacity());
    context->GetRawTilingData()->SetDataSize(tiling.GetDataSize());
    ASCENDC_TPL_SEL_PARAM(context, D_T_X, D_T_Y, D_T_Z, TILE_NUM, IS_SPLIT);
    size_t *currentWorkspace = context->GetWorkspaceSizes(1);
    currentWorkspace[0] = 0;
    return ge::GRAPH_SUCCESS;
}
4.6.7 Tiling 下沉
4.6.7.1 DEVICE_IMPL_OP_OPTILING
功能说明
在Tiling下沉场景中，该宏定义用于生成Tiling下沉的注册类，再通过调用注册类的成
员函数来注册需要下沉的Tiling函数。
函数原型
namespace optiling {
using SinkTilingFunc = std::function<ge::graphStatus(gert::TilingContext *context)>;
class DeviceOpImplRegisterImpl;
// 开发者仅关注Tiling成员函数
class DeviceOpImplRegister {
public:
  DeviceOpImplRegister(const char *opType);
  ~DeviceOpImplRegister();
  DeviceOpImplRegister(DeviceOpImplRegister &&other) noexcept;
  DeviceOpImplRegister(const DeviceOpImplRegister &other);
  DeviceOpImplRegister &operator=(const DeviceOpImplRegister &) = delete;
  DeviceOpImplRegister &operator=(DeviceOpImplRegister &&) = delete;
  DeviceOpImplRegister &Tiling(SinkTilingFunc func);
// ...
};
}  // namespace optiling
#define DEVICE_IMPL_OP_OPTILING(optype)                                                                      \
  static optiling::DeviceOpImplRegister VAR_UNUSED g_deviceOpImplRegister##optype 
=                                    \
      optiling::DeviceOpImplRegister(#optype)
#endif
参数说明
表4-1016 DEVICE_IMPL_OP_OPTILING 参数说明
参数
输入/输出
说明
optype
输入
需要注册Tiling函数的OpType（算子类型）。

4 API 参考

### 4.6.8 RTC


#### 4.6.8.1 RTC简介


#### 4.6.8.2 aclrtcCompileProg


表4-1017 Tiling 成员函数参数说明
参数
输入/输出
说明
func
输入
需要注册的Tiling函数，该函数接受一个TilingContext
作为输入，以ge::graphStatus为返回值。

返回值说明
无
约束说明
无
调用示例
DEVICE_IMPL_OP_OPTILING(TestOptype).Tiling(TestTilingFunc); // 将Tiling函数以及其OpType注册到Tiling下
沉
4.6.8 RTC
4.6.8.1 RTC 简介
RTC是Ascend C运行时编译库，通过aclrtc接口，在程序运行时，将中间代码动态编译
成目标机器码，提升程序运行性能。开发指导请参考2.3.1.5 RTC。
使用aclrtc接口前需要包含如下头文件：
#include "acl/acl_rt_compile.h"
4.6.8.2 aclrtcCompileProg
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
编译接口，编译指定的程序。
4 API 参考

#### 4.6.8.3 aclrtcCreateProg


函数原型
aclError aclrtcCompileProg(aclrtcProg prog, int numOptions, const char **options)
参数说明
表4-1018 接口参数说明
参数名
输入/输出
描述
prog
输入
运行时编译程序的句柄。
numOption
s
输入
编译选项数量。
options
输入
编译选项数组，保存具体的编译选项（默认添加-std=c
++17）。
支持的编译选项可以参考《毕昇编译器用户指南》。

返回值说明
aclError为int类型变量，详细说明请参考4.6.8.9 RTC错误码。
约束说明
无
调用示例
aclrtcProg prog;
const char *options[] = {"--npu-arch=dav-2201"};
int numOptions = sizeof(options) / sizeof(options[0]);
aclError result = aclrtcCompileProg(prog, numOptions, options);
4.6.8.3 aclrtcCreateProg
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

4 API 参考

功能说明
通过给定的参数，创建编译程序的实例。
函数原型
aclError aclrtcCreateProg(aclrtcProg *prog, const char *src, const char *name, int numHeaders, const char 
**headers, const char **includeNames)
参数说明
表4-1019 接口参数说明
参数名
输入/输出
描述
prog
输出
运行时编译程序的句柄。
src
输入
以字符串形式提供的Ascend C Device侧源代码内容。
name
输入
用户自定义的程序名称，用于标识和区分不同的编译程
序，默认值为"default_program"。
numHeader
s
输入
指定要包含的头文件数量，必须为非负整数。
无需包含头文件或者Ascend C Device侧源代码中已包
含所需头文件时，此参数需设置为0。
headers
输入
一个指向数组的指针，数组中的每个元素都是以'\0'结
尾的字符串，表示头文件的源代码内容。当
numHeaders为0时，此参数可以设置为nullptr。
includeNam
es
输入
一个指向数组的指针，数组中的每个元素都是以'\0'结
尾的字符串，表示头文件的名称。
这些名称必须与源代码中#include指令中包含的头文件
名称完全一致。

返回值说明
aclError为int类型变量，详细说明请参考4.6.8.9 RTC错误码。
约束说明
无
调用示例
aclrtcProg prog;
const char *src = R""""(
#include "kernel_operator.h"
#include "my_const_a.h"
#include "my_const_b.h"
extern "C" __global__ __aicore__ void hello_world(GM_ADDR x)
{
    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIC_ONLY);
    *x = *x + MY_CONST_A + MY_CONST_B;
}
4 API 参考

#### 4.6.8.4 aclrtcDestroyProg


)"""";
const char* headerSrcA = R"(
#ifndef CONST_A_H
#define CONST_A_H
const int MY_CONST_A = 100;
#endif // CONST_A_H
)";
const char* includeNameA = "my_const_a.h";
const char* headerSrcB = R"(
#ifndef CONST_B_H
#define CONST_B_H
const int MY_CONST_B = 50;
#endif // CONST_B_H
)";
const char* includeNameB = "my_const_b.h";
const char* headersArray[] = { headerSrcA, headerSrcB };
const char* includeNameArray[] = { includeNameA, includeNameB };
aclError result = aclrtcCreateProg(&prog, src, "hello_world", 2,  headersArray,  includeNameArray);
4.6.8.4 aclrtcDestroyProg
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
销毁编译程序的实例。
函数原型
aclError aclrtcDestroyProg(aclrtcProg *prog)
参数说明
表4-1020 接口参数说明
参数名
输入/输出
描述
prog
输入
运行时编译程序的句柄。

4 API 参考

#### 4.6.8.5 aclrtcGetBinData


返回值说明
aclError为int类型变量，详细说明请参考4.6.8.9 RTC错误码。
约束说明
无
调用示例
aclrtcProg prog;
aclError result = aclrtcDestroyProg(&prog);
4.6.8.5 aclrtcGetBinData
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
获取编译后的二进制数据。
函数原型
aclError aclrtcGetBinData(aclrtcProg prog, char *binData)
参数说明
表4-1021 接口参数说明
参数名
输入/输出
描述
prog
输入
运行时编译程序的句柄。
binData
输出
编译得到的Device侧二进制数据。

返回值说明
aclError为int类型变量，详细说明请参考4.6.8.9 RTC错误码。
4 API 参考

#### 4.6.8.6 aclrtcGetBinDataSize


约束说明
无
调用示例
aclrtcProg prog;
char binData[32] = "some bin data ...";
aclError result = aclrtcGetBinData(prog, binData);
4.6.8.6 aclrtcGetBinDataSize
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
获取编译的二进制数据大小。用于在aclrtcGetBinData获取二进制数据时分配对应大
小的内存空间。
函数原型
aclError aclrtcGetBinDataSize(aclrtcProg prog, size_t *binDataSizeRet)
参数说明
表4-1022 接口参数说明
参数名
输入/输出
描述
prog
输入
运行时编译程序的句柄。
binDataSize
Ret
输出
编译得到的Device侧二进制数据大小。

返回值说明
aclError为int类型变量，详细说明请参考4.6.8.9 RTC错误码。
4 API 参考

#### 4.6.8.7 aclrtcGetCompileLogSize


约束说明
无
调用示例
aclrtcProg prog;
size_t binDataSizeRet = 0;
aclError result = aclrtcGetBinDataSize(prog, &binDataSizeRet);
4.6.8.7 aclrtcGetCompileLogSize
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
获取编译日志的大小。用于在4.6.8.8 aclrtcGetCompileLog获取日志内容时分配对应
大小的内存空间。
函数原型
aclError aclrtcGetCompileLogSize(aclrtcProg prog, size_t *logSizeRet)
参数说明
表4-1023 接口参数说明
参数名
输入/输出
描述
prog
输入
运行时编译程序的句柄。
logSizeRet
输出
编译日志的长度。

返回值说明
aclError为int类型变量，详细说明请参考4.6.8.9 RTC错误码。
4 API 参考

#### 4.6.8.8 aclrtcGetCompileLog


约束说明
无
调用示例
aclrtcProg prog;
size_t logSize;
aclError result = aclrtcGetCompileLogSize(prog, &logSize);
4.6.8.8 aclrtcGetCompileLog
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
获取编译日志的内容，以字符串形式保存。
函数原型
aclError aclrtcGetCompileLog(aclrtcProg prog, char *log)
参数说明
表4-1024 接口参数说明
参数名
输入/输出
描述
prog
输入
运行时编译程序的句柄。
log
输出
编译日志的内容，以字符串形式保存。

返回值说明
aclError为int类型变量，详细说明请参考4.6.8.9 RTC错误码。
约束说明
无
4 API 参考

#### 4.6.8.9 RTC错误码


### 4.6.9 log


#### 4.6.9.1 ASC_CPU_LOG


调用示例
aclrtcProg prog;
size_t logSize;
aclrtcGetCompileLogSize(prog, &logSize);
char* log = (char*)malloc(logSize);
aclError result = aclrtcGetCompileLog(prog, log);
4.6.8.9 RTC 错误码
表4-1025 aclrtc 接口返回aclError 错误码说明
错误码名称
错误码
值
含义
ACL_SUCCESS
执行成功。
ACL_ERROR_RTC_INVALID_PROG
无效的aclrtcProg (handle)。
ACL_ERROR_RTC_INVALID_INPUT
除prog入参以外的入参错误。
ACL_ERROR_RTC_INVALID_OPTIO
N
编译选项错误。
ACL_ERROR_RTC_COMPILATION
编译报错。
ACL_ERROR_RTC_LINKING
链接报错。
ACL_ERROR_RTC_NO_NAME_EXP
R_AFTER_COMPILATION
编译后没有函数名。
ACL_ERROR_RTC_NO_LOWERED_
NAMES_BEFORE_COMPILATION
编译后核函数名无法转换成
Mangling名称。
ACL_ERROR_RTC_NAME_EXPR_N
OT_VALID
传入无效的核函数名。
ACL_ERROR_RTC_NAME_EXPR_N
OT_VALID
创建aclrtcProg (handle) 失败。
ACL_ERROR_RTC_OUT_OF_MEM
ORY
内存不足。
ACL_ERROR_RTC_FAILURE
RTC内部错误。

4.6.9 log
4.6.9.1 ASC_CPU_LOG
产品支持情况
产品
是否支持
Atlas A3 训练系列产品/Atlas A3 推理系列产品
√
4 API 参考

产品
是否支持
Atlas A2 训练系列产品/Atlas A2 推理系列产品
√
Atlas 200I/500 A2 推理产品
√
Atlas 推理系列产品AI Core
√
Atlas 推理系列产品Vector Core
x
Atlas 训练系列产品
√

功能说明
提供Host侧打印Log的功能。开发者可以在算子的TilingFunc代码中使用
ASC_CPU_LOG_XXX接口来输出相关内容。一般情况下，开发者也可以选择使用printf
等Host侧通用的打印方式进行调试。然而，在Tiling下沉场景中，由于Tiling函数运行
在AI CPU上，必须使用本接口进行打印。
●
非Tiling下沉场景，日志输出到plog中。比如，debug级别的日志输出到/root/
ascend/log/debug/plog中，日志级别通过环境变量
ASCEND_GLOBAL_LOG_LEVEL控制。会打印日志级别、时间戳、日志所在代码行
和日志所在函数名。
●
Tiling下沉场景，日志不会输出到plog中，而是需要落盘并进行解析。算子运行之
前需要开启Dump功能，使得日志Dump功能生效。如何开启Dump功能依赖于具
体的网络运行方式。以TorchAir图模式为例，需要配置enable_dump、
dump_path、dump_mode等Dump参数。详细说明可参考《PyTorch图模式使用
指南(TorchAir)》中的“max-autotune模式功能 > 算子输入输出dump功能（图
模式）”章节。示例如下：
import torch_npu, torchair
config = torchair.CompilerConfig()
# data dump开关：[必选]
config.dump_config.enable_dump = True
# dump类型：[可选]，all代表dump所有数据
config.dump_config.dump_mode = "all"
# dump路径：[可选]，缺省为当前目录
config.dump_config.dump_path = '/home/dump'
...
算子运行完成后，在Dump数据存放路径下会有日志Dump文件生成，文件名命名
规则格式为{op_type}.{op_name}.{taskid}.{stream_id}.{timestamp}，其中
{op_type}表示算子类型，{op_name}表示算子名称，{taskid}表示调用算子计算
接口的taskId，{stream_id}表示算子具体执行的流Id，{timestamp}表示时间戳。
需要包含的头文件
#include "utils/log/asc_cpu_log.h"
函数原型
#define ASC_CPU_LOG_ERROR(format, ...)
#define ASC_CPU_LOG_INFO(format, ...)
#define ASC_CPU_LOG_WARNING(format, ...)
#define ASC_CPU_LOG_DEBUG(format, ...)
4 API 参考

参数说明
表4-1026 参数说明
参数名
输入/
输出
描述
format
输入
格式控制字符串，包含两种类型：普通字符和转换说明。
●普通字符将直接输出。
●转换说明用于控制参数的格式化输出。每个转换说明以
百分号（%）开始，后跟类型说明符，用于指定输出数
据的类型。支持的数据类型和C/C++规范保持一致。
...
输入
附加参数，数量和类型可变的参数列表。其数量和类型需
与格式控制字符串中的%标签数量和类型匹配。每个参数将
替换格式字符串中的相应%标签，以实现预期的输出效果。

返回值说明
无
约束说明
Tiling下沉场景下，若使用旧版本CANN包（不支持ASC_CPU_LOG接口）生成的自定
义算子工程，需特别注意兼容性问题，此时调用该接口无法输出日志。您可以通过查
看自定义算子工程下cmake/device_task.cmake中有无DEVICE_OP_LOG_BY_DUMP字
段来确认当前工程是否支持日志Dump功能，如果未找到该字段，则需要重新生成自定
义算子工程。
调用示例
#include "utils/log/asc_cpu_log.h"
namespace optiling {
static ge::graphStatus TilingFunc(gert::TilingContext *context)
{
    TilingData tiling;
    uint32_t totalLength = context->GetInputShape(0)->GetOriginShape().GetShapeSize();
    ...
    ASC_CPU_LOG_ERROR("I am ERROR log: %d\n", 0x123);
    ASC_CPU_LOG_INFO("I am INFO log: %d\n", 0x123);
    ASC_CPU_LOG_WARNING("I am WARNING log: %d\n", 0x123);
    ASC_CPU_LOG_DEBUG("I am DEBUG log: %d\n", 0x123);
    ...
}
} // namespace optiling
非Tiling下沉场景，打印会输出至xxxxxxx_2025xxxxxxxxxxxxx.log中，结果示例如下：
[ERROR] ASCENDCKERNEL(xxx,execute_add_op):2025-xx-xx-xx:xx:xx.xxx.xxx [/xxx/xxx.cpp:xx][TilingFunc] I 
am ERROR log: 291
[INFO] ASCENDCKERNEL(xxx,execute_add_op):2025-xx-xx-xx:xx:xx.xxx.xxx [/xxx/xxx.cpp:xx][TilingFunc] I 
am INFO log: 291
[WARNING] ASCENDCKERNEL(xxx,execute_add_op):2025-xx-xx-xx:xx:xx.xxx.xxx [/xxx/xxx.cpp:xx]
[TilingFunc] I am WARNING log: 291
[DEBUG] ASCENDCKERNEL(xxx,execute_add_op):2025-xx-xx-xx:xx:xx.xxx.xxx [/xxx/xxx.cpp:xx][TilingFunc] I 
am DEBUG log: 291
4 API 参考