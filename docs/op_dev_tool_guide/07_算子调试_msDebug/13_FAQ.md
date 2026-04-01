---
source: CANN社区版 8.5.0 算子开发工具用户指南 01.pdf
section: 7.13 FAQ
pages: 223-226
---

## 7.13 FAQ


●
进行核切换，切换至另一个aic核，并打印需要的信息。
(msdebug) ascend aic 24  // ascend info cores中选择block 3对应的coreId,此处为24
[Switching to focus on Kernel 
_ZN7Catlass13KernelAdapterINS_4Gemm6Kernel11BasicMatmulINS1_5Blo, CoreId 24, Type aic]
* thread #1, name = '00_basic_matmul', stop reason = breakpoint 1.1
    frame #0: 0x0000000000001c38 
device_debugdata`_ZN7Catlass13KernelAdapterINS_4Gemm6Kernel11BasicMatmulINS1_5Block9Block
MmadINS1_19MmadAtlasA2PingpongILb1EEENS_9GemmShapeILj128ELj256ELj256EEENS8_ILj128ELj2
56ELj64EEENS1_8GemmTypeIDhNS_6layout8RowMajorELN7AscendC9TPositionE0EEESG_SG_vNS1_4Til
e8TileCopyINS_4Arch7AtlasA2ESG_SG_SG_vEENSH_8TileMmadISK_SG_SG_vEEEEvNS4_24GemmIdentit
yBlockSwizzleILj3ELj0EEEEEEEvNT_6ParamsE_mix_aic at basic_matmul.hpp:121:71
   119          for (uint32_t loopIdx = AscendC::GetBlockIdx(); loopIdx < coreLoops; loopIdx += 
AscendC::GetBlockNum()) {
   120              // Compute block location
-> 121              GemmCoord blockCoord = matmulBlockScheduler.GetBlockCoord(loopIdx);
   122              GemmCoord actualBlockShape = 
matmulBlockScheduler.GetActualBlockShape(blockCoord);
   124              // Compute initial location in logical coordinates
(msdebug) p loopIdx
(uint32_t) $1 = 0
步骤6 查询并删除断点，恢复程序运行。
(msdebug) breakpoint list
Current breakpoints:
1: file = 'basic_matmul.hpp', line = 121, exact_match = 0, locations = 2, resolved = 2, hit count = 1
  1.1: where = 
device_debugdata`_ZN7Catlass13KernelAdapterINS_4Gemm6Kernel11BasicMatmulINS1_5Block9BlockMmad
INS1_19MmadAtlasA2PingpongILb1EEENS_9GemmShapeILj128ELj256ELj256EEENS8_ILj128ELj256ELj64EEEN
S1_8GemmTypeIDhNS_6layout8RowMajorELN7AscendC9TPositionE0EEESG_SG_vNS1_4Tile8TileCopyINS_4Ar
ch7AtlasA2ESG_SG_SG_vEENSH_8TileMmadISK_SG_SG_vEEEEvNS4_24GemmIdentityBlockSwizzleILj3ELj0EEE
EEEEvNT_6ParamsE_mix_aic + 4748 [inlined] 
_ZN7Catlass4Gemm6Kernel11BasicMatmulINS0_5Block9BlockMmadINS0_19MmadAtlasA2PingpongILb1EEE
NS_9GemmShapeILj128ELj256ELj256EEENS7_ILj128ELj256ELj64EEENS0_8GemmTypeIDhNS_6layout8RowMa
jorELN7AscendC9TPositionE0EEESF_SF_vNS0_4Tile8TileCopyINS_4Arch7AtlasA2ESF_SF_SF_vEENSG_8TileMm
adISJ_SF_SF_vEEEEvNS3_24GemmIdentityBlockSwizzleILj3ELj0EEEEclILi1EEEvRKNSQ_6ParamsE_mix_aic + 
4632 at basic_matmul.hpp:121:71, address = 0x0000000000001c38, resolved, hit count = 1
  1.2: where = 
