---
source: CANN社区版 8.5.0 Ascend C算子开发指南 01.pdf
section: 3.6 SIMD算子性能优化
pages: 460-525
---

## 3.6 SIMD算子性能优化


图3-78 op_summary_*.csv 示例
上图示例中为某款AI处理器上获取的数据，通过硬件平台可以查看该AI处理器有
48个Vector核，Mul算子是一个纯Vector算子，但是有些场景没有用满所有Vector
核（Block Dim < 48），造成算力浪费。那么下一步的主要优化方向为Tiling优
化。
●
方法三：通过仿真流水图分析流水情况
图3-79 仿真流水图示例
上图示例中为某款AI处理器上获取的数据，可以看到Vector核的相关流水（vec0
的MTE2、MTE3，vec1的MTE2、MTE3等）有规律性的断流现象。可以结合算子
逻辑分析，是否存在数据依赖等因素导致断流。那么下一步的主要优化方向为流
水优化，其次结合Tiling优化和内存优化等手段进一步提升Vector流水利用率。
●
方法四：通过上板Profiling查看头开销
头开销是算子执行计算前产生的时延，包含核启动、核取址TLB MISS、同地址访
问（由于硬件限制，多核同时访问相同内存地址冲突带来额外的时延）以及变量
资源初始化带来的时延。以Atlas A2 训练系列产品/Atlas A2 推理系列产品为例，
满核头开销约为20~21微秒。对于推理领域等本身延迟为微秒级别的算子，头开
销是一个值得优化的对象。
通过上板Profiling数据（空Kernel时的TaskDuration数据）可以看到每个核的启
动开销耗时，继而通过使用恰当的核数和算子Kernel Type等方法来不断的实践，
尝试找到最优的配置，具体优化方向可以参考3.6.3 头尾开销优化。
3.6 SIMD 算子性能优化

### 3.6.1 优化建议总览表


3.6.1 优化建议总览表
表3-13 性能优化建议总览表
分类
分类描述
优化建议
Tiling
策略
提供Tiling相关的优化建议，便于
开发者选择合适的Tiling切分策
略。
核间负载均衡
头尾开
销优化
提供降低算子头尾开销（算子执行
计算前后产生的时延）的优化建
议。
设置合适的核数和算子Kernel类型
限制TilingData结构大小
避免TPipe在对象内创建和初始化
流水编
排
通过任务并行化、异步调度等方
法，提升硬件资源利用率，实现更
高的吞吐率。
使能DoubleBuffer
使能Iterate或IterateAll异步接口避
免AIC/AIV同步依赖
内存访
问
通过控制搬运的数据块大小和GM
地址等来实现搬运效率的最大化；
通过Buffer的共享与复用、数据压
缩精简、使用专用存储空间、访存
调度优化等方法来减少内存占用，
提升计算效率。
尽量一次搬运较大的数据块
GM地址尽量512B对齐
高效的使用搬运API
避免同地址访问
设置合理的L2 CacheMode
算子与高阶API共享临时Buffer
纯搬运类算子VECIN和VECOUT建
议复用
通过缩减Tensor ShapeInfo维度，
优化栈空间
避免Unified Buffer的bank冲突
L2 Cache切分
矢量计
算
矢量计算相关优化建议。
通过Unified Buffer融合实现连续
vector计算
Vector算子灵活运用Counter模式
选择低延迟指令，优化归约操作性
能
矩阵计
算
矩阵计算相关优化建议。
通过BT Buffer实现高效的bias计算
通过FP Buffer存放量化参数实现高
效随路量化
通过L0C Buffer数据暂存实现高效
的矩阵乘结果累加

### 3.6.2 Tiling策略


#### 3.6.2.1 核间负载均衡


分类
分类描述
优化建议
较小矩阵长驻L1 Buffer，仅分次搬
运较大矩阵
Matmul使能AtomicAdd选项

3.6.2 Tiling 策略
3.6.2.1 核间负载均衡
【优先级】：中
【描述】AI处理器的物理核数是固定的，当L2 Cache切分之后，可能发生部分核有计
算拖尾的情况，即每次所有核计算量除以每个核处理的数据量不能被核数整除，导致
最后需要部分尾核来计算尾块数据。而在尾核计算时，部分核始终处于空闲状态，从
而使得算子的整体性能变差。如图1，假设总的数据量为TotalSize，L2 Cache切分之后
分为两份TotalSize / 2，每个核每次的计算量为TotalSize / 2 / 25，即需要25个核进行
处理，由于AI处理器的核数为20，因此每次计算时，1到5核的每个核需要多算一份数
据，导致发生拖尾的情况。
【反例】
图3-80 计算拖尾示意图
【正例】
针对上述切分策略，调整拖尾核的位置后可以达到全局负载最优，如图2所示。完成所
有计算时，1到10核多一次数据块的计算，可以实现全局负载最优。
图3-81 核间负载均衡示意图

### 3.6.3 头尾开销优化


#### 3.6.3.1 设置合适的核数和算子Kernel类型


3.6.3 头尾开销优化
3.6.3.1 设置合适的核数和算子Kernel 类型
在算子执行过程中，可能会因为以下几个原因产生额外的启动开销或者头开销：
1.
核启动：每个核在启动时需要进行初始化操作，加载必要的配置和资源。
2.
核取址TLB MISS：当核在访问内存时，如果Translation Lookaside Buffer
（TLB）中没有对应的页表项，就需要从内存中加载页表项，这会导致额外的延
迟。
3.
同地址访问冲突：由于硬件限制，多个核同时访问相同的内存地址时可能会发生
冲突，导致额外的时延。
4.
变量资源初始化：在算子执行前，需要初始化一些变量和资源，这也可能带来额
外的性能开销。
头开销会随着使用的核数增加而增加。下图展示了这部分头开销随启动核数的变化情
况。
图3-82 头开销随启动核数的变化
对于整体耗时在微秒级别且单核计算量耗时较少的算子，可以通过减少启动核数并增
加单核计算量的方式来获得性能提升。这种优化方式的本质是在头开销耗时和单核计

#### 3.6.3.2 限制TilingData结构大小


算量耗时之间进行权衡。为了达到最佳性能，开发者需要通过实践尝试，找到最合适
的核数设置。
●
对于自定义算子工程，可以在TilingFunc（算子工程提供的在Host侧计算Tiling的
默认函数）中通过SetBlockDim接口来设置算子使用的核数，具体设置方法请参考
SetBlockDim；对于Kernel直调工程，可以在<<<>>>调用时指定算子使用的核
数。
●
此外，算子的Kernel类型也会影响算子启动的核数。以纯Vector算子为例，如果
以混合启动的方式执行该算子，调度器会同时启动Vector核和Cube核。然而，此
时Cube核并没有实际的计算指令，但仍会产生核启动和核初始化的头开销。因
此，建议设置合适的Kernel类型以最小化头开销。
通常，算子工程会通过算子使用的指令自动识别算子类型，但该功能无法区分AIC
和AIV的配比，默认按照AIV:AIC为1:2的配比下发任务。此外，自动识别功能可能
失效，因为其依赖于编译优化的结果。所以推荐用户手动设置算子的Kernel类
型。具体设置方法请参考设置Kernel类型。
3.6.3.2 限制TilingData 结构大小
【优先级】中
【描述】TilingData结构是Tiling切分信息的载体，当Host侧按照Tiling切分策略计算
完Tiling后，算子会以入参的方式将Tiling切分信息从Host侧传递到Device侧，此时
Tiling信息存放在GM上。调用GET_TILING_DATA宏后，会将Tiling信息从GM拷贝到AI
处理器的栈空间上，期间会有拷贝开销，由于GM访问效率较低，同时考虑到栈空间限
制，需要限制TilingData结构大小。拷贝耗时为us级别，在小shape的场景下，进行此
类优化收益会更加明显。
限制TilingData结构大小，可以从以下方面考虑：
●
减少不必要的TilingData结构变量；
●
根据Tiling的数据范围选择合适的变量类型；
●
合理排布TilingData结构；
●
TilingData整体结构要求8字节补齐。
【反例】
●
如下的示例中存在TilingData结构变量冗余的情况：BlockDim信息已经通过
SetBlockDim接口进行设置，可以在Kernel侧调用GetBlockNum接口获取，无需
通过TilingData结构传递。
●
此外，变量的数据类型也不合理：formerNum和tailNum分别为计算整块数据的
核数和计算尾块数据的核数，不会超过BLOCK_DIM的值，使用uint8_t类型即可；
formerLength等变量根据其计算逻辑，不会超出uint32_t的范围，使用uint32_t类
型即可。
// Tiling结构体定义
BEGIN_TILING_DATA_DEF(TilingDataUnalign)
  TILING_DATA_FIELD_DEF(uint64_t, blockDim);
  TILING_DATA_FIELD_DEF(uint64_t, formerNum);
  TILING_DATA_FIELD_DEF(uint64_t, tailNum);
  TILING_DATA_FIELD_DEF(uint64_t, formerLength);
  TILING_DATA_FIELD_DEF(uint64_t, tailLength);
  TILING_DATA_FIELD_DEF(uint64_t, alignNum);
END_TILING_DATA_DEF;
// Host侧Tiling函数计算Tiling结构信息
constexpr uint32_t BLOCK_DIM = 8;
constexpr uint32_t SIZE_OF_HALF = 2;
constexpr uint32_t BLOCK_SIZE = 32;

#### 3.6.3.3 避免TPipe在对象内创建和初始化


constexpr uint32_t ALIGN_NUM = BLOCK_SIZE / SIZE_OF_HALF;
static ge::graphStatus TilingFunc(gert::TilingContext *context)
{
    TilingDataUnalign tiling;
    uint32_t totalLength = context->GetInputTensor(0)->GetShapeSize();
    // BlockDim信息已经通过SetBlockDim接口进行设置
    context->SetBlockDim(BLOCK_DIM);
    uint32_t totalLengthAligned = ((totalLength + ALIGN_NUM - 1) / ALIGN_NUM) * ALIGN_NUM;
    // formerNum、tailNum保证不超过0-BLOCK_DIM数据范围
    uint32_t formerNum = (totalLengthAligned / ALIGN_NUM) % BLOCK_DIM;
    uint32_t tailNum = BLOCK_DIM - formerNum;
    // formerLength等变量根据其计算逻辑，不会超出uint32_t的范围   
    uint32_t formerLength = ((totalLengthAligned / BLOCK_DIM + ALIGN_NUM - 1) / ALIGN_NUM) * 
ALIGN_NUM;
    uint32_t tailLength = (totalLengthAligned / BLOCK_DIM / ALIGN_NUM) * ALIGN_NUM;
    ...
}
【正例】
Tiling变量无冗余，变量数据类型最小化。
BEGIN_TILING_DATA_DEF(TilingDataUnalign)
  TILING_DATA_FIELD_DEF(uint8_t, formerNum);
  TILING_DATA_FIELD_DEF(uint8_t, tailNum); 
  TILING_DATA_FIELD_DEF(uint32_t, formerLength);
  TILING_DATA_FIELD_DEF(uint32_t, tailLength);
  TILING_DATA_FIELD_DEF(uint32_t, alignNum);
END_TILING_DATA_DEF;
【反例】
如下的示例中TilingData结构不合理：由于AI处理器访存需要8字节对齐，在用户定义
TilingData结构后，Ascend C工程框架会按照8字节对齐的方式对字节进行补齐，并保
证整体TilingData结构满足8字节对齐要求。如下TilingData结构formerNum和
tailNum变量都会补充3个字节，整体TilingData结构会因为8字节对齐再补充4个字
节，该TilingData结构共计补充10个字节。
BEGIN_TILING_DATA_DEF(TilingDataUnalign)
  TILING_DATA_FIELD_DEF(uint8_t, formerNum); // 需补充3个字节，使得formerLength变量访问无误
  TILING_DATA_FIELD_DEF(uint32_t, formerLength);
  TILING_DATA_FIELD_DEF(uint8_t, tailNum); // 需补充3个字节，使得tailLength变量访问无误
  TILING_DATA_FIELD_DEF(uint32_t, tailLength);
  TILING_DATA_FIELD_DEF(uint32_t, alignNum);// 需补充4个字节，使得下个TilingData结构访问无误
END_TILING_DATA_DEF;
【正例】
如下的示例中，对Tiling参数的排布进行了调整，字节排布合理，只需要补充2个字
节，达到了减小TilingData结构的目的。
BEGIN_TILING_DATA_DEF(TilingDataUnalign)
  TILING_DATA_FIELD_DEF(uint8_t, formerNum);
  TILING_DATA_FIELD_DEF(uint8_t, tailNum); // 需补充2个字节，使得formerLength变量访问无误
  TILING_DATA_FIELD_DEF(uint32_t, formerLength);
  TILING_DATA_FIELD_DEF(uint32_t, tailLength);
  TILING_DATA_FIELD_DEF(uint32_t, alignNum);
END_TILING_DATA_DEF;
3.6.3.3 避免TPipe 在对象内创建和初始化
【优先级】中
【编译器背景知识】创建类对象时，会分配内存空间，用于存储类中的相关成员变量
或函数。当类中变量需要参与计算时，变量值从内存被加载到寄存器，计算完成后，
变量从寄存器存储回内存。Scalar常量折叠和常量传播是编译器编译时的优化方式，优

化前编译器会判断变量是否只初始化过一次或只赋值过一次，若满足此编译优化的前
提条件，变量值将会尽量驻留在寄存器中，从而在后续使用变量时，将减少读取内存
的操作，提升运行性能。
【描述】TPipe是用来管理全局内存和同步的框架，用户可以调用TPipe的接口，为
TQue/TBuf进行内存分配。在编写Ascend C算子过程中，经常用一个类存放计算所需
的相关变量，这里称类名为KernelExample。当TPipe对象在KernelExample类的实现
中定义并初始化时，TPipe对象的内存空间在整个KernelExample对象的内存空间之
中；需要注意的是，创建TPipe对象时，对象初始化会设置全局变量的TPipe指针，这
导致KernelExample对象的内存有被外部污染的风险，此时编译器的编译优化将采取保
守策略，不会对KernelExample对象中的Scalar变量进行常量折叠和常量传播。因此，
在任何场景下，我们都建议将TPipe对象创建于KernelExample类外部，使得TPipe对象
的内存空间独立于KernelExample类对象的内存空间，触发编译器对KernelExample类
内Scalar的编译优化，减少算子Scalar指令耗时。
【反例】
代码中TPipe对象由KernelExample类内部创建并初始化，影响编译器Scalar折叠优
化，在NPU侧导致Scalar不必要的增加。
template <typename ComputeT> class KernelExample {
 public:
     __aicore__ inline KernelExample() {}
     __aicore__ inline void Init(...)
     {
         ...
         pipe.InitBuffer(xxxBuf, BUFFER_NUM, xxxSize);
         ...
     }
 private:
     ...
     TPipe pipe;
     ...
 };
 extern "C" __global__ __aicore__ void example_kernel(...)
 {
     ...
     KernelExample<float> op;
     op.Init(...);
     ...
 }
【正例】
改为由Kernel入口函数创建TPipe对象，在KernelExample类中保存TPipe指针使用。
template <typename ComputeT> class KernelExample {
 public:
     __aicore__ inline KernelExample() {}
     __aicore__ inline void Init(..., TPipe* pipeIn)
     {
         ...
         pipe = pipeIn;
         pipe->InitBuffer(xxxBuf, BUFFER_NUM, xxxSize);
         ...
     }
 private:
     ...
     TPipe* pipe;
     ...
 };

 extern "C" __global__ __aicore__ void example_kernel(...)
 {
     ...
     TPipe pipe;
     KernelExample<float> op;
     op.Init(..., &pipe);
     ...
 }
【性能对比】
图3-83 aiv_scalar_time 优化前后对比
图3-84 aiv_scalar_ratio 优化前后对比
通过性能数据对比可以看出，Scalar优化效果显著，平均时间从281us减少到236us，
下降17%；平均scalar_time时延占比从21%下降到17%。因此在Scalar bound（达到
上限）的场景下可以使用此优化措施。

### 3.6.4 流水编排


#### 3.6.4.1 使能DoubleBuffer


3.6.4 流水编排
3.6.4.1 使能DoubleBuffer
【优先级】中
【描述】执行于AI Core上的指令队列主要包括如下几类，Vector指令队列（V）、
Cube指令队列（M）、Scalar指令队列（S）和搬运指令队列（MTE1/MTE2/
MTE3）。不同指令队列间的相互独立性和可并行执行特性，是DoubleBuffer优化机制
的基石。
以纯Vector计算为例，矢量计算前后的CopyIn、CopyOut过程使用搬运指令队列
（MTE2/MTE3），Compute过程使用Vector指令队列（V），不同指令队列可并行执
行，意味着CopyIn、CopyOut过程和Compute过程是可以并行的。如图3-85所示，考
虑一个完整的数据搬运和计算过程，CopyIn过程将数据从Global Memory搬运到Local
Memory，Vector计算单元完成Compute计算后，经过CopyOut过程将计算结果搬回
Global Memory。
图3-85 数据搬运与Vector 计算过程
图3-86 未使能DoubleBuffer 的流水图
在此过程中，数据搬运与Vector计算串行执行，Vector计算单元不可避免存在资源闲置
问题，假设CopyIn、Compute、CopyOut三阶段分别耗时相同均为t，则Vector的利用
率仅为1/3，等待时间过长，Vector利用率严重不足。
为减少Vector等待时间，使能DoubleBuffer机制将待处理的数据一分为二，例如
Tensor1、Tensor2。如图3-87所示，当Vector单元对Tensor1中数据进行Compute计算
时，Tensor2数据流可以执行CopyIn的过程；而当Vector切换到计算Tensor2时，
Tensor1数据流可以执行CopyOut的过程。由此，数据的进出搬运和Vector计算实现并
行执行，Vector闲置问题得以有效缓解。

