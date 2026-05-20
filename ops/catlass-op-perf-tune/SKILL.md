---
name: catlass-op-perf-tune
description: catlass kernel 性能调优——基于 catlass 优化指南调整 TileShape / DispatchPolicy / Swizzle 等可调参数，每次只动一个变量便于归因。本 skill **只产出 catlass kernel 代码层面的调参动作与策略**，profiler 采集、PRE/POST 报告生成、报告路径、构建命令等工程层职责由 cannbot 主线（`ops-profiling` / `torch-ops-profiler` / `ascendc-registry-invoke-template`）负责。
---

# Catlass Kernel 调优

> **职责边界**：本 skill 仅规定 **catlass kernel 代码层面调什么、怎么调**。profiler 采集流程、PRE/POST 报告格式、报告落盘路径、构建与部署命令一律不在本 skill 范围内——这些由 cannbot 主线规定。

## 输入

由调用方（通常是 `catlass-op-developer` 接到性能优化任务时）准备：

| 字段 | 说明 |
|------|------|
| 算子选型 | catlass 拼装类（`using BlockMmad / BlockEpilogue / BlockScheduler / Kernel`），由 `catlass-op-design` 产出 |
| 当前性能 | 已采集的 profiler 基线（每个 case 的耗时、与标杆比值），调用方负责 |
| 性能目标 | per-step 时延或与标杆比值的目标 |
| 目标 shape | 用户关心的 case 集 |

## 必读

| 文档 | 用途 |
|------|------|
| `catlass/docs/1_Practice/10_matmul_optimization.md` | catlass 官方调优指南（**调优策略以此为准**） |
| `catlass/docs/2_Design/01_kernel_design/03_dispatch_policies.md` | DispatchPolicy 参数详解 |
| `catlass/docs/2_Design/01_kernel_design/02_swizzle.md` | Swizzle 策略图解 |
| `catlass/docs/2_Design/01_kernel_design/04_matmul_summary.md` | 全量模板清单与场景对照 |

---

## 可调参数清单

| 参数 | 影响 | 落地位置 |
|------|------|---------|
| `L1TileShape` / `L0TileShape` | L1/L0 层分块大小，影响 buffer 利用率与流水深度 | catlass 拼装类（`using L1TileShape = GemmShape<...>;`） |
| `DispatchPolicy` | 流水调度（Pingpong / Preload / FullLoadA / Small / SingleCoreSplitK / PreloadAsyncWithCallback 等） | catlass 拼装类（`using DispatchPolicy = ...;`） |
| `BlockScheduler`（Swizzle） | offset / direction，影响数据搬运访问顺序 | catlass 拼装类（`using BlockScheduler = GemmIdentityBlockSwizzle<offset, direction>;`） |
| Kernel 类型 | 模板换型（如 `BasicMatmul` → `MatmulMultiCoreSplitK` → `SingleCoreSplitKMatmul`） | catlass 拼装类（`using Kernel = ...;`） |
| Padding / ShuffleK / Preload / Multi Buffer 开关 | 流水优化手段，与 DispatchPolicy / Kernel 类型组合 | 选 catlass `examples/` 中含对应优化的 example 模板 |
| `BUFFER_MODE` | Buffer 数 / 并行度 | catlass 拼装类的相关模板形参 |

> Tiling 字段的具体写入（host TilingData 字段、aclnn 调用 shape 等）由调用方处理；本 skill 只规定 catlass 拼装类内的 `using` 怎么改。

---

## 调优原则

- **以 catlass 官方优化指南为准**（`10_matmul_optimization.md`），不要随意扫参
- 每次**只动一个变量**，便于归因
- 性能下降 → 立即回滚到上一稳定配置，再换方向
- 性能提升 → 记录配置，继续按指南尝试下一项
- 性能稳定 → 在当前配置附近微调

---

## 调优流程（catlass 代码侧）

### 1. 定位瓶颈

调用方提供 profiler 基线后，参考 `10_matmul_optimization.md` 判断瓶颈类别：