device_debugdata`_ZN7Catlass13KernelAdapterINS_4Gemm6Kernel11BasicMatmulINS1_5Block9BlockMmad
INS1_19MmadAtlasA2PingpongILb1EEENS_9GemmShapeILj128ELj256ELj256EEENS8_ILj128ELj256ELj64EEEN
S1_8GemmTypeIDhNS_6layout8RowMajorELN7AscendC9TPositionE0EEESG_SG_vNS1_4Tile8TileCopyINS_4Ar
ch7AtlasA2ESG_SG_SG_vEENSH_8TileMmadISK_SG_SG_vEEEEvNS4_24GemmIdentityBlockSwizzleILj3ELj0EEE
EEEEvNT_6ParamsEm_mix_aic + 4772 [inlined] 
_ZN7Catlass4Gemm6Kernel11BasicMatmulINS0_5Block9BlockMmadINS0_19MmadAtlasA2PingpongILb1EEE
NS_9GemmShapeILj128ELj256ELj256EEENS7_ILj128ELj256ELj64EEENS0_8GemmTypeIDhNS_6layout8RowMa
jorELN7AscendC9TPositionE0EEESF_SF_vNS0_4Tile8TileCopyINS_4Arch7AtlasA2ESF_SF_SF_vEENSG_8TileMm
adISJ_SF_SF_vEEEEvNS3_24GemmIdentityBlockSwizzleILj3ELj0EEEEclILi1EEEvRKNSQ_6ParamsE_mix_aic + 
4632 at basic_matmul.hpp:121:71, address = 0x000000000000dd54, resolved, hit count = 0
(msdebug) breakpoint delete 1
1 breakpoints deleted; 0 breakpoint locations disabled.
(msdebug) continue 
Process 3344307 resuming
Compare success.
Process 3344307 exited with status = 0 (0x00000000)
步骤7 调试完以后，执行q命令并输入Y或y结束调试。
(msdebug) q
----结束
7.13 FAQ
7 算子调试（msDebug）

### 7.13.1 msDebug工具打印Tensor变量功能不可用，提示“unavailable”或“memory read failed”


### 7.13.2 msDebug工具在容器环境中调试运行失败，提示需安装HDK驱动包


7.13.1 msDebug 工具打印Tensor 变量功能不可用，提示
“unavailable”或“memory read failed”
现象描述
提示“unavailable”或“Failed to dereference pointer from xxx for DW_OP_deref:
memory read failed for xxx”。
原因分析
单步调试功能不支持Tensor按值传递的写法。
解决措施
当打印对象a为Tensor类型且以值传递作为函数入参时会出现该问题。
void Foo(const LocalTensor<float> a); // 该写法变量a打印失败
若需打印该变量，可修改代码使对象a以引用传递作为函数入参，修复该问题。
void Foo(const LocalTensor<float> &a); // 该写法变量a可正常打印
7.13.2 msDebug 工具在容器环境中调试运行失败，提示需安装
HDK 驱动包
现象描述
提示msdebug failed to initialize. please install HDK with --debug before
debugging。
原因分析
未使用--debug选项安装HDK驱动包或msDebug工具依赖的驱动设备节点/dev/
drv_debug未映射至容器环境内。
解决措施
步骤1 检查宿主机是否使用--debug选项安装HDK驱动包。
若回显一致，则调试驱动已安装；否则需要使用--debug命令安装配套的HDK驱动包。
[mindstudio@localhost ~]$ ls /dev/drv_debug     #查看是否存在/dev/drv_debug设备节点
/dev/drv_debug
步骤2 若驱动包已安装，算子运行环境为容器环境，那么请检查该容器环境中是否满足以下
条件。
●
能找到调试依赖的设备节点/dev/drv_debug。
●
容器环境具有该设备节点的访问权限。
说明
建议在容器启动命令中增加选项--privileged --device=/dev/drv_debug，可保证调试依赖的设备
节点被映射，且允许容器环境访问该节点。
----结束
7 算子调试（msDebug）

### 7.13.3 msDebug工具断点设置在核函数内，命中断点后执行continue命令，算子运行失败


### 7.13.4 msDebug工具在docker中执行"run"命令运行程序后，提示“'A' packet returned an error: 8”


7.13.3 msDebug 工具断点设置在核函数内，命中断点后执行
continue 命令，算子运行失败
现象描述
打印信息Synchronize stream failed. error code is 507035，查看plog显示aic error
code=0x8000000000000000，并且在命中断点时使用ascend info cores命令可以看到
当前核的PC值与预期不符。
原因分析
Kernel函数中workspace入参的空间大小在Tiling函数中被设置为0，经过单算子API调
用后变成一个非法地址。虽然workspace入参在Kernel函数未被使用，调试器展示
Kernel入参时也会对workspace指针进行解引用，导致算子运行错误。
解决措施
参考《Ascend C算子开发指南》中的“编程指南 > 附录 > 工程化算子开发 > Host侧
Tiling实现”章节，将workspacesize从0设置成预留内存大小。API在计算过程需要一
些workspace内存作为缓存，因此算子Tiling函数需要为API预留workspace内存，预留
内存大小通过GetLibApiWorkSpaceSize接口获取。参考如下代码：
#include "tiling/platform/platform_ascendc.h"
auto ascendcPlatform = platform_ascendc::PlatformAscendC(context->GetPlatformInfo());
size_t systemWorkspaceSize = ascendcPlatform.GetLibApiWorkSpaceSize();
size_t*currentWorkspace = context->GetWorkspaceSizes(1); //只使用1块Workspace
currentWorkspace[0]= systemWorkspaceSize;
7.13.4 msDebug 工具在docker 中执行"run"命令运行程序后，提
示“'A' packet returned an error: 8”
现象描述
在docker中，msDebug工具在执行"run"命令运行程序后，出现以下报错。
(msdebug) run
'A' packet returned an error: 8
(msdebug)
...
原因分析
出现该错误，可能与“地址空间布局随机化”有关。
解决措施
需输入并执行下列命令来规避此问题。
...
(msdebug) settings set target.disable-aslr false
...
7 算子调试（msDebug）

### 7.13.5 算子使用"-O0 -g"编译选项编译后，运行出错，"min stack size is xxx, larger than current process default size 32768. Please modify aclInit json, and reboot process."


7.13.5 算子使用"-O0 -g"编译选项编译后，运行出错，"min stack
size is xxx, larger than current process default size 32768.
Please modify aclInit json, and reboot process."
现象描述
算子使用"-O0 -g"编译选项编译后，运行出错，出现以下报错。
[ERROR] xxx min stack size is xxx, larger than current process default size 32768. Please modify aclInit json, 
and reboot process.
原因分析
出现该错误代表核函数使用的栈空间过大，超过了当前进程默认配置的栈空间大小，
算子注册失败。
解决措施
参考AI Core栈空间大小配置示例，在aclInit()接口传入的json文件中，配置更大的栈
空间，比如在json文件中增加如下配置，扩大栈空间大小至65536字节：
{   
      "StackSize":{
            "aicore_stack_size":65536   
      } 
}
7 算子调试（msDebug）