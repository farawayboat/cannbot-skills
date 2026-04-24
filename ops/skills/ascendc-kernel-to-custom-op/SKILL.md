---
name: ascendc-kernel-to-custom-op
description: Refactors an Ascend C kernel direct-call operator (a single .asc file that mixes host and kernel code with <<<>>> launch) into a tiling/kernel-separated custom operator following the CANN standard msOpGen workflow (op_host/op_kernel/op_graph). Use when the user asks to convert, split, refactor, or "拆解" a kernel direct-call / 直调 .asc file into a tiling-kernel separated (tiling、kernel 分离) custom operator, or mentions converting to op_host/op_kernel/op_graph structure, aclnn, CANN msOpGen, or add_example style.
---

# Ascend C Kernel 直调 → Tiling/Kernel 分离自定义算子

把 **kernel 直调**的 Ascend C 算子(单个 `.asc`,host/kernel 混写,`kernel<<<blockNum, nullptr, stream>>>` 直接拉起)拆解为符合 **CANN 标准 msOpGen** 的 **tiling/kernel 分离**自定义算子,产物可直接 `bash build.sh` 编译为 `custom_opp_*.run`(aclnn / 图模式通用)。

- **唯一目标框架**:CANN 标准 msOpGen(`op_host/` + `op_kernel/` [+ `op_graph/`]) — 见 [R-001](references/rules.md#r-001唯一目标框架--cann-标准-msopgen)
- **零号原则**:kernel 计算逻辑**只搬不改**。允许的 7 类形式适配(include / 入口签名 / `GET_TILING_DATA` / `TILING_KEY_IS` / `AscendC::` 前缀 / `bfloat16_t` / STL 脱敏)之外**一律保留**,哪怕数学等价也不得改写累加顺序或换 API — 见 [R-054](references/rules.md#r-054kernel-计算逻辑原样迁移禁止改写最高优先级凌驾于任何风格偏好)
- **五阶段严格流程**:读 .asc → 拆 host/kernel → 生成 `<op>.json` → `msopgen gen` → 编译构建。**任何阶段产物缺失即判交付失败** — 见 [R-057](references/rules.md#r-057五阶段严格流程不得跳步或合并)
- **host 拆分 4 件套**:`_def.cpp` / `_tiling.cpp` / `_infershape.cpp` / `_tiling.h`,**禁止**合并为 `<op>.cpp` — 见 [R-056](references/rules.md#r-056host-必须严格拆成-4-个文件禁止合并单-cpp)
- **双目录并列交付**:`<UserOutputDir>`(纯净成果)与 `<VerifyProjectDir>`(编译证据链)**必须独立**(绝对路径不同且不互为父子),两者都是最终交付件,**任何阶段都不得 `rm -rf` 验证目录** — 见 [R-058](references/rules.md#r-058useroutputdir-与-verifyprojectdir-必须独立共存禁止清理验证目录)
- **msopgen 命令必带** `-lan cpp`(默认 `py` 会走旧版 TBE DSL) — 见 [R-053](references/rules.md#r-053msopgen-gen-必须显式带--lan-cpp-并校验生成结构)

## 工作流程

> **严格五阶段、不得跳步合并**([R-057])。每阶段产物齐全方可进下一阶段;任一阶段失败 → 回本阶段重做,不得凑合交付。

### 阶段 1:读取原 `.asc` — 产物:OpDef 契约表 + kernel 清单

1. 扫描 `.asc`:抽取 tiling 结构字段 / kernel 类名 / schMode 分发逻辑 / 计算 API 清单(`ReduceSum` / `Mul` / `Div` / `Sqrt` / `Rsqrt` / `Cast` 等调用次数),同时**先填 OpDef 契约表**(Input/Output 名+DataType 数组+Format 数组+Attr 默认值+SOC 系列名+schMode 数 N) — [R-027](references/rules.md#r-027开工前必填-opdef-契约表)
2. 不满足契约表完整前**不进下一阶段**

### 阶段 2:拆分 host / kernel 逻辑 — 产物:`<UserOutputDir>/op_host/` 4 件套 + `op_kernel/` 2 件套 + `config/<soc>/` 双文件

3. **host 侧严格拆成 4 件套**(合并成单 cpp 直接判失败) — [R-056](references/rules.md#r-056host-必须严格拆成-4-个文件禁止合并单-cpp):
   - `<op>_tiling.h` — TilingData 结构 + `REGISTER_TILING_DATA_CLASS`;SDK tiling 结构用 `TILING_DATA_FIELD_DEF_STRUCT` 直接嵌入([R-009](references/rules.md#r-009sdk-官方-tiling-结构用-tiling_data_field_def_struct-直接嵌入))
   - `<op>_tiling.cpp` — `TilingFunc` + `IMPL_OP_OPTILING`;host API 只从 `tiling/tiling_api.h` 走([R-015](references/rules.md#r-015host-侧-ascendc-tiling-api-只能来自-tilingtiling_apih));填充时**直接**把 `tiling.fieldName` 作 OUT 引用传给 `AscendC::GetXxxTilingInfo`
   - `<op>_def.cpp` — `class <Op> : public OpDef` + `AICore().AddConfig("ascend910b", cfg)` + `OP_ADD(<Op>)`;SOC **系列名全小写无尾数**([R-034](references/rules.md#r-034soc-用系列名三处一致))
   - `<op>_infershape.cpp` — `InferShape` / `InferDataType` + `IMPL_OP_INFERSHAPE`;`gert::InferShapeContext::GetInputShape()` 直接返回 `gert::Shape*`,**不要**调 `GetStorageShape`
4. **kernel 侧拆成 2 件套**,严格遵守零号原则([R-054](references/rules.md#r-054kernel-计算逻辑原样迁移禁止改写最高优先级凌驾于任何风格偏好)):
   - `<op>.h` — kernel class 声明 + inline 成员函数,**逐字搬运**,只做 7 类形式适配
   - `<op>.cpp` — extern "C" __global__ __aicore__ 入口 + `GET_TILING_DATA(...)` + `TILING_KEY_IS(...)` 分发;`TILING_KEY_IS` 用**数字字面量**([R-020](references/rules.md#r-020tiling_key_is-用数字字面量));`bfloat16` 一律写成 `bfloat16_t`([R-023](references/rules.md#r-023device-端-c-数据类型用实现名));`GetBlockIdx` 加 `AscendC::` 前缀
5. **config 文件**:`<op>_binary.json`(条目数 ≥ schMode 数,[R-041](references/rules.md#r-041op_binaryjson-条目数--schmode-数))+ `<op>_simplified_key.ini`,放在 `op_host/config/<soc>/`;SOC 名与 AddConfig / msopgen -c / CMakePresets 四处一致([R-034])
6. 可选:图模式生成 `op_graph/<op>_proto.h` + `<op>_graph_infer.cpp`
7. 归档原 `.asc`:保留原文件但不 `#include`,原 `CMakeLists.txt` 另存为 `CMakeLists.txt.kernel-direct-call`([R-006](references/rules.md#r-006保留-asc-原文件但不-include));**不**生成 `main` / `ReadConfig` / `KernelCall`([R-052](references/rules.md#r-052本-skill-不生成不修改-main--readconfig--kernelcall))

### 阶段 3:生成 `<op>.json`(msopgen 原型定义)— 产物:`<UserOutputDir>/<op>.json`

8. 根据阶段 1 的 OpDef 契约表手写 JSON,字段与 `<op>_def.cpp` **逐列一致**([R-046](references/rules.md#r-046json-与-opdef-逐列严格一致));dtype 用 `float` / `float16` / `bfloat16` 语义名(**不带** `DT_` 前缀,[R-043](references/rules.md#r-043opjson-顶层数组--op-大驼峰));顶层为数组,`op` 用大驼峰
9. **漏生成 JSON = 交付失败**:msopgen 的唯一输入入口就是这个 JSON,没它阶段 4 跑不动

### 阶段 4:`msopgen gen` 生成单算子工程 — 产物:`<VerifyProjectDir>/`(CMakeLists/build.sh/op_host/op_kernel/)

10. **选路径**:`<VerifyProjectDir>` 与 `<UserOutputDir>` **同级并列**,**绝对路径不得相同,也不得互为父子**,也不得落在 `/tmp`([R-058](references/rules.md#r-058useroutputdir-与-verifyprojectdir-必须独立共存禁止清理验证目录));推荐命名 `<parent>/<op_snake>_verify_project_<timestamp>`
11. **必须实际执行** `msopgen gen -i <op>.json -c ai_core-<soc> -lan cpp -out <VerifyProjectDir>`([R-053](references/rules.md#r-053msopgen-gen-必须显式带--lan-cpp-并校验生成结构));`-lan cpp` 不能漏,默认 `py` 会生成旧版 TBE DSL
12. 跑结构校验门:必须存在 `op_host/` + `op_kernel/` + `CMakePresets.json` + `build.sh`,**不得**出现 `tbe/` / `impl/` / `op_info_cfg/`;**校验失败**改用 `mv` 重命名备份,**禁止** `rm -rf` 验证目录([R-058])
13. **删除** msopgen 生成的合并文件 `<VerifyProjectDir>/op_host/<op>.cpp`([R-056]),然后 `cp -rf <UserOutputDir>/op_host/. <VerifyProjectDir>/op_host/`,同步覆盖 `op_kernel/`
14. 跑 host 文件拆分校验门([build-verify.md § B.2.1](references/build-verify.md#b21-host-文件拆分校验门-r-056))+ kernel 语义完整性预检([R-055])+ OpDef 静态预检([R-049])

### 阶段 5:基于单算子工程编译构建 — 产物:`build_out/custom_opp_*.run`

15. **必须实际执行** `bash build.sh`;失败不得直接交付给用户,按错误关键字 → 修复动作 → 规则映射表走最多 5 轮修复循环([R-050](references/rules.md#r-050最多-5-轮错误修复循环))
16. **双目录交付**:最终汇报必须同时给出 `<UserOutputDir>` 和 `<VerifyProjectDir>` 的绝对路径;验证目录**原封保留**供复现/审计,**不得**建议用户清理([R-058])
17. msopgen / CANN 环境不可用 → 按 [build-verify.md § D](references/build-verify.md#d-降级环境不可用时的人工验证手册) 出人工验证手册,**明确告知用户本次未做编译验证**

## 脚本工具

所有可执行 shell 片段都内嵌在 `references/build-verify.md`,可直接 copy-paste:

- `references/build-verify.md § B.1` — msopgen 环境探测(`command -v` + 五条常见路径)
- `references/build-verify.md § B.2` — `msopgen gen -lan cpp` 生成骨架 + 源文件替换 + **msopgen 结构校验门**([R-053](references/rules.md#r-053msopgen-gen-必须显式带--lan-cpp-并校验生成结构))
- `references/build-verify.md § B.2.1` — **host 文件拆分校验门**:4 件套齐全 + 无合并 `<op>.cpp` + 内容未错位([R-056](references/rules.md#r-056host-必须严格拆成-4-个文件禁止合并单-cpp))
- `references/build-verify.md § B.3.0` — **kernel 语义完整性预检**:类名/函数名集合比对 + AscendC 计算 API 调用计数单调不减([R-055](references/rules.md#r-055kernel-语义完整性静态校验编译前执行))
- `references/build-verify.md § B.3` — **OpDef 静态预检**:空壳 / 占位符 / AddConfig / OP_ADD 七项 rg 自检([R-049](references/rules.md#r-049编译循环前先跑-opdef-静态预检))
- `references/build-verify.md § B.4 / B.5` — 编译循环(最多 5 轮)+ 错误关键字 → 修复动作 → 规则映射表
- `references/build-verify.md § D` — msopgen 不可用时的完整人工验证手册

## 参考资料

- `references/rules.md` — **58 条硬规则**的单一事实源(`R-xxx` 跨文档引用锚点)
- `references/cases.md` — 6 类历史真实错误案例(含错误现象 / 根因反思 / 正确做法)
- `references/reference.md` — 各交付文件的可 copy-paste 代码模板(JSON / tiling.h / tiling.cpp / def.cpp / infershape.cpp / kernel.h / kernel.cpp / binary.json / simplified_key.ini / README)
- `references/verification-checklist.md` — 交付前逐项自检清单(命名 / TilingData / Host include / Kernel 零号原则 / OpDef 九点 / JSON / 构建验证 / 红灯映射)
- `references/build-verify.md` — 构建验证闭环(自动闭环 + msopgen 不可用的人工手册)
- `references/examples.md` — `rms_norm.asc` 端到端拆解示例

## 交付约束

- **不**生成端到端测试代码([R-051](references/rules.md#r-051skill-不生成端到端测试));aclnn 测试指向 CANN 官方文档
- **不**修改原 `.asc` 的 `main` / `ReadConfig` / `KernelCall`;迁移时整段删除(框架自动拉起)— [R-052](references/rules.md#r-052本-skill-不生成不修改-main--readconfig--kernelcall)
- 违反零号原则(改写 kernel 计算)= 拆解任务**失败**,即使编过能跑 — [R-054](references/rules.md#r-054kernel-计算逻辑原样迁移禁止改写最高优先级凌驾于任何风格偏好)
- 违反五阶段流程(跳过 `<op>.json` / 漏跑 `msopgen gen` / 漏跑 `bash build.sh` / 交付合并 `<op>.cpp`)= 拆解任务**失败** — [R-056](references/rules.md#r-056host-必须严格拆成-4-个文件禁止合并单-cpp) / [R-057](references/rules.md#r-057五阶段严格流程不得跳步或合并)
- `<UserOutputDir>` 与 `<VerifyProjectDir>` 必须**独立共存**(路径不同且不互为父子),**两者都是最终交付件**,任何阶段(包括失败)都**禁止** `rm -rf` 验证目录;需要换工程时用 `mv` 重命名备份 — [R-058](references/rules.md#r-058useroutputdir-与-verifyprojectdir-必须独立共存禁止清理验证目录)
