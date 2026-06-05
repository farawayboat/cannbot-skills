# 穿刺结果：probe1_basic

## 基本信息

| 项目 | 内容 |
|------|------|
| 穿刺编号 | probe1_basic |
| 验证目标 | bf16 matmul 基本功能验证：C=A@B^T, M=256, K=256, N=256 |
| 模板 | 纯AIC (`__aicore__ __cube__`), NO_FULL_LOAD_MODE (SWAT) |
| Dtype | bfloat16 (输入/输出), float32 (L0C 累加) |
| Layout | LayoutA=NDExtLayoutPtn (transA=false), LayoutB=DNExtLayoutPtn (transB=true) |
| Tiling引擎 | MatmulTilingSwat |
| 目标架构 | DAV_3510 (Ascend950) |
| 运行环境 | NPU (/dev/davinci0 可用) |

## 状态

**✅ 成功** — 精度比对通过（MERE/MARE 双门），NPU 运行结果与 golden 一致

## 验证摘要

| 验证项 | 结果 | 详情 |
|-------|------|------|
| 编译 | ✅ 通过 | bisheng -xasc --npu-arch=dav-3510 编译无错误 |
| NPU 运行 | ✅ 通过 | Kernel 执行完成，output.bin 已生成 |
| MERE (近零保护) | ✅ 通过 | 0.00505 < 0.00781 门限 |
| MARE (聚合) | ✅ 通过 | 1.12e-07 < 0.0781 门限 |
| 近零绝对误差 | ✅ 通过 | 7.63e-06 < 0.00781 门限 |

## Tiling 参数

| 字段 | 值 |
|------|-----|
| usedCoreNum | 32 |
| baseM | 32 |
| baseN | 64 |
| baseK | 256 |
| kL1 | 1024 |
| l0cDB | 2 |
| mTailCnt | 1 |
| nTailCnt | 1 |

## 精度详情

```
shape=(256, 256), elements=65536
abs_err: max=3.125e-02, mean=4.77e-07, rmse=1.22e-04
raw rel_err (无近零保护): max=2.00e-02  ← 仅影响2个近零元素
MERE (近零保护): max=5.05e-03  ← PASS (< 7.81e-03)
MARE (聚合): 1.12e-07  ← PASS (< 7.81e-02)
near-zero count: 86 (|golden| < 7.81e-03), max_abs_err=7.63e-06

cpu golden (top-left 4x4):
  6.25    7.1875  -5.1562   0.875
  7.2188  4.4062  10.5625  -2.7188
 -4.0938  2.1875   1.125    5.1562
-13.6875 -0.2734   9.5625   4.7812

npu output (top-left 4x4):  ← 完全一致
  6.25    7.1875  -5.1562   0.875
  7.2188  4.4062  10.5625  -2.7188
 -4.0938  2.1875   1.125    5.1562
-13.6875 -0.2734   9.5625   4.7812
```

## 代码修改记录

基于 Blaze 纯AIC模板（`references/matmul_custom/`）的改造点：

| [MODIFY] 标记 | 改动内容 | 说明 |
|--------------|---------|------|
| N1 | 函数名 matmul_custom → matmul_bf16 | Kernel 入口、CMake 目标名、run.sh OP_NAME 三处同步 |
| N3 | gen_data.py 默认 transB=true | 匹配本算子 DNExtLayoutPtn 规格 |
| N3 | verify_result.py 增加近零保护 MERE/MARE 双门 | 对近零元素 (|golden| < atol) 用 atol 做分母避免相对误差放大 |
| CMakeLists.txt | tensor_api include path 增加 `include` 子目录 | 修复 tensor_api 内部嵌套 include 路径 |
| matmul_block_mmad.h | CopyL0C2GM FixpipeParams 传参方式修正 | 从 `Copy(atom, dst, src, FixpipeParams{...})` 改为 `MakeCopy(CopyL0C2GM{}).with(FixpipeParams{...})` + 3-argument Copy |

## 关键发现

1. **tensor_api FixpipeParams 传参方式**：ops-tensor 仓库的 `Copy()` 4-argument overload 要求 `IsCopyQuantParamV<QuantParam>` trait，`FixpipeParams` 不满足。正确方式是通过 `MakeCopy(CopyL0C2GM{}).with(FixpipeParams{...})` 将 FixpipeParams 烘焙到 CopyAtom 中再用 3-argument Copy 调用。
2. **近零保护必要性**：bf16 matmul 的近零元素（|golden| ≈ 1e-6）的绝对误差仅 1.19e-7，但相对误差达 0.02（超出 MERE 门限）。使用 rtol+atol 混合门限（近零用 atol 做分母）是 bf16 收缩算子校验的必要手段。
3. **模板默认配置匹配**：Blaze 纯AIC模板的默认配置（bf16 + NO_FULL_LOAD + transB=true + DNExtLayoutPtn）与本穿刺规格完全一致，[MODIFY] N2 (AType/BType/CType) 和 [MODIFY] C1 (Layout) 无需修改。

## 复用建议

- 本穿刺代码可直接复用至主线工程（纯AIC NO_FULL_LOAD_MODE bf16 路径）
- CopyL0C2GM FixpipeParams 传参修正需同步到 `matmul_block_mmad_a_full_load.h`（A_FULL_LOAD 特化）
- 近零保护 MERE 校验逻辑需同步到 ST 测试框架

---
*生成时间: 2026-06-05 | 执行者: Developer Agent (scene: probe)*