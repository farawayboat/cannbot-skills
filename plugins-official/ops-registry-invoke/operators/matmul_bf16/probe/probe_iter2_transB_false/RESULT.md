# probe_iter2_transB_false 穿刺结果

## 状态

✅ 通过

## 验证摘要

| 验证项 | 结果 | 详情 |
|-------|------|------|
| 编译 | ✅ 通过 | CMake + bisheng 编译成功，Kernel 二进制生成 |
| NPU 运行 | ✅ 通过 | `/dev/davinci0` 上执行成功，tiling: baseM=32/baseN=64/baseK=256/kL1=1024/usedCoreNum=32/l0cDB=2 |
| 精度验证 | ✅ 通过 | 逐元素 rtol=2e-2 / atol=2e-2 PASS；max_rel_err=5.882353e-03 |
| output.bin 大小 | ✅ 正确 | 131072 bytes = M×N×sizeof(bfloat16_t) = 256×256×2 |
| MERE | ✅ 达标 | mean_abs_err=1.87e-08 < 0.00781 (阈值) |
| MARE | ✅ 达标 | max_rel_err=5.88e-03 < 0.0781 (阈值) |

## 算子配置

| 参数 | 值 |
|------|-----|
| Shape | M=256, K=256, N=256 |
| transB | false (NDExtLayoutPtn) |
| Dtype | bfloat16 |
| Memory Strategy | NO_FULL_LOAD_MODE (SWAT) |
| TilingKey | 单 key（Blaze 无多 key） |
| L0C 累加类型 | float32 |

## Tiling 参数（SWAT 自动计算）

| 参数 | 值 | 说明 |
|------|-----|------|
| usedCoreNum | 32 | 实际启动核数 |
| baseM | 32 | L0 M 切分颗粒 |
| baseN | 64 | L0 N 切分颗粒 |
| baseK | 256 | L0 K 切分颗粒 |
| kL1 | 1024 | L1 K 方向窗口 |
| mL1 | 32 | L1 M 方向窗口 |
| nL1 | 64 | L1 N 方向窗口 |
| l0cDB | 2 | L0C 双缓冲 |
| mTailCnt | 1 | M 尾块次数 |
| nTailCnt | 1 | N 尾块次数 |
| l1BufferNum | 2 | L1 双缓冲 |

## 精度分析

- **逐元素对比**: NPU 输出与 CPU golden 在 bf16 rtol=2e-2 / atol=2e-2 容差内一致
- **max_abs_err**: 9.765625e-04 (< 2e-2 atol ✅)
- **max_rel_err**: 5.882353e-03 (< 2e-2 rtol ✅)
- **超过容差元素数**: 0 / 65536 (0% ✅)
- **参考**: spec.yaml numerical_tolerance.per_dtype.bf16 = {rtol:2e-2, atol:2e-2}

## NDExt 路径验证要点

本穿刺专门验证 `transB=false` 时的 NDExt Layout 路径：

| 数据搬运步骤 | Routing | 验证状态 |
|-------------|---------|---------|
| GM→L1 (A) | CopyGmToCbufMultiND2Nz（行主序→NZ） | ✅ probe1 已验证，共用代码 |
| GM→L1 (B) | **CopyGmToCbufMultiND2Zn**（行主序→ZN，transB=false 区别点） | ✅ 本穿刺验证通过 |
| L1→L0A | LoadDataL12L0ANZ2NZ3510（NZ→NZ NORMAL） | ✅ probe1 已验证 |
| L1→L0B | **LoadDataL12L0BZN2ZN3510**（ZN→ZN NORMAL，默认 trait） | ✅ 本穿刺验证通过 |
| MMAD | Mmad3510（L0C fp32 累加） | ✅ probe1 已验证 |
| L0C→GM | CopyL0C2GM Fixpipe（fp32→bf16 cast） | ✅ probe1 已验证 |

**关键结论**：`transB=false` (NDExtLayoutPtn) 时 B 矩阵行主序存储为 (K, N)，GM→L1 的 Routing `CopyGmToCbufMultiND2Zn` 正确完成行主序→ZN 的格式转换。L1→L0B 层无需额外 transpose（ZN→ZN NORMAL，默认 LoadDataTrait），精度与 `transB=true` 路径一致。

## 关键发现

### NDExt vs DNExt 数据布局差异确认

| transB | B 物理存储 | B GM Layout | GM→L1 Routing | L1 Layout | L0B Layout | CopyL12L0B Trait |
|--------|----------|-------------|--------------|-----------|------------|------------------|
| true (DNExt) | (N, K) 列主序 | DNExtLayoutPtn | CopyGmToCbufMultiDN2Zn | ZN | ZN | 默认 trait (transposed=false) |
| false (NDExt) | (K, N) 行主序 | NDExtLayoutPtn | CopyGmToCbufMultiND2Zn | ZN | ZN | 默认 trait (transposed=false) |

- B L1 始终为 ZN（Cube 硬件要求），L0B 始终为 ZN
- 无论 transB 值，L1→L0B 均为 ZN→ZN NORMAL，无需 `.with(LoadDataTrait{true})`
- GM→L1 路由已完成格式转换，L1→L0B 层无需额外 transpose
- **Golden 计算确认**：transB=false 时 `C = A × B`（A 行主序, B 行主序），无转置操作

### 精度对比（与 probe1 transB=true 路径）

| 指标 | probe1 (32×32×32, transB=true) | 本穿刺 (256×256×256, transB=false) |
|------|-------------------------------|-----------------------------------|
| max_abs_err | 0.000000e+00 | 9.765625e-04 |
| max_rel_err | 0.000000e+00 | 5.882353e-03 |
| 超容差元素数 | 0 | 0 |
| MERE 达标 | ✅ | ✅ |
| MARE 达标 | ✅ | ✅ |

> 256×256×256 shape 下 max_rel_err=5.88e-03 主要由 bf16 表示精度限制导致（bf16 有效位数约 7-8 bit），远低于 rtol=2e-2 容差上限。

## 代码变更清单

| 文件 | 变更内容 |
|------|---------|
| `matmul_custom.cpp` | [MODIFY N1] kernel 函数名改为 `matmul_bf16_probe_iter2_transB_false`；[MODIFY C1] host 侧默认 transB=false |
| `CMakeLists.txt` | [MODIFY N1] project/add_executable 名改为 `matmul_bf16_probe_iter2_transB_false` |
| `run.sh` | [MODIFY N1] OP_NAME 改为 `matmul_bf16_probe_iter2_transB_false`；默认 M/K/N=256/256/256, transB=false |
| `include/block/matmul_block_mmad.h` | 复用 probe1 修正版（CopyAtom::Call() FixpipeParams） |
| `scripts/gen_data.py` | 复用 probe1 版本（已支持 transB 参数） |
| `scripts/verify_result.py` | 复用 probe1 版本（rtol=2e-2 / atol=2e-2） |