# Verified Pitfalls

> **收录标准**: 仅收录有具体证据支撑的条目（编译错误信息、具体算子名称、统计数据、wrong/right 代码对比）。
> **验证日期**: 2026-04-07
> **编号规则**: P001-P999, 按收录顺序编号。

---

## P001: bfloat16 精度测试失败 -- binary.json 缺少 bf16 编译配置

**平台**: ascend950 regbase / ascend910b membase (通用)
**来源**: `draft/950/regbase/pitfalls_dtype.md` §15, `draft/910b/pitfalls_dtype.md` §15
**症状**: TTK 精度测试中 bfloat16 用例出现 `STC_COMPILE_FAILURE`，fp16/fp32 用例正常通过。
**case**: 统计数据：此问题导致 7/9 个精度测试失败（fast_gelu、neg、gelu_grad、sinh、reciprocal、log1p、hardtanh_grad）。典型报告：
```
testcase_name: FastGelu_ND_bfloat16_xxx
stc_gold: STC_COMPILE_FAILURE
precision_status: FAIL
```
**原因**: `_binary.json` 中没有为 bfloat16 生成编译配置条目。TTK 在 STC 编译阶段找不到匹配的 kernel binary。
**修复**: binary.json 必须为每个声明支持的 dtype 都包含独立的编译配置条目。

---

## P002: ge::DataType 枚举值与 ACL 枚举值不一致 -- FP8_E5M2 是 35 不是 37

**平台**: ascend950 regbase / ascend910b membase (通用)
**来源**: `draft/950/regbase/pitfalls_dtype.md` §27, `draft/910b/pitfalls_dtype.md` §27
**症状**: `aclnnXxxGetWorkspaceSize` 返回 161002 错误（找不到匹配的 kernel binary）。
**case**: 实测确认的枚举值（从 binary.json 的 simplifiedKey 中提取）：FP8_E5M2=35, FP8_E4M3=36, FP8_E8M0=37。常见错误：把 37 当成 FP8_E5M2（实际是 float8_e8m0）。
**原因**: 框架用 output tensor 的 dtype 匹配 binary.json 的 simplifiedKey，dtype 值错误则无法匹配。
**修复**: 使用 `ge::DT_*` 枚举宏，不硬编码数字。可从已编译 binary.json 的 simplifiedKey 中验证真实值。

---

## P003: Ascend950 vcvt FP8 Cast 仅支持 ROUND_R

**平台**: ascend950 regbase
**来源**: `draft/950/regbase/pitfalls_dtype.md` §24
**症状**: 编译器 static_assert 失败。
**case**: 错误信息：`static assertion failed: The 4th argument of this vcvt (f322e4m3) can only be: ROUND_R`。f32->f8e4m3 和 f32->f8e5m2 仅支持 ROUND_R，使用 CAST_FLOOR 或 CAST_ROUND 触发此断言。
**原因**: 硬件限制，FP8 Cast 路径只支持 rint 舍入模式。
**修复**: FP8 输出 + round_mode 非 rint 时在 host tiling 阶段返回 GRAPH_FAILED。

---

## P004: Build system "silent success" -- kernel binary 未生成但报编译成功

**平台**: ascend950 regbase / ascend910b membase (通用)
**来源**: `draft/950/regbase/pitfalls_structure.md` §6.0, §32
**症状**: `build.sh` 返回 0，但部署后 `STC_OPERATOR_NOT_FOUND`。
**case**: 构建日志中可见：
```
[ERROR] [MyOp]build_binary_opc_gen_task failed with ErrorCode[2].
[ERROR] op:MyOp do not get the opc info from ...tmp.csv, will ignore
[SUCCESS] Build package success!   <-- misleading!
```
**原因**: build.sh 返回码只反映 host 编译（g++）成功，kernel 编译（ccec）失败被静默吞没。三种常见根因：simplified_key.ini 为空、binary.json dtype 不匹配、CMakeLists SUPPORT_COMPUTE_UNIT 缺少目标 SoC。
**修复**: 编译后必须检查 `find build_out/ -name "*.o" -path "*<op_name>*"` 确认 kernel binary 存在。

