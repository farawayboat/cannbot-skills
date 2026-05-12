# NPU 硬件参数真值参考

> **数据源**：`{CANN}/aarch64-linux/data/platform_config/*.ini`
> 基于已验证的 INi 文件，将参数分类呈现：子型号间一致的参数、随子型号变化的参数、以及基于公开资料与经验值的规格。

---

## 1. 跨架构一致参数

以下参数在所有已验证的 Ascend NPU 架构上保持一致：

| 参数 | INi 字段 | 值 | 说明 |
|------|---------|:---:|------|
| L0A | `[AICoreSpec] l0_a_size` | 64 KB (65536) | Cube 左矩阵操作数 |
| L0B | `[AICoreSpec] l0_b_size` | 64 KB (65536) | Cube 右矩阵操作数 |
| Cube MAC 阵列 | `cube_m_size / cube_k_size / cube_n_size` | 16×16×16 | 一个周期完成 4096 次 MAC |

> **注意**：即便以上参数通常一致，代码中仍应通过 `GetCoreMemSize` 获取，避免硬编码。

---

## 2. 各架构参数（子型号间通常一致）

通常同 NpuArch 的子型号中，以下参数值一致：

### 2.1 DAV_1001 — Ascend 910 系列

| 参数 | INi 字段 | 值 |
|------|---------|:---:|
| NpuArch | `NpuArch` | 1001 |
| L1 | `l1_size` | 1 MB (1048576) |
| L0C | `l0_c_size` | 256 KB (262144) |
| UB | `ub_size` | 256 KB (262144) |
| L2 | `l2_size` | 32 MB (33554432) |
| BT | `bt_size` | — (不存在) |
| FB | `fix_buf_size` | — (不存在) |
| 稀疏 | `sparsity` | — (不存在) |
| 核心类型 | `core_type_list` | `AICore`（无独立 VectorCore） |
| 核间关系 | — | VectorCore 不存在，ai_core 内聚 Cube+Vector 功能 |

### 2.2 DAV_2002 — Ascend 310P 系列

| 参数 | INi 字段 | 值 |
|------|---------|:---:|
| NpuArch | `NpuArch` | 2002 |
| L1 | `l1_size` | 1 MB (1048576) |
| L0C | `l0_c_size` | 256 KB (262144) |
| UB | `ub_size` | 256 KB (262144) |
| L2 | `l2_size` | 16 MB (16777216) |
| Memory | `memory_size` | 24 GB (24000000000) |
| BT | `bt_size` | — (不存在) |
| FB | `fix_buf_size` | — (不存在) |
| 稀疏 | `sparsity` | — (不存在) |
| 核心类型 | `core_type_list` | `AICore,VectorCore`（无独立 CubeCore） |
| 核间关系 | — | Cube 功能集成在 AICore 内，AICore 与 VectorCore 非 1:2 关系 |

### 2.3 DAV_2201 — Ascend 910B / 910_93 系列

| 参数 | INi 字段 | 值 |
|------|---------|:---:|
| NpuArch | `NpuArch` | 2201 |
| L1 | `l1_size` | 512 KB (524288) |
| L0C | `l0_c_size` | 128 KB (131072) |
| UB (物理) | `ub_size` | 192 KB (196608) |
| BT | `bt_size` | 1 KB (1024) |
| FB | `fix_buf_size` | 7 KB (7168) |
| 稀疏 | `sparsity` | 1（支持 4:2） |
| 核心类型 | `core_type_list` | `CubeCore,VectorCore` |
| 核间关系 | — | CubeCore : VectorCore = 1 : 2 |

### 2.4 DAV_3002 — Ascend 310B 系列

