<!-- @file: regbase_api_reference.md
     @topic: api, kernel, regbase, ascend950
     @agents: implementer, compile_debugger
     @platform: ascend950 -->
# ascend950 regbase Kernel API Reference

> 本文件覆盖 ascend950 (arch35) regbase 编程范式的 Kernel 侧 API。
> 消费者：implementer（ascend950 算子）、compile_debugger
> 触发条件：`ascend950` + `regbase`

> **⚠ 范式隔离警告**
>
> 本文件描述的是 **regbase（MicroAPI / RegTensor）** 接口，与 membase（LocalTensor / TPipe）是**完全不同的编程范式**。
> 在 direct-invoke 场景中，`ascend950` 默认走 regbase，`ascend910b` 才走 membase。

本文件保留共享 skill 的 regbase 速查项，便于在本 skill 内做 API 预筛选和实现对照。

## §1 RegTensor / MaskReg / __VEC_SCOPE__

- `RegTensor<T>`：寄存器级 Tensor
- `MaskReg`：掩码寄存器
- `CreateMask(maskReg, count)`：按元素数创建掩码
- `UpdateMask(maskReg)`：应用掩码
- `__VEC_SCOPE__ { ... }`：regbase 计算作用域

## §2 MicroAPI 计算指令

常用算子包括：

- `Abs`, `Exp`, `Relu`, `Sqrt`, `Reciprocal`
- `Mul`, `Add`, `Sub`
- `Muls`, `Adds`
- `Compare`, `Select`

设计阶段优先确认这些函数是否在 `regbase_api_whitelist.md` 中出现，再结合本文件确认调用方式。

## §3 LoadDist / StoreDist

常见搬运/打包方向：

- `LoadDist(regDst, gmAddr, loadParams)`：GM 到 Reg
- `StoreDist(gmAddr, regSrc, storeParams)`：Reg 到 GM
- `LoadDist::DIST_UNPACK_B16`：bf16/fp16 解包到 fp32
- `StoreDist::DIST_PACK_B32`：fp32 打包回 fp16/bf16

## §4 CastTrait

regbase 的 Cast 需要关注：

- `RegLayout`
- `SatMode`
- `MaskMergeMode`
- `RoundMode`

常见策略是：

- 简单 elementwise 链优先减少不必要的 cast
- reduce / norm / exp / reciprocal 链路优先在 fp32 中间态完成

## §5 白名单使用规则

- 先读 `regbase_api_whitelist.md`
- 再读本文件确认签名与用法
- 再到 `$ASCEND_HOME_PATH/include/` 做最终存在性验证
- 如果需求实际上落在 `ascend910b / membase` 兼容路径，请回到 `ops/teams/ops-direct-invoke/workflows/development-guide.md` 查看默认直调路径要求，并结合 `/ascendc-api-best-practices` 做 API 约束核对；本 regbase skill 不是 membase 细节范式的来源
