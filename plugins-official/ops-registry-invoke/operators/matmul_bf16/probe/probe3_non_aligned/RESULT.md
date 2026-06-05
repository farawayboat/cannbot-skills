# Probe3: 非 16 对齐尾块验证 — 结果报告

## 状态：✅通过

## 验证摘要

| 验证项 | 结果 | 详情 |
|-------|------|------|
| 编译 | ✅通过 | Bisheng ASC 编译成功，kernel 二进制已生成 |
| NPU 运行 | ✅通过 | M=100, K=100, N=100, transB=true 非对齐 shape 正常执行 |
| 精度比对 | ✅通过 | MERE = 0.000000, MARE = 0.000000（逐元素零误差） |

## 穿刺配置

| 参数 | 值 |
|------|-----|
| 穿刺编号 | probe3_non_aligned |
| TilingKey | 1（单一分支, transA=false, transB=true） |
| Dtype | bfloat16 |
| Memory Strategy | NO_FULL_LOAD_MODE（SWAT 流式） |
| Shape | M=100, K=100, N=100 |
| 精度要求 | MERE < 0.00781, MARE < 0.0781 |

## Tiling 参数

| 字段 | 值 | 说明 |
|------|-----|------|
| usedCoreNum | 16 | 启动核数 |
| m | 100 | 问题规模 M |
| n | 100 | 问题规模 N |
| k | 100 | 问题规模 K |
| baseM | 32 | L0 M 方向切分颗粒 |
| baseN | 32 | L0 N 方向切分颗粒 |
| baseK | 112 | L0 K 方向切分颗粒 |
| kL1 | 448 | L1 K 方向窗口（baseK × stepK） |
| mL1 | 32 | L1 M 方向覆盖 |
| nL1 | 32 | L1 N 方向覆盖 |
| mTailCnt | 1 | M 尾块 split 次数（100 % 32 = 4，非对齐） |
| nTailCnt | 1 | N 尾块 split 次数（100 % 32 = 4，非对齐） |
| l0cDB | 2 | L0C ping-pong 级数 |

## 精度结果

| 指标 | 值 | 阈值 | 判定 |
|------|-----|------|------|
| MERE (max relative error) | 0.000000 | < 0.00781 | ✅PASS |
| MARE (mean relative error) | 0.000000 | < 0.0781 | ✅PASS |

## 关键验证结论

1. **Tiling 引擎尾块切分**：MatmulTilingSwat 正确处理非 16 对齐 shape (M=100, K=100, N=100)，自动计算 baseM=32, baseN=32 的切分参数，mTailCnt=1 和 nTailCnt=1 表示有尾块需要处理。

2. **Slice 自动夹断**：tensor_api 的 MakeTensor + Slice 在尾块（M%32=4, N%32=4 的非对齐部分）正确夹断，不会读取越界数据。

3. **非对齐 shape 精度**：逐元素精度达到零误差（MERE=0），完美匹配 golden。这是因为 bf16 的精度分辨率足够表示这些计算结果，且 fp32 L0C 累加后 Fixpipe cast bf16 与 golden（A.float() @ B.T.float() cast bf16）语义一致。

4. **DNExtLayoutPtn（transB=true）验证**：B 矩阵列主序加载路径（GM DNExt → L1 ZN → L0B ZN）正常工作，物理转置由 GM→L1 层格式转换完成，L1→L0B 仅做 ZN→ZN NORMAL 拷贝。

## 修复记录

| 问题 | 根因 | 修复 |
|------|------|------|
| 编译报错 `no matching function for call to 'Copy'` | `FixpipeParams` 不满足通用 `Te::Copy()` 4 参数 overload 的 `IsCopyQuantParamV` SFINAE 约束 | 将 `AscendC::Te::Copy(CopyL0C2GM, gmC, tensorL0C, FixpipeParams{})` 改为 `copyL0C2GM.Call(gmC, tensorL0C, FixpipeParams{})`，走 atom 自有的 `CopyUnpack → CopyL0C2GM::Copy → DataCopyImpl` 链路 |
| tensor_api include 路径缺失 | CMakeLists.txt 仅添加 `third_party/tensor_api` 根目录，未添加 `include` 和 `impl` 子目录 | CMakeLists.txt 中 `matmul_tensor_api` 的 include directories 补充 `third_party/tensor_api/include` 和 `third_party/tensor_api/impl` |

## 运行环境

- **NPU 设备**: Ascend950 (DAV_3510)
- **CANN 版本**: 9.0.0
- **编译器**: Bisheng (ASC 模式, --npu-arch=dav-3510)

---
*生成时间: 2026-06-05 | 执行者: Developer Agent (scene: probe)*