| 现象 | 可能瓶颈 | 优先尝试 |
|------|---------|---------|
| MTE2 占比高、Cube 利用率低 | GM→L1 带宽 | Preload、Padding（NZ）、ShuffleK |
| Cube 利用率高、Vector 空闲 | 计算密度合适，搬运瓶颈 | 调 `L1TileShape` 增大 K 或 ShuffleK |
| 任务块少 / K 大 | 多核切 K 不均衡 | `MmadAtlasA2SingleCoreSplitk` 或 `MultiCoreSplitK` 模板 |
| 小 Shape，任务块 ≤ AIC 数 | 标量 / 调度开销 | `MmadAtlasA2Small` + 31_small_matmul |
| A 矩阵反复重读 | L1 重复加载 | `MmadAtlasA2FullLoadA` + 25_matmul_full_loadA |
| AIC/AIV 协同空泡（量化） | AIC→AIV 同步 | `MmadAtlasA2PreloadAsyncWithCallback` |

### 2. 修改 catlass 拼装

按指南挑一个变量，在 catlass 拼装类（不是 op_kernel 入口）中改：

```diff
// 例：Pingpong → Preload
- using DispatchPolicy = Gemm::MmadAtlasA2Pingpong<true>;
+ using DispatchPolicy = Gemm::MmadAtlasA2Preload<true>;

// 例：Swizzle offset 0 → 3
- using BlockScheduler = Gemm::Block::GemmIdentityBlockSwizzle<0, 0>;
+ using BlockScheduler = Gemm::Block::GemmIdentityBlockSwizzle<3, 0>;

// 例：L1TileShape 调大 K
- using L1TileShape = GemmShape<128, 256, 128>;
+ using L1TileShape = GemmShape<128, 256, 256>;
```

每次改完调用方按主线流程重新构建并 profiler 采集。

### 3. 记录与归因

调用方负责把每次尝试的 **(变量, 取值, 耗时, 与上轮 Δ%)** 记进调用方约定的搜索日志（如调用方维护一份 tiling 探索笔记）；本 skill 关心的是：

- 哪个变量在调
- 当前取值范围
- 已验证回退的组合
- 待试组合（按指南给出的下一手）

### 4. 单目标 shape 的 tiling 探索

用户只关心少数大 shape 时：

- 在调用方约定的探索笔记里**追加**（不覆盖）每次尝试，含：日期、标签、L1(M,N,K)、L0、Swizzle、custom per-step、标杆 per-step、相对默认 Δ%
- **临时**为单 shape 实例化的极简 kernel 仅作探测；同轮结束前**必须**恢复形状分派的生产版本（不得作为最终交付）
- 探索笔记是检索过程，不替代全量回归

---

## NEVER / ALWAYS

**NEVER**：
- 未读 catlass 优化指南就改 tiling
- 一次修改多个变量
- 忽略硬件资源限制（UB / L1 / L0 容量）
- 改代码不让调用方重新构建就声明"已优化"
- 在本 skill 输出中规定 profiler 采集命令、报告路径、构建命令（这些是主线职责）
- 把探测用极简 kernel 留作交付

**ALWAYS**：
- 先读 `10_matmul_optimization.md` 再动手
- 每次只动一个变量
- 性能下降立即回滚
- 把调参动作落到 catlass 拼装类的 `using` 改动，不要扩散到 op_kernel 入口或工程文件
- 单 shape 探索后恢复生产版 catlass 拼装类

---

## 检查清单（catlass 调参）

- [ ] 已读 catlass 优化指南，调参方向有依据
- [ ] 每次迭代仅调整一个 `using`（DispatchPolicy / TileShape / Swizzle / Kernel 之一）
- [ ] 性能回退已回滚，未把回退配置作为最终交付
- [ ] 单 shape 探索后已恢复形状分派的生产版本 catlass 拼装类
- [ ] 已向调用方提供：当前 catlass 拼装配置 + 已验证有效 / 回退组合 + 待试组合

---

## 参考资料

| 文档 | 用途 |
|------|------|
| `catlass/docs/1_Practice/10_matmul_optimization.md` | 调优策略主文档 |
| `catlass/docs/2_Design/01_kernel_design/03_dispatch_policies.md` | DispatchPolicy 详解 |
| `catlass/docs/2_Design/01_kernel_design/02_swizzle.md` | Swizzle 策略 |
| `catlass/docs/2_Design/01_kernel_design/04_matmul_summary.md` | 模板清单 |
| `catlass-op-design` | catlass 拼装类的最初选型（上游） |
| `catlass-op-develop` | catlass 拼装类的实现规则（同源） |
