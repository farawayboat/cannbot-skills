# FlashAttention 类算子工程骨架指南

适用：FlashAttention / GQA / MHA / MLA / FlashDecoding 等 `__mix__(1,2)` AIC+AIV 协同算子。

## 子族选型（设计阶段先做）

| 子族 | 适用场景 | 工程骨架差异 |
|------|---------|------------|
| **FA / GQA**（默认） | Sq ≥ 1，Hq = G × Hkv | 本指南默认布局 |
| **MLA** | KV latent compression（如 DeepSeek-V2） | service 头文件改名为 `cube_service_mla.h` / `vector_service_mla.h`；增加 int32 中间 workspace；L1 rotation 7 槽（K25b） |
| **FlashDecoding** | Sq=1 纯 decode + Sk > 2K + 核数富余 | **去掉 cube_service.h**（无 Cube）；改用 `vector_service_fd.h`；TaskInfo 替代 RunInfo；Workspace 增加 partial reduce 段 |

完整子族扩展点见 [`patterns.md §10`](./patterns.md) 与 [`methodology.md §3.H K31`](./methodology.md)。

## 工程布局

**不使用** `op_kernel/op_host/op_extension` 三目录拆分（该结构适用于 ATB 风格算子库，与 methodology §模板 1/§模板 7 节拍编排错配，多文件穿梭增加调试成本）。

**推荐 single-asc + service headers 布局**：

```
operators/{op_name}/
├── {op_name}.asc          # Kernel 入口 + Process + ExecuteTask（节拍编排）+ Host main
├── cube_service.h         # ComputeMm1 / ComputeMm2（Nd2Nz + LoadData2D + Mmad + Fixpipe）
├── vector_service.h       # ComputeVec1（SoftmaxFlashV2）/ ComputeVec2（streaming 归一化）
├── common_def.h           # TilingData 结构体 + 编译期常量（PRELOAD_NUM / PRELOAD_TASK_CACHE_SIZE / BUFFER_SIZE / dtype typedef）
├── data_utils.h           # ReadFile/WriteFile 工具
├── CMakeLists.txt         # 多 target（按 dtype × causal 组合，见 methodology §2.3）
├── run.sh                 # 编译 + 运行 + 精度验证
└── scripts/
    ├── gen_data.py         # 测试数据生成 + golden 计算
    ├── verify_result.py    # 精度比对
    └── regression_test.sh  # 全场景回归
```

## PyTorch 接入

`torch_library/` 在主开发周期内可标 ⬜ 后续，待 Step 4 PASS / PASS WITH NOTES 后再追加，避免 Step A 工程骨架阶段过度引入接入层调试成本。

## 开发起点

0. **基线验证（强制）**：先编译运行 asc-devkit 中至少一个 `__mix__(1,2)` 参考示例
1. 工程骨架沿用 [`/ascendc-direct-invoke-template`](../../../ascendc-direct-invoke-template/) skill 的 A 分支（`add_custom/`）或 B 分支（`matmul_custom/`）目录布局（CMakeLists、run.sh、scripts/、PyTorch 接入层），FA 类**不另起独立模板**
2. Cube matmul 模式见 [`cube_matmul_pattern.md`](./cube_matmul_pattern.md)
3. 完整模板与 K1-K31 关键约束见 [`methodology.md`](./methodology.md)

## 关键约束速查

| 约束 | 说明 |
|------|------|
| 入口属性 | `extern "C" __global__ __mix__(1, 2)` |
| 内存管理 | `TPipe` + `TQue<VECIN/VECOUT>` + `TBuf<A1/B1/A2/B2/CO1>` |
| 跨核同步 | `SetFlag<2, PIPE>` (需模板参数) / `WaitFlag(id)` (无需模板参数) |
| 三级流水 | PRELOAD_TASK_CACHE_SIZE=3。数据流节拍 1=C1 → 2=V1+C2 → 3=V2（intra-task）；loop body 执行顺序 C1(本轮) → V2(上两轮) → V1+C2(上一轮)（避免 V1 覆盖 V2 所需 softmax state），详见 methodology §模板 1 |
| 双缓冲 | PRELOAD_NUM=2 (mm1ResGm/mm2ResGm) |
| AIC TBuf 端口 | Q/P→A1, K/V→B1, L0A→A2, L0B→B2, L0C→CO1 |

## 参考资源

- 算子族方法论：[`methodology.md`](./methodology.md)
- Cube Matmul 模式：[`cube_matmul_pattern.md`](./cube_matmul_pattern.md)
