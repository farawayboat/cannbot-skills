# probe3_non_aligned 穿刺结果

## 状态: ✅ 通过

## 验证摘要

| 验证项 | 结果 | 详情 |
|-------|------|------|
| 编译 | 通过 | Bisheng 编译成功，Kernel 二进制已生成 |
| NPU 运行 | 通过 | 100×100×100 bf16 matmul (transB=true) 成功执行 |
| 精度验证 | 通过 | NPU vs CPU golden: max abs_err=0.0, max rel_err=0.0, 0/10000 元素超容差 |
| 尾块处理 | 正确 | mTailCnt=1, nTailCnt=1（100-96=4 尾块），输出完整正确 |

## 穿刺配置

| 参数 | 值 |
|------|----|
| Shape | M=100, K=100, N=100 |
| Dtype | bfloat16 |
| transB | true (DNExtLayoutPtn) |
| Memory Strategy | NO_FULL_LOAD (SWAT) |
| TilingKey | 单 key（Blaze 无多 key） |

## Tiling 数据

| 参数 | 值 | 说明 |
|------|----|------|
| usedCoreNum | 16 | 实际启动核数 |
| baseM | 32 | L0 M 切分颗粒 |
| baseN | 32 | L0 N 切分颗粒 |
| baseK | 112 | L0 K 切分颗粒 |
| kL1 | 448 | L1 K 方向窗口 |
| mTailCnt | 1 | M 尾块 split 次数 |
| nTailCnt | 1 | N 尾块 split 次数 |
| l0cDB | 2 | L0C ping-pong 级数 |
| l1BufferNum | 2 | L1 双缓冲 |

## 精度详情

- 容差标准: bf16 rtol=2e-2 / atol=2e-2 (spec.yaml numerical_tolerance)
- 实测精度: max abs_err = 0.0, max rel_err = 0.0
- 超容差元素: 0 / 10000
- **远优于** 容差上限，非对齐尾块处理无精度退化

## 编译修复记录

| 问题 | 原因 | 修复 |
|------|------|------|
| `Copy(CopyL0C2GM, gmC, tensorL0C, FixpipeParams{...})` 编译失败 | `FixpipeParams` 不满足 `IsCopyQuantParamV` trait，不能作为 `Copy()` 的第 4 参数 | 改用 `.with(FixpipeParams{...})` 将 FixpipeParams 嵌入 CopyAtom，再调用 3-参数 `Copy()` |
| tensor_api 头文件找不到 | 初始 CMake 仅包含 `third_party/tensor_api` 路径，`impl/` 和 `include/` 子目录未被搜索 | CMake 添加 `third_party/tensor_api/include` 和 `third_party/tensor_api/impl` 为额外搜索路径 |

## 关键发现

1. **非对齐尾块处理正确**: 100×100×100（M/N 尾块 100-96=4 元素）通过 SWAT Tiling 的 mTailCnt/nTailCnt 机制正确处理
2. **精度无退化**: 非对齐 shape 精度与对齐 shape 一致（0 误差），远优于 bf16 容差标准
3. **FixpipeParams API**: 当前 tensor_api 版本要求通过 `MakeCopy(CopyL0C2GM{}).with(FixpipeParams{...})` 传递 Fixpipe 参数，不能作为 `Copy()` 的量化参数

## 运行环境: NPU