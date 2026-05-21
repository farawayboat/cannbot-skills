# {operator_name} Catlass 算子开发计划

> ⚠️ `{operator_name}` → 实际算子名称（必须含 `catlass` 子串）。本文档在开发流程中持续更新。

---

## 1. 需求概述

| 项目 | 内容 |
|-----|------|
| 算子名称 | {operator_name} |
| 数学公式 | C = epilogue(A @ B, ...) |
| 输入 | A: shape=[M,K], dtype=...; B: shape=[K,N], dtype=... |
| 输出 | C: shape=[M,N], dtype=... |
| 算子类别 | GEMM / Matmul + Epilogue / Quant Matmul / 其他 |
| 是否量化 | 是 / 否 |
| 目标 SoC | Atlas A2 / A3 / A5 |

---

## 2. 文件清单

| 文件 | 状态 |
|------|------|
| `op_host/{operator_name}_tiling.h` — TilingData POD（host/kernel 共用） | ⬜ |
| `op_host/{operator_name}.asc` — main + ACL 初始化 + Tiling 计算 + Kernel 启动 | ⬜ |
| `op_kernel/{operator_name}.asc` — catlass 拼装类 + kernel 入口（含 TilingKey 分支） | ⬜ |
| `op_kernel/tiles/{tile_name}.hpp` — 自定义 Tile（如有） | ⬜ |
| `scripts/gen_data.py` — Golden 数据生成（NumPy） | ⬜ |
| `scripts/golden.py` — Golden 计算（gen_data 与 verify 共用） | ⬜ |
| `scripts/verify_result.py` — 精度比对（atol/rtol） | ⬜ |
| `CMakeLists.txt` — 含 catlass 编译选项注入 | ⬜ |
| `run.sh` — 端到端跑脚本（编译 → gen_data → 跑可执行 → verify） | ⬜ |

---

## 3. 编译选项（catlass 必备）

```cmake
target_compile_options(<kernel_target> PRIVATE
    $<$<COMPILE_LANGUAGE:ASC>:-I${CMAKE_SOURCE_DIR}/../../catlass/include>
    $<$<COMPILE_LANGUAGE:ASC>:-DCATLASS_ARCH={arch}>   # 220 / 100
)
# 量化算子追加：
# target_compile_definitions(<kernel_target> PRIVATE BUILD_CATLASS_MODULE=ON)
```

---

## 4. 测试计划

### 4.1 测试 shape 约束（catlass 运行期）

- 避免过小 M/N（个位数易触发 AIV UB 越界）
- 优先选 L1 分块 M/N 整数倍

### 4.2 用例（覆盖 DESIGN.md §2.1 每个 TilingKey 分支）

| 编号 | Level | dtype 组合 | 转置 | M | N | K | 备注 |
|-----|-------|----------|-----|---|---|---|------|
| L0-1 | 0 | fp16/fp16/fp32 | NN | 128 | 256 | 256 | L1 分块整数倍 |
| L1-1 | 1 | fp16/fp16/fp32 | NN | 256 | 512 | 512 | TilingKey 分支 0 |
| L1-2 | 1 | bf16/bf16/fp32 | NN | 256 | 512 | 512 | TilingKey 分支 1 |
| L1-3 | 1 | fp16/fp16/fp16 | TN | 256 | 512 | 512 | TilingKey 分支 2 |
| L2-1 | 2 | fp16/fp16/fp32 | NN | 128 | 256 | 1 | K=1 极值 |

精度标准对齐 `/ops-precision-standard`：
- FP32 atol=1e-5 / rtol=1e-5
- FP16 atol=1e-3 / rtol=1e-3
- BF16 atol=1e-2 / rtol=1e-2

---

## 5. 开发进度

| 阶段 | 检查项 | 状态 |
|------|--------|------|
| 框架搭建 | 工程创建 + CMake catlass 选项注入 + 空 Kernel 编译通过 | ⬜ |
| Host Tiling | TilingData + Host Tiling 函数 + ACL 框架 + 编译通过 | ⬜ |
| op_kernel 拼装 | catlass `using` + kernel 入口分支 + `Kernel{}(params)` + 编译通过 | ⬜ |
| 自定义 Tile（如有） | 头文件落盘 + 编译通过 | ⬜ |
| Level 0–2 测试 | 全部通过 | ⬜ |
| 性能验收 | msprof 采集 + 数据归档 + 与 catlass example 基线对比 | ⬜ |

---

## 6. 已知问题和决策记录

| 日期 | 问题/决策 | 说明 |
|------|----------|------|

---

## 7. 测试结果

### 7.1 编译

| 通路 | 状态 | 备注 |
|------|------|------|
| 空 Kernel | ⬜ | |
| 完整 Kernel | ⬜ | |

### 7.2 功能与精度

| 编号 | 结果 | Max Abs Err | Max Rel Err |
|-----|------|------------|-------------|
| L0-1 | ⬜ | | |
| L1-1 | ⬜ | | |
| L1-2 | ⬜ | | |
| L1-3 | ⬜ | | |
| L2-1 | ⬜ | | |

### 7.3 产物

- [ ] `build/{operator_name}` 可执行文件存在
- [ ] CMake 已注入 `-I<catlass>/include` + `-DCATLASS_ARCH=<arch>`
- [ ] op_kernel 直接 `Kernel{}(params)`（无 `DeviceGemm`）

---

## 8. 性能验收

**状态**: ⬜ | **数据**: docs/perf/round_NNN/

| 指标 | 值 | 判定 |
|------|------|------|
| Task Duration | | |
| Block Dim | | |
| 主导流水 | | |
| 与 catlass example 基线差距 | | |

**达标判定**: ⬜ | **理由**:

### 8.1 调优记录（如调优）

| 轮次 | 变更项（DispatchPolicy / TileShape / Swizzle / Kernel） | PRE Task Duration | POST Task Duration | 是否回滚 |
|------|----------------------------------------------------|-------------------|--------------------|---------|

---

## 9. 汇总

| 通路 | 用例数 | 通过 | 失败 | 状态 |
|------|--------|------|------|------|
| 编译 | | | | ⬜ |
| 功能与精度 | | | | ⬜ |
| 性能 | | | | ⬜ |

| catlass 检视项 | 状态 |
|--------------|------|
| C1 命名 | ⬜ |
| C2 源码位置 | ⬜ |
| C3 编译选项 | ⬜ |
| C4 直接 Kernel{} | ⬜ |
| C5 无自实现 | ⬜ |
| C6 GetUserWorkspace | ⬜ |
| C7 不 include 自身 tiling | ⬜ |