总体来说，DoubleBuffer是基于MTE指令队列与Vector指令队列的独立性和可并行
性，通过将数据搬运与Vector计算并行执行以隐藏大部分的数据搬运时间，并降低
Vector指令的等待时间，最终提高Vector单元的利用效率。通过为队列申请内存时设置
内存块的个数为2，使能DoubleBuffer，实现数据并行，简单代码示例如下：
pipe.InitBuffer(inQueueX, 2, 256);
图3-87 DoubleBuffer 机制
图3-88 使能DoubleBuffer 的流水图
需要注意：
多数情况下，采用DoubleBuffer能有效提升Vector的利用率，缩减算子执行时间。然
而，DoubleBuffer机制缓解Vector闲置问题，并不代表它总能带来明显的整体性能提
升。例如：
●
当数据搬运时间较短，而Vector计算时间较长时，由于数据搬运在整个计算过程
中的时间占比较低，DoubleBuffer机制带来的性能收益会偏小。
●
当原始数据较小且Vector可一次性完成所有数据量的计算时，强行使用
DoubleBuffer会降低Vector计算资源的利用率，最终效果可能适得其反。
因此，DoubleBuffer的使用需综合考虑Vector算力、数据量大小、搬运与计算时间占
比等多种因素。
【反例】
__aicore__ inline void Init(__gm__ uint8_t* src0Gm, __gm__ uint8_t* src1Gm, __gm__ uint8_t* dstGm)
{
    src0Global.SetGlobalBuffer((__gm__ half*)src0Gm);
    src1Global.SetGlobalBuffer((__gm__ half*)src1Gm);
    dstGlobal.SetGlobalBuffer((__gm__ half*)dstGm);
    // 不使能DoubleBuffer,占用的物理空间是1 * sizeSrc0 * sizeof(half)
    // 3个InitBuffer执行后总空间为1 * (sizeSrc0 * sizeof(half) + sizeSrc1 * sizeof(half) + sizeDst0 * 
sizeof(half)) 
    pipe.InitBuffer(inQueueSrc0, 1, sizeSrc0 * sizeof(half));
    pipe.InitBuffer(inQueueSrc1, 1, sizeSrc1 * sizeof(half));
    pipe.InitBuffer(outQueueDst, 1, sizeDst0 * sizeof(half));
    }
__aicore__ inline void Process()
{
    // 需要round*2次循环才能处理完数据

#### 3.6.4.2 使能Iterate或IterateAll异步接口避免AIC/AIV同步依赖


for (uint32_t index = 0; index < round * 2; ++index) {
        CopyIn(index);
        Compute();
        CopyOut(index);
    }
}
【正例】
__aicore__ inline void Init(__gm__ uint8_t* src0Gm, __gm__ uint8_t* src1Gm, __gm__ uint8_t* dstGm)
{
    src0Global.SetGlobalBuffer((__gm__ half*)src0Gm);
    src1Global.SetGlobalBuffer((__gm__ half*)src1Gm);
    dstGlobal.SetGlobalBuffer((__gm__ half*)dstGm);
    // InitBuffer中使用2表示使能DoubleBuffer,占用的物理空间是2 * sizeSrc0 * sizeof(half)
    // 3个InitBuffer执行后总空间为2 * (sizeSrc0 * sizeof(half) + sizeSrc1 * sizeof(half) + sizeDst0 * 
sizeof(half)) 
    pipe.InitBuffer(inQueueSrc0, 2, sizeSrc0 * sizeof(half));
    pipe.InitBuffer(inQueueSrc1, 2, sizeSrc1 * sizeof(half));
    pipe.InitBuffer(outQueueDst, 2, sizeDst0 * sizeof(half));
    }
__aicore__ inline void Process()
{
    // 开启DoubleBuffer的前提是循环次数 >= 2
    for (uint32_t index = 0; index < round; ++index) {
        CopyIn(index);
        Compute();
        CopyOut(index);
    }
}
3.6.4.2 使能Iterate 或IterateAll 异步接口避免AIC/AIV 同步依赖
【优先级】高
【描述】在MIX场景，即AIC（AI Cube核）和AIV（AI Vector核）混合编程中，调用
Matmul Iterate或者IterateAll时，AIV发送消息到AIC启动Matmul计算。若通过
Iterate<true>同步方式，如图1 同步方式消息发送示意图，每次调用都会触发一次消
息发送，而通过Iterate<false>异步方式，如图2 异步方式消息发送示意图，仅第一次
需要发送消息，后续无需发送消息，从而减少Cube与Vector核间交互，减少核间通信
开销。因此，MIX场景推荐使用Iterate<false>或者IterateAll<false>异步接口（注意：
使用异步接口时需要设置Workspace）。
图3-89 同步方式消息发送示意图
图3-90 异步方式消息发送示意图

### 3.6.5 内存访问


#### 3.6.5.1 尽量一次搬运较大的数据块


【反例】
MIX场景使用Iterate接口的同步方式。
TQueBind<TPosition::CO2, TPosition::VECIN>  qVecIn;
TQueBind<TPosition::VECIN, TPosition::VECOUT>  qVecOut;
mm.SetTensorA(gmA);
mm.SetTensorB(gmB);
int16_t scalar = 2;
while(mm.template Iterate()){
    auto cInUB = qVecIn.AllocTensor<float>();
    mm.GetTensorC(cInUB);
    qVecIn.EnQue(cInUB);
    cInUB = qVecIn.DeQue<float>();
    auto cOutUB = qVecOut.AllocTensor<float>();
    Muls(cOutUB, cInUB, scalar, baseM*baseN);
    qVecIn.FreeTensor(cInUB);
    ...
}
【正例】
MIX场景使用Iterate接口的异步方式。
TQueBind<TPosition::CO2, TPosition::VECIN>  qVecIn;
TQueBind<TPosition::VECIN, TPosition::VECOUT>  qVecOut;
mm.SetTensorA(gmA);
mm.SetTensorB(gmB);
mm.SetWorkspace(workspace, size);//其中，workspace为临时空间的物理地址，size为
singleCoreM*singleCoreN大小的矩阵C占用的内存大小：singleCoreM*singleCoreN*sizeof(float)
int16_t scalar = 2;
while(mm.template Iterate<false>()){
    auto cInUB = qVecIn.AllocTensor<float>();
    mm.GetTensorC(cInUB);
    qVecIn.EnQue(cInUB);
    cInUB = qVecIn.DeQue<float>();
    auto cOutUB = qVecOut.AllocTensor<float>();
    Muls(cOutUB, cInUB, scalar, baseM*baseN);
    qVecIn.FreeTensor(cInUB);
    ...
}
3.6.5 内存访问
3.6.5.1 尽量一次搬运较大的数据块
【优先级】高
【描述】搬运不同大小的数据块时，对带宽的利用率（有效带宽/理论带宽）不一样。
根据实测经验，单次搬运数据长度16KB以上时，通常能较好地发挥出带宽的最佳性
能。因此对于单次搬运，应考虑尽可能的搬运较大的数据块。下图展示了某款AI处理
器上实测的不同搬运数据量下带宽的变化图。
说明
测试数据与处理器型号相关，且实际测试时可能会存在略微抖动，具体带宽数值并不一定和下文
的测试数据严格一致。

#### 3.6.5.2 GM地址尽量512B对齐


图3-91 UB->GM 方向不同单次搬运数据量下实际占用带宽的变化
图3-92 GM->UB 方向不同单次搬运数据量下实际占用带宽的变化
3.6.5.2 GM 地址尽量512B 对齐
【优先级】高
【描述】由于AI处理器内部设计约束，从GM向Local Memory搬运数据时，保证GM地
址512B对齐可以最有效的发挥出带宽的效率。如下图示例，展示了在512B对齐以及
32B对齐情况下单核的带宽效率：搬运同等数据量，带宽差距最大的情况，32B对齐场
景只能达到512B对齐场景的70%。

说明
●
本性能优化手段仅针对Atlas A2 训练系列产品/Atlas A2 推理系列产品生效。
●
测试数据与处理器型号相关，且实际测试时可能会存在略微抖动，具体带宽数值并不一定和
下文的测试数据严格一致。
图3-93 GM->UB 方向512B 对齐和32B 对齐实测带宽的差异对比

#### 3.6.5.3 高效的使用搬运API


图3-94 UB->GM 方向512B 对齐和32B 对齐实测带宽的差异对比
3.6.5.3 高效的使用搬运API
【优先级】高
【描述】在使用搬运API时，应该尽可能地通过配置搬运控制参数实现连续搬运或者固
定间隔搬运，避免使用for循环，二者效率差距极大。如下图示例，图片的每一行为
16KB，需要从每一行中搬运前2KB，针对这种场景，使用for循环遍历每行，每次仅能
搬运2KB。若直接配置DataCopyParams参数（包含srcStride/dstStride/blockLen/
blockCount），则可以达到一次搬完的效果，每次搬运32KB；参考3.6.5.1 尽量一次
搬运较大的数据块章节介绍的搬运数据量和实际带宽的关系，建议一次搬完。

#### 3.6.5.4 避免同地址访问


图3-95 待搬运数据排布
【反例】
// 搬运数据存在间隔，从GM上每行16KB中搬运2KB数据, 共16行
LocalTensor<float> tensorIn;
GlobalTensor<float> tensorGM;
...
constexpr int32_t copyWidth = 2 * 1024 / sizeof(float);
constexpr int32_t imgWidth = 16 * 1024 / sizeof(float);
constexpr int32_t imgHeight = 16;
// 使用for循环，每次只能搬运2K，重复16次
for (int i = 0; i < imgHeight; i++) {
    DataCopy(tensorIn[i * copyWidth], tensorGM[i * imgWidth], copyWidth);
}
【正例】
LocalTensor<float> tensorIn;
GlobalTensor<float> tensorGM;
...
constexpr int32_t copyWidth = 2 * 1024 / sizeof(float);
constexpr int32_t imgWidth = 16 * 1024 / sizeof(float);
constexpr int32_t imgHeight = 16;
// 通过DataCopy包含DataCopyParams的接口一次搬完
DataCopyParams copyParams;
copyParams.blockCount = imgHeight;
copyParams.blockLen = copyWidth / 8; // 搬运的单位为DataBlock(32Byte)，每个DataBlock内有8个float
copyParams.srcStride = (imgWidth  - copyWidth) / 8; // 表示两次搬运src之间的间隔，单位为DataBlock
copyParams.dstStride = 0; // 连续写，两次搬运之间dst的间隔为0，单位为DataBlock
DataCopy(tensorGM, tensorIn, copyParams);
3.6.5.4 避免同地址访问
【优先级】高
说明
该性能优化指导适用于如下产品型号：
●
Atlas A3 训练系列产品/Atlas A3 推理系列产品
●
Atlas A2 训练系列产品/Atlas A2 推理系列产品
【描述】MTE2、MTE3、Scalar等单元访问Global Memory数据时，其地址请求会按
照512字节粒度对齐后进行处理。当同时访问Global Memory的数据，且地址处于连续

的512字节范围内时，由于数据一致性的原因，多个请求会被串行处理，进而影响数据
搬运效率。
当前算子执行机制保证用户Kernel入参（包括Workspace/Tiling）的地址512字节对
齐，因此开发者只需要根据地址的偏移量即可判断两个地址是否会落入连续的512字节
范围内。
如下图所示，AI Core内的各个核对Global Memory的数据同时发出读写请求，尽管
addr0~addr5是多个不同的地址，但因为落在连续的512字节范围内，被视为同一个地
址请求，此时这几个数据请求会被串行处理，数据访问效率会降低。同地址访问的影
响受同时访问的核数影响，同地址访问的核数越多时，串行导致的性能劣化越严重。
避免同地址访问的方法主要有以下两种：调整数据访问顺序和修改切分策略。下文介
绍配套的样例请参考避免同地址访问样例。
调整数据访问顺序
以一个形状为 (8192, 128) 的float类型输入进行Adds计算为例。
为了体现同地址冲突的影响，上述场景设计中每一行的数据大小为512字节（128个
float），每个核每一轮计算处理512 * 8字节的数据，并进行全核同步（实际场景中并
不需要），每一轮计算都需要等待所有核完成当前数据块的计算后，再进行下一轮。
实现
方案
原始实现
优化实现
实现
方法
使用16个核参与计算，按列方向进
行切分，每个核总计算数据量为
8192 * 8；单核执行循环16次，每次
计算的数据量为512 * 8；每个核的
循环顺序如下图所示，列方向0~15
表示每个核的数据块执行顺序。
由于多个核同时访问同一行数据
（512字节），导致同地址冲突的发
生。
使用16个核参与计算，按列方向进行
切分，每个核总计算数据量为8192 *
8；单核执行循环16次，每次计算的
数据量为512 * 8；每个核的循环顺序
如下图所示，列方向0~15表示每个核
的数据块执行顺序。
由于每个核每一轮处理的地址在不同
行，不会同时访问连续的512字节，
所以不会导致同地址访问冲突。

实现
方案
原始实现
优化实现
示意
图
示例
代码
for (int32_t i = 0; i < tiling->loopOneCore; i+
+) {
    AscendC::SyncAll();
    CopyIn(i);
    Compute();
    AscendC::SyncAll();
    CopyOut(i);
}
for (int32_t i = 0; i < tiling->loopOneCore; i++) 
{
    int32_t newProgress = (i + 
AscendC::GetBlockIdx()) % tiling-
>loopOneCore;
    AscendC::SyncAll();
    CopyIn(newProgress);
    Compute();
    AscendC::SyncAll();
    CopyOut(newProgress);
}

修改切分策略
仍以一个形状为 (8192, 128) 的float类型输入进行Adds计算为例。
为了体现同地址冲突的影响，上述场景设计中每一行的数据大小为512字节（128个
float），每个核每一轮计算处理512 * 8字节的数据，并进行全核同步（实际场景中并
不需要），每一轮计算都需要等待所有核完成当前数据块的计算后，再进行下一轮。

实
现
方
案
原始实现
优化实现
实
现
方
法
使用16个核参与计算，按列方向进行
切分，每个核总计算数据量为8192 *
8；单核执行循环16次，每次计算的
数据量为512 * 8；每个核的循环顺序
如下图所示，列方向0~15表示每个核
的数据块执行顺序。
由于多个核同时访问同一行数据
（512字节），导致同地址冲突的发
生。
使用16个核参与计算，按行方向进行
切分，每个核总计算数据量为512 *
128；单核执行循环16次，每次计算的
数据量为512 * 8；每个核的循环顺序
如下图所示（行方向），均为从块0~
块15。
由于每个核每一轮处理的地址在不同
行，不会同时访问连续的512字节，所
以不会导致同地址访问冲突。
示
意
图

#### 3.6.5.5 设置合理的L2 CacheMode


实
现
方
案
原始实现
优化实现
示
例
代
码
__aicore__ inline void Init(GM_ADDR x, 
GM_ADDR z, AddsCustomTilingData* tilingPtr)
{
    tiling = tilingPtr;
    xGm.SetGlobalBuffer((__gm__ float *)x + 
AscendC::GetBlockIdx() * tiling->tileN);
    zGm.SetGlobalBuffer((__gm__ float *)z + 
AscendC::GetBlockIdx() * tiling->tileN);
   // we disable the L2 cache mode to 
highlight the influence of the gm address 
conflict    

xGm.SetL2CacheHint(AscendC::CacheMode::CA
CHE_MODE_DISABLE);

zGm.SetL2CacheHint(AscendC::CacheMode::CA
CHE_MODE_DISABLE);
    pipe.InitBuffer(inQueueX, BUFFER_NUM, 
tiling->tileM * tiling->tileN * sizeof(float));
    pipe.InitBuffer(outQueueZ, BUFFER_NUM, 
tiling->tileM * tiling->tileN * sizeof(float));
}
__aicore__ inline void Init(GM_ADDR x, 
GM_ADDR z, AddsCustomTilingData* tilingPtr)
{
    tiling = tilingPtr;
    // change the tile method from column split 
to row split
    xGm.SetGlobalBuffer((__gm__ float *)x + 
AscendC::GetBlockIdx() * tiling->tileM * tiling-
>n);
    zGm.SetGlobalBuffer((__gm__ float *)z + 
AscendC::GetBlockIdx() * tiling->tileM * tiling-
>n);
    // we disable the L2 cache mode to highlight 
the influence of the gm address conflict

xGm.SetL2CacheHint(AscendC::CacheMode::CAC
HE_MODE_DISABLE);

zGm.SetL2CacheHint(AscendC::CacheMode::CAC
HE_MODE_DISABLE);
    pipe.InitBuffer(inQueueX, BUFFER_NUM, 
tiling->tileM * tiling->tileN * sizeof(float));
    pipe.InitBuffer(outQueueZ, BUFFER_NUM, 
tiling->tileM * tiling->tileN * sizeof(float));
}

说明
你可以通过执行如下命令行，通过msprof工具获取上述示例的性能数据并进行对比。
msprof op --launch-count=3 --output=./prof ./execute_adds_op
重点关注PipeUtilization.csv中的aiv_mte2_time(us)和aiv_mte3_time(us)搬运指令耗时。
3.6.5.5 设置合理的L2 CacheMode
【优先级】高
说明
该性能优化指导适用于如下产品型号：
●
Atlas A3 训练系列产品/Atlas A3 推理系列产品
●
Atlas A2 训练系列产品/Atlas A2 推理系列产品
【描述】L2 Cache常用于缓存频繁访问的数据，其物理位置如下图所示：

L2 Cache的带宽相比GM的带宽有数倍的提升，因此当数据命中L2 Cache时，数据的
搬运耗时会优化数倍。通常情况下，L2 Cache命中率越高，算子的性能越好，在实际
访问中需要通过设置合理的L2 CacheMode来保证重复读取的数据尽量缓存在L2
Cache上。
L2 Cache 访问的原理及CacheMode 介绍
数据通过MTE2搬运单元搬入时，L2 Cache访问的典型流程如下：
数据通过MTE3或者Fixpipe搬运单元搬出时，L2 Cache访问的典型流程如下：