---

## P005: simplified_key.ini 为空导致静默跳过 kernel 编译

**平台**: ascend950 regbase / ascend910b membase (通用)
**来源**: `draft/950/regbase/pitfalls_structure.md` §30
**症状**: build.sh 返回 0（成功），无 kernel binary（.o 文件缺失）。部署后 `STC_OPERATOR_NOT_FOUND`。
**case**: 诊断命令 `wc -c op_host/config/ascend950/*_simplified_key.ini` 返回 0 字节。
**原因**: 空 simplified_key.ini 导致 OPC 认为无 kernel 需要编译，静默跳过。
**修复**: 文件必须至少包含 `[ClassName]\ndefault=0`，ClassName 与 OP_ADD 一致。

---

## P006: TTK 自定义算子 STC_OPERATOR_NOT_FOUND 假通过

**平台**: ascend950 regbase / ascend910b membase (通用)
**来源**: `draft/950/regbase/pitfalls_runtime.md` §17
**症状**: TTK 报 `PRECISION_STATUS: PASS` 但实际未执行任何精度对比。
**case**: result CSV 中 `stc_precision = STC_OPERATOR_NOT_FOUND`，所有四列精度值均为占位字符串而非数值。precision_test.py 已内置 `_has_real_precision()` 检查和 UNTESTED 状态防护。
**原因**: stc 路径仅搜索 CANN 内置算子（built-in），不搜索 vendor 目录。自定义算子 stc 返回 NOT_FOUND，TTK 的 `_filter_fake_fail()` 将其视为非真实失败。
**修复**: 对自定义算子必须同时开启 stc 和 dyn 模式（`-s -d`），让 TTK 回退到 dyn 路径。

---

## P007: ops-info.json 被覆盖导致 FIND_KERNEL_ERROR

**平台**: ascend950 regbase / ascend910b membase (通用)
**来源**: `draft/950/regbase/pitfalls_runtime.md` §23.1
**症状**: `ACLNN_ERR_INNER_FIND_KERNEL_ERROR`，前一个算子精度测试通过，后续算子安装后前者测试变为失败（100% 复现）。
**case**: 关键路径：`{cann_path}/opp/vendors/custom_nn/op_impl/ai_core/tbe/config/{soc}/aic-{soc}-ops-info.json`。precision_test.py 已内置 `_backup_ops_info()` + `_merge_ops_info()` 备份合并机制。
**原因**: 每次执行 .run 安装包时，安装脚本覆盖整个 vendor 目录，导致之前安装的算子的 ops-info.json 注册条目丢失。
**修复**: 安装前备份 ops-info.json，安装后合并旧条目回新文件（新条目优先）。

---

## P008: 禁止在 kernel 代码中 include graph/types.h

**平台**: ascend950 regbase / ascend910b membase (通用)
**来源**: `draft/950/regbase/pitfalls_structure.md` §11.2
**症状**: 编译错误（237+ errors, 100% reproducible）。
**case**: 在 op_kernel/ 文件中 `#include "graph/types.h"` 后使用 `ge::DT_FLOAT` 导致大量编译失败。
**原因**: op_kernel/ 下的文件由 ccec 编译器编译，不能引用 host 端头文件。
**修复**: 通过 TilingData 传递类型标识整数值，kernel 端使用 `if (tilingData.dtype == 0)` 判断。

---

## P009: Kernel-side TilingData 使用 BEGIN_TILING_DATA_DEF 宏

**平台**: ascend950 regbase / ascend910b membase (通用)
**来源**: `draft/950/regbase/pitfalls_structure.md` §11.4
**症状**: 编译错误（100% reproducible）。
**case**: `BEGIN_TILING_DATA_DEF(MyTilingData)` 在 op_kernel/ 下使用时产生 private: 访问说明符和序列化方法，ccec 无法编译。
**原因**: 这些宏是 host-side only（op_host/），kernel 端必须用 plain C struct。
**修复**: op_kernel/ 中使用 `struct MyTilingData { uint32_t totalLength; ... };`。

