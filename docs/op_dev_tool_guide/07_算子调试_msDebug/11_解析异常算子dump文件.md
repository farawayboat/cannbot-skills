---
source: CANN社区版 8.5.0 算子开发工具用户指南 01.pdf
section: 7.11 解析异常算子dump文件
pages: 212-213
---

## 7.11 解析异常算子dump文件


145  __aicore__ inline void SetSyncBaseAddrImpl(uint64_t config)
7.11 解析异常算子dump 文件
客户现场发生硬件异常时，需要反复压测复现问题，定位效率低。为了解决该问题，
系统检测到潜在的硬件异常时，会自动触发一个dump操作，捕获当前的状态信息。
msDebug工具通过对异常算子dump文件的解析，即使在没有主动压测的情况下也能
收集到足够的数据用于问题分析。通过上述功能，不仅提高了硬件异常问题的定位效
率，还减少因反复压测给用户带来的不便。
操作步骤
步骤1 准备acl.json配置文件。
●
工程化算子开发：单算子API调用场景：参考《应用开发指南 (C&C++)》的“初
始化与去初始化”节点，自行创建acl.json文件，然后通过aclinit接口进行加载。
●
AI框架算子适配：PyTorch框架场景：在用户torch_npu的安装目录中搜索acl.json
文件。
说明
配置acl.json文件后将不能使用msDebug的其他功能。
步骤2 参见《应用开发指南 (C&C++)》的“acl API参考（C） > 系统配置 > aclInit”章节的
配置文件示例（异常算子Dump配置），开启生成异常算子dump文件的功能。
1.
在acl.json配置文件中，将dump_scene参数设置为aic_err_detail_dump。
2.
在acl.json配置文件中，配置dump_path参数设置导出异常算子dump文件的路
径。
步骤3 程序崩溃时（如内存溢出、段错误等），触发生成异常算子core文件，文件名以.core
结尾。
步骤4 使用msDebug工具执行以下命令，加载异常算子dump文件。
msdebug --core output2/extra-info/data-dump/0/xxx.core add.fatbin
msdebug(MindStudio Debugger) is part of MindStudio Operator-dev Tools.
The tool provides developers with a mechanism for debugging Ascend kernels running on actual hardware.
This enables developers to debug Ascend kernels without being affected by potential changes brought by 
simulation and emulation environments.
(msdebug) target create "add.fatbin" --core "output2/extra-info/data-dump/0/xxx.core"
Core file '/home/xxx/coredump_test/output2/extra-info/data-dump/0/xxx.core' (aarch64) was loaded.
[Switching to focus on CoreId 26, Type aiv]
说明
如果需要查看调用栈，需使用-g选项编译生成包含调试信息的kernel.o文件，或者生成fatbin结
构的ELF文件。
步骤5 查看异常算子dump文件信息。
msdebug --core output2/extra-info/data-dump/0/xxx.core /home/xxxxx/Ascend/cann/opp/vendors/
customize/op_impl/ai_core/tbe/kernel/ascend910b/add_custom/AddCustom_xxxx.o
msdebug(MindStudio Debugger) is part of MindStudio Operator-dev Tools.
The tool provides developers with a mechanism for debugging Ascend kernels running on actual hardware.
This enables developers to debug Ascend kernels without being affected by potential changes brought by 
simulation and emulation environments.
(msdebug) target create "/home/xxx/Ascend/cann/opp/vendors/customize/op_impl/ai_core/tbe/kernel/
7 算子调试（msDebug）

ascend910b/add_custom/AddCustom_xxx.o" --core "output2/extra-info/data-dump/0/xxx.core"
Core file '/home/xxx/output2
/extra-info/data-dump/0/xxx.core' (hiipu64) was loaded.
[Switching to focus on CoreId 34, Type aiv]
(msdebug) ascend info summary
  CoreId  CoreType        PC         DeviceId    ChipType
    33       AIV    0x12c0412004c8       0        A2/A3
 *  34       AIV    0x12c0412007c0       0        A2/A3
    35       AIV    0x12c0412007c0       0        A2/A3
    36       AIV    0x12c0412007c0       0        A2/A3
    37       AIV    0x12c0412007c0       0        A2/A3
    38       AIV    0x12c0412007c0       0        A2/A3
    39       AIV    0x12c0412007c0       0        A2/A3
    40       AIV    0x12c0412007c0       0        A2/A3
  Id           DataType                   MemType                     Addr                       Size             CoreId    
