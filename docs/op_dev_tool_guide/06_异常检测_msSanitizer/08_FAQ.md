---
source: CANN社区版 8.5.0 算子开发工具用户指南 01.pdf
section: 6.8 FAQ
pages: 177-177
---

## 6.8 FAQ


### 6.8.1 msSanitizer工具异常报告中未打印正确的文件名和行号


### 6.8.2 msSanitizer工具使用"--cce-enable-sanitizer -g"编译算子时出现"InputSection too large"错误


{RUN_MODE},sim>>:host_intf_pub>>
    $<BUILD_INTERFACE:$<$<STREQUAL:${RUN_MODE},cpu>:ascendcl>>
    ascendc_kernels_${RUN_MODE}
    # 将算子可执行文件链接至libascend_acl_hook.so动态库
    ascend_acl_hook
)
步骤4 导入环境变量，并重新编译算子。
说明
在安装昇腾AI处理器的服务器执行npu-smi info命令进行查询，获取Chip Name信息。实际配
置值为AscendChip Name，例如Chip Name取值为xxxyy，实际配置值为Ascendxxxyy。
export LD_LIBRARY_PATH=${ASCEND_HOME_PATH}/tools/mssanitizer/lib64:$LD_LIBRARY_PATH
mssanitizer --check-cann-heap=yes --leak-check=yes -- bash run.sh -r npu -v Ascendxxxyy
----结束
6.8 FAQ
6.8.1 msSanitizer 工具异常报告中未打印正确的文件名和行号
现象描述
文件名和行号显示为"<unknown>:0"，或文件名显示正确，但行号显示为"0"。
解决措施
●
文件名和行号显示为"<unknown>:0"
说明msSanitizer工具没有解析到正确的文件名和行号，根据用户的检测场景有以
下两种解决方法：
–
如果启用了"--check-cann-heap=yes"选项，对CANN软件栈内存进行检测，
则可以通过引入Sanitizer API头文件并重新编译用户程序使检测工具获取到正
确的文件名和行号，具体可参考通过msSanitizer检测工具中提供的新接
口...。
–
如果正在对算子进行异常检测，那么可能是在算子编译阶段未启用"-g"编译
选项，启用"-g"编译选项后才能生成正确的文件名和行号，具体可参考内核
调用符场景准备。
●
文件名显示正确，但行号显示为"0"
这种情况一般是因为使用了"-O2"或"-O3"编译选项进行算子代码编译，编译器对
算子代码进行优化时导致代码行变化，可通过在算子编译阶段使用"-O0"禁用编译
器优化来解决这个问题。
6.8.2 msSanitizer 工具使用"--cce-enable-sanitizer -g"编译算子
时出现"InputSection too large"错误
现象描述
报错ld.lld: error: InputSection too large for range extension thunk。
6 异常检测（msSanitizer）

### 6.8.3 msSanitizer工具提示--cache-size异常