| 参数 | INi 字段 | 值 |
|------|---------|:---:|
| NpuArch | `NpuArch` | 3002 |
| L1 | `l1_size` | 1 MB (1048576) |
| L0C | `l0_c_size` | 128 KB (131072) |
| UB (物理) | `ub_size` | 248 KB (253952) |
| BT | `bt_size` | 1 KB (1024) |
| L2 | `l2_size` | 4 MB (4194304) |
| 稀疏 | `sparsity` | 1（支持 4:2） |
| 核心类型 | `core_type_list` | `AICore,VectorCore,CubeCore`（三合一） |
| 核心数 | `ai_core_cnt / cube_core_cnt / vector_core_cnt` | 均为 1（单核集成） |

### 2.5 DAV_3510 — Ascend 950DT / 950PR 系列

| 参数 | INi 字段 | 值 |
|------|---------|:---:|
| NpuArch | `NpuArch` | 3510 |
| L1 | `l1_size` | 512 KB (524288) |
| L0C | `l0_c_size` | 256 KB (262144) |
| UB (物理) | `ub_size` | 248 KB (253952) |
| BT | `bt_size` | 4 KB (4096) |
| FB | `fix_buf_size` | 6 KB (6144) |
| 稀疏 | `sparsity` | 0（不再支持 4:2） |
| 核心类型 | `core_type_list` | `CubeCore,VectorCore` |
| 核间关系 | — | CubeCore : VectorCore = 1 : 2 |

> **关于 UB 可用容量**：DAV_3510 物理 UB=256 KB，`ub_size=253952` ≈ 248 KB，差值 ~8 KB 为系统保留区。DAV_2201 `ub_size=196608` == 192 KB 无预留。**运行时始终以 `GetCoreMemSize(CoreMemType::UB, ...)` 返回值分块。**

---

## 3. 各架构子型号变化参数

以下参数通常在同一 NpuArch 内随子型号不同而变化，**算子代码禁止硬编码**，必须运行时通过 `PlatformAscendC` 接口获取。

### 3.1 DAV_1001 变化参数

| 参数 | INi 字段 | 实测范围 | 示例: `Ascend910A.ini` |
|------|---------|---------|:---:|
| AICore 核数 | `ai_core_cnt` | 30 ~ 32 | 32 |
| Cube 频率 | `cube_freq` | 1000 ~ 1220 MHz | 1000 MHz |

### 3.2 DAV_2002 变化参数

| 参数 | INi 字段 | 实测范围 | 示例: `Ascend310P3.ini` |
|------|---------|---------|:---:|
| AICore 核数 | `ai_core_cnt` | 8 ~ 10 | 8 |
| VectorCore 核数 | `vector_core_cnt` | 7 ~ 8 | 7 |
| Cube 频率 | `cube_freq` | 550 ~ 1060 MHz | 1060 MHz |
| Vector 频率 | `vec_freq` | 1000 MHz（已查均同） | 1000 MHz |

### 3.3 DAV_2201 变化参数

| 参数 | INi 字段 | 实测范围 | 示例: `Ascend910B2.ini` |
|------|---------|---------|:---:|
| CubeCore 核数 | `cube_core_cnt` | 20 ~ 24 | 24 |
| VectorCore 核数 | `vector_core_cnt` | 40 ~ 48 | 48 |
| Cube 频率 | `cube_freq` | 1500 ~ 1850 MHz | 1800 MHz |
| L2 容量 | `l2_size` | 96 ~ 192 MB | 192 MB |
| Memory 容量 | `memory_size` | 32 ~ 64 GB | 64 GB |

> 注：CubeCore : VectorCore = 1 : 2 在本架构内始终成立。

### 3.4 DAV_3002 变化参数

| 参数 | INi 字段 | 实测范围 | 示例: `Ascend310B1.ini` |
|------|---------|---------|:---:|
| Cube 频率 | `cube_freq` | 500 ~ 1224 MHz | 1224 MHz |
| Vector 频率 | `vec_freq` | 500 ~ 1224 MHz | 1224 MHz |
| Memory 容量 | `memory_size` | 32 GB / (部分未定义) | 32 GB |

> 注：DAV_3002 各子型号的 `ai_core_cnt=cube_core_cnt=vector_core_cnt=1`、`l2_size=4MB` 为常数（见 §2.4）。

