# probe1_min_shape 穿刺结果

## 状态

✅ 通过

## 验证摘要

| 验证项 | 结果 | 详情 |
|-------|------|------|
| 编译 | ✅ 通过 | CMake + bisheng 编译成功，Kernel 二进制生成 |
| NPU 运行 | ✅ 通过 | `/dev/davinci0` 上执行成功，tiling: baseM=16/baseN=16/baseK=32/kL1=128/usedCoreNum=4/l0cDB=2 |
| 精度验证 | ✅ 通过 | 逐元素 rtol=2e-2 / atol=2e-2 PASS；max_rel_err=0.000000e+00 |
| output.bin 大小 | ✅ 正确 | 2048 bytes = M×N×sizeof(bfloat16_t) = 32×32×2 |
| MERE | ✅ 达标 | 0.000000e+00 < 0.00781 (阈值) |
| MARE | ✅ 达标 | 0.000000e+00 < 0.0781 (阈值) |

## 算子配置

| 参数 | 值 |
|------|-----|
| Shape | M=32, K=32, N=32 |
| transB | true (DNExtLayoutPtn) |
| Dtype | bfloat16 |
| Memory Strategy | NO_FULL_LOAD_MODE (SWAT) |
| TilingKey | 单 key（Blaze 无多 key） |
| L0C 累加类型 | float32 |

## Tiling 参数（SWAT 自动计算）

| 参数 | 值 | 说明 |
|------|-----|------|
| usedCoreNum | 4 | 实际启动核数 |
| baseM | 16 | L0 M 切分颗粒 |
| baseN | 16 | L0 N 切分颗粒 |
| baseK | 32 | L0 K 切分颗粒 |
| kL1 | 128 | L1 K 方向窗口 |
| mL1 | 16 | L1 M 方向窗口 |
| nL1 | 16 | L1 N 方向窗口 |
| l0cDB | 2 | L0C 双缓冲 |
| mTailCnt | 1 | M 尾块次数 |
| nTailCnt | 1 | N 尾块次数 |
| l1BufferNum | 2 | L1 双缓冲 |

## 精度分析

- **逐元素对比**: NPU 输出与 CPU golden 完全一致（32×32×32 最小 shape，单 tile，无累加误差）
- **max_abs_err**: 0.000000e+00
- **max_rel_err**: 0.000000e+00
- **BF16 rtol=2e-2 / atol=2e-2**: PASS
- **参考**: spec.yaml numerical_tolerance.per_dtype.bf16 = {rtol:2e-2, atol:2e-2}

## 关键发现

### 编译期修复

1. **tensor_api include path**：ops-tensor 仓库结构为 `impl/` + `include/` 双层目录，CMakeLists.txt 需配置三个 include path：
   - `third_party/tensor_api`（供 `#include "include/tensor_api/tensor.h"` 解析）
   - `third_party/tensor_api/include`（供 `#include "tensor_api/tensor.h"` 解析）
   - `third_party/tensor_api/impl`（供 tensor_api 内部 `#include "tensor_api/..."` 解析）

2. **CopyL0C2GM FixpipeParams 调用方式变更**：新版 tensor_api 中通用 `Copy(atom, dst, src, FixpipeParams)` 的 4 参数版本要求第 4 参数满足 `IsCopyQuantParamV` trait，而 `FixpipeParams` 不满足。**正确做法**：使用 `CopyAtom::Call(dst, src, FixpipeParams)` 方法，而非通用 `AscendC::Te::Copy()` 函数。

### 运行时确认

- 32×32×32 最小 shape 在 DAV_3510 上单 tile 完成，精度零误差
- SWAT Tiling 引擎自动将 l0cDB 设为 2（L0C 双缓冲），符合设计预期
- transB=true (DNExtLayoutPtn) 路径验证通过

## 代码变更清单

| 文件 | 变更内容 |
|------|---------|
| `matmul_custom.cpp` | [MODIFY N1] kernel 函数名改为 `matmul_bf16_probe1`，host 侧调用同步更新 |
| `CMakeLists.txt` | [MODIFY N1] project/add_executable 名改为 `matmul_bf16_probe1`；tensor_api include path 三层配置 |
| `run.sh` | [MODIFY N1] OP_NAME 改为 `matmul_bf16_probe1` |
| `scripts/verify_result.py` | [MODIFY N3] 容差从 1e-3 改为 rtol=2e-2 / atol=2e-2（spec 标准） |
| `include/block/matmul_block_mmad.h` | FixpipeParams 调用方式：`Copy()` → `CopyAtom::Call()` |