从上面的流程可以看出，当数据访问总量超出L2 Cache容量时，AI Core会对L2 Cache
进行数据替换。由于Cache一致性的要求，替换过程中旧数据需要先写回GM（此过程
中会占用GM带宽），旧数据写回后，新的数据才能进入L2 Cache。
开发者可以针对访问的数据设置其CacheMode，对于只访问一次的Global Memory数
据设置其访问状态为不进入L2 Cache，这样可以更加高效的利用L2 Cache缓存需要重
复读取的数据，避免一次性访问的数据替换有效数据。
设置L2 CacheMode 的方法
Ascend C基于GlobalTensor提供了SetL2CacheHint接口，用户可以根据需要指定
CacheMode。
考虑如下场景，构造两个Tensor的计算，x的输入Shape为(5120, 5120)，y的输入
Shape为(5120, 15360)，z的输出Shape为(5120, 15360)，由于两个Tensor的Shape不
相等，x分别与y的3个数据块依次相加。该方案主要为了演示CacheMode的功能，示
例代码中故意使用重复搬运x的实现方式，真实设计中并不需要采用这个方案。下文完
整样例请参考设置合理L2 CacheMode样例。

#### 3.6.5.6 算子与高阶API共享临时Buffer


实
现
方
案
原始实现
优化实现
实
现
方
法
总数据量700MB，其中：x：
100MB；y：300MB；z：
300MB。
使用40个核参与计算，按列方向
切分。
x、y、z 对应GlobalTensor的
CacheMode均设置为
CACHE_MODE_NORMAL，需要
经过L2 Cache，需要进入L2
Cache的总数据量为700MB。
总数据量700MB，其中：x：100MB；
y：300MB；z：300MB。
使用40个核参与计算，按列方向切分。
x对应的GlobalTensor的CacheMode设置
为CACHE_MODE_NORMAL；y和z对应
的GlobalTensor的CacheMode设置为
CACHE_MODE_DISABLE。只有需要频繁
访问的x，设置为需要经过L2 Cache。需
要进入L2 Cache的总数据量为100MB。
示
例
代
码
xGm.SetGlobalBuffer((__gm__ float *)x + 
AscendC::GetBlockIdx() * TILE_N);
yGm.SetGlobalBuffer((__gm__ float *)y + 
AscendC::GetBlockIdx() * TILE_N);
zGm.SetGlobalBuffer((__gm__ float *)z + 
AscendC::GetBlockIdx() * TILE_N);
xGm.SetGlobalBuffer((__gm__ float *)x + 
AscendC::GetBlockIdx() * TILE_N);
yGm.SetGlobalBuffer((__gm__ float *)y + 
AscendC::GetBlockIdx() * TILE_N);
zGm.SetGlobalBuffer((__gm__ float *)z + 
AscendC::GetBlockIdx() * TILE_N);
// disable the L2 cache mode of y and z
yGm.SetL2CacheHint(AscendC::CacheMode::CACHE_
MODE_DISABLE);
zGm.SetL2CacheHint(AscendC::CacheMode::CACHE_
MODE_DISABLE);

说明
你可以通过执行如下命令行，通过msprof工具获取上述示例的性能数据并进行对比。
msprof op --launch-count=2 --output=./prof ./execute_add_op
重点关注Memory.csv中的aiv_gm_to_ub_bw(GB/s)和aiv_main_mem_write_bw(GB/s)写带宽的
速率。
3.6.5.6 算子与高阶API 共享临时Buffer
【优先级】高
【描述】如果算子使用的高阶API需要传入临时Buffer，如SoftMax，该临时空间会挤
占算子其他计算的空间，从而导致单次计算搬运的数据量变少，搬运的次数变多。此
场景可通过共享临时Buffer空间，提升单次搬运的数据量，减少搬运的次数，提升内存
使用效率。
【反例】
SoftMax高阶API计算需要临时Buffer空间，算子在进行其他计算时拥有独立临时
Buffer。UB空间是固定的，假设可以给SoftMax和Add能分配临时空间为64KB，
SoftMax计算需要的临时Buffer空间tmpSoftmaxBuf占用32KB，则存储Add计算结果
的LocalTensor tmpSumBuf最多只能分配32KB。如果src0Tensor计算的数据量是
512KB，则需要搬运512 / 32 = 16次。
...
constexpr int32_t blockLen = 32 * 1024;
TBuf<TPosition::VECCALC> tmpSoftmaxBuf; 
pipe.InitBuffer(tmpSoftmaxBuf, softmaxBufSize * sizeof(uint8_t));  // 单独分配Softmax的临时Buf 32KB
TBuf<TPosition::VECCALC> tmpSumBuf;

#### 3.6.5.7 纯搬运类算子VECIN和VECOUT建议复用


pipe.InitBuffer(tmpSumBuf, sumBufSize * sizeof(T)); // 单独分配Add的临时Buf，且softmaxBufSize * 
sizeof(uint8_t) + sumBufSize * sizeof(T) <= 64KB
...
for (int i = 0; i < 16; i++) {
    ...
    LocalTensor<uint8_t> tmpSoftmaxTensor = tmpSoftmaxBuf.Get<uint8_t>(softmaxBufSize);
    SoftMax<T, true, true>(dstTensor, expSumTensor, dstMaxTensor, srcTensor, tmpSoftmaxTensor, tiling);
    ...
    DataCopy(src0Tensor, src0Gm[i * blockLen / sizeof(T)], Params);
    ...
    LocalTensor<T> tmpSumTensor = tmpSumBuf.Get<T>(sumBufSize);
    Add<T>(tmpSumTensor, src0Tensor, src1Tensor, count);
    ...
}
...
【正例】
SoftMax高阶API计算需要临时Buffer空间，算子在进行其他计算时可以共享此临时
Buffer，按照上述假设只需要搬运512 / 64 = 8次。
...
constexpr int32_t blockLen = 64 * 1024;
TBuf<TPosition::VECCALC> tmpSharedBuf;
pipe.InitBuffer(tmpSharedBuf, bufferSize); // 共享分配bufferSize = MAX(softmaxBufSize * sizeof(uint8_t), 
sumBufSize * sizeof(T)) <= 64KB
...
for (int i = 0; i < 8; i++) {
    ...
    LocalTensor<uint8_t> tmpSharedTensor = tmpSharedBuf.Get<uint8_t>(softmaxBufSize);
    SoftMax<T, true, true>(dstTensor, expSumTensor, dstMaxTensor, srcTensor, tmpSharedTensor, tiling);
    ...
    DataCopy(src0Tensor, src0Gm[i * blockLen / sizeof(T)], Params);
    ...
    LocalTensor<T> tmpSumTensor = tmpSharedBuf.Get<T>(sumBufSize);
    Add<T>(tmpSumTensor, src0Tensor, src1Tensor, count);
    ...
}
...
3.6.5.7 纯搬运类算子VECIN 和VECOUT 建议复用
【优先级】高
【描述】纯搬运类算子在执行时并不涉及实际vector计算，若存在冗余的vector指令，
会导致算子整体执行时间变长。这种场景可以使用Ascend C针对纯搬运类算子提供的
TQueBind接口，该接口可以将VECIN与VECOUT绑定，省略将数据从VECIN拷贝到
VECOUT的步骤，从而避免vector的无谓消耗。
【反例】
此段代码为了保证数据搬入和数据搬出之间的流水同步，存在LocalTensor ->
LocalTensor的DataCopy指令。
template <typename ComputeT> class KernelExample {
 public:
     ...
     __aicore__ inline void Process(...)
     {
         for (int i = 0; i < iLen; ++i) {
             ... 
             auto iLocal = QueI.AllocTensor<ComputeT>();
             DataCopy(iLocal, inGm[i * 32], size);
             QueI.EnQue(iLocal);
             iLocal = QueI.DeQue<ComputeT>();
             for (int j = 0; j < jLen; ++j) { 
                 ...
                 auto oLocal = QueO.AllocTensor<ComputeT>();

                 DataCopy(oLocal, iLocal, size); // LocalTensor -> LocalTensor的DataCopy指令,以实现数据从VECIN
到VECOUT的搬运
                 QueO.EnQue(oLocal);
                 auto oLocal = QueO.DeQue<ComputeT>();
                 DataCopyPad(outGm[j], oLocal, ...);
                 QueO.FreeTensor(oLocal);
             }
             QueI.FreeTensor(iLocal);
         }
     }
 private:
     ... 
     TQue<TPosition::VECIN, BUFFER_NUM> QueI;
     TQue<TPosition::VECOUT, BUFFER_NUM> QueO;
     ...
 };
 extern "C" __global__ __aicore__ void example_kernel(...)
 {
     ...
     op.Process(...);
 }
【正例】
将LocalTensor -> LocalTensor的DataCopy指令替换为TQueBind接口，减少将VECIN
拷贝到VECOUT的步骤，从而避免了冗余拷贝。
template <typename ComputeT> class KernelExample {
 public:
     ...
     __aicore__ inline void Process(...)
     {
         for (int i = 0; i < iLen; ++i) {
             ... 
             auto bindLocal = queBind.AllocTensor<ComputeT>();
             DataCopy(bindLocal, inGm[i * 32], size);
             queBind.EnQue(bindLocal);
             bindLocal = queBind.DeQue<ComputeT>();
             for (int j = 0; j < jlen; ++j) {
                 ...
                 DataCopyPad(outGm[j], bindLocal, ...);
             }
             queBind.FreeTensor(bindLocal);
         }
     }
 private:
     ... 
     TQueBind<TPosition::VECIN, TPosition::VECOUT, BUFFER_NUM> queBind; // 使用TQueBind替换原来的
QueI，QueO
     ...
 };
 extern "C" __global__ __aicore__ void example_kernel(...)
 {
     ...
     op.Process(...);
 }
【性能对比】

#### 3.6.5.8 通过缩减Tensor ShapeInfo维度，优化栈空间


图3-96 aiv_vec_time 优化前后对比
如上图所示，将反例中DataCopy指令替换为TQueBind之后有明显优化。由于省略了
数据从VECIN拷贝到VECOUT的步骤，aiv_vec_time几乎缩减为0。
3.6.5.8 通过缩减Tensor ShapeInfo 维度，优化栈空间
【优先级】中
【描述】GlobalTensor和LocalTensor中通过ShapeInfo类型的成员变量来保存shape信
息，SetShapeInfo/GetShapeInfo可以设置或者获取ShapeInfo，在算子实现内部用于
shape信息保存和传递。默认情况下支持的最大维度为8。在不使用上述ShapeInfo功能
的情况下，不需要这些信息，可以通过K_MAX_SHAPE_DIM宏将其设置为0。经实测减
小K_MAX_SHAPE_DIM值，可缩减栈空间，减少scalar指令和cache miss几率，提升算
子性能。
...
#ifndef K_MAX_SHAPE_DIM
#define K_MAX_SHAPE_DIM 8
#endif
...
struct ShapeInfo {
public:
    ...
    uint32_t shape[K_MAX_SHAPE_DIM];
    uint32_t originalShape[K_MAX_SHAPE_DIM];
};
template <typename T> class GlobalTensor {
....
private:
    ShapeInfo shapeInfo_;
}
template <typename T> class LocalTensor {
....
private:
    ShapeInfo shapeInfo_;
}
...

#### 3.6.5.9 避免Unified Buffer的bank冲突


【反例】
算子无需使用ShapeInfo，但未对ShapeInfo大小进行限制（使用默认值8），导致浪费
K_MAX_SHAPE_DIM * sizeof(uint32_t) * 2 * 4字节的栈空间。2表示有shape和
originalShape两个数组，4表示该样例中使用了GlobalTensor和LocalTensor共4个
Tensor。
...
#include "kernel_operator.h" ...
extern "C" __global__ __aicore__ void add_custom(GM_ADDR x, GM_ADDR x, GM_ADDR z, GM_ADDR 
workspace, GM_ADDR tiling)
{
    ...
    GlobalTensor<T> dataIn;
    GlobalTensor<T> dataOut;
    LocalTensor<T> vecIn;
    LocalTensor<T> vecOut;
    ...
}
...
【正例】
算子无需使用ShapeInfo，设置#define K_MAX_SHAPE_DIM 0，有效缩减了
K_MAX_SHAPE_DIM * sizeof(uint32_t) * 2 * 4大小的栈空间。
#define K_MAX_SHAPE_DIM 0
...
#include "kernel_operator.h" //需注意定义K_MAX_SHAPE_DIM宏的位置须在包含Ascend C相关头文件之前
...
extern "C" __global__ __aicore__ void add_custom(GM_ADDR x, GM_ADDR x, GM_ADDR z, GM_ADDR 
workspace, GM_ADDR tiling)
{
    ...
    GlobalTensor<T> dataIn;
    GlobalTensor<T> dataOut;
    LocalTensor<T> vecIn;
    LocalTensor<T> vecOut;
    ...
}
...
3.6.5.9 避免Unified Buffer 的bank 冲突
【优先级】高
说明
该性能优化指导适用于如下产品型号：
●
Atlas A3 训练系列产品/Atlas A3 推理系列产品
●
Atlas A2 训练系列产品/Atlas A2 推理系列产品
【描述】为了提高数据访问的效率和吞吐量，Unified Buffer采用了bank（大小相等的
内存模块）结构设计。Unified Buffer总大小为192K，划分为48个bank。每个bank由
128行组成，每行长度为32B。这48个bank进一步组织为16个bank group，每个bank
group包含3个bank，例如bank15、bank31和bank47组成一个bank group。

图3-97 bank 结构示意图（图中箭头方向表示内存排布的顺序）
每个bank可以独立地进行数据的读写操作，允许多个数据请求同时进行。然而，当多
个读写操作试图同时访问同一个bank或bank group时，由于硬件资源的限制，这些操
作必须排队等待，会导致bank冲突，引起性能下降。
具体来说，Vector计算单元每拍（一个指令周期）能够从每个bank group中读取或写
入一行数据。如果同一个API中的多个操作试图同时访问同一个bank或bank group，
Vector计算单元无法在同一个周期内处理所有请求，导致这些请求排队等待。这种排
队增加了数据访问的延迟，降低了系统的整体性能。
bank 冲突的典型场景
bank冲突主要可以分为以下三种场景：
●
读写冲突：读操作和写操作同时尝试访问同一个bank。
●
写写冲突：多个写操作同时尝试访问同一个bank group。
●
读读冲突：多个读操作同时尝试访问同一个bank group。
下文给出了一些具体的示例，假设，0x10000地址在bank16上，0x10020在bank17
上，0x20020在bank33上，如下图所示：

图3-98 地址分配示意图
●
读写冲突示例
●
写写冲突示例
Vector指令目的操作数dst对应的8个DataBlock（block0-block7）同时写到一个
bank group时造成写写冲突，具体分析如下：
表3-14 写写冲突示例
序
号
dst
地
址
blk_
strid
e
bloc
k0_
add
r
bloc
k1_
add
r
bloc
k2_
add
r
...
结论
示
例
0x1
FE0
0x1
FE0
0x2
0x20
...
8个DataBlock均在一个bank
group下，故全部冲突，8拍完成
一个Repeat的写入。
示
例
0x1
FE0
0x1
FE0
0x1
FF0
0x20
...
block0和block2在一个bank
group，存在冲突，4拍完成一个
Repeat的写入。

●
读读冲突
–
Vector指令多个源操作数同时读到同一个bank group时造成读读冲突，具体
分析如下：

表3-15 双src 场景读读冲突示例
序
号
src0地
址
src1地
址
bank
bank group
结论
示
例
0x1002
0x2002
bank_id0 !
= bank_id1
bank_group_id0 ==
bank_group_id1
存在冲
突。
示
例
0x1002
0x1000
bank_id0 !
= bank_id1
bank_group_id0 !=
bank_group_id1
无冲突。

–
Vector指令某一个源操作数对应的8个DataBlock（block0-block7）读到同一
个bank group时造成读读冲突，具体分析如下：
表3-16 单src 场景读读冲突示例
序
号
src地
址
blk_
strid
e
block
0_ad
dr
bloc
k1_a
ddr
bloc
k2_
add
r
...
结论
示
例
0x1FE
0x1F
E00
0x20
0x2
...
8个DataBlock均在一个
bank group下，故全部
冲突，8拍完成一个
Repeat的读操作。
示
例
0x1FE
0x1F
E00
0x1F
F00
0x2
...
block0和block2在同一
个bank group下，存在
冲突，4拍完成一个
Repeat。

说明
通过msProf工具可以进行资源冲突占比的相关性能数据采集。
工具的具体使用方法和资源冲突占比文件性能数据文件说明请参考《算子开发工具用户指南》。
如何避免bank 冲突
避免bank冲突的方法有两种：优化计算逻辑和优化地址分配。
●
优化计算逻辑
实
现
方
案
原始实现
优化实现
实
现
方
法
跳读，连续写
同一Repeat内输入的8个
DataBlock都在同一个bank
group而发生读读冲突。
连续读，跳写
同一个Repeat内输入的8个DataBlock
不在同一个bank group内，避免了读
读冲突。

实
现
方
案
原始实现
优化实现
示
意
图
示
例
代
码
uint64_t mask = 128;
UnaryRepeatParams params;
params.dstBlkStride  = 1;
params.srcBlkStride = 16;
for(uint32_t i=0; i<16; i++)   {
    AscendC::Adds(dstLocal[i * 128], 
srcLocal[i * 16], 0, mask, 1, params);
}
uint64_t mask = 128;
UnaryRepeatParams params;
params.dstBlkStride  = 8;
params.srcBlkStride = 1;
for(uint32_t i=0; i<8; i++)   {
    AscendC::Adds(dstLocal[i * 16], srcLocal[i * 
256], 0, mask, 2, params);
}

●
优化地址分配
实现连续4096个float元素的加法z = x + y，通过在内存分配时适当扩大内存，保
证在一个Repeat内，x和y不会同时出现在同一个bank group内，x/y和z不会同时
出现同一个bank内。完整样例可参考避免bank冲突样例。

#### 3.6.5.10 L2 Cache切分