### 3.5 DAV_3510 变化参数

| 参数 | INi 字段 | 实测范围 | 示例 (Ascend950PR) |
|------|---------|---------|:---:|
| CubeCore 核数 | `cube_core_cnt` | 8 ~ 36 | 32 |
| VectorCore 核数 | `vector_core_cnt` | 16 ~ 72 | 64 |
| Cube 频率 | `cube_freq` | 1650 ~ 1800 MHz | 1650 MHz |
| Vector 频率 | `vec_freq` | 1650 ~ 1800 MHz | 1650 MHz |
| L2 容量 | `l2_size` | 16 ~ 134 MB | 128 MB |
| Memory 容量 | `memory_size` | 24 ~ 144 GB | 128 GB |

> 注：CubeCore : VectorCore = 1 : 2 在本架构内始终成立。

---

## 4. 架构关键差异速查

| 特征 | DAV_1001 | DAV_2002 | DAV_2201 | DAV_3002 | DAV_3510 |
|------|:--:|:--:|:--:|:--:|:--:|
| 核心类型 | AICore | AICore+VectorCore | CubeCore+VectorCore | AICore+VectorCore+CubeCore | CubeCore+VectorCore |
| Cube:Vec 比例 | N/A (无Vec) | 非 1:2 | 1:2 | N/A (单核) | 1:2 |
| L1 | 1 MB | 1 MB | 512 KB | 1 MB | 512 KB |
| L0C | 256 KB | 256 KB | 128 KB | 128 KB | 256 KB |
| UB (物理) | 256 KB | 256 KB | 192 KB | 248 KB | 248 KB |
| BT | — | — | 1 KB | 1 KB | 4 KB |
| FB | — | — | 7 KB | — | 6 KB |
| 稀疏 4:2 | — | — | 支持 | 支持 | 不支持 |
| Cube 16³ | ✓ | ✓ | ✓ | ✓ | ✓ |
| L0A/B 64KB | ✓ | ✓ | ✓ | ✓ | ✓ |

---

## 5. 基于公开资料与经验值的规格

以下信息无法从当前安装的 INi 直接推导，数据来源于公开资料或工程经验积累：

| # | 内容 | 文档位置 | 信息来源 |
|---|------|---------|---------|
| 1 | SIMT Register File 128KB | Guide:275 | 公开资料 / 经验值 |
| 2 | SIMT DCache 最大 128KB | Guide:277 | 同上 |
| 3 | SSBuffer 256KB | SKILL.md:52 / Guide:153 | 同上 |
| 4 | CV 直通通路：L0C→UB、UB→L1、SSBuffer 消息 | SKILL.md:52 / Guide:250 | 同上 |
| 5 | L1→GM 和 GM→L0A/L0B 通路已删除 | Guide:258 | 同上 |
| 6 | BufferID 取代 set/wait 同步 | SKILL.md:55 / Guide:264 | 同上 |
| 7 | 多核同时访问 GM 同地址性能优化 | Guide:246 | 同上 |
| 8 | SIMD-Regbase：OOO 指令双发 | Guide:294 | 同上 |
| 9 | Warp Scheduler 每 AIV 4 个 | Guide:277 | 同上 |
| 10 | NDDMA + ND-DMA Cache 规格 | Guide:333 | 同上 |
| 11 | CCU 三种通信范式及 KFC 调度变化 | Guide:345 | 同上 |
| 12 | convertMap "Ascend910_93"→ASCEND910B 运行时映射 | Guide:61 | 同上 |
| 13 | Cube 算力 FP8/HiF8/MXFP8 = 757T | Guide:94 | 同上 |
| 14 | Cube 算力 MXFP4 = 1514T | Guide:95 | 同上 |
| 15 | Vector 算力 FP16: 910B2=23.5T / 950PR=54T | Guide:96 | 同上 |
| 16 | Memory 带宽 1.6 TB/s | Guide:98 | 同上 |
