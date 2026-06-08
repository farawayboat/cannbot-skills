# 迭代二 联调验证报告 — matmul_bf16

**日期**: 2026-06-05
**迭代**: 迭代二（策略整合 — transB=false + BMM + l0cDB=2）
**算子**: matmul_bf16（基于 Blaze/tensor_api 的 BF16 矩阵乘法，无 bias）

---

**状态**: ❌失败

**验证摘要**:
| 验证项 | 结果 | 详情 |
|-------|------|------|
| UT验证 | 通过 | 通过率: 100% (54/54) |
| ST验证 | 失败 | 通过率: 0% (0/48), opbuild dual SEL 限制导致 361001 runtime error |
| 前序回归 | 失败 | 迭代一 16 条 L0 用例也无法通过（361001） |

**关键指标**:
- UT 总用例数: 54, 通过: 54, 失败: 0
- ST 总用例数: 48, 通过: 0, 失败: 48
- ST 通过率: 0%

---

## UT 验证详情

### op_host UT（28 用例）
- MatmulBf16InferShape: 9 tests 全通过
- MatmulBf16TilingTest: 19 tests 全通过
  - 迭代一基础: 7 tests (2D GEMM, 3D BMM, error cases)
  - 迭代二新增 transB=true: 5 tests (2D/3D/1024×512 shapes)
  - 迭代二新增 transB=false: 7 tests (2D/3D/1024×512/128×256×128 shapes + k_mismatch)
  - transA=true 组合: 2 tests

### op_api UT（26 用例）
- L0MatmulBf16Test: 9 tests 全通过
  - 新增: TransposeATrueTransBFalseNotSupported, InferShapeKMismatchTransBFalse, InferShapeMLess16TransBFalse, InferShapeBatchMismatchTransBFalse
- AclnnMatmulBf16Test: 17 tests 全通过
  - 新增: Success2DGemmBF16TransBFalse, NullptrX1TransBFalseFailure, KMismatchTransBFalseFailure, TransposeATrueTransBFalseFailure, InputDtypeMismatchTransBFalseFailure, MLess16TransBFalseFailure

---

## ST 验证详情

### 执行环境
- NPU: Ascend950 (DAV_3510), 1 device
- CANN: 9.0.0
- 算子包: matmul_bf16_custom（--force 安装）

### 核心问题: 361001 Runtime Error（ACLNN_ERR_RUNTIME_ERROR）

**问题描述**: 所有 48 条 ST 用例均返回 361001 (API内部调用npu runtime的接口异常)。

**根因分析**:

opbuild (Bisheng v220) 在 DAV_3510 架构下存在以下限制:

1. **ASCENDC_TPL_SEL dual 机制无法正确工作** — tiling_key.h 声明了 2 个 SEL 条目 (TRANS_B=0 和 TRANS_B=1)，但 opbuild 只生成了 1 个 kernel binary (`_0` 后缀)，无法为两个 TilingKey 编译出各自独立的 kernel 变体。

2. **`#if TILING_KEY` 编译期分支与 registry-invoke 不兼容** — kernel 使用 `#if TILING_KEY == 1` / `#elif TILING_KEY == 0` 选择 LayoutB 类型，但 registry-invoke (opbuild) 不像 kernel-direct-invoke 那样为每个 SEL 条目单独编译。opbuild 将所有 SEL 条目映射到同一个 kernel binary，导致 `#if TILING_KEY` 宏在编译时只有一个固定值。

3. **opParaSize 不匹配** — JSON 中 opParaSize=80，但 MatmulBf16TilingData struct sizeof=72。8 字节差异来自 REGISTER_TILING_DEFAULT 的元数据前缀。迭代一也存在同样的差异（72 struct + 8 prefix = 80 opParaSize）且正常工作，因此 opParaSize 不是本次 361001 的根因。

**影响范围**: 不仅 transB=false 用例失败，迭代一的 16 条 transB=true L0 用例也全部返回 361001。这表明一旦引入 dual SEL（即使在 tiling.cpp 中正确设置了 ASCENDC_TPL_SEL_PARAM），整个 runtime 就无法正常工作。

**验证证据**: 
- 移除 ASCENDC_TPL_SEL_PARAM 并强制单一 TilingKey → 361001 持续存在
- 迭代一使用单一 TilingKey（无 SEL）→ 所有 16 条 L0 用例通过
- 穿刺验证（kernel-direct-invoke）→ transB=false NPU 验证通过
- 穿刺验证（kernel-direct-invoke）→ BMM(batch=8) NPU 验证通过
- 穿刺验证（kernel-direct-invoke）→ l0cDB=2 NPU 验证通过

---

## 穿刺验证状态

| 穿刺 | Shape | transB | 状态 | 说明 |
|------|-------|--------|------|------|
| probe_iter2_transB_false | 256×256×256 | false | ✅ 通过 | NPU 运行验证通过, NDExt 路径正确 |
| probe_iter2_batch_matmul | [8,32,64]×[8,64,32] | true | ✅ 通过 | BMM batch=8 精度零误差 |
| probe_iter2_l0cDB_2 | 256×256×256 | true | ✅ 通过 | l0cDB=2 三段握手验证通过 |

---

## 前序回归详情

迭代一的 16 条 L0 用例（transB=true/DNExt）在当前 dual SEL 算子包下全部返回 361001。这表明 dual SEL 机制破坏了原有的单一 TilingKey 运行路径。

---

## 关键结论

1. **UT 全通过** — 54/54 用例通过，覆盖了 transB=true 和 transB=false 的 Tiling 和 InferShape 逻辑
2. **ST 全失败** — 0/48 用例通过，根因是 opbuild dual SEL + `#if TILING_KEY` 在 DAV_3510 下不兼容
3. **穿刺全通过** — kernel-direct-invoke 路径下 transB=false/BMM/l0cDB=2 均验证通过
4. **核心矛盾**: 算子逻辑正确（UT 和穿刺验证），但 registry-invoke (opbuild) 的 SEL 机制无法为 dual LayoutB 生成独立的 kernel binary

---

## 需要解决的问题

### 阻塞级问题（❌阻塞迭代二验收）

1. **opbuild dual SEL 无法生成多个 kernel binary** — 需要找到替代方案:
   - 方案 A: 使用 ASCENDC_TPL_KERNEL (C++ template) 机制替代 `#if TILING_KEY`，但注释指出 DAV_3510 下 opbuild 无法正确注入 TEMPLATE_PARAMS 实参
   - 方案 B: 拆分为两个独立 .cpp 文件 (matmul_bf16_transB_true.cpp / matmul_bf16_transB_false.cpp)，每个文件对应一个 SEL 条目
   - 方案 C: 保持单一 TilingKey (DNExt/transB=true)，ST 测试中对 transB=false 用例在调用前 transpose B 矩阵（golden 也需相应调整）
   - 方案 D: 将 transB=false 的 kernel 改为 runtime 读取 TilingData.transB 字段来选择数据搬运路径，而非编译期 Layout 类型切换（需验证 Blaze/tensor_api 是否支持 runtime routing 选择）

---

## 日志摘要（供主 Agent 写入 LOG.md）
- **状态**: ❌失败
- **关键结论**: ST 48/48 全失败(361001)，根因是 opbuild dual SEL + #if TILING_KEY 在 DAV_3510 不兼容；UT 54/54 全通过；穿刺 3/3 NPU 全通过
- **新增文件**: operators/matmul_bf16/tests/reports/iter2-integration-report.md
- **问题**:
  - opbuild dual SEL 无法生成两个 kernel binary → 需方案 B/C/D 解决，详见报告 "需要解决的问题" 章节