实
现
方
案
原始实现
优化实现
实
现
方
法
不做地址优化，直接使用
InitBuffer分配内存，各个
Tensor的地址分别为：
x：起始地址0x0，tensor长度为
4096 * sizeof(float)字节
y：起始地址0x4000，tensor长
度为4096 * sizeof(float)字节
z：起始地址0x8000，tensor长
度为4096 * sizeof(float)字节
在一个Repeat内，x和y同时读
同一个bank group，x/y和z同
时读写同一个bank。
优化地址，使用InitBuffer分配内存时适
当扩大内存申请，各个Tensor的地址分
别为：
x：起始地址0x0，tensor长度为(4096 *
sizeof(float) + 256)字节
y：起始地址0x4100，tensor长度为(64
* 1024 - (4096 * sizeof(float) + 256))
字节
z：起始地址0x10000，tensor长度为
4096 * sizeof(float) 字节
x多申请256字节，避免一个Repeat内x
y同时读同一个bank group；y多申请空
间，确保z不会和x/y落入同一个bank
示
意
图
示
例
代
码
pipe.InitBuffer(inQueueX, 1, 4096 * 
sizeof(float));
pipe.InitBuffer(inQueueY, 1, 4096 * 
sizeof(float));
pipe.InitBuffer(outQueueZ, 1, 4096 * 
sizeof(float));
pipe.InitBuffer(inQueueX, 1, 4096 * sizeof(float) 
+ 256); // 多申请256字节
pipe.InitBuffer(inQueueY, 1, 64 * 1024 - (4096 * 
sizeof(float) + 256)); //多申请空间，确保z不会和
x/y落入同一个bank， 64 * 1024是16个bank group
的空间，4096 * sizeof(float) + 256是x所占的空间
pipe.InitBuffer(outQueueZ, 1, 4096 * 
sizeof(float));

3.6.5.10 L2 Cache 切分
【优先级】：高
【描述】假设，AI处理器的L2 Cache大小为192MB，L2 Cache读写混合带宽约为
7TB/s，而GM的带宽约为1.6TB/s，两者之间存在较大差距。搬入或搬出相同数据量的
情况下，访问L2 Cache读写数据比GM更快。若数据无法命中L2 Cache，即需要访问
的数据不在L2 Cache内，导致需要去GM上读写，带宽利用效率较低，最终算子搬入或
搬出数据变为算子整个运行过程的性能瓶颈。切分策略建议：当输入和输出数据的数
据量超过L2 Cache大小时，Tiling中使能L2 Cache切分策略。

【反例】
假设输入数据大小为InputTotalSize，L2 Cache大小为L2CacheSize，InputTotalSize =
L2CacheSize * 2，总核数为20个核，数据未切分，整体一次完成计算。假设20个核一
次可以处理共L2CacheSize的数据，则每个核至少两次读取输入数据。
图3-99 未使能L2 Cache 切分
constexpr int32_t TOTAL_LENGTH = InputTotalSize / sizeof(half);
constexpr int32_t USE_CORE_NUM = 20;
constexpr int32_t TILE_NUM = 2;
constexpr int32_t BLOCK_LENGTH = TOTAL_LENGTH / USE_CORE_NUM;
constexpr int32_t TILE_LENGTH = BLOCK_LENGTH / TILE_NUM;
class KernelSample {
public:
    __aicore__ inline KernelSample() {}
    __aicore__ inline void Init(GM_ADDR x)
    {
        xGm.SetGlobalBuffer((__gm__ half*)x + BLOCK_LENGTH * GetBlockIdx(), BLOCK_LENGTH);
        yGm.SetGlobalBuffer((__gm__ half*)y + BLOCK_LENGTH * GetBlockIdx(), BLOCK_LENGTH);
        pipe.InitBuffer(inQueueX, 1, BLOCK_LENGTH * sizeof(half));
        pipe.InitBuffer(inQueueY, 1, BLOCK_LENGTH * sizeof(half));
    }
    __aicore__ inline void Process()
    {
        // 示例演示对输入数据加2的运算
        constexpr int32_t loopCount = 2;
        for (int32_t i = 0; i < loopCount; i++) {
            // 外层的每次循环对输入数据进行加1的运算
            for (int32_t j = 0; j < TILE_NUM; j++) {
                // 内层循环分别处理每个核第0块和第1块数据
                CopyIn(j);
                Compute();
                CopyOut(j);
            }
        }
    }
private:
    __aicore__ inline void CopyIn(int32_t process)
    {
        LocalTensor<half> xLocal = inQueueX.AllocTensor<half>();
        // 对于每个核，除了首次读取外，读取第0块数据时，L2 Cache内缓存的是第1块数据；
        // 对于每个核，读取第1块数据时，L2 Cache内缓存的是第0块数据；
        // 每个核需要4次读取GM上的数据
        DataCopy(xLocal, xGm[process * TILE_LENGTH], TILE_LENGTH );
        inQueueX.EnQue(xLocal);
    }
    __aicore__ inline void Compute()
    {
        LocalTensor<half> yLocal = inQueueY.AllocTensor<half>();
        LocalTensor<half> xLocal = inQueueX.DeQue<half>();
        Adds(yLocal, xLocal, 1, TILE_LENGTH);   
        inQueueY.EnQue<half>(yLocal);
        inQueueX.FreeTensor(xLocal);
    }
    __aicore__ inline void CopyOut(int32_t process)
    {
        LocalTensor<half> yLocal = inQueueY.DeQue<half>();
        DataCopy(yGm[process * TILE_LENGTH], yLocal, TILE_LENGTH);
        inQueueY.FreeTensor(yLocal);

    }
}
...
【正例】
假设输入数据大小为InputTotalSize，L2 Cache大小为L2CacheSize，InputTotalSize =
L2CacheSize * 2，能使用的总核数为20个核，输入数据均等切分成2份数据，则整体
分两次进行计算，每次的计算量为L2CacheSize，第一次20个核先计算前L2CacheSize
个数据，第二次20个核计算后L2CacheSize个数据。每次计算前读取的数据能够命中L2
Cache，提升算子性能。
图3-100 使能L2 Cache 切分
constexpr int32_t TOTAL_LENGTH = InputTotalSize / sizeof(half);
constexpr int32_t TILE_NUM = 2;
constexpr int32_t USE_CORE_NUM = 20;
constexpr int32_t TILE_LENGTH = TOTAL_LENGTH / TILE_NUM;
constexpr int32_t BLOCK_LENGTH = TILE_LENGTH / USE_CORE_NUM;
class KernelSample {
public:
    __aicore__ inline KernelSample() {}
    __aicore__ inline void Init(GM_ADDR x, GM_ADDR y, int32_t index)
    {
        xGm.SetGlobalBuffer((__gm__ half*)x + BLOCK_LENGTH * GetBlockIdx() + index * TILE_LENGTH, 
BLOCK_LENGTH);
        yGm.SetGlobalBuffer((__gm__ half*)y + BLOCK_LENGTH * GetBlockIdx() + index * TILE_LENGTH, 
BLOCK_LENGTH);
        pipe.InitBuffer(inQueueX, 1, BLOCK_LENGTH * sizeof(half));
        pipe.InitBuffer(inQueueY, 1, BLOCK_LENGTH * sizeof(half));
    }
    __aicore__ inline void Process()
    {
        // 示例演示对输入数据加2的运算
        constexpr int32_t loopCount = 2;
        for (int32_t i = 0; i < loopCount; i++) {
            // 每次循环对输入数据进行加1的运算
            CopyIn();
            Compute();
            CopyOut();
        }
    }
private:
    __aicore__ inline void CopyIn()
    {
        LocalTensor<half> xLocal = inQueueX.AllocTensor<half>();
        // 对于每个核，除了首次读取外，第二次读取可以命中L2 Cache；
        // 每个核2次读取GM上的数据，2次访问L2 Cache读数据
        DataCopy(xLocal, xGm, BLOCK_LENGTH );
        inQueueX.EnQue(xLocal);
    }
    __aicore__ inline void Compute()
    {
        LocalTensor<half> yLocal = inQueueY.AllocTensor<half>();
        LocalTensor<half> xLocal = inQueueX.DeQue<half>();
        Adds(yLocal, xLocal, 1, BLOCK_LENGTH);   
        inQueueY.EnQue<half>(yLocal);
        inQueueX.FreeTensor(xLocal);
    }

### 3.6.6 矢量计算


#### 3.6.6.1 通过Unified Buffer融合实现连续vector计算


__aicore__ inline void CopyOut()
    {
        LocalTensor<half> yLocal = inQueueY.DeQue<half>();
        DataCopy(yGm, yLocal, BLOCK_LENGTH);
        inQueueY.FreeTensor(yLocal);
    }
}
...
extern "C" __global__ __aicore__ void simple_kernel(__gm__ uint8_t* srcGm, __gm__ uint8_t* dstGm)
{
    AscendC::KernelSample op;
    // 输入数据均等切分成2份数据进行计算
    for (int32_t i = 0; i < TILE_NUM; i++) {
        op.Init(srcGm, dstGm, i);
        op.Process();
    }
}
...
3.6.6 矢量计算
3.6.6.1 通过Unified Buffer 融合实现连续vector 计算
【优先级】高
【描述】算子实现中涉及多次vector计算，且前一次计算输出是后一次计算输入的情况
下，可将前一次计算输出暂存在UB（Unified Buffer）上直接作为下一次计算的输入，
不需要将前一次的计算输出从UB搬运到GM后再从GM搬运到UB。这种UB Buffer融合
的方式可以减少搬入搬出次数，实现连续vector计算，提升内存使用效率。数据流图对
比如下：
图3-101 数据流图对比
【反例】
该算子的计算逻辑为进行Exp计算后再进行Abs计算。计算过程中先把源操作数从GM
搬运到UB进行Exp计算，Exp计算完成后将Exp的结果从UB搬运到GM；再从GM中把
Exp的结果搬运到UB上作为Abs计算的输入，Abs计算完成后将目的操作数结果从UB搬
运到GM。整个过程从GM搬进搬出共4次。当需要进行的vector计算为n次时，从GM
搬进搬出共需要2n次。
class KernelSample {
public:
    __aicore__ inline KernelSample() {}
    __aicore__ inline void Init(__gm__ uint8_t* src0Gm, __gm__ uint8_t* dstGm)
    {
        src0Global.SetGlobalBuffer((__gm__ float*)src0Gm);

        dstGlobal.SetGlobalBuffer((__gm__ float*)dstGm);
        pipe.InitBuffer(inQueueSrc0, 1, 1024 * sizeof(float));
        pipe.InitBuffer(outQueueDst, 1, 1024 * sizeof(float));
    }
    __aicore__ inline void Process()
    {
        CopyIn();
        Compute();
        CopyOut();
        CopyIn1();
        Compute1();
        CopyOut1();
    }
private:
    __aicore__ inline void CopyIn()
    {
        LocalTensor<float> src0Local = inQueueSrc0.AllocTensor<float>();
        DataCopy(src0Local, src0Global, 1024);
        inQueueSrc0.EnQue(src0Local);
    }
    __aicore__ inline void Compute()
    {
        LocalTensor<float> src0Local = inQueueSrc0.DeQue<float>();
        LocalTensor<float> dstLocal = outQueueDst.AllocTensor<float>();
        Exp(dstLocal, src0Local, 1024);
        outQueueDst.EnQue<float>(dstLocal);
        inQueueSrc0.FreeTensor(src0Local);
    }
    __aicore__ inline void CopyOut()
    {
        LocalTensor<float> dstLocal = outQueueDst.DeQue<float>();
        DataCopy(dstGlobal, dstLocal, 1024);
        outQueueDst.FreeTensor(dstLocal);
    }
    __aicore__ inline void CopyIn1()
    {
        LocalTensor<float> src0Local = inQueueSrc0.AllocTensor<float>();
        DataCopy(src0Local, dstGlobal, 1024);
        inQueueSrc0.EnQue(src0Local);
    }
    __aicore__ inline void Compute1()
    {
        LocalTensor<float> src0Local = inQueueSrc0.DeQue<float>();
        LocalTensor<float> dstLocal = outQueueDst.AllocTensor<float>();
        Abs(dstLocal, src0Local, 1024);
        outQueueDst.EnQue<float>(dstLocal);
        inQueueSrc0.FreeTensor(src0Local);
    }
    __aicore__ inline void CopyOut1()
    {
        LocalTensor<float> dstLocal = outQueueDst.DeQue<float>();
        DataCopy(dstGlobal, dstLocal, 1024);
        outQueueDst.FreeTensor(dstLocal);
    }
private:
    TPipe pipe;
    TQue<TPosition::VECIN, 1> inQueueSrc0;
    TQue<TPosition::VECOUT, 1> outQueueDst;
    GlobalTensor<float> src0Global, dstGlobal;
};
【正例】
使用UB Buffer融合方式后，在UB上进行连续vector计算时，前一次的结果可直接作为
后一次计算的输入，继续在UB上进行计算，不需要中间的搬进搬出，只需在开始计算
时将源操作数搬运到UB，以及全部计算结束后将最终结果从UB搬运到GM，共2次搬
进搬出。

#### 3.6.6.2 Vector算子灵活运用Counter模式


class KernelSample {
public:
    __aicore__ inline KernelSample() {}
    __aicore__ inline void Init(__gm__ uint8_t* src0Gm, __gm__ uint8_t* dstGm)
    {
        src0Global.SetGlobalBuffer((__gm__ float*)src0Gm);
        dstGlobal.SetGlobalBuffer((__gm__ float*)dstGm);
        pipe.InitBuffer(inQueueSrc0, 1, 1024 * sizeof(float));
        pipe.InitBuffer(outQueueDst, 1, 1024 * sizeof(float));
    }
    __aicore__ inline void Process()
    {
        CopyIn();
        Compute();
        CopyOut();
    }
private:
    __aicore__ inline void CopyIn()
    {
        LocalTensor<float> src0Local = inQueueSrc0.AllocTensor<float>();
        DataCopy(src0Local, src0Global, 1024);
        inQueueSrc0.EnQue(src0Local);
    }
    __aicore__ inline void Compute()
    {
        LocalTensor<float> src0Local = inQueueSrc0.DeQue<float>();
        LocalTensor<float> dstLocal = outQueueDst.AllocTensor<float>();
        Exp(dstLocal, src0Local, 1024);
        Abs(dstLocal, dstLocal, 1024);
        outQueueDst.EnQue<float>(dstLocal);
        inQueueSrc0.FreeTensor(src0Local);
    }
    __aicore__ inline void CopyOut()
    {
        LocalTensor<float> dstLocal = outQueueDst.DeQue<float>();
        DataCopy(dstGlobal, dstLocal, 1024);
        outQueueDst.FreeTensor(dstLocal);
    }
private:
    TPipe pipe;
    TQue<TPosition::VECIN, 1> inQueueSrc0;
    TQue<TPosition::VECOUT, 1> outQueueDst;
    GlobalTensor<float> src0Global, dstGlobal;
};
3.6.6.2 Vector 算子灵活运用Counter 模式
【优先级】高
【描述】Normal模式下，通过迭代次数repeatTimes和掩码mask，控制Vector算子中
矢量计算API的计算数据量；当用户想要指定API计算的总元素个数时，首先需要自行
判断是否存在不同的主块和尾块，主块需要将mask设置为全部元素参与计算，并且计
算主块所需迭代次数，然后根据尾块中剩余元素个数重置mask，再进行尾块的运算，
在此过程中涉及大量Scalar计算。
Counter模式下，用户不需要计算迭代次数以及判断是否存在尾块，将mask模式设置
为Counter模式后，只需要设置mask为{0, 总元素个数}，然后调用相应的API，处理逻
辑更简便，减少了指令数量和Scalar计算量，同时更加高效地利用了指令单次执行的并
发能力，进而提升性能。
提示：Normal模式和Counter模式、掩码的介绍可参考2.5.2.3.1 如何使用掩码操作
API。

以下反例和正例中的代码均以AddCustom算子为例，修改其中Add接口的调用代码，
以说明Counter模式的优势。
AscendC::Add(zLocal, xLocal, yLocal, this->tileLength);
【反例】
输入数据类型为half的xLocal, yLocal，数据量均为15000。Normal模式下，每个迭代
内参与计算的元素个数最多为256B/sizeof(half)=128个，所以15000次Add计算会被分
为：主块计算15000/128=117次迭代，每次迭代128个元素参与计算；尾块计算1次迭
代，该迭代15000-117*128=24个元素参与计算。从代码角度，需要计算主块的
repeatTimes、尾块元素个数；主块计算时，设置mask值为128，尾块计算时，需要设
置mask值为尾块元素个数24；这些过程均涉及Scalar计算。
uint32_t ELE_SIZE = 15000;
AscendC::BinaryRepeatParams binaryParams;
uint32_t numPerRepeat = 256 / sizeof(DTYPE_X);  // DTYPE_X为half数据类型
uint32_t mainRepeatTimes = ELE_SIZE / numPerRepeat;
uint32_t tailEleNum = ELE_SIZE % numPerRepeat;
AscendC::SetMaskNorm();
AscendC::SetVectorMask<DTYPE_X, AscendC::MaskMode::NORMAL>(numPerRepeat); // 设置normal模式
mask，使每个迭代计算128个数
AscendC::Add<DTYPE_X, false>(zLocal, xLocal, yLocal, AscendC::MASK_PLACEHOLDER, mainRepeatTimes, 
binaryParams);   // MASK_PLACEHOLDER值为0，此处为mask占位，实际mask值以SetVectorMask设置的为准
if (tailEleNum > 0) {
     AscendC::SetVectorMask<DTYPE_X, AscendC::MaskMode::NORMAL>(tailEleNum); // 设置normal模式
mask，使每个迭代计算24个数
     // 偏移tensor的起始地址，在xLocal和yLocal的14976个元素处，进行尾块计算
     AscendC::Add<DTYPE_X, false>(zLocal[mainRepeatTimes * numPerRepeat], xLocal[mainRepeatTimes * 
numPerRepeat], 
           yLocal[mainRepeatTimes * numPerRepeat], AscendC::MASK_PLACEHOLDER, 1, binaryParams);  
}
AscendC::ResetMask();  // 还原mask值
【正例】
输入数据类型为half的xLocal, yLocal，数据量均为15000。Counter模式下，只需要设
置mask为所有参与计算的元素个数15000，然后直接调用Add指令，即可完成所有计
算，不需要繁琐的主尾块计算，代码较为简练。
当要处理多达15000个元素的矢量计算时，Counter模式的优势更明显，不需要反复修
改主块和尾块不同的mask值，减少了指令条数以及Scalar计算量，并充分利用了指令
单次执行的并发能力。
uint32_t ELE_SIZE = 15000;
AscendC::BinaryRepeatParams binaryParams;
AscendC::SetMaskCount();
AscendC::SetVectorMask<DTYPE_X, AscendC::MaskMode::COUNTER>(ELE_SIZE);  // 设置counter模式mask，
总共计算15000个数
AscendC::Add<DTYPE_X, false>(zLocal, xLocal, yLocal, AscendC::MASK_PLACEHOLDER, 1, 
binaryParams);                // MASK_PLACEHOLDER值为0，此处为mask占位，实际mask值以SetVectorMask设
置的为准
AscendC::ResetMask();  // 还原mask值
【性能对比】