---

## P010: REGISTER_TILING_DATA_CLASS 与手写 struct 重定义冲突

**平台**: ascend950 regbase / ascend910b membase (通用)
**来源**: `draft/950/regbase/pitfalls_structure.md` §18
**症状**: 编译错误（redefinition, 100% reproducible）。
**case**: `REGISTER_TILING_DATA_CLASS(L2Loss, L2LossTilingData)` 在 host 端注册后，CANN 构建系统自动生成 kernel 端头文件，与 `op_kernel/l2loss_tiling_data.h` 中手写的同名 struct 冲突。
**原因**: 双重定义，auto-generated + manual。
**修复**: 使用 REGISTER_TILING_DATA_CLASS 后删除 op_kernel/ 下的手写 tiling data header，kernel 端通过 GET_TILING_DATA 访问。

---

## P011: add_modules_sources 参数签名按仓库不同

**平台**: ascend950 regbase / ascend910b membase (通用)
**来源**: `draft/950/regbase/pitfalls_structure.md` §20
**症状**: CMake configuration failure, 100% reproducible。
**case**: ops-math 只接受 OPTYPE + ACLNNTYPE；ops-nn 需要 HOSTNAME, DIR, COMPUTE_UNIT 等；ops-transformer 有 ACLNN_EXTRA_VERSION 等。跨仓库复制 CMakeLists 模板必定失败。
**原因**: 各仓库的 cmake 宏定义完全不同。
**修复**: 生成 CMakeLists.txt 前确认目标仓库，参考同仓库已有算子的格式。

---

## P012: ops-nn/cv/transformer 禁止使用 add_all_modules_sources

**平台**: ascend950 regbase / ascend910b membase (通用)
**来源**: `draft/950/regbase/pitfalls_structure.md` §10.5
**症状**: CMake error: unknown macro (100% reproducible)。
**case**: 在 ops-nn 中使用 `add_all_modules_sources(...)` 报错。该宏仅 ops-math 独有。
**原因**: 宏不存在于 ops-nn/cv/transformer 的 cmake 定义中。
**修复**: 其他仓库使用 `add_modules_sources()` 并带 `HOSTNAME` 参数。

---

## P013: C 标准库 f 后缀数学函数在 ccec 中不可用

**平台**: ascend950 regbase / ascend910b membase (通用)
**来源**: `draft/950/regbase/pitfalls_api.md` §4.0, `draft/910b/pitfalls_api.md` §4.0
**症状**: 编译错误 `use of undeclared identifier 'sqrtf'`。
**case**: ccec 编译器不链接 C 标准库 (libm)。sqrtf/fabsf/expf/logf/powf/ceilf/floorf/roundf 均不可用。
**原因**: AI Core 上运行的 ccec 编译器不包含 libm。
**修复**: 使用无 f 后缀版本（sqrt/fabs/exp 等），向量数据优先使用向量级 API（Sqrt/Abs/Exp 等）。

---

## P014: Binary-Add 归约对小尺寸输入零次迭代

**平台**: ascend950 regbase / ascend910b membase (通用)
**来源**: `draft/950/regbase/pitfalls_api.md` §4.4, `draft/910b/pitfalls_api.md` §4.4
**症状**: 不崩溃、不报错，但输出数值完全错误（与预期值无任何关联）。
**case**: 当输入列数 numColAlign < 4*V_LENGTH (256 for float) 时，归约循环迭代次数为 0，不执行任何计算。影响范围：所有使用 Binary-Add 归约的算子（rms_norm、layer_norm、softmax 等），hidden_size < 256 for float 时触发。
**原因**: 循环终止条件 `loopNum = (count/2 - VL) / VL`，当 count < 2*VL 时 loopNum 为 0，使用 UB 中未初始化残值作为归约输出。
**修复**: 在 Binary-Add 归约前添加 fallback 路径，小尺寸输入使用 ReduceSum 单步完成。

---

## P015: __simd_vf__ 函数不能调用 __simd_vf__ 函数

