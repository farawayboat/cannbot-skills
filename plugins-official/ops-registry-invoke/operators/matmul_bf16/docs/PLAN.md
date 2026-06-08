# matmul_bf16 迭代执行计划

## 迭代一穿刺列表

> 单 dtype = bfloat16（算子支持的唯一 dtype），transB=true（默认配置）

**运行时分支覆盖**：l0cDB=1（默认单缓冲 L0C）+ problemShape.b=1（2D GEMM）。l0cDB=2 和 3D BMM 在迭代二/三覆盖。

| 任务类型 | TilingKey | Dtype | Memory Strategy | Shape | transB | 说明 |
|---------|-----------|-------|-----------------|-------|--------|------|
| 主线 | 单 key（Blaze 无多 key） | bfloat16 | NO_FULL_LOAD (SWAT) | 256×256×256 | true | 骨架搭建：Blaze 模板复制 + [MODIFY] N1/N2/N3 + ACLNN 骨架 |
| 穿刺1 | 单 key | bfloat16 | NO_FULL_LOAD | 32×32×32 | true | 最小 shape 验证计算逻辑（单 tile） |
| 穿刺2 | 单 key | bfloat16 | NO_FULL_LOAD | 1024×1024×1024 | true | 大 shape 验证多 tile + K 累加 + Serpentine 调度 |
| 穿刺3 | 单 key | bfloat16 | NO_FULL_LOAD | 100×100×100 | true | 非对齐 shape 验证尾块处理 |

**并行要求**：主线 + 穿刺1 + 穿刺2 + 穿刺3 必须同一次响应发起

**穿刺结果判定标准**：
- 精度验证：使用 `torch.matmul` golden，bf16 容差 rtol=2e-2 / atol=2e-2
- Blaze 实测预期 max relative diff ≈ 0.002 for bf16
- 验证 `output.bin` 大小 = M×N×sizeof(bfloat16_t) = M×N×2 bytes

## 迭代二整合目标

主线 + 穿刺1/2/3 代码合并，增加 transB=false 分支覆盖

## 迭代二穿刺列表

> 验证迭代三目标，扩展 transB 分支 + 多 shape Tiling 验证

**运行时分支覆盖**：l0cDB=1+2（迭代一仅 l0cDB=1，迭代二补充 l0cDB=2 验证）+ problemShape.b=1（2D）+ problemShape.b≥2（3D BMM）。

| 任务类型 | 验证目标 | Shape | transB | 说明 |
|---------|---------|-------|--------|------|
| 穿刺1 | transB=false NDExt 路径 | 256×256×256 | false | B 行主序，验证 NDExt→ZN Routing |
| 穿刺2 | 小 shape + transB=false | 32×32×32 | false | 最小 shape 验证 transB=false |
| 穿刺3 | 非 16 对齐尾块 | 100×100×100 | true/false | 尾块处理 + 双 transB 组合 |
| 穿刺4 | BatchMatMul (3D) | [8, 32, 64] × [8, 64, 32] | true | BMM 批次验证（problemShape.b=8） |
| 穿刺5 | l0cDB=2 双缓冲 | 256×256×256 | true | L0C ping-pong + M_FIX/FIX_M 三段握手 |

## 迭代三全覆盖目标

> 整合迭代二穿刺结果 → 全功能覆盖

| 覆盖维度 | 内容 | 说明 |
|---------|------|------|
| 全 dtype | bfloat16（唯一 dtype） | spec 仅支持 bf16 |
| 全 transB | true (DNExt) + false (NDExt) | 两种 Layout 实例化 |
| l0cDB 分支 | l0cDB=1（默认）+ l0cDB=2（可选增强） | 两套 L0C 同步机制（§4.2） |
| 2D vs 3D | problemShape.b=1（GEMM）+ b≥2（BMM） | scheduler 按 batch 维区分 |
| boundary case | K 不匹配 → 报错 | spec boundary_conditions case 1，host 侧校验（见 DESIGN §5.4） |
| boundary case | K=0 空内积 → 报错 | spec boundary_conditions case 2，host 侧校验（见 DESIGN §5.4） |
| boundary case | M/N < 16 → 报错 | spec boundary_conditions case 6，host 侧校验（见 DESIGN §5.4） |
| boundary case | batch 维不匹配 → 报错 | spec boundary_conditions case 5，host 侧校验（见 DESIGN §5.4） |
| extreme input | 含 NaN → produces_nan | spec extreme_inputs case 1，kernel 侧自然传播（见 DESIGN §5.4） |
| extreme input | 全零 → zero_propagation | spec extreme_inputs case 2，硬件保证（见 DESIGN §5.4） |
| extreme input | 大 K (4096) → fp32 accumulator 验证 | spec extreme_inputs case 3，L0C fp32 累加保证（见 DESIGN §5.4） |
| 精度验证 | rtol=2e-2 / atol=2e-2 (bf16) | spec numerical_tolerance，逐元素容差（见 DESIGN §5.4 精度容差说明） |
| 确定性 | 相同输入相同输出 | spec determinism.required=true |

## 穿刺结果判定

| 状态 | 处理 |
|------|------|
| ✅ 成功 | 复用代码，进入下一迭代 |
| ⚠️ 部分成功 | 参考逻辑，分析失败原因并修正 |
| ❌ 失败 | 下一迭代重做，回退到上一个稳定版本 |