图3-102 Normal 模式和Counter 模式下的Scalar 执行时间对比

#### 3.6.6.3 选择低延迟指令，优化归约操作性能


图3-103 Normal 模式和Counter 模式下的Vector 执行时间对比
以上性能数据是分别循环运行1000次反例和正例代码得到的Scalar和Vector执行时
间。从上述两幅性能对比图和示例代码可以看到，使用Counter模式能够大幅度简化代
码，易于维护，同时能够降低Scalar和Vector计算耗时，获得性能提升。
3.6.6.3 选择低延迟指令，优化归约操作性能
【优先级】高
【描述】
指令执行延迟（Instruction Execution Latency） 指的是一条指令从开始执行到完全完
成（即所有操作结束，结果可用）所消耗的时间，它直接影响程序的响应速度和实时
性。在延迟敏感的场景中，降低指令执行延迟是提升性能的关键。下文以归约操作为
例，介绍了几种归约方案的性能对比，便于开发者在使用归约指令时，能够根据具体
的数据规模和场景，选择性能更高的方案。

二分累加方案和归约类指令方案的对比
根据单指令性能测试数据（开发者可以自行测试）分析，WholeReduceSum等归约指
令的延迟时间约为Add指令的2-5倍。因此，对于连续数据的归约操作，可以采用Add
指令和WholeReduceSum指令的组合，以优化整体性能。该方案简称为二分累加方
案，具体方案说明如下：
●
二分累加：将数据一分为二，使用Add指令将两部分数据相加；将相加后的结果
再次一分为二，继续使用Add指令进行累加，重复此过程。
●
当二分累加后的数据量小于等于256Byte（一条指令一个Repeat的数据操作
量），使用WholeReduceSum指令，一次执行得到归约结果。
假设输入数据的数据类型为float，shape为(5, 256)，下图展示了一行数据的执行过
程：
图3-104 二分累加方案示意图
将以上过程，针对每一行，各自执行，得到最终归约结果，即shape为(m, k)的数据，
归约完成后，shape为(m, 1)。
由于ReduceSum接口是由多种指令组合实现，通常来说，数据量较大，循环次数较多
的场景，二分累加方案性能 > WholeReduceSum单指令操作性能 > ReduceSum接口
性能。而小数据量或者特殊shape下的场景，需要拆分开来，依据指令执行时间和指令
执行数目等条件，具体问题具体分析。
下文给出了二分累加方案和归约类指令方案的核心代码片段和性能数据对比。完整样
例请参考ReduceCustom。
【性能数据】
输入shape为30000，数据类型为float时，如下示例的性能数据对比如下，数据单位为
cycle，使用GetSystemCycle接口获取。
二分累加方案
WholeReduceSum单指令操作


【二分累加方案】
__aicore__ inline void BinaryReduceSumImpl(const AscendC::LocalTensor<float>& dst, const 
AscendC::LocalTensor<float>& src, const uint32_t bsLength, const uint32_t hLength)
{
    // src为二维数据，shape为(bsLength, hLength)，dst的shape为(bsLength,1)
    AscendC::BinaryRepeatParams binaryParams;
    AscendC::UnaryRepeatParams unaryParams;
    AscendC::SetMaskCount();
    for (uint32_t i = 0; i < bsLength; i++) {
        AscendC::LocalTensor<float> srcTmp = src[i * hLength];
        AscendC::LocalTensor<float> dstTmp = dst[i * hLength];
        uint32_t totalNum = hLength / 16 * 16;
        uint32_t remaining = hLength - totalNum;
        AscendC::LocalTensor<float> remainingTensor = srcTmp[totalNum];
        while (totalNum > ONE_REPEAT_FLOAT_SIZE) {
            uint32_t halfNum = AscendC::DivCeil(totalNum, 16) * DEFAULT_REP_STRIDE;
            AscendC::SetVectorMask<uint8_t, AscendC::MaskMode::COUNTER>(0, totalNum - halfNum);
            AscendC::Add<float, false>(dstTmp, srcTmp, srcTmp[halfNum], AscendC::MASK_PLACEHOLDER, 1, 
binaryParams);
            totalNum = halfNum;
            srcTmp = dstTmp;
        }
        if (remaining != 0 && hLength > ONE_REPEAT_FLOAT_SIZE) {
            AscendC::SetVectorMask<uint8_t, AscendC::MaskMode::COUNTER>(0, remaining);
            AscendC::Add<float, false>(dstTmp, dstTmp, remainingTensor, AscendC::MASK_PLACEHOLDER, 1, 
binaryParams);
        }
        AscendC::SetVectorMask<uint8_t, AscendC::MaskMode::COUNTER>(0, totalNum);
        AscendC::WholeReduceSum<float, false>(dstTmp, srcTmp, AscendC::MASK_PLACEHOLDER, 1, 
DEFAULT_BLK_STRIDE,
            DEFAULT_BLK_STRIDE, DEFAULT_REP_STRIDE);
    }
    AscendC::ResetMask();
    AscendC::SetMaskNorm();
}
【WholeReduceSum单指令操作】
__aicore__ inline void WholeReduceSumImpl(const AscendC::LocalTensor<float>& dst, const 
AscendC::LocalTensor<float>& src, const uint32_t bsLength, const uint32_t hLength)
{ 
    // src为二维数据，shape为(bsLength, hLength)，dst的shape为(bsLength,1)
    AscendC::SetMaskCount();
    for (uint32_t i = 0; i < bsLength; i++) {
        uint32_t totalNum = hLength;
        AscendC::LocalTensor<float> srcTmp = src[i * hLength];
        AscendC::LocalTensor<float> dstTmp = dst[i * hLength];
        while (totalNum > 1) {
            AscendC::SetVectorMask<uint8_t, AscendC::MaskMode::COUNTER>(0, totalNum);
            AscendC::WholeReduceSum<float, false>(dstTmp, srcTmp, AscendC::MASK_PLACEHOLDER, 1, 
DEFAULT_BLK_STRIDE,
                DEFAULT_BLK_STRIDE, DEFAULT_REP_STRIDE);
            totalNum = AscendC::DivCeil(totalNum, ONE_REPEAT_FLOAT_SIZE);
            srcTmp = dstTmp;
        }
    }
    AscendC::ResetMask();
    AscendC::SetMaskNorm();
}
BlockReduceSum 和WholeReduceSum 归约方案对比
进一步测试分析可知，单指令BlockReduceSum的执行效率优于WholeReduceSum，
因此，根据不同的shape，通过不同的指令组合，可以达到更佳的执行性能。

例如数据类型为float，shape大小为256的数据，可以通过如下三种方式得到归约结
果：
●
使用两次WholeReduceSum；
●
使用三次BlockReduceSum；
●
一次BlockReduceSum操作加一次WholeReduceSum操作。
通过分析单指令性能数据（开发者可以自行测试）可知：一次BlockReduceSum操作加
一次WholeReduceSum操作性能优于两次WholeReduceSum，同时也优于三次
BlockReduceSum的方案。
下文给出了上面三种方式的核心代码片段和性能数据对比。完整样例请参考
ReduceCustom。
【性能数据】
输入shape为256，数据类型为float。如下示例的性能数据如下：
表3-17 两次WholeReduceSum、三次BlockReduceSum、一次WholeReduceSum
加一次BlockReduceSum，三种归约操作的性能数据（循环100 次的时间总和）
两次WholeReduceSum
三次BlockReduceSum
一次WholeReduceSum
加一次BlockReduceSum
13us
13.94us
8.44us

【两次WholeReduceSum操作】
...
pipe.InitBuffer(calcBuf, totalLength * sizeof(DTYPE));
AscendC::LocalTensor<DTYPE> tempTensor1 = calcBuf.Get<DTYPE>();
const uint32_t repeatNum = (totalLength * sizeof(DTYPE) + REP_LEN - 1) / REP_LEN;
AscendC::SetMaskCount();
AscendC::SetVectorMask<DTYPE>(0, totalLength);
AscendC::WholeReduceSum<DTYPE, false>(tempTensor1, xLocal, 1, AscendC::MASK_PLACEHOLDER,
    DEFAULT_BLK_STRIDE, DEFAULT_BLK_STRIDE, DEFAULT_REP_STRIDE);
AscendC::PipeBarrier<PIPE_V>();
AscendC::SetVectorMask<DTYPE>(0, repeatNum);
AscendC::WholeReduceSum<DTYPE, false>(zLocal, tempTensor1, 1, AscendC::MASK_PLACEHOLDER,
    DEFAULT_BLK_STRIDE, DEFAULT_BLK_STRIDE, DEFAULT_REP_STRIDE);
AscendC::PipeBarrier<PIPE_V>();
AscendC::SetMaskNorm();
...
【三次BlockReduceSum操作】
...
static constexpr uint32_t BLK_LEN = 32;
TBuf<TPosition::VECCALC> calcBuf;
constexpr uint32_t c0Count = BLK_LEN / sizeof(DTYPE_X);
const uint32_t blockNum0 = (totalLength + c0Count - 1) / c0Count;
const uint32_t blockNum1 = (blockNum0 + c0Count - 1) / c0Count;
AscendC::SetMaskCount();
AscendC::SetVectorMask<DTYPE_X>(0, totalLength);
AscendC::BlockReduceSum<DTYPE_X, false>(tempTensor1, xLocal, AscendC::MASK_PLACEHOLDER, 1,
    DEFAULT_BLK_STRIDE, DEFAULT_BLK_STRIDE, DEFAULT_REP_STRIDE);
AscendC::PipeBarrier<PIPE_V>();
AscendC::SetVectorMask<DTYPE_X>(0, blockNum0);
AscendC::BlockReduceSum<DTYPE_X, false>(tempTensor1, tempTensor1, AscendC::MASK_PLACEHOLDER, 1,
    DEFAULT_BLK_STRIDE, DEFAULT_BLK_STRIDE, DEFAULT_REP_STRIDE);
AscendC::PipeBarrier<PIPE_V>();

### 3.6.7 矩阵计算


#### 3.6.7.1 通过BT Buffer实现高效的bias计算


AscendC::SetVectorMask<DTYPE_X>(0, blockNum1);
AscendC::BlockReduceSum<DTYPE_X, false>(zLocal, tempTensor1, AscendC::MASK_PLACEHOLDER, 1,
    DEFAULT_BLK_STRIDE, DEFAULT_BLK_STRIDE, DEFAULT_REP_STRIDE);
AscendC::PipeBarrier<PIPE_V>();
AscendC::SetMaskNorm();
...
【BlockReduceSum + WholeReduceSum操作】
...
pipe.InitBuffer(calcBuf, totalLength * sizeof(DTYPE));
AscendC::LocalTensor<DTYPE> tempTensor1 = calcBuf.Get<DTYPE>();
constexpr uint32_t c0Count = BLK_LEN / sizeof(DTYPE);
const uint32_t blockNum0 = (totalLength + c0Count - 1) / c0Count;
AscendC::SetMaskCount();
AscendC::SetVectorMask<DTYPE>(0, totalLength);
AscendC::BlockReduceSum<DTYPE, false>(tempTensor1, xLocal, 1, AscendC::MASK_PLACEHOLDER,
    DEFAULT_BLK_STRIDE, DEFAULT_BLK_STRIDE, DEFAULT_REP_STRIDE);
AscendC::PipeBarrier<PIPE_V>();
AscendC::SetVectorMask<DTYPE>(0, blockNum0);
AscendC::WholeReduceSum<DTYPE, false>(zLocal, tempTensor1, 1, AscendC::MASK_PLACEHOLDER,
    DEFAULT_BLK_STRIDE, DEFAULT_BLK_STRIDE, DEFAULT_REP_STRIDE);
AscendC::PipeBarrier<PIPE_V>();
AscendC::SetMaskNorm();
...
3.6.7 矩阵计算
3.6.7.1 通过BT Buffer 实现高效的bias 计算
【优先级】高
【描述】算子中进行带bias的矩阵乘计算时，可将bias数据搬运至C2(Bias Table
Buffer)上，调用一次Mmad接口实现矩阵乘加bias的计算，或者直接调用Matmul高阶
API完成功能。相比于先将矩阵乘的结果从CO1(L0C)搬运到GM上，再搬运到UB上进
行加bias的过程，减少了数据搬运的次数，可提升内存使用效率。数据流图对比如
下：
图3-105 反例数据流图

图3-106 正例数据流图
【反例】
该算子进行带bias的矩阵乘计算时，过程如下：
●
将矩阵乘的计算结果从CO1(L0C)搬运到workspace(GM)上；
●
从workspace搬运到UB上；
●
在UB上进行加bias的运算；
●
最后将结果搬运到GM。
当循环n次该计算过程，则分别增加了n次CO1->workspace、workspace->UB的搬
运。
// 该样例仅做示例说明，非完整代码，省略了部分同步控制代码
public:
    __aicore__ inline KernelSample()
    {
        aSize = m * k;
        bSize = k * n;
        cSize = m * n;
    }
    __aicore__ inline void Init(__gm__ uint8_t *a, __gm__ uint8_t *b, __gm__ uint8_t *bias, __gm__ uint8_t *c)
    {
        aGM.SetGlobalBuffer((__gm__ half *)a);
        bGM.SetGlobalBuffer((__gm__ half *)b);
        cGM.SetGlobalBuffer((__gm__ float *)c);
        biasGM.SetGlobalBuffer((__gm__ float *)bias);
        pipe.InitBuffer(inQueueA1, 1, aSize * sizeof(half));
        pipe.InitBuffer(inQueueA2, 1, aSize * sizeof(half));
        pipe.InitBuffer(inQueueB1, 1, bSize * sizeof(half));
        pipe.InitBuffer(inQueueB2, 2, bSize * sizeof(half));
        pipe.InitBuffer(outQueueCO1, 1, cSize * sizeof(float));
        pipe.InitBuffer(inQueueBias, 1, n * sizeof(float));
        pipe.InitBuffer(inQueueSrc0, 1, cSize * sizeof(float));
        pipe.InitBuffer(outQueueDst, 1, cSize * sizeof(float));
    }
    __aicore__ inline void Process()
    {
        CopyIn();
        SplitA();
        SplitB();
        Compute();
        CopyOut();
        CopyIn1();
        Compute1();
        CopyOut1();
    }
private:
    __aicore__ inline void CopyIn()
    {
        LocalTensor<half> a1Local = inQueueA1.AllocTensor<half>();
        LocalTensor<half> b1Local = inQueueB1.AllocTensor<half>();
        LocalTensor<float> biasLocal = inQueueBias.AllocTensor<float>();

        Nd2NzParams dataCopyA1Params;
        dataCopyA1Params.ndNum = 1;
        dataCopyA1Params.nValue = m;
        dataCopyA1Params.dValue = k;
        dataCopyA1Params.srcNdMatrixStride = 0;
        dataCopyA1Params.srcDValue = k;
        dataCopyA1Params.dstNzC0Stride = m;
        dataCopyA1Params.dstNzNStride = 1;
        dataCopyA1Params.dstNzMatrixStride = 0;
        DataCopy(a1Local, aGM, dataCopyA1Params);
        Nd2NzParams dataCopyB1Params;
        dataCopyB1Params.ndNum = 1;
        dataCopyB1Params.nValue = k;
        dataCopyB1Params.dValue = n;
        dataCopyB1Params.srcNdMatrixStride = 0;
        dataCopyB1Params.srcDValue = n;
        dataCopyB1Params.dstNzC0Stride = k;
        dataCopyB1Params.dstNzNStride = 1;
        dataCopyB1Params.dstNzMatrixStride = 0;
        DataCopy(b1Local, bGM, dataCopyB1Params);
        // 将bias搬运到UB
        DataCopy(biasLocal, biasGM, n);
        inQueueA1.EnQue(a1Local);
        inQueueB1.EnQue(b1Local);
        inQueueBias.EnQue(biasLocal);
    }
    __aicore__ inline void SplitA()
    {
        ...
    }
    __aicore__ inline void SplitB()
    {
        ...
    }
    __aicore__ inline void Compute()
    {
        LocalTensor<half> a2Local = inQueueA2.DeQue<half>();
        LocalTensor<half> b2Local = inQueueB2.DeQue<half>();
        LocalTensor<float> c1Local = outQueueCO1.AllocTensor<float>();
        MmadParams mmadParams;
        mmadParams.m = m;
        mmadParams.n = n;
        mmadParams.k = k;
        // 矩阵乘
        Mmad(c1Local, a2Local, b2Local, mmadParams); // m*n
        outQueueCO1.EnQue<float>(c1Local);
        inQueueA2.FreeTensor(a2Local);
        inQueueB2.FreeTensor(b2Local);
    }
    __aicore__ inline void CopyOut()
    {
        LocalTensor<float> c1Local = outQueueCO1.DeQue<float>();
        GM_ADDR usrWorkspace = AscendC::GetUserWorkspace(workspace);
        xGm.SetGlobalBuffer((__gm__ float *)(usrWorkspace));
        FixpipeParamsV220 fixpipeParams;
        fixpipeParams.nSize = n;
        fixpipeParams.mSize = m;
        fixpipeParams.srcStride = m;
        fixpipeParams.dstStride = n;
        fixpipeParams.ndNum = 1;
        fixpipeParams.srcNdStride = 0;
        fixpipeParams.dstNdStride = 0;
        // 将矩阵乘的计算结果从CO1搬运到workspace
        Fixpipe(xGm, c1Local, fixpipeParams);
        outQueueCO1.FreeTensor(c1Local);
    }

    __aicore__ inline void CopyIn1()
    {
        PipeBarrier<PIPE_ALL>();
        // 将矩阵乘的计算结果从workspace搬运到UB
        LocalTensor<float> src0Local = inQueueSrc0.AllocTensor<float>();
        DataCopy(src0Local, xGm, cSize);
        inQueueSrc0.EnQue(src0Local);
    }
    __aicore__ inline void Compute1()
    {
        LocalTensor<float> src0Local = inQueueSrc0.DeQue<float>();
        LocalTensor<float> biasLocal = inQueueBias.DeQue<float>();
        LocalTensor<float> dstLocal = outQueueDst.AllocTensor<float>();
        BinaryRepeatParams addRepeatParams;
        addRepeatParams.dstRepStride = 8;
        addRepeatParams.src0RepStride = 8;
        addRepeatParams.src1RepStride = 0;
        // 加bias的运算
        Add(dstLocal, src0Local, biasLocal, 32, m, addRepeatParams);
        outQueueDst.EnQue<float>(dstLocal);
        inQueueSrc0.FreeTensor(src0Local);
        inQueueBias.FreeTensor(biasLocal);
    }
    __aicore__ inline void CopyOut1()
    {
        ...
    }