**平台**: ascend950 regbase
**来源**: `draft/950/regbase/pitfalls_api.md` §25
**症状**: 编译错误。
**case**: 错误信息：`error: simd_vf function can only call simd_callee function`。指针参数缺少 __ubuf__ 时报 `error: pointer arguments to simd_vf functions must reside in '__ubuf__' address space`。
**原因**: VF 函数内部只能调用 __simd_callee__ 函数。
**修复**: 将辅助函数标记为 `__simd_callee__`，指针参数声明为 `__ubuf__`。

---

## P016: API 层次混淆 -- 白名单名称不等于可用于 RegTensor

**平台**: ascend950 regbase
**来源**: `draft/950/regbase/pitfalls_api.md` §4.8A
**症状**: 编译错误或逻辑错误。
**case**: 已知混淆对：`CreateVecIndex` 白名单存在但 RegTensor 版本不存在（应用 `Arange`）；`Gather` 白名单存在但纯 Reg->Reg 版本不存在（应用 `DataCopyGather`）。concat 算子 GenGatherIndex 的实际用法展示了正确的 MicroAPI 调用方式。
**原因**: api_whitelist.md 只确认"API 名称存在"，不确认"能用在什么数据结构上"。同名 API 可能有 LocalTensor 版本和 RegTensor 版本，签名完全不同。
**修复**: 推荐 RegTensor API 前，搜索 ops-* 仓库中 arch35/regbase 代码的实际调用确认兼容性。

---

## P017: LocalMemBar 必须指定 MemType 模板参数

**平台**: ascend950 regbase
**来源**: `draft/950/regbase/pitfalls_api.md` §4.10
**症状**: 编译错误。
**case**: 无参调用 `LocalMemBar()` 报 `no matching function for call to 'LocalMemBar'`。必须指定两个 MemType 模板参数如 `LocalMemBar<MemType::VEC_STORE, MemType::VEC_LOAD>()`。
**原因**: regbase 中 LocalMemBar 是模板函数，需显式指定源和目标内存操作类型。
**修复**: 使用 `LocalMemBar<MemType::VEC_STORE, MemType::VEC_LOAD>()` 等带模板参数的调用。

---

## P018: 禁止为自定义算子手写 op_api/ 目录

**平台**: ascend950 regbase / ascend910b membase (通用)
**来源**: `draft/950/regbase/pitfalls_api.md` §4.12, `draft/910b/pitfalls_api.md` §4.12
**症状**: 编译错误（100% 复现）。
**case**: 超级迭代第一轮 4 个算子因此失败（含 1 个连带失败）。op_api/ 使用 `l0op::ReduceMax` 等内部符号，对自定义算子不可用。一个算子的 op_api 编译错误会导致同仓库其他算子编译失败。
**原因**: op_api/ 是 CANN 内置算子的 API 适配层，使用 l0op:: 命名空间内部符号。
**修复**: CMakeLists.txt 中设置 `ACLNNTYPE aclnn`，框架自动生成 aclnn 接口。

---

## P019: Shape 和 hostData 大小不匹配导致 driver 错误

**平台**: ascend950 regbase / ascend910b membase (通用)
**来源**: `draft/950/regbase/pitfalls_structure.md` §5.1
**症状**: aclrtMemcpy 越界，driver 错误。
**case**: 错误信息 `Get_user_pages_fast fail, error 107017`。示例：shape={128,8,8,8} 需要 32768 元素但 hostData 只分配了 2048。
**原因**: aclCreateTensor 中 shape 决定设备内存需求，hostData 大小必须匹配。
**修复**: 验证 `GetShapeSize(shape) == hostData.size()`。

---

## P020: SetVar 不存在 -- 应使用 SetScalar

