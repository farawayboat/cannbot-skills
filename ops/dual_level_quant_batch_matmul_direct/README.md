# Dual-Level Quantized Batch MatMul — 本地运行指南

## 项目概述

本算子在华为昇腾 NPU (Atlas A2 / Ascend 910B) 上实现 **MX 双层量化的批量矩阵乘法**：

```
Y[M,N] = Dequant(X1[M,K]) × Dequant(X2[N,K])^T
```

- 输入: `fp4x2_e2m1` (4-bit浮点)
- 量化: Level1 (`fp8_e8m0`, 每32元素) + Level0 (`float32`, 每512元素)
- 输出: `bfloat16` 或 `float16`

## 目录结构

```
ops/dual_level_quant_batch_matmul_direct/
├── CMakeLists.txt                 # 构建系统
├── host/                          # Host 端代码
│   ├── main.asc                   # 主驱动 (ACL + 内核启动)
│   ├── dual_level_quant_batch_matmul_tiling.h    # Tiling API 头文件
│   └── dual_level_quant_batch_matmul_tiling.cpp  # Tiling 计算实现
├── kernel/                        # NPU 内核代码 (Ascend C)
│   ├── dual_level_quant_batch_matmul_tilingdata.h         # 共享 POD tiling 数据
│   ├── dual_level_quant_batch_matmul_local_deps.h         # SDK 包含 + 工具函数
│   ├── dual_level_quant_batch_matmul_entry.h              # 4 个内核入口
│   ├── dual_level_quant_batch_matmul_basic_block_controller.h  # 顶层块控制器
│   ├── dual_level_quant_batch_matmul_basic_block.h        # AIC/AIV 分离计算
│   ├── dual_level_quant_batch_matmul_block.h              # 块索引/偏移/Tiling 数学
│   ├── dual_level_quant_batch_matmul_cube_compute.h       # Cube 单元: GM→L1→L0→Mmad→Fixpipe
│   ├── dual_level_quant_batch_matmul_cube_compute_tools.h # LoadA/B, Mmad, Fixpipe 工具
│   ├── dual_level_quant_batch_matmul_vec_compute.h        # 向量单元: 反量化 + 输出
│   ├── dual_level_quant_batch_matmul_vf.h                 # 向量微操作 (MulAdd, Init, Cast)
│   └── tool_arch35.h              # Buffer 大小, DataCopyPad2D, Min 工具
├── test/                          # 测试和验证脚本
│   ├── golden_test.cpp            # CPU golden test (不需要 NPU)
│   ├── compare_golden.cpp         # ND vs NZ 格式诊断
│   ├── test_tiling.cpp            # 独立 Tiling 验证
│   ├── dual_level_quant_batch_matmul.py          # Python golden (tbetoolkits)
│   ├── dual_level_quant_batch_matmul_compare.py  # Python vs NPU 交叉验证
│   └── _final_compare.py         # 最终 3 方对比脚本
└── visualization.html            # 交互式可视化 (浏览器打开)
```

## 环境要求

### 必需

| 组件 | 版本 | 说明 |
|---|---|---|
| **CANN SDK** | 9.0.0+ | 华为昇腾计算架构软件栈 |
| **bisheng 编译器** | 随 CANN 安装 | Ascend C 编译器 |
| **NPU 设备** | Atlas A2 / 910B | 运行实际内核需要 |
| **CMake** | 3.16+ | 构建系统 |
| **g++** | 支持 C++17 | CPU 测试需要 |

### 推荐

- Linux x86_64 或 aarch64
- 内存 ≥ 16GB (大方阵测试)

## 快速开始

### 1. 设置 CANN 环境

```bash
# 设置 CANN SDK 路径（根据你的安装位置）
export ASCEND_HOME_PATH=/path/to/cann-9.0.0

# 或者使用默认路径（CMakeLists.txt 中配置）
# /home/developer/Ascend/cann-9.0.0
# source /home/m30064046/20260422/cann/set_env.sh
```

### 2. CPU Golden Test（不需要 NPU）

验证算法正确性，纯 CPU 运行：

```bash
cd ops/dual_level_quant_batch_matmul_direct

# 编译
g++ -O2 -std=c++17 -o golden_test test/golden_test.cpp -lm

# 运行
./golden_test
```