private:
    TPipe pipe;
    TQue<TPosition::A1, 1> inQueueA1;
    TQue<TPosition::A2, 1> inQueueA2;
    TQue<TPosition::B1, 1> inQueueB1;
    TQue<TPosition::B2, 1> inQueueB2;
    TQue<TPosition::VECIN, 1> inQueueBias;
    TQue<TPosition::VECIN, 1> inQueueSrc0;
    TQue<TPosition::VECOUT, 1> outQueueDst;
    GlobalTensor<half> aGM;
    GlobalTensor<half> bGM;
    GlobalTensor<float> cGM;
    GlobalTensor<float> biasGM;
    uint16_t m = 32, k = 32, n = 32;
    uint16_t aSize, bSize, cSize;  
...
【正例】
该算子进行带bias的矩阵乘计算时，先将bias搬运到BT上，调用一次Mmad接口实现矩
阵乘加bias的计算。
...
// 该样例仅做示例说明，非完整代码，省略了部分同步控制代码
public:
    __aicore__ inline KernelSample()
    {
        aSize = m * k;
        bSize = k * n;
        cSize = m * n;
    }
    __aicore__ inline void Init(__gm__ uint8_t *a, __gm__ uint8_t *b, __gm__ uint8_t *bias, __gm__ uint8_t *c)
    {
        aGM.SetGlobalBuffer((__gm__ half *)a);
        bGM.SetGlobalBuffer((__gm__ half *)b);
        cGM.SetGlobalBuffer((__gm__ float *)c);
        biasGM.SetGlobalBuffer((__gm__ float *)bias);
        pipe.InitBuffer(inQueueA1, 1, aSize * sizeof(half));
        pipe.InitBuffer(inQueueA2, 1, aSize * sizeof(half));
        pipe.InitBuffer(inQueueB1, 1, bSize * sizeof(half));
        pipe.InitBuffer(inQueueB2, 2, bSize * sizeof(half));
        pipe.InitBuffer(outQueueCO1, 1, cSize * sizeof(float));

        pipe.InitBuffer(inQueueC1, 1, n * sizeof(float));
        pipe.InitBuffer(outQueueC2, 1, n * sizeof(float));
    }
    __aicore__ inline void Process()
    {
        CopyIn();
        SplitA();
        SplitB();
        SplitBias();
        Compute();
        CopyOut();
    }
private:
    __aicore__ inline void CopyIn()
    {
        LocalTensor<half> a1Local = inQueueA1.AllocTensor<half>();
        LocalTensor<half> b1Local = inQueueB1.AllocTensor<half>();
        LocalTensor<float> bias1Local = inQueueC1.AllocTensor<float>();
        Nd2NzParams dataCopyA1Params;
        dataCopyA1Params.ndNum = 1;
        dataCopyA1Params.nValue = m;
        dataCopyA1Params.dValue = k;
        dataCopyA1Params.srcNdMatrixStride = 0;
        dataCopyA1Params.srcDValue = k;
        dataCopyA1Params.dstNzC0Stride = m;
        dataCopyA1Params.dstNzNStride = 1;
        dataCopyA1Params.dstNzMatrixStride = 0;
        DataCopy(a1Local, aGM, dataCopyA1Params);
        Nd2NzParams dataCopyB1Params;
        dataCopyB1Params.ndNum = 1;
        dataCopyB1Params.nValue = k;
        dataCopyB1Params.dValue = n;
        dataCopyB1Params.srcNdMatrixStride = 0;
        dataCopyB1Params.srcDValue = n;
        dataCopyB1Params.dstNzC0Stride = k;
        dataCopyB1Params.dstNzNStride = 1;
        dataCopyB1Params.dstNzMatrixStride = 0;
        DataCopy(b1Local, bGM, dataCopyB1Params);
        // 将bias从GM搬运到L1
        DataCopy(bias1Local, biasGM, n);
        inQueueA1.EnQue(a1Local);
        inQueueB1.EnQue(b1Local);
        inQueueC1.EnQue(bias1Local);
    }
    __aicore__ inline void SplitA()
    {
        ...
    }
    __aicore__ inline void SplitB()
    {
        ...
    }
    __aicore__ inline void SplitBias()
    {
        LocalTensor<float> bias1Local = inQueueC1.DeQue<float>();
        LocalTensor<float> bias2Local = outQueueC2.AllocTensor<float>();
        // 将bias从L1搬运到BT
        DataCopy(bias2Local, bias1Local, { 1, (uint16_t)(n * sizeof(float) / 64), 0, 0 });
        outQueueC2.EnQue<float>(bias2Local);
        inQueueC1.FreeTensor(bias1Local);
    }
    __aicore__ inline void Compute()
    {
        LocalTensor<half> a2Local = inQueueA2.DeQue<half>();
        LocalTensor<half> b2Local = inQueueB2.DeQue<half>();
        LocalTensor<float> bias2Local = outQueueC2.DeQue<float>();

#### 3.6.7.2 通过FP Buffer存放量化参数实现高效随路量化


LocalTensor<float> c1Local = outQueueCO1.AllocTensor<float>();
        MmadParams mmadParams;
        mmadParams.m = m;
        mmadParams.n = n;
        mmadParams.k = k;
        mmadParams.cmatrixInitVal = false;
        // 矩阵乘
        Mmad(c1Local, a2Local, b2Local, bias2Local, mmadParams);
        outQueueCO1.EnQue<float>(c1Local);
        inQueueA2.FreeTensor(a2Local);
        inQueueB2.FreeTensor(b2Local);
        outQueueC2.FreeTensor(bias2Local);
    }
    __aicore__ inline void CopyOut()
    {
        LocalTensor<float> c1Local = outQueueCO1.DeQue<float>();
        FixpipeParamsV220 fixpipeParams;
        fixpipeParams.nSize = n;
        fixpipeParams.mSize = m;
        fixpipeParams.srcStride = m;
        fixpipeParams.dstStride = n;
        fixpipeParams.ndNum = 1;
        fixpipeParams.srcNdStride = 0;
        fixpipeParams.dstNdStride = 0;
        Fixpipe(cGM, c1Local, fixpipeParams);
        outQueueCO1.FreeTensor(c1Local);
    }
private:
    TPipe pipe;
    TQue<TPosition::A1, 1> inQueueA1;
    TQue<TPosition::A2, 1> inQueueA2;
    TQue<TPosition::B1, 1> inQueueB1;
    TQue<TPosition::B2, 1> inQueueB2;
    TQue<TPosition::CO1, 1> outQueueCO1;
    TQue<TPosition::C1, 1> inQueueC1;
    TQue<TPosition::C2, 1> outQueueC2;
    GlobalTensor<half> aGM;
    GlobalTensor<half> bGM;
    GlobalTensor<float> cGM;
    GlobalTensor<float> biasGM;
    uint16_t m = 32, k = 32, n = 32;
    uint16_t aSize, bSize, cSize; 
3.6.7.2 通过FP Buffer 存放量化参数实现高效随路量化
【优先级】高
【描述】算子实现中对矩阵乘结果进行量化计算时，可将量化参数搬运到C2PIPE2GM
（Fixpipe Buffer）上，调用一次Fixpipe接口实现矩阵乘结果的量化计算。相比于将矩
阵乘的结果从CO1（L0C）搬运到GM，再从GM搬运到UB，在UB进行量化计算的过
程，数据搬运的次数更少，内存使用效率更高。
说明
本性能优化手段仅针对Atlas A2 训练系列产品/Atlas A2 推理系列产品生效。

图3-107 反例数据流图
图3-108 正例数据流图
【反例】
对矩阵乘结果进行量化计算的过程如下：
●
将矩阵乘的结果从CO1搬运到workspace上；
●
再从workspace搬运到UB上；
●
将量化参数搬运到UB上，和矩阵乘的结果一起在UB上进行一系列量化计算；
●
将最终量化结果从UB搬运到GM上。
相比于正确示例多增加了CO1->workspace、workspace->UB的搬运过程和量化的
vector计算。
...
// 该样例仅做示例说明，非完整代码，省略了部分同步控制代码
public:
    __aicore__ inline KernelSample()
    {
        aSize = m * k;
        bSize = k * n;
        cSize = m * n;
    }
    __aicore__ inline void Init(__gm__ uint8_t *a, __gm__ uint8_t *b, __gm__ uint8_t *c, __gm__ uint8_t 
*deqTensor)
    {
        aGM.SetGlobalBuffer((__gm__ half *)a);
        bGM.SetGlobalBuffer((__gm__ half *)b);
        cGM.SetGlobalBuffer((__gm__ float *)c);
        deqGM.SetGlobalBuffer((__gm__ half *)deqTensor);
        pipe.InitBuffer(inQueueA1, 1, aSize * sizeof(half));
        pipe.InitBuffer(inQueueA2, 1, aSize * sizeof(half));
        pipe.InitBuffer(inQueueB1, 1, bSize * sizeof(half));
        pipe.InitBuffer(inQueueB2, 2, bSize * sizeof(half));
        pipe.InitBuffer(outQueueCO1, 1, cSize * sizeof(float));
        pipe.InitBuffer(inQueueSrc0, 1, cSize * sizeof(float));
        pipe.InitBuffer(inQueueTmp, 1, cSize * sizeof(half));

        pipe.InitBuffer(inQueueDeq, 1, cSize * sizeof(half));
        pipe.InitBuffer(outQueueDst, 1, cSize * sizeof(int8_t));
    }
    __aicore__ inline void Process()
    {
        CopyIn();
        SplitA();
        SplitB();
        Compute();
        CopyOut();
        CopyIn1();
        Compute1();
        CopyOut1();
    }
private:
    __aicore__ inline void CopyIn()
    {
        LocalTensor<half> a1Local = inQueueA1.AllocTensor<half>();
        LocalTensor<half> b1Local = inQueueB1.AllocTensor<half>();
        LocalTensor<half> deqLocal = inQueueDeq.AllocTensor<half>();
        Nd2NzParams dataCopyA1Params;
        dataCopyA1Params.ndNum = 1;
        dataCopyA1Params.nValue = m;
        dataCopyA1Params.dValue = k;
        dataCopyA1Params.srcNdMatrixStride = 0;
        dataCopyA1Params.srcDValue = k;
        dataCopyA1Params.dstNzC0Stride = m;
        dataCopyA1Params.dstNzNStride = 1;
        dataCopyA1Params.dstNzMatrixStride = 0;
        DataCopy(a1Local, aGM, dataCopyA1Params);
        Nd2NzParams dataCopyB1Params;
        dataCopyB1Params.ndNum = 1;
        dataCopyB1Params.nValue = k;
        dataCopyB1Params.dValue = n;
        dataCopyB1Params.srcNdMatrixStride = 0;
        dataCopyB1Params.srcDValue = n;
        dataCopyB1Params.dstNzC0Stride = k;
        dataCopyB1Params.dstNzNStride = 1;
        dataCopyB1Params.dstNzMatrixStride = 0;
        DataCopy(b1Local, bGM, dataCopyB1Params);
        // 将量化参数搬运到UB
        DataCopy(deqLocal, deqGM, cSize);
        inQueueA1.EnQue(a1Local);
        inQueueB1.EnQue(b1Local);
        inQueueDeq.EnQue(deqLocal);
    }
    __aicore__ inline void SplitA()
    {
        ...
    }
    __aicore__ inline void SplitB()
    {
        ...
    }
    __aicore__ inline void Compute()
    {
        LocalTensor<half> a2Local = inQueueA2.DeQue<half>();
        LocalTensor<half> b2Local = inQueueB2.DeQue<half>();
        LocalTensor<float> c1Local = outQueueCO1.AllocTensor<float>();
        MmadParams mmadParams;
        mmadParams.m = m;
        mmadParams.n = n;
        mmadParams.k = k;
        // 矩阵乘
        Mmad(c1Local, a2Local, b2Local, mmadParams); // m*n
        outQueueCO1.EnQue<float>(c1Local);

        inQueueA2.FreeTensor(a2Local);
        inQueueB2.FreeTensor(b2Local);
    }
    __aicore__ inline void CopyOut()
    {
        LocalTensor<float> c1Local = outQueueCO1.DeQue<float>();
        GM_ADDR usrWorkspace = AscendC::GetUserWorkspace(workspace);
        xGm.SetGlobalBuffer((__gm__ float *)(usrWorkspace));
        FixpipeParamsV220 fixpipeParams;
        fixpipeParams.nSize = n;
        fixpipeParams.mSize = m;
        fixpipeParams.srcStride = m;
        fixpipeParams.dstStride = n;
        fixpipeParams.ndNum = 1;
        fixpipeParams.srcNdStride = 0;
        fixpipeParams.dstNdStride = 0;
        // 将矩阵乘的计算结果从CO1搬运到workspace
        Fixpipe(xGm, c1Local, fixpipeParams);
        outQueueCO1.FreeTensor(c1Local);
    }
    __aicore__ inline void CopyIn1()
    {
        // 将矩阵乘的计算结果从workspace搬运到UB
        LocalTensor<float> src0Local = inQueueSrc0.AllocTensor<float>();
        DataCopy(src0Local, xGm, cSize);
        inQueueSrc0.EnQue(src0Local);
    }
    __aicore__ inline void Compute1()
    {
        LocalTensor<float> src0Local = inQueueSrc0.DeQue<float>();
        LocalTensor<half> tmpLocal = inQueueTmp.AllocTensor<half>();
        LocalTensor<half> deqLocal = inQueueDeq.DeQue<half>();
        LocalTensor<int8_t> dstLocal = outQueueDst.AllocTensor<int8_t>();
        // 量化计算
        Cast(tmpLocal, src0Local, RoundMode::CAST_NONE, cSize);
        LocalTensor<half> tmpHalfBuffer = src0Local.ReinterpretCast<half>();
        Mul(tmpHalfBuffer, tmpLocal, deqLocal, cSize);
        Cast(dstLocal, tmpHalfBuffer, RoundMode::CAST_NONE, cSize);
        outQueueDst.EnQue<int8_t>(dstLocal);
        inQueueSrc0.FreeTensor(src0Local);
        inQueueTmp.FreeTensor(tmpLocal);
        inQueueDeq.FreeTensor(deqLocal);
    }
    __aicore__ inline void CopyOut1()
    {
        ...
    }
private:
    TPipe pipe;
    TQue<TPosition::A1, 1> inQueueA1;
    TQue<TPosition::A2, 1> inQueueA2;
    TQue<TPosition::B1, 1> inQueueB1;
    TQue<TPosition::B2, 1> inQueueB2;
    TQue<TPosition::CO1, 1> outQueueCO1;
    TQue<TPosition::VECIN, 1> inQueueDeq;
    TQue<TPosition::VECIN, 1> inQueueSrc0;
    TQue<TPosition::VECCALC, 1> inQueueTmp;
    TQue<TPosition::VECOUT, 1> outQueueDst;
    GlobalTensor<half> aGM;
    GlobalTensor<half> bGM;
    GlobalTensor<float> cGM;
    GlobalTensor<float> biasGM;
    uint16_t m = 32, k = 32, n = 32;
    uint16_t aSize, bSize, cSize;
    ...
【正例】

该算子对矩阵乘的结果进行量化计算时，可将量化参数搬运到FB(Fixpipe Buffer)上，
调用一次Fixpipe接口实现矩阵乘结果的量化计算。
...
public:
    __aicore__ inline KernelSample()
    {
        aSize = m * k;
        bSize = k * n;
        cSize = m * n;
        QuantSize = n;
    }
    __aicore__ inline void Init(__gm__ uint8_t *a, __gm__ uint8_t *b, __gm__ uint8_t *c, __gm__ uint8_t 
*deqTensor)
    {
        aGM.SetGlobalBuffer((__gm__ half *)a);
        bGM.SetGlobalBuffer((__gm__ half *)b);
        cGM.SetGlobalBuffer((__gm__ float *)c);
        deqGM.SetGlobalBuffer((__gm__ uint64_t *)deqTensor);
        pipe.InitBuffer(inQueueA1, 1, aSize * sizeof(half));
        pipe.InitBuffer(inQueueA2, 1, aSize * sizeof(half));
        pipe.InitBuffer(inQueueB1, 1, bSize * sizeof(half));
        pipe.InitBuffer(inQueueB2, 2, bSize * sizeof(half));
        pipe.InitBuffer(outQueueCO1, 1, cSize * sizeof(float));
        pipe.InitBuffer(inQueueDeq1, 1, QuantSize * sizeof(uint64_t));
        pipe.InitBuffer(inQueueDeq, 1, QuantSize * sizeof(uint64_t));
    }
    __aicore__ inline void Process()
    {
        CopyIn();
        SplitA();
        SplitB();
        SplitDeq();
        Compute();
        CopyOut();
    }