**平台**: ascend950 regbase / ascend910b membase (通用)
**来源**: `draft/950/regbase/pitfalls_tiling.md` §14.6, `draft/910b/pitfalls_tiling.md` §14.6
**症状**: 编译错误。
**case**: `brcBaseTiling.SetVar(0, this->beta_)` 编译失败。参考实现：smooth_l1_loss_grad_v2 和 clipped_swiglu 使用 `SetScalar<float>()`。
**原因**: ElewiseBaseTiling 和 BroadcastBaseTiling 没有 SetVar() 方法。
**修复**: 使用 `brcBaseTiling.SetScalar<float>(this->beta_)`，按 DAG 中 Placeholder::Var 的声明顺序调用。

---

## P021: GET_TILING_DATA_WITH_STRUCT 不支持 namespace 限定

**平台**: ascend950 regbase / ascend910b membase (通用)
**来源**: `draft/950/regbase/pitfalls_tiling.md` §21, `draft/910b/pitfalls_tiling.md` §21
**症状**: 编译/验证错误。
**case**: `GET_TILING_DATA_WITH_STRUCT(L2LossNs::L2LossTilingData, tilingBuf)` 宏内正则解析失败。
**原因**: 宏内部使用正则解析类型名，namespace 限定符导致解析失败。
**修复**: 直接使用类型名不带 namespace：`GET_TILING_DATA_WITH_STRUCT(L2LossTilingData, tilingBuf)`。

---

## P022: Host Tiling API 误用 -- softmax_v2 编译修复 5 条经验

**平台**: ascend950 regbase / ascend910b membase (通用)
**来源**: `draft/950/regbase/pitfalls_tiling.md` §34, `draft/910b/pitfalls_tiling.md` §34
**症状**: 多种编译错误。
**case**: 来自 softmax_v2 算子编译修复过程的具体错误：
1. `has no member named 'RunTiling'; did you mean 'DoTiling'?` -- 使用 DoTiling() 替代
2. `'virtual bool IsCapable()' is protected within this context` -- 不直接调用，让 DoTiling() 内部判断
3. `'const class gert::RuntimeAttrs' has no member named 'GetArraySize'` -- 用 GetAttrPointer<T>(index) + nullptr 检查
4. `'ops' has not been declared` -- ops::CeilDiv 是 __aicore__ 限定，host 侧自定义 CeilDiv 函数
5. `Attr key:[dtype] is not exist in json` -- binary.json attrs 用 "dtype"+"value" 而非 "type"+"defaultValue"
**原因**: API 签名误记、host/kernel 编译隔离、JSON 字段名规范。
**修复**: 见各子项修复方案。

---

## P023: binary.json attrs 字段 Schema 错误

**平台**: ascend950 regbase / ascend910b membase (通用)
**来源**: `draft/950/regbase/pitfalls_structure.md` §13.1
**症状**: OPC tool failure 编译错误。
**case**: 错误信息 `parameter[rows]'s type should be [<class 'int'>], but actually is [str]`。错误写法用 "type"+"defaultValue"，正确写法用 "dtype"+"value"，且 value 必须是原生 JSON 类型（false 不是 "false"，[] 不是 "[]"）。
**原因**: attrs 字段名和值类型不符合规范。
**修复**: 使用 `{"name": "xxx", "dtype": "list_int", "value": []}` 格式。

---

## P024: PyTorch .to(device) 静默连续化陷阱

**平台**: ascend950 regbase / ascend910b membase (通用)
**来源**: `draft/950/regbase/pitfalls_runtime.md` §28
**症状**: 测试假通过（名义上测了非连续场景，实际测的是连续场景）。
**case**: 适用场景：PagedAttention KV Cache（block_num 维度非连续）、IgnoreContiguous 算子、Scatter/Gather 类算子。示例代码展示了 CPU 上构造非连续 view 后 .to("npu:0") 导致连续化。
**原因**: PyTorch .to(device) 对非连续 tensor 做 contiguous copy，返回连续的新 tensor。
**修复**: 先搬后切 -- 先把完整连续 buffer 搬到 device，再在 device 上做 view。

---

## P025: ReduceMax/ReduceSum 需要 4 参数形式（含 workBuf）