**预期输出：**
```
====================================================
  CPU Golden Test: dual_level_quant_batch_matmul
  Shape: M=256, N=256, K=512
  Level0 GroupSize=512, Level1 GroupSize=32
  HasBias=0
====================================================

[1] Input data generated:
    x1 packed: 65536 bytes (256 x 512 fp4 elements)
    x2 packed: 65536 bytes (256 x 512 fp4 elements)
    ...

[4] Cross-validation: simplified golden vs full MX dequant golden
    (With identity scales, these should match exactly)
    Total elements: 65536
    Mismatches (atol=1e-6): 0
    Max abs error: 0.000000e+00
    ...

====================================================
  PASS: Simplified golden == Full dequant golden
====================================================
```

### 3. Tiling 策略验证（不需要 NPU）

验证 8 种不同形状的 Tiling 计算：

```bash
# 编译
g++ -O2 -std=c++17 -I kernel -I host -o test_tiling test/test_tiling.cpp \
    host/dual_level_quant_batch_matmul_tiling.cpp -DSTUB_FILL_COMPILE_INFO

# 运行
./test_tiling
```

**预期输出：**
```
=== Atlas A2 CompileInfo ===
  aicNum=32 aivNum=64 ubSize=262144 l1Size=1048576
  l0aSize=32768 l0bSize=32768 l0cSize=65536

─── Test: Large square (M=4096, N=4096, K=8192) ───
[Tiling] M=4096 N=4096 K=8192, baseM=256 baseN=256 baseK=512, usedCoreNum=32
[Tiling] mTailTile=1 nTailTile=1 ...
  [PASS]

...

=== Summary: 8 passed, 0 failed, 8 total ===
```

### 4. 构建 NPU 内核（需要 CANN）

```bash
cd ops/dual_level_quant_batch_matmul_direct

# 创建构建目录
mkdir -p build && cd build

# CMake 配置
cmake ..

# 编译（使用 bisheng 编译器）
make -j

# 产出二进制
ls -lh dual_level_quant_batch_matmul_direct
```

**编译选项说明：**
- `--npu-arch=dav-3510`: 目标 NPU 架构 (Atlas A2 / Ascend 910B)
- `-O0`: 调试优化级别（可改为 `-O2` 提高性能）
- `-w`: 抑制警告

### 5. 运行 NPU 内核（需要 NPU 设备）

```bash
# 加载 CANN 运行时环境
source /path/to/cann-9.0.0/set_env.sh

# 运行
./build/dual_level_quant_batch_matmul_direct
```

**预期输出：**
```
=== Running bfloat16 ===

--- bfloat16 NPU output (first 4x8 of 256x256) ---
  [0]  2544.00  2524.00  2576.00  2580.00  2624.00  2496.00  2580.00  2672.00
  [1]  2536.00  2520.00  2572.00  2700.00  2600.00  2456.00  2576.00  2716.00
  ...

bfloat16: total=65536, mismatch=0, max_abs_err=4.500000
bfloat16 run completed.

=== Running float16 ===
...

float16: total=65536, mismatch=0, max_abs_err=1.750000
float16 run completed.
```

### 6. 查看可视化

用浏览器打开交互式可视化页面：

```bash
# 方式 1: 直接打开
xdg-open visualization.html

# 方式 2: 启动本地服务器
python3 -m http.server 8080
# 然后访问 http://localhost:8080/visualization.html
```

可视化包含 9 个章节：
1. 算子总览 (NPU 架构、数据格式)
2. FP4 编码 (交互打包演示)
3. MX 双层量化 (滑块调参)
4. Tiling 策略 (6 种形状、蛇形走位动画)
5. 执行流水线 (13 步动画、AIC/AIV 同步时序)
6. 矩阵乘法 (4×4 逐步演示)
7. Buffer 布局 (L1 双缓冲、UB 空间)
8. 反量化 (AntiQuant 数据流、MulAddDst 详解)
9. 完整流程 (17 步全流程动画)

## 测试用例

### CPU 测试

| 测试文件 | 说明 | 编译命令 |
|---|---|---|
| `golden_test.cpp` | 完整 MX 反量化 golden vs 简化 golden | `g++ -O2 -std=c++17 -o golden_test test/golden_test.cpp -lm` |
| `compare_golden.cpp` | ND vs NZ 格式诊断 | `g++ -O2 -std=c++17 -o compare_golden test/compare_golden.cpp -lm` |
| `test_tiling.cpp` | 8 种形状 Tiling 验证 | `g++ -O2 -std=c++17 -I kernel -I host -o test_tiling test/test_tiling.cpp host/dual_level_quant_batch_matmul_tiling.cpp -DSTUB_FILL_COMPILE_INFO` |