private:
    __aicore__ inline void CopyIn()
    {
        LocalTensor<half> a1Local = inQueueA1.AllocTensor<half>();
        LocalTensor<half> b1Local = inQueueB1.AllocTensor<half>();
        LocalTensor<uint64_t> deq1Local = inQueueDeq1.AllocTensor<uint64_t>();
        Nd2NzParams dataCopyA1Params;
        dataCopyA1Params.ndNum = 1;
        dataCopyA1Params.nValue = m;
        dataCopyA1Params.dValue = k;
        dataCopyA1Params.srcNdMatrixStride = 0;
        dataCopyA1Params.srcDValue = k;
        dataCopyA1Params.dstNzC0Stride = m;
        dataCopyA1Params.dstNzNStride = 1;
        dataCopyA1Params.dstNzMatrixStride = 0;
        DataCopy(a1Local, aGM, dataCopyA1Params);
        Nd2NzParams dataCopyB1Params;
        dataCopyB1Params.ndNum = 1;
        dataCopyB1Params.nValue = k;
        dataCopyB1Params.dValue = n;
        dataCopyB1Params.srcNdMatrixStride = 0;
        dataCopyB1Params.srcDValue = n;
        dataCopyB1Params.dstNzC0Stride = k;
        dataCopyB1Params.dstNzNStride = 1;
        dataCopyB1Params.dstNzMatrixStride = 0;
        DataCopy(b1Local, bGM, dataCopyB1Params);
        // 将量化参数搬运到L1上
        DataCopy(deq1Local, deqGM, QuantSize);
        inQueueA1.EnQue(a1Local);
        inQueueB1.EnQue(b1Local);

        inQueueDeq.EnQue(deq1Local);
    }
    __aicore__ inline void SplitA()
    {
        ...
    }
    __aicore__ inline void SplitB()
    {
        ...
    }
    __aicore__ inline void SplitDeq()
    {
        LocalTensor<uint64_t> deq1Local = inQueueDeq1.DeQue<uint64_t>();
        LocalTensor<uint64_t> deqLocal = inQueueDeq.AllocTensor<uint64_t>();
        // 将量化参数从L1->FB
        DataCopy(deqLocal, deq1Local, { 1, (uint16_t)(QuantSize * sizeof(uint64_t) / 128), 0, 0 });
        inQueueDeq.EnQue<uint64_t>(deqLocal);
        inQueueDeq1.FreeTensor(deq1Local);
    }
    __aicore__ inline void Compute()
    {
        LocalTensor<half> a2Local = inQueueA2.DeQue<half>();
        LocalTensor<half> b2Local = inQueueB2.DeQue<half>();
        LocalTensor<float> c1Local = outQueueCO1.AllocTensor<float>();
        MmadParams mmadParams;
        mmadParams.m = m;
        mmadParams.n = n;
        mmadParams.k = k;
        // 矩阵乘
        Mmad(c1Local, a2Local, b2Local, mmadParams); // m*n
        outQueueCO1.EnQue<float>(c1Local);
        inQueueA2.FreeTensor(a2Local);
        inQueueB2.FreeTensor(b2Local);
    }
    __aicore__ inline void CopyOut()
    {
        LocalTensor<float> c1Local = outQueueCO1.DeQue<float>();
        LocalTensor<uint64_t> deqLocal = inQueueDeq.DeQue<uint64_t>();
        SetFixpipeNz2ndFlag(1, 0, 0);
        DataCopyCO12DstParams dataCopyParams;
        dataCopyParams.nSize = n;
        dataCopyParams.mSize = m;
        dataCopyParams.srcStride = m;
        dataCopyParams.dstStride = n;
        dataCopyParams.quantPre = QuantMode_t::VQF322B8_PRE;
        dataCopyParams.nz2ndEn = true;
        // 将矩阵乘进行量化后的计算结果搬出
        DataCopy(cGM, c1Local, DataCopyCO12DstParams);
        outQueueCO1.FreeTensor(c1Local);
    }
private:
    TPipe pipe;
    TQue<QuePosition::A1, 1> inQueueA1;
    TQue<QuePosition::A2, 1> inQueueA2;
    TQue<QuePosition::B1, 1> inQueueB1;
    TQue<QuePosition::B2, 1> inQueueB2;
    TQue<QuePosition::C1, 1> inQueueDeq1;
    TQue<QuePosition::C2PIPE2GM, 1> inQueueDeq;
    TQue<QuePosition::CO1, 1> outQueueCO1;
    GlobalTensor<half> aGM;
    GlobalTensor<half> bGM;
    GlobalTensor<float> cGM;
    GlobalTensor<uint64_t> deqTensorGM;
    uint16_t m = 32, k = 32, n = 32;
    uint16_t aSize, bSize, cSize, QuantSize;
    ...

#### 3.6.7.3 通过L0C Buffer数据暂存实现高效的矩阵乘结果累加


3.6.7.3 通过L0C Buffer 数据暂存实现高效的矩阵乘结果累加
【优先级】高 
【描述】算子实现中对矩阵乘的结果进行累加时（比如矩阵A1 * B1 + A2 * B2...结果的
累加），可将前一次矩阵乘的结果暂存在CO1（L0C）上，调用Mmad接口实现矩阵乘
结果累加。相比于每次矩阵乘的结果从CO1搬运到GM上，再搬运到UB上进行累加计
算，可减少数据搬运的次数，提升内存使用效率。
图3-109 反例数据流图
图3-110 正例数据流图
【反例】
优化前，算子进行2次矩阵乘结果累加的过程如下：
●
将前一次矩阵乘的计算结果从CO1搬运到workspace上，再从workspace搬运到
UB上；
●
下一次矩阵乘计算重复完成上述步骤将结果搬运到UB上；
●
在UB上将2次矩阵乘的结果相加。
当需要累加n次矩阵乘时，分别增加了n次CO1->workspace、workspace->UB搬运以
及n次Add运算。
...
// 该样例仅做示例说明，非完整代码，省略了部分同步控制代码
public:
    __aicore__ inline KernelSample()
    {
        aSize = m * k;
        bSize = k * n;
        cSize = m * n;
    }
    __aicore__ inline void Init(__gm__ uint8_t *a, __gm__ uint8_t *b, __gm__ uint8_t *c)
    {
        aGM.SetGlobalBuffer((__gm__ half *)a);
        bGM.SetGlobalBuffer((__gm__ half *)b);
        cGM.SetGlobalBuffer((__gm__ float *)c);
        pipe.InitBuffer(inQueueA1, 1, aSize * sizeof(half));
        pipe.InitBuffer(inQueueA2, 1, aSize * sizeof(half));

        pipe.InitBuffer(inQueueB1, 1, bSize * sizeof(half));
        pipe.InitBuffer(inQueueB2, 2, bSize * sizeof(half));
        pipe.InitBuffer(outQueueCO1, 1, cSize * sizeof(float));
        pipe.InitBuffer(inQueueSrc0, 1, cSize * sizeof(float));
        pipe.InitBuffer(inQueueSrc1, 1, cSize * sizeof(float));
        pipe.InitBuffer(outQueueDst, 1, cSize * sizeof(float));
    }
    __aicore__ inline void Process()
    {
        // 第一次矩阵乘计算
        CopyIn();
        SplitA();
        SplitB();
        Compute();
        // 将第一次矩阵乘的结果搬出
        CopyOut();
        // 将第一次矩阵乘的结果搬运到UB
        CopyIn1();
        // 第二次矩阵乘计算
        Compute1();
        // 将第一次矩阵乘的结果搬出
        CopyOut1();
        // 将第二次矩阵乘的结果搬运到UB
        CopyIn1();
        // 将两次矩阵乘的结果累加
        Compute2();
        CopyOut2();
    }
private:
    __aicore__ inline void CopyIn()
    {
        LocalTensor<half> a1Local = inQueueA1.AllocTensor<half>();
        LocalTensor<half> b1Local = inQueueB1.AllocTensor<half>();
        Nd2NzParams dataCopyA1Params;
        dataCopyA1Params.ndNum = 1;
        dataCopyA1Params.nValue = m;
        dataCopyA1Params.dValue = k;
        dataCopyA1Params.srcNdMatrixStride = 0;
        dataCopyA1Params.srcDValue = k;
        dataCopyA1Params.dstNzC0Stride = m;
        dataCopyA1Params.dstNzNStride = 1;
        dataCopyA1Params.dstNzMatrixStride = 0;
        DataCopy(a1Local, aGM, dataCopyA1Params);
        Nd2NzParams dataCopyB1Params;
        dataCopyB1Params.ndNum = 1;
        dataCopyB1Params.nValue = k;
        dataCopyB1Params.dValue = n;
        dataCopyB1Params.srcNdMatrixStride = 0;
        dataCopyB1Params.srcDValue = n;
        dataCopyB1Params.dstNzC0Stride = k;
        dataCopyB1Params.dstNzNStride = 1;
        dataCopyB1Params.dstNzMatrixStride = 0;
        DataCopy(b1Local, bGM, dataCopyB1Params);
        inQueueA1.EnQue<half>(a1Local);
        inQueueB1.EnQue<half>(b1Local);
    }
    __aicore__ inline void SplitA()
    {
        ...
    }
    __aicore__ inline void SplitB()
    {
        ...
    }
    __aicore__ inline void Compute()

    {
        LocalTensor<half> a2Local = inQueueA2.DeQue<half>();
        LocalTensor<half> b2Local = inQueueB2.DeQue<half>();
        LocalTensor<float> c1Local = outQueueCO1.AllocTensor<float>();
        MmadParams mmadParams;
        mmadParams.m = m;
        mmadParams.n = n;
        mmadParams.k = k;
        // 矩阵乘
        Mmad(c1Local, a2Local, b2Local, mmadParams);
        outQueueCO1.EnQue<float>(c1Local);
        inQueueA2.EnQue<half>(a2Local);
        inQueueB2.EnQue<half>(b2Local);
    }
    __aicore__ inline void CopyOut()
    {
        LocalTensor<float> c1Local = outQueueCO1.DeQue<float>();
        GM_ADDR usrWorkspace = AscendC::GetUserWorkspace(workspace);
        xGm.SetGlobalBuffer((__gm__ float *)(usrWorkspace));
        FixpipeParamsV220 fixpipeParams;
        fixpipeParams.nSize = n;
        fixpipeParams.mSize = m;
        fixpipeParams.srcStride = m;
        fixpipeParams.dstStride = n;
        fixpipeParams.ndNum = 1;
        fixpipeParams.srcNdStride = 0;
        fixpipeParams.dstNdStride = 0;
        // 将矩阵乘的计算结果从CO1搬运到workspace
        Fixpipe(xGm, c1Local, fixpipeParams);
        outQueueCO1.EnQue<float>(c1Local);
    }
    __aicore__ inline void CopyIn1()
    {
        LocalTensor<float> src0Local = inQueueSrc0.AllocTensor<float>();
        // 将矩阵乘的计算结果从workspace搬运到UB
        DataCopy(src0Local, xGm, cSize);
        inQueueSrc0.EnQue<float>(src0Local);
    }
    __aicore__ inline void Compute1()
    {
        LocalTensor<half> a2Local = inQueueA2.DeQue<half>();
        LocalTensor<half> b2Local = inQueueB2.DeQue<half>();
        LocalTensor<float> c1Local = outQueueCO1.DeQue<float>();
        MmadParams mmadParams;
        mmadParams.m = m;
        mmadParams.n = n;
        mmadParams.k = k;
        // 矩阵乘
        Mmad(c1Local, a2Local, b2Local, mmadParams);
        outQueueCO1.EnQue<float>(c1Local);
        inQueueA2.FreeTensor(a2Local);
        inQueueB2.FreeTensor(b2Local);
    }
    __aicore__ inline void CopyOut1()
    {
        LocalTensor<float> c1Local = outQueueCO1.DeQue<float>();
        FixpipeParamsV220 fixpipeParams;
        fixpipeParams.nSize = n;
        fixpipeParams.mSize = m;
        fixpipeParams.srcStride = m;
        fixpipeParams.dstStride = n;
        fixpipeParams.ndNum = 1;
        fixpipeParams.srcNdStride = 0;
        fixpipeParams.dstNdStride = 0;
        // 将矩阵乘的计算结果从CO1搬运到workspace
        Fixpipe(xGm, c1Local, fixpipeParams);
        outQueueCO1.FreeTensor(c1Local);
    }
    __aicore__ inline void CopyIn2()

    {
        PipeBarrier<PIPE_ALL>();
        LocalTensor<float> src1Local = inQueueSrc1.AllocTensor<float>();
        // 将矩阵乘的计算结果从workspace搬运到UB
        DataCopy(src1Local, xGm, cSize);
        inQueueSrc1.EnQue<float>(src1Local);
    }
    __aicore__ inline void Compute2()
    {
        LocalTensor<float> src0Local = inQueueSrc0.DeQue<float>();
        LocalTensor<float> src1Local = inQueueSrc1.DeQue<float>();
        LocalTensor<float> dstLocal = outQueueDst.AllocTensor<float>();
        // 两次矩阵乘的结果相加
        Add(dstLocal, src0Local, src1Local, cSize);
        outQueueDst.EnQue<float>(dstLocal);
        inQueueSrc0.FreeTensor(src0Local);
        inQueueSrc1.FreeTensor(src1Local);
    }
    __aicore__ inline void CopyOut2()
    {
        ...
    }
private:
    TPipe pipe;
    TQue<TPosition::A1, 1> inQueueA1;
    TQue<TPosition::A2, 1> inQueueA2;
    TQue<TPosition::B1, 1> inQueueB1;
    TQue<TPosition::B2, 1> inQueueB2;
    TQue<TPosition::CO1, 1> outQueueCO1;
    TQue<TPosition::VECIN, 1> inQueueSrc0;
    TQue<TPosition::VECIN, 1> inQueueSrc1;
    TQue<TPosition::VECOUT, 1> outQueueDst;
    GlobalTensor<half> aGM;
    GlobalTensor<half> bGM;
    GlobalTensor<float> cGM;
    uint16_t m = 32, k = 32, n = 32;
    uint16_t aSize, bSize, cSize;  
...
【正例】
通过优化，算子对矩阵乘结果累加时，可将前一次矩阵乘的结果暂存在L0C上，通过
Mmad接口参数cmatrixInitVal和cmatrixSource配置C矩阵的初始值，只调用2次
Mmad接口实现2次矩阵乘结果累加。
...
// 该样例仅做示例说明，非完整代码，省略了部分同步控制代码
public:
    __aicore__ inline KernelSample()
    {
        aSize = m * k;
        bSize = k * n;
        cSize = m * n;
    }
    __aicore__ inline void Init(__gm__ uint8_t *a, __gm__ uint8_t *b, __gm__ uint8_t *c)
    {
        aGM.SetGlobalBuffer((__gm__ half *)a);
        bGM.SetGlobalBuffer((__gm__ half *)b);
        cGM.SetGlobalBuffer((__gm__ float *)c);
        pipe.InitBuffer(inQueueA1, 1, aSize * sizeof(half));
        pipe.InitBuffer(inQueueA2, 1, aSize * sizeof(half));
        pipe.InitBuffer(inQueueB1, 1, bSize * sizeof(half));
        pipe.InitBuffer(inQueueB2, 2, bSize * sizeof(half));
        pipe.InitBuffer(outQueueCO1, 1, cSize * sizeof(float));
    }
    __aicore__ inline void Process()
    {
        CopyIn();

        SplitA();
        SplitB();
        Compute();
        CopyOut();
    }
private:
    __aicore__ inline void CopyIn()
    {
        LocalTensor<half> a1Local = inQueueA1.AllocTensor<half>();
        LocalTensor<half> b1Local = inQueueB1.AllocTensor<half>();
        Nd2NzParams dataCopyA1Params;
        dataCopyA1Params.ndNum = 1;
        dataCopyA1Params.nValue = m;
        dataCopyA1Params.dValue = k;
        dataCopyA1Params.srcNdMatrixStride = 0;
        dataCopyA1Params.srcDValue = k;
        dataCopyA1Params.dstNzC0Stride = m;
        dataCopyA1Params.dstNzNStride = 1;
        dataCopyA1Params.dstNzMatrixStride = 0;
        DataCopy(a1Local, aGM, dataCopyA1Params);
        Nd2NzParams dataCopyB1Params;
        dataCopyB1Params.ndNum = 1;
        dataCopyB1Params.nValue = k;
        dataCopyB1Params.dValue = n;
        dataCopyB1Params.srcNdMatrixStride = 0;
        dataCopyB1Params.srcDValue = n;
        dataCopyB1Params.dstNzC0Stride = k;
        dataCopyB1Params.dstNzNStride = 1;
        dataCopyB1Params.dstNzMatrixStride = 0;
        DataCopy(b1Local, bGM, dataCopyB1Params);
        inQueueA1.EnQue(a1Local);
        inQueueB1.EnQue(b1Local);
    }
    __aicore__ inline void SplitA()
    {
        ...
    }
    __aicore__ inline void SplitB()
    {
        ...
    }
    __aicore__ inline void Compute()
    {
        LocalTensor<half> a2Local = inQueueA2.DeQue<half>();
        LocalTensor<half> b2Local = inQueueB2.DeQue<half>();
        LocalTensor<float> c1Local = outQueueCO1.AllocTensor<float>();
        MmadParams mmadParams;
        mmadParams.m = m;
        mmadParams.n = n;
        mmadParams.k = k;
        // 第一次矩阵乘
        Mmad(c1Local, a2Local, b2Local, mmadParams);
        PipeBarrier<PIPE_M>();
        // 第二次矩阵乘累加第一次矩阵乘的结果
        mmadParams.cmatrixInitVal = false;
        Mmad(c1Local, a2Local, b2Local, c1Local, mmadParams);
        outQueueCO1.EnQue<float>(c1Local);
        inQueueA2.FreeTensor(a2Local);
        inQueueB2.FreeTensor(b2Local);
    }
    __aicore__ inline void CopyOut()
    {
        LocalTensor<float> c1Local = outQueueCO1.DeQue<float>();
        FixpipeParamsV220 fixpipeParams;
        fixpipeParams.nSize = n;
        fixpipeParams.mSize = m;

#### 3.6.7.4 较小矩阵长驻L1 Buffer，仅分次搬运较大矩阵


fixpipeParams.srcStride = m;
        fixpipeParams.dstStride = n;
        fixpipeParams.ndNum = 1;
        fixpipeParams.srcNdStride = 0;
        fixpipeParams.dstNdStride = 0;
        Fixpipe(cGM, c1Local, fixpipeParams);
        outQueueCO1.FreeTensor(c1Local);
    }