**平台**: ascend910b membase
**来源**: `draft/910b/pitfalls_api.md` §4.6
**症状**: 编译错误。
**case**: 错误写法 `ReduceMax(dst, src, count, false)` 编译失败。正确写法 `ReduceMax(dst, src, workBuf, count)`。注意 regbase 使用不同的 3 参数形式 `ReduceSum(regDst, regSrc, mask)`。
**原因**: ascend910b membase 的 ReduceMax/ReduceSum API 需要额外的 workBuf 参数。
**修复**: 使用 4 参数形式，UB 内存规划中为 workBuf 额外分配空间。

---

## P026: ASCENDC_TPL_ARGS_DECL 全类型编译陷阱

**平台**: ascend910b membase
**来源**: `draft/910b/pitfalls_structure.md` §6.10
**症状**: 编译错误（所有类型失败）。
**case**: 列了 7 个 schMode 值，其中 int16(4)/int64(6) 不支持 AscendC::Abs on ascend910b。编译日志显示 `the 1st parameter maybe need a type '__ubuf__ half *'`，但实际只有不支持的类型有问题。
**原因**: ASCENDC_TPL_ARGS_DECL 宏在编译时实例化所有列出的 schMode 模板变体，任一变体编译失败导致整个算子编译失败。
**修复**: 只列硬件支持的类型。四文件一致性规则：tiling_key.h schMode list, binary.json dtype entries, tiling_pipeline.cpp supportedDtype set, kernel .cpp if constexpr branches 必须同步。

---

## P027: membase bf16 必须使用独立 Cast 类

**平台**: ascend910b membase
**来源**: `draft/910b/pitfalls_structure.md` §6.11
**症状**: 编译错误。
**case**: ascend910b 上大多数一元向量 API（如 AscendC::Abs, AscendC::Floor）不直接支持 bfloat16_t。Bf16Op 类需要额外 fp32 tmpBuf，内存约为普通类型的 1.5-2 倍。
**原因**: 硬件限制，bf16 需要先 Cast 到 fp32 计算再 Cast 回 bf16。
**修复**: 创建独立 Bf16Op 类实现 Cast bf16->fp32 -> compute -> Cast fp32->bf16 路径，tiling 需为 bf16 路径单独估算 UB 内存预算。

---

## P028: CompileInfo 在 nnopbase 路径下为 nullptr

**平台**: ascend910b membase
**来源**: `draft/910b/pitfalls_tiling.md` §35
**症状**: segfault 或硬件参数（coreNum, ubSize）为 0。
**case**: `context->GetCompileInfo()` 返回 nullptr，直接解引用导致崩溃。nnopbase aclnn 路径下 TilingParse 回调不一定被调用。
**原因**: nnopbase 框架可能跳过 CompileInfo 解析阶段，直接调用 tiling 函数。
**修复**: 加 nullptr 检查和 fallback，通过 `context->GetPlatformInfo()` + `PlatformAscendC` 直接获取 coreNum 和 ubSize。

---

## P029: ValueDepend 输入的 DataType 数组必须交叉排列

**平台**: ascend910b membase
**来源**: `draft/910b/pitfalls_api.md` §28
**症状**: gen_aclnn 阶段编译错误。
**case**: 错误信息：`One combination of input and output dtypes of op XxxGrad is [...], the combinations should add [...]`. 影响算子：所有含 shape/size 类 ValueDepend 输入的算子（pooling grad、resize grad、pad 等）。
**原因**: gen_aclnn 工具要求 ValueDepend 输入的 INT32/INT64 两种变体必须相邻排列，按类型分组排列找不到配对。
**修复**: DataType 数组中 INT32 和 INT64 交替出现：`{DT_INT32, DT_INT64, DT_INT32, DT_INT64, ...}`。

---

## P030: ValueDepend(OPTIONAL) 不支持 BF16 输入

**平台**: ascend910b membase
**来源**: `draft/910b/pitfalls_api.md` §29
**症状**: gen_aclnn 编译错误。
**case**: 错误信息：`Error: ValueDepend input '<name>' type DT_BF16 is not supported. Supported types: DT_FLOAT, DT_FLOAT16, DT_DOUBLE, DT_BOOL, DT_INT8, ...`。
**原因**: ValueDepend 机制支持的类型集不包含 DT_BF16。
**修复**: 对包含 BF16 的输入不声明 SetValueDependInput。ValueDepend 仅用于整数类 shape/size 输入。