### Python 测试

```bash
# Python golden (tbetoolkits 框架)
python3 test/dual_level_quant_batch_matmul.py

# Python vs NPU 交叉验证（需要先运行 NPU 生成输出）
python3 test/dual_level_quant_batch_matmul_compare.py

# 最终 3 方对比
python3 test/_final_compare.py
```

## 内核入口

算子提供 4 个入口点，按输出类型和是否有 bias 区分：

| 入口 | 输出类型 | 有 Bias |
|---|---|---|
| `dual_level_quant_batch_matmul_bf16` | bfloat16 | ❌ |
| `dual_level_quant_batch_matmul_bf16_bias` | bfloat16 | ✅ |
| `dual_level_quant_batch_matmul_fp16` | float16 | ❌ |
| `dual_level_quant_batch_matmul_fp16_bias` | float16 | ✅ |

调用示例：

```cpp
// 计算 Tiling
MatmulInfo matInfo;
matInfo.mSize = 256;
matInfo.nSize = 256;
matInfo.kSize = 512;
matInfo.hasBias = false;
matInfo.level0GroupSize = 512;
matInfo.level1GroupSize = 32;

CompileInfo compile = FillCompileInfo();
auto td = ComputeTiling(matInfo, compile);

// 启动内核
dual_level_quant_batch_matmul_bf16<<<td.usedCoreNum, nullptr, stream>>>(
    x1Dev, x2Dev, x1L0Dev, x1L1Dev, x2L0Dev, x2L1Dev, nullptr, yDev, wsDev, td);
```

## 计算流程

### Host 端

1. **ACL 初始化**: `aclInit → SetDevice → CreateStream`
2. **生成输入**: FP4 打包矩阵 + MX 缩放因子
3. **格式转换**: X2 从 ND (行主序) → NZ (分形格式)
4. **Golden 计算**: CPU 上计算 `Y = X1 @ X2^T` (简化版，无 scale)
5. **Tiling 计算**: 自适应滑窗切分策略
6. **内存分配**: 分配设备内存 (GM_ADDR)
7. **H2D 拷贝**: Host → Device
8. **内核启动**: `<<<usedCoreNum, nullptr, stream>>>`
9. **同步**: `aclrtSynchronizeStream`
10. **D2H 拷贝**: Device → Host
11. **比较验证**: NPU 输出 vs Golden (容差 0.05)
12. **清理**: 释放内存，销毁 Stream

### NPU 内核

每个核心包含 **AIC (Cube 单元)** 和 **AIV (Vector 单元)**，通过 `CrossCoreSetFlag/WaitFlag` 同步：

```
AIC 流程:
  1. WaitMte1→Mte2 (等待上一轮 L1 空闲)
  2. GM→L1 (A: ND→NZ, B: NZ pad, Scale: DN→NZ)
  3. L1→L0A/L0B (LoadA/B + MX Scale fused load)
  4. Mmad (C += A × B, 硬件 MX 反量化)
  5. Fixpipe (L0C → UB, 分形→行主序, M 轴切两半)
  6. SetFlag→AIV (通知向量核 C_tmp 就绪)

AIV 流程:
  1. CopyX1Level0Scale (GM→UB)
  2. CopyX2Level0Scale + Bias (GM→UB)
  3. WaitFlag(AIC) (等待 Cube 计算完成)
  4. AntiQuant: c += cTmp × (L0_x1 × L0_x2) (MulAddDst)
  5. SetFlag→AIC (通知 Cube 可以继续)
  6. UB→GM (Cast f32→bf16/fp16, DataCopyPad2D)
```

## L1 Buffer 布局

L1 共享缓存 (512KB) 使用双缓冲流水线：

```
0 ~ 256KB: | B_P0 (64KB) | A_SCALE_P0 (32KB) | B_SCALE_P0 (32KB) | A_P0 (128KB) |
256 ~ 512KB: | A_P1 (128KB) | B_SCALE_P1 (32KB) | A_SCALE_P1 (32KB) | B_P1 (64KB) |
```

**双缓冲原理：**
- MTE2 搬运 P1 数据时，Cube 从 P0 读取计算
- MTE2 搬运 P0 数据时，Cube 从 P1 读取计算
- 两个 buffer 物理内存不重叠，避免冲突

## Tiling 策略