private:
    TPipe pipe;
    TQue<TPosition::A1, 1> inQueueA1;
    TQue<TPosition::A2, 1> inQueueA2;
    TQue<TPosition::B1, 1> inQueueB1;
    TQue<TPosition::B2, 1> inQueueB2;
    TQue<TPosition::CO1, 1> outQueueCO1;
    GlobalTensor<half> aGM;
    GlobalTensor<half> bGM;
    GlobalTensor<dst_T> cGM;
    uint16_t m = 32, k = 32, n = 32;
    uint16_t aSize, bSize, cSize; 
3.6.7.4 较小矩阵长驻L1 Buffer，仅分次搬运较大矩阵
【优先级】高 
【描述】在进行cube计算时，当L1无法全载左右矩阵时，可以让较小的矩阵长驻于L1
上，只分次搬运较大的矩阵，减少搬运次数。
【反例】
假设L1的大小为512K，左矩阵和右矩阵的大小分别为992K、16K，数据类型为half，
单次无法将左右矩阵全部载入L1中。开发者规划的切分策略为：不切K轴，将左矩阵平
均分成两块A1、A2，shape大小均为[992, 256]；将右矩阵平均分成两块，shape大小
均为[256, 16]。计算时的加载顺序如下：先加载A1矩阵至L1，将B1、B2依次加载并计
算；然后再加载A2至L1，将B1、B2依次加载并计算。

图3-111 反例切分策略图示
...
public:
    __aicore__ inline KernelSample()
    {
        aSize = baseM * baseK;
        bSize = baseK * baseN;
        cSize = m * n;
    }
    __aicore__ inline void Init(__gm__ uint8_t *a, __gm__ uint8_t *b, __gm__ uint8_t *c)
    {
        aGM.SetGlobalBuffer((__gm__ half *)a);
        bGM.SetGlobalBuffer((__gm__ half *)b);
        cGM.SetGlobalBuffer((__gm__ float *)c);
        pipe.InitBuffer(inQueueA1, 1, aSize * sizeof(half));
        pipe.InitBuffer(inQueueA2, 1, aSize * sizeof(half));
        pipe.InitBuffer(inQueueB1, 1, bSize * sizeof(half));
        pipe.InitBuffer(inQueueB2, 2, bSize * sizeof(half));
        pipe.InitBuffer(outQueueCO1, 1, cSize * sizeof(float));
    }
    __aicore__ inline void Process()
    {
        for (uint32_t i = 0; i < 2; i++) {
            CopyInA1(i);
            SplitA();
            for (uint32_t j = 0; j < 2; j++) {
                CopyInB1(j);
                SplitB();
                Compute(i, j);
            }

        }
        CopyOut();
    }
private:
    __aicore__ inline void CopyInA1(uint32_t i)
    {
        LocalTensor<half> a1Local = inQueueA1.AllocTensor<half>();
        // 左矩阵a1/a2分块载入A1
        Nd2NzParams dataCopyA1Params;
        dataCopyA1Params.ndNum = 1;
        dataCopyA1Params.nValue = baseM;
        dataCopyA1Params.dValue = baseK;
        dataCopyA1Params.srcNdMatrixStride = 0;
        dataCopyA1Params.srcDValue = baseK;
        dataCopyA1Params.dstNzC0Stride = baseM;
        dataCopyA1Params.dstNzNStride = 1;
        dataCopyA1Params.dstNzMatrixStride = 0;
        DataCopy(a1Local, aGM[i * baseM * baseK], dataCopyA1Params);
        inQueueA1.EnQue(a1Local);
    }
    __aicore__ inline void SplitA()
    {
        LocalTensor<half> a1Local = inQueueA1.DeQue<half>();
        LocalTensor<half> a2Local = inQueueA2.AllocTensor<half>();
        // 左矩阵a1/a2分块从A1->A2
        LoadData2dParams loadL0AParams;
        loadL0AParams.repeatTimes = baseM * baseK * sizeof(half) / 512;
        loadL0AParams.srcStride = 1;
        loadL0AParams.dstGap = 0;
        LoadData(a2Local, a1Local, loadL0AParams);
        inQueueA2.EnQue(a2Local);
        inQueueA1.FreeTensor(a1Local);
    }
    __aicore__ inline void CopyInB1(uint32_t j)
    {
        LocalTensor<half> b1Local = inQueueB1.AllocTensor<half>();
        // 右矩阵分块b1/b2载入B1
        Nd2NzParams dataCopyB1Params;
        dataCopyB1Params.ndNum = 1;
        dataCopyB1Params.nValue = baseK;
        dataCopyB1Params.dValue = baseN;
        dataCopyB1Params.srcNdMatrixStride = 0;
        dataCopyB1Params.srcDValue = n;
        dataCopyB1Params.dstNzC0Stride = baseK;
        dataCopyB1Params.dstNzNStride = 1;
        dataCopyB1Params.dstNzMatrixStride = 0;
        DataCopy(b1Local, bGM[j * baseN], dataCopyB1Params);
        inQueueB1.EnQue(b1Local);
    }
    __aicore__ inline void SplitB()
    {
        LocalTensor<half> b1Local = inQueueB1.DeQue<half>();
        LocalTensor<half> b2Local = inQueueB2.AllocTensor<half>();
        // 右矩阵分块b1/b2从B1->B2
        LoadData2dTransposeParams loadL0BParams;
        loadL0BParams.startIndex = 0;
        loadL0BParams.repeatTimes = baseK / nBlockSize;
        loadL0BParams.srcStride = 1;
        loadL0BParams.dstGap = 1;
        LoadDataWithTranspose(b2Local, b1Local, loadL0BParams);
        inQueueB2.EnQue(b2Local);
        inQueueB1.FreeTensor(b1Local);
    }
    __aicore__ inline void Compute(uint32_t i, uint32_t j)
    {
        LocalTensor<half> a2Local = inQueueA2.DeQue<half>();
        LocalTensor<half> b2Local = inQueueB2.DeQue<half>();
        LocalTensor<float> c1Local = outQueueCO1.AllocTensor<float>();
        // 矩阵乘

        mmadParams.m = baseM;
        mmadParams.n = baseN;
        mmadParams.k = baseK;
        Mmad(c1Local[i * baseM * baseN + j * m * baseN], a2Local, b2Local, mmadParams);
        outQueueCO1.EnQue<float>(c1Local);
        inQueueA2.FreeTensor(a2Local);
        inQueueB2.FreeTensor(b2Local);
    }
    __aicore__ inline void CopyOut()
    {
        ...
    }
private:
    TPipe pipe;
    TQue<TPosition::A1, 1> inQueueA1;
    TQue<TPosition::A2, 1> inQueueA2;
    TQue<TPosition::B1, 1> inQueueB1;
    TQue<TPosition::B2, 1> inQueueB2;
    TQue<TPosition::CO1, 1> outQueueCO1;
    GlobalTensor<half> aGM;
    GlobalTensor<half> bGM;
    GlobalTensor<float> cGM;
    uint16_t m = 1984, k = 256, n = 32;
    uint16_t baseM = 992, baseK = 256, baseN = 16;
    uint16_t aSize, bSize, cSize;
    uint16_t nBlockSize = 16;
...
【正例】
该示例中，将较小的右矩阵一次性搬入L1并长存于L1上，循环内不断搬运A矩阵，当循
环次数为2时，共需要3次搬运。
...
public:
    __aicore__ inline KernelSample()
    {
        aSize = baseM * baseK;
        bSize = baseK * n;
        cSize = m * n;
    }
    __aicore__ inline void Init(__gm__ uint8_t *a, __gm__ uint8_t *b, __gm__ uint8_t *c)
    {
        aGM.SetGlobalBuffer((__gm__ half *)a);
        bGM.SetGlobalBuffer((__gm__ half *)b);
        cGM.SetGlobalBuffer((__gm__ float *)c);
        pipe.InitBuffer(inQueueA1, 1, aSize * sizeof(half));
        pipe.InitBuffer(inQueueA2, 1, aSize * sizeof(half));
        pipe.InitBuffer(inQueueB1, 1, bSize * sizeof(half));
        pipe.InitBuffer(inQueueB2, 2, bSize * sizeof(half));
        pipe.InitBuffer(outQueueCO1, 1, cSize * sizeof(float));
    }
    __aicore__ inline void Process()
    {
        CopyInB1();
        SplitB();
        for (uint32_t i = 0; i < 2; i++) {
            CopyInA1(i);
            SplitA();
            for (uint32_t j = 0; j < 2; j++) {
                Compute(i, j);
            }
        }
        CopyOut();
    }
private:
    __aicore__ inline void CopyInB1()
    {
        LocalTensor<half> b1Local = inQueueB1.AllocTensor<half>();

        // 右矩阵全载入B1
        Nd2NzParams dataCopyB1Params;
        dataCopyB1Params.ndNum = 1;
        dataCopyB1Params.nValue = baseK;
        dataCopyB1Params.dValue = n;
        dataCopyB1Params.srcNdMatrixStride = 0;
        dataCopyB1Params.srcDValue = n;
        dataCopyB1Params.dstNzC0Stride = baseK;
        dataCopyB1Params.dstNzNStride = 1;
        dataCopyB1Params.dstNzMatrixStride = 0;
        DataCopy(b1Local, bGM, dataCopyB1Params);
        inQueueB1.EnQue(b1Local);
    }
    __aicore__ inline void SplitB()
    {
        LocalTensor<half> b1Local = inQueueB1.DeQue<half>();
        LocalTensor<half> b2Local = inQueueB2.AllocTensor<half>();
        // 右矩阵全部从B1->B2
        LoadData2dTransposeParams loadL0BParams;
        loadL0BParams.startIndex = 0;
        loadL0BParams.repeatTimes = baseK / nBlockSize;
        loadL0BParams.srcStride = 1;
        loadL0BParams.dstGap = 1;
        for (int blockNum = 0; blockNum < (n / nBlockSize); blockNum++) {
            LoadDataWithTranspose(b2Local[blockNum * 16 * nBlockSize], b1Local[blockNum * baseK * 
nBlockSize], loadL0BParams);
        }
        inQueueB2.EnQue(b2Local);
        inQueueB1.FreeTensor(b1Local);
    }
    __aicore__ inline void CopyInA1(uint32_t i)
    {
        LocalTensor<half> a1Local = inQueueA1.AllocTensor<half>();
        // 左矩阵a1/a2分块载入A1
        Nd2NzParams dataCopyA1Params;
        dataCopyA1Params.ndNum = 1;
        dataCopyA1Params.nValue = baseM;
        dataCopyA1Params.dValue = baseK;
        dataCopyA1Params.srcNdMatrixStride = 0;
        dataCopyA1Params.srcDValue = baseK;
        dataCopyA1Params.dstNzC0Stride = baseM;
        dataCopyA1Params.dstNzNStride = 1;
        dataCopyA1Params.dstNzMatrixStride = 0;
        DataCopy(a1Local, aGM[i * baseM * baseK], dataCopyA1Params);
        inQueueA1.EnQue(a1Local);
    }
    __aicore__ inline void SplitA()
    {
        LocalTensor<half> a1Local = inQueueA1.DeQue<half>();
        LocalTensor<half> a2Local = inQueueA2.AllocTensor<half>();
        // 左矩阵a1/a2分块从A1->A2
        LoadData2dParams loadL0AParams;
        loadL0AParams.repeatTimes = baseM * baseK * sizeof(half) / 512;
        loadL0AParams.srcStride = 1;
        loadL0AParams.dstGap = 0;
        LoadData(a2Local, a1Local, loadL0AParams);
        inQueueA2.EnQue(a2Local);
        inQueueA1.FreeTensor(a1Local);
    }
    __aicore__ inline void Compute(uint32_t i, uint32_t j)
    {
        LocalTensor<half> a2Local = inQueueA2.DeQue<half>();
        LocalTensor<half> b2Local = inQueueB2.DeQue<half>();
        LocalTensor<float> c1Local = outQueueCO1.AllocTensor<float>();
        // 矩阵乘
        mmadParams.m = baseM;
        mmadParams.n = baseN;
        mmadParams.k = baseK;
        Mmad(c1Local[i * baseM * baseN + j * m * baseN], a2Local, b2Local, mmadParams);

#### 3.6.7.5 Matmul使能AtomicAdd选项


outQueueCO1.EnQue<float>(c1Local);
        inQueueA2.FreeTensor(a2Local);
        inQueueB2.FreeTensor(b2Local);
    }
    __aicore__ inline void CopyOut()
    {
        ...
    }
private:
    TPipe pipe;
    TQue<TPosition::A1, 1> inQueueA1;
    TQue<TPosition::A2, 1> inQueueA2;
    TQue<TPosition::B1, 1> inQueueB1;
    TQue<TPosition::B2, 1> inQueueB2;
    TQue<TPosition::CO1, 1> outQueueCO1;
    GlobalTensor<half> aGM;
    GlobalTensor<half> bGM;
    GlobalTensor<float> cGM;
    uint16_t m = 1984, k = 256, n = 32;
    uint16_t baseM = 992, baseK = 256, baseN = 16;
    uint16_t aSize, bSize, cSize;
    uint16_t nBlockSize = 16;
...
3.6.7.5 Matmul 使能AtomicAdd 选项
【优先级】中
【描述】对于Matmul得到的结果矩阵C(m, n)，若后续需要和GM上的矩阵D(m, n)进
行Add操作，则可以在GetTensorC接口或者IterateAll接口的GM通路上，将enAtomic
参数设为1，开启AtomicAdd累加操作，在搬出矩阵C到GM时，矩阵C的结果将直接累
加到矩阵D的GM地址上，从而实现与矩阵D的Add操作。
【反例】
将Matmul的结果矩阵C和GM上的矩阵D分别搬到UB上，做完Add操作后，结果再搬出
到GM。这样至少要多分配一块UB内存给矩阵D，假设在分离架构的处理器上执行，将
多做三次搬运操作（矩阵C从GM搬到UB、矩阵D从GM搬到UB、Add结果从UB搬出到
GM）。
 template <class A_TYPE, class B_TYPE, class C_TYPE, class BIAS_TYPE>
 __aicore__ inline void MatMulKernel(...)
 {
    ...
    AscendC::Matmul<A_TYPE, B_TYPE, C_TYPE, BIAS_TYPE, CFG_MDL> mm;
    TPipe pipe;
    REGIST_MATMUL_OBJ(&pipe, GetSysWorkSpacePtr(), mm);
    mm.SetTensorA(gm_a);
    mm.SetTensorB(gm_b);
    mm.SetBias(gm_bias);
    mm.IterateAll(gm_c);

    DataCopy(local_c, gm_c, c_size);
    DataCopy(local_d, gm_d, d_size);
    event_t eventIdMTE2ToV = static_cast<event_t>(GetTPipePtr()->FetchEventID(HardEvent::MTE2_V));
    SetFlag<HardEvent::MTE2_V>(eventIdMTE2ToV);
    WaitFlag<HardEvent::MTE2_V>(eventIdMTE2ToV);
    Add(local_d, local_d, local_c, d_size);
    DataCopy(gm_d, local_d, d_size);
    ...
 }
 extern "C" __global__ __aicore__ void example_kernel(...)
 {
     ...

     typedef AscendC::MatmulType<TPosition::GM, CubeFormat::ND, half> aType; 
     typedef AscendC::MatmulType<TPosition::GM, CubeFormat::ND, half> bType; 
     typedef AscendC::MatmulType<TPosition::GM, CubeFormat::ND, float> cType; 
     typedef AscendC::MatmulType<TPosition::GM, CubeFormat::ND, float> biasType;
     MatMulKernel<aType, bType, cType, biasType>(...);
     ...
 }
【正例】
计算Matmul结果时，调用IterateAll接口或者GetTensorC接口搬运到矩阵D的GM地址
上，同时将接口中enAtomic参数设为1，搬出到GM时，Matmul结果矩阵C会累加到矩
阵D上，从而得到两个矩阵Add后的结果。
 template <class A_TYPE, class B_TYPE, class C_TYPE, class BIAS_TYPE>
 __aicore__ inline void MatMulKernel(...)
 {
    ...
    AscendC::Matmul<A_TYPE, B_TYPE, C_TYPE, BIAS_TYPE, CFG_MDL> mm;
    TPipe pipe;
    REGIST_MATMUL_OBJ(&pipe, GetSysWorkSpacePtr(), mm);
    mm.SetTensorA(gm_a);
    mm.SetTensorB(gm_b);
    mm.SetBias(gm_bias);
    mm.IterateAll(gm_d, 1); // IterateAll接口中的enAtomic设为1
    // while (mm. Iterate()) {
        // mm.GetTensorC(gm_d, 1);     // GetTensorC接口中的enAtomic设为1
    // }
    ...
 }
 extern "C" __global__ __aicore__ void example_kernel(...)
 {
     ...
     typedef AscendC::MatmulType<TPosition::GM, CubeFormat::ND, half> aType; 
     typedef AscendC::MatmulType<TPosition::GM, CubeFormat::ND, half> bType; 
     typedef AscendC::MatmulType<TPosition::GM, CubeFormat::ND, float> cType; 
     typedef AscendC::MatmulType<TPosition::GM, CubeFormat::ND, float> biasType;
     MatMulKernel<aType, bType, cType, biasType>(...);
     ...
 }
【性能对比】