---

## P031: Tiling 代码使用 OP_LOGD/OP_CHECK 宏缺少头文件

**平台**: ascend910b membase
**来源**: `draft/910b/pitfalls_tiling.md` §34.6
**症状**: 编译错误。
**case**: `'OP_CHECK_NULL_WITH_CONTEXT' was not declared in this scope` 或 `'OP_LOGD' was not declared in this scope`。参考已有算子（如 add_layer_norm）的 tiling 文件。
**原因**: _tiling.cpp 中使用了 OP_LOGD/OP_LOGE/OP_CHECK_NULL_WITH_CONTEXT 等宏但缺少 include。
**修复**: 在 _tiling.cpp 的 include 区域添加 `#include "log/log.h"`。

---

## P032: 动态偏移写入的 UB 对齐陷阱 -- cannsim 不检测

**平台**: ascend950 regbase
**来源**: `draft/950/regbase/pitfalls_structure.md` §1.4
**症状**: cannsim 仿真通过但真机报 UB 非对齐错误。
**case**: 当 offset 来自运行时参数（如 520, 520%32=8）时，`DataCopy(ubAddr + offset, regTensor, mask)` 在真机上报错。必须改用 `StoreUnAlign` + `StoreUnAlignPost`。cannsim 功能仿真器不校验此约束。
**原因**: DataCopy 的 UB 端地址必须 32B 对齐，运行时计算的偏移可能不满足。
**修复**: offset 依赖运行时参数时，使用 StoreUnAlign/DataCopyUnAlign 等非对齐 API。

---

## P033: regbase 双平台算子 namespace 不一致

**平台**: ascend950 regbase
**来源**: `draft/950/regbase/pitfalls_api.md` §4.11
**症状**: 编译错误 `no type named 'XXXTilingData' in namespace 'XXXOp'`。
**case**: _struct.h 声明 namespace BiasAddGradNs，_regbase.h 引用 BiasAddGradOp::BiasAddGradTilingData 导致编译失败。
**原因**: membase 平台用 `<Op>Ns` 命名空间，regbase 用 `<Op>Op` 命名空间，双平台算子两套文件 namespace 命名不一致。
**修复**: 为 arch35 创建单独的 struct 文件，或在 _regbase.h 中引用正确的 namespace。

---

## P034: LocalTensor 非对齐偏移访问 -- 未定义行为

**平台**: ascend910b membase
**来源**: `draft/910b/pitfalls_api.md` §4.5.1
**症状**: 静默产生错误结果或硬件异常。
**case**: `LocalTensor[offset]` 的字节地址 = 原始地址 + offset * sizeof(T)，必须满足 32B 对齐。fp16/bf16 的 offset 需为 16 的倍数，fp32 需为 8 的倍数，int8 需为 32 的倍数。反模式：`Duplicate(buf[N], float(0), count)` 当 N 不对齐时为未定义行为。
**原因**: 所有向量 API 要求操作的 LocalTensor 起始地址 32B 对齐。
**修复**: 使用 DataCopyPad 搬运时填充、整块预填充后覆盖、或 tiling 阶段保证分片大小满足对齐要求。

---

## P035: membase/regbase 范式混淆

**平台**: ascend910b membase
**来源**: `draft/910b/pitfalls_api.md` §33
**症状**: 编译错误。
**case**: 在 membase 代码中使用 CastTrait 结构体、MaskReg、MicroAPI:: 命名空间前缀、RegTensor 类型均不可用。CANN 官方文档 100% 覆盖 membase，0% 覆盖 regbase，但项目知识库中大量 regbase 参考代码可能被错误套用。
**原因**: 两种范式的 API 签名完全不同。
**修复**: 确认目标平台后使用对应范式的 API。membase 使用 LocalTensor + count 参数，regbase 使用 RegTensor + mask 参数。

---

More entries to be added as real cases are encountered.
