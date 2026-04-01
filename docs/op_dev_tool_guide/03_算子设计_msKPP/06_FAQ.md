---
source: CANN社区版 8.5.0 算子开发工具用户指南 01.pdf
section: 3.6 FAQ
pages: 90-90
---

## 3.6 FAQ


### 3.6.1 运行Kernel时提示权限错误


-I$ASCEND_HOME_PATH/compiler/tikcpp \
    -I$ASCEND_HOME_PATH/include/aclnn \
    -I$ASCEND_HOME_PATH/compiler/tikcpp/tikcfw \
    -I$ASCEND_HOME_PATH/compiler/tikcpp/tikcfw/impl \
    -I$ASCEND_HOME_PATH/compiler/tikcpp/tikcfw/interface \
    -I$ASCEND_HOME_PATH/include \
    -I$ASCEND_HOME_PATH/include/experiment/runtime \
    -I$ASCEND_HOME_PATH/include/experiment/msprof \
    -I../../../include \
    -I../../common \
    -L${ASCEND_HOME_PATH}/lib64 \
    -Wno-macro-redefined -Wno-ignored-attributes \
    -lruntime -lstdc++ -lascendcl -lm -ltiling_api -lplatform -lc_sec -ldl -lnnopbase \
    $LAUNCH_SRC_FILE -o $OUTPUT_LIB_FILE
exit $?
3.6 FAQ
3.6.1 运行Kernel 时提示权限错误
现象描述
运行Kernel时出现以下报错：
raise PermissionError(f'Path {path} cannot have write permission of group.')
PermissionError: Path /any_path/_gen_module.so cannot have write permission of group.
错误原因
当前用户创建的文件的默认权限过大（具有group写权限）。
解决措施
先使用umask -S命令查询权限配置，再使用umask 0022命令调整权限配置。
$ umask -S
$ umask 0022
u=rwx,g=rx,o=rx
3 算子设计（msKPP）