CoreType    Dim
   0    DEVICE_KERNEL_OBJECT                GM                   0x12c041200000                 167872             
NA         AIV        NA
   1            STACK                    GM/DCACHE           0xff000108000(invalid)              32768             33         
AIV        NA
   2            STACK                    GM/DCACHE           0xff000110000(invalid)              32768             34         
AIV        NA
   3            STACK                    GM/DCACHE           0xff000118000(invalid)              32768             35         
AIV        NA
   4            STACK                    GM/DCACHE           0xff000120000(invalid)              32768             36         
AIV        NA
   5            STACK                    GM/DCACHE           0xff000128000(invalid)              32768             37         
AIV        NA
   6            STACK                    GM/DCACHE           0xff000130000(invalid)              32768             38         
AIV        NA
   7            STACK                    GM/DCACHE           0xff000138000(invalid)              32768             39         
AIV        NA
   8            STACK                    GM/DCACHE           0xff000140000(invalid)              32768             40         
AIV        NA
   9      WORKSPACE_TENSOR                  GM                         0x0                         0               NA          
NA        NA
  10         TILING_DATA                 GM/DCACHE               0x12c100000038                   16               
NA          NA        NA
  11        OUTPUT_TENSOR                   GM                   0x12c0c0024000                  32768             
NA          NA        [8, 2048]
  12        INPUT_TENSOR                    GM                   0x12c0c0012000                  32768             
NA          NA        [8, 2048]
  13        INPUT_TENSOR                    GM                   0x12c0c001b000                  32768             
NA          NA        [8, 2048]
  14            ARGS                     GM/DCACHE               0x12c100000000                   96               NA          
NA        NA
(msdebug) bt
   * thread #1, stop reason = VEC_ERROR
     * frame #0: 0x000012c0412004c8 AddCustom_xxx.o`::AddCustom_xxx_0(uint8_t *__gm__, uint8_t 
*__gm__, uint8_t *__gm__, u
   int8_t *__gm__, uint8_t *__gm__) [inlined] void 
AscendC::TPipe::ReleaseEventID<(AscendC::HardEvent)5>(this=<unavailable>, id=<unavailable>) at 
kernel_tpipe_impl.h:454:24
       frame #1: 0x000012c0412004c8 AddCustom_xxx.o`::AddCustom_xxx_0(uint8_t *__gm__, uint8_t 
*__gm__, uint8_t *__gm__, u
   int8_t *__gm__, uint8_t *__gm__) [inlined] AscendC::TQueBind<(AscendC::TPosition)0, 
(AscendC::TPosition)9, 2, 0>::AllocBuffer(this=<unavailable>) at kernel_tquebind_impl.h:512:3
       frame #2: 0x000012c041200474 AddCustom_xxx.o`::AddCustom_xxx_0(uint8_t *__gm__, uint8_t 
*__gm__, uint8_t *__gm__, u
   int8_t *__gm__, uint8_t *__gm__) [inlined] AscendC::LocalTensor<half> 
AscendC::TQueBind<(this=<unavailable>)0, (AscendC::TPosition)9, 2, 0>::AllocTensor<half>() at kernel_tquebi
   nd_impl.h:78:16
       frame #3: 0x000012c041200474 AddCustom_xxx.o`::AddCustom_xxx_0(uint8_t *__gm__, uint8_t 
*__gm__, uint8_t *__gm__, u
   int8_t *__gm__, uint8_t *__gm__) [inlined] KernelAdd::CopyIn(this=<unavailable>, progress=<unavailable>) 
7 算子调试（msDebug）