自适应滑窗算法：

1. **CalcBasicBlock**: 计算基础块大小
   - `baseM = min(M, 256)`, 向上对齐到 64
   - `baseN = min(N, 256)`, 向上对齐到 16
   - `baseK = min(K, 512)`, 向上对齐到 64

2. **Block Distribution**: 分配到各核心
   - `mBlockCnt = ceil(M / baseM)`
   - `nBlockCnt = ceil(N / baseN)`
   - `totalBlockCnt = mBlockCnt × nBlockCnt`
   - `usedCoreNum = min(32, totalBlockCnt)`

3. **CalcTailBasicBlock**: 尾块重切分优化
   - 最后一轮的块按 `mTailTile × nTailTile` 重切分
   - 提高尾部核心利用率

4. **蛇形走位**: 偶数行从左到右，奇数行从右到左
   - 提高 L2 缓存命中率

## 常见问题

### Q: 为什么 L1 布局是"镜像"的？

A: 这不是刻意设计，而是分配顺序的自然结果。L1 是统一的 512KB，P0 的分配顺序是 B → scales → A，A 最大 (128KB) 被塞到最后。P1 用相同的布局往上偏移，自然 A_P1 就落在了高半区开头。如果先分配 A 再分配 B，P0 和 P1 的 A 就都在前面了。

### Q: 恒等缩放 (identity scale) 是什么意思？

A: 测试用例使用恒等缩放验证正确性：
- Level0 scale = 1.0 (float32)
- Level1 scale = 127 (fp8_e8m0 → 2^(127-127) = 2^0 = 1.0)

此时反量化公式简化为 `y = x1 @ x2^T`，简化 golden 与完整 MX dequant golden 结果完全一致。

### Q: 为什么需要 ND→NZ 格式转换？

A: X2 (权重矩阵) 使用 NZ 分形格式 `[K/C0, N_aligned, C0]`，其中 `C0=64` (fp4)。这种格式优化了 Cube 单元的数据访问模式，提高 L1 缓存效率。X1 (激活矩阵) 使用 ND 行主序，在 AIC 内部通过 MTE2 引擎转换为 NZ。

### Q: 编译时找不到 bisheng 编译器？

A: 检查 `ASCEND_HOME_PATH` 环境变量是否正确设置：

```bash
export ASCEND_HOME_PATH=/path/to/cann-9.0.0
ls $ASCEND_HOME_PATH/x86_64-linux/ccec_compiler/bin/bisheng
```

如果路径不对，修改 `CMakeLists.txt` 第 30 行的默认路径。

### Q: 运行时 NPU 输出与 Golden 有误差？

A: 这是正常的。NPU 硬件的 fp4 反量化、Cube 计算、Fixpipe 转换都有浮点精度限制。容差设置：
- bfloat16: 0.05
- float16: 0.05

如果误差超过容差，检查：
1. 输入数据生成是否一致 (seed=42)
2. NZ 格式转换是否正确
3. Tiling 参数是否匹配

## 性能优化

### 编译优化

```bash
# CMakeLists.txt 中修改优化级别
set(ASCENDC_COMPILE_OPTS "-xasc" "--npu-arch=dav-3510" "-w" "-O2")  # 从 -O0 改为 -O2
```

### 调整 Tiling 参数

修改 `host/dual_level_quant_batch_matmul_tiling.cpp` 中的启发式策略：
- `baseM/baseN/baseK`: 基础块大小
- `aicNum`: 使用的核心数
- `mTailTile/nTailTile`: 尾块重切分因子

### 减少 H2D/D2H 开销

- 使用 pinned memory (`aclrtHostMalloc` with `ACL_MEMCPY_HOST_TO_DEVICE_NONBLOCK`)
- 批量处理多个矩阵乘法
- 使用 workspace 缓存中间结果

## 参考资料

- [CANN 官方文档](https://www.hiascend.com/software/cann)
- [Ascend C 编程指南](https://www.hiascend.com/document/detail/zh/CANNCommunityEdition/900/ascendcprg)
- [MX (Microscaling) 格式规范](https://www.opencompute.org/documents/ocp-microscaling-formats-mx-v1-0-spec-final-pdf)
- [Atlas A2 硬件规格](https://www.hiascend.com/hardware/ascend910)

## 许可证

本项目遵循 CANN Open Software License Agreement Version 2.0。

---

**最后更新**: 2026-06-04
**维护者**: cannbot-skills 团队
