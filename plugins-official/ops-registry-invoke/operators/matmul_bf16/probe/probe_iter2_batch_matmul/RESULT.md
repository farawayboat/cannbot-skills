# probe_iter2_batch_matmul 验证结果

## 状态

**✅ 成功** — BMM (Batch MatMul) BF16 穿刺验证通过

## 验证摘要

| 验证项 | 结果 | 详情 |
|-------|------|------|
| 编译通过 | ✅ PASS | Bisheng 编译无错误，Kernel 二进制已生成 |
| NPU 运行结果比对 | ✅ PASS | 全部 8 个 batch 精度零误差 |
| output.bin 大小验证 | ✅ PASS | 16384 bytes = 8×32×32×2（bf16），大小匹配 |
| 精度验证 (bf16 rtol=2e-2 / atol=2e-2) | ✅ PASS | max_abs_err=0.0, max_rel_err=0.0, 0/8192 超容差 |

## 穿刺配置

| 参数 | 值 |
|------|------|
| 算子名称 | matmul_bf16 |
| 穿刺任务 | probe_iter2_batch_matmul |
| Shape | [8, 32, 64] × [8, 64, 32] → [8, 32, 32] |
| Dtype | bfloat16 (输入/输出) / float32 (L0C 累加) |
| transB | true (DNExt 列主序) |
| Memory Strategy | NO_FULL_LOAD (SWAT) |
| TilingKey | 单 key (Blaze 无多 key) |
| problemShape.b | 8 (3D BMM) |

## Tiling 参数

| 参数 | 值 |
|------|------|
| strategy | swat (NO_FULL_LOAD_MODE) |
| usedCoreNum | 4 |
| baseM | 16 |
| baseN | 16 |
| baseK | 64 |
| kL1 | 256 |
| l0cDB | 2 (L0C ping-pong 双缓冲) |

## BMM 实现方式

本穿刺对 `MatmulKernel` 增加了 batch 维循环：

1. **TilingData 新增 `batch` 字段**（`tilingData.batch = 8`）
2. **MatmulKernel 新增 `BatchParams` 结构体**（strideA/strideB/strideC）
3. **`operator()` 内按 `problemShape.b` 遍历 batch**：
   - 每个 batch 独立做 2D GEMM
   - GM 地址按 stride 偏移（A: `bIdx × M×K×2`, B: `bIdx × K×N×2`, C: `bIdx × M×N×2`）
   - 每个 batch 重新初始化 BlockScheduler 和 BlockMmad
4. **Host 侧**分配 B×M×K, B×K×N, B×M×N 内存

> batch=1 时退化为标准 2D GEMM（与原模板完全一致），无额外开销。

## 精度结果

| batch | max_abs_err | max_rel_err |
|-------|------------|------------|
| batch[0] | 0.000000 | 0.000000 |
| batch[1] | 0.000000 | 0.000000 |
| batch[2] | 0.000000 | 0.000000 |
| batch[3] | 0.000000 | 0.000000 |
| batch[4] | 0.000000 | 0.000000 |
| batch[5] | 0.000000 | 0.000000 |
| batch[6] | 0.000000 | 0.000000 |
| batch[7] | 0.000000 | 0.000000 |

- 超容差元素数: 0 / 8192
- golden: torch.bmm(A_logical.float() @ B_logical.float()).to(bf16)
- 容差标准: rtol=2e-2, atol=2e-2 (spec.yaml bf16 标准)

## 关键代码改动

| 文件 | 改动 | 说明 |
|------|------|------|
| `matmul_tiling_data.h` | 新增 `uint32_t batch{1}` | TilingData 增加 batch 维度字段 |
| `matmul_kernel.h` | 新增 `BatchParams` + batch 循环 | Process() 按 bIdx 遍历，ResetGmAddr 按 stride 偏移 |
| `matmul_custom.cpp` | Host 侧分配 B×M×K 等内存 | 新增 batch 参数，tilingData.batch 写入 |
| `matmul_block_mmad.h` | `CopyL0C2GM` 改用 `.Call()` | FixpipeParams 不满足 IsCopyQuantParamV，改用 CopyAtom::Call() |
| `scripts/gen_data.py` | 支持 BMM 3D 数据 | (batch, M, K) × (batch, K, N) golden = torch.bmm |
| `scripts/verify_result.py` | 支持 BMM 3D 验证 | reshape(batch, M, N), 逐 batch 精度统计 |
| `run.sh` | 支持 batch 参数 | M K N batch transA transB |

## 设计一致性检查

| 设计文档章节 | 穿刺实现 | 一致性 |
|-------------|---------|--------|
| §3.1 模板划分总览 (transB=true DNExt) | LayoutB=DNExtLayoutPtn, transB=true | ✅ 一致 |
| §3.2 TilingData (batch 字段) | MatmulTilingData.batch = 8 | ✅ 一致 |
| §3.3.3 Kernel 入口 (problemShape.b) | problemShape{m,n,k,b=8} | ✅ 一致 |
| §5.4 精度容差 (rtol=2e-2, atol=2e-2) | 验证通过（实际零误差） | ✅ 一致 |
| §3.3.7 内存管理 (NO_FULL_LOAD) | MatmulTilingSwat + SWAT scheduler | ✅ 一致 |

## 代码路径

- 穿刺工程: `operators/matmul_bf16/probe/probe_iter2_batch_matmul/matmul_custom/`
- Kernel 二进制: `operators/matmul_bf16/probe/probe_iter2_batch_matmul/matmul_custom/build/matmul_custom`
- 输出数据: `operators/matmul_bf16/probe/probe_iter2_batch_matmul/matmul_custom/build/output/output.bin`

---
## 日志摘要（供主 Agent 写入 LOG.md）
- **状态**: ✅完成
- **关键结论**: BMM (Batch=8) BF16 穿刺通过，所有 8 个 batch 精度零误差
- **新增文件**: operators/matmul_bf16/probe/probe_iter2_batch_matmul/ (完整穿刺工程)
- **运行环境**: NPU
- **问题**:
  - tensor_api FixpipeParams 不满足 IsCopyQuantParamV → 改用 CopyAtom::Call()（已修复，与 probe_iter2_transB_false 一致）