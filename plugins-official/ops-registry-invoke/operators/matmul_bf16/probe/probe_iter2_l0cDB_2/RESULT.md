# probe_iter2_l0cDB_2 穿刺结果

## 状态

✅ 通过

## 验证摘要

| 验证项 | 结果 | 详情 |
|-------|------|------|
| 编译 | ✅ 通过 | CMake + bisheng 编译成功，Kernel 二进制生成 |
| NPU 运行 | ✅ 通过 | `/dev/davinci0` 上执行成功，tiling: baseM=32/baseN=64/baseK=256/kL1=1024/usedCoreNum=32/l0cDB=2 |
| 精度验证 | ✅ 通过 | 逐元素 rtol=2e-2 / atol=2e-2 PASS；max_rel_err=7.407407e-03 |
| output.bin 大小 | ✅ 正确 | 131072 bytes = M×N×sizeof(bfloat16_t) = 256×256×2 |
| MERE | ✅ 达标 | 5.340183e-07 < 0.00781 (阈值) |
| MARE | ✅ 达标 | 7.407407e-03 < 0.0781 (阈值) |

## 算子配置

| 参数 | 值 |
|------|-----|
| Shape | M=256, K=256, N=256 |
| transB | true (DNExtLayoutPtn) |
| Dtype | bfloat16 |
| Memory Strategy | NO_FULL_LOAD_MODE (SWAT) |
| TilingKey | 单 key（Blaze 无多 key） |
| L0C 累加类型 | float32 |
| l0cDB | 2（L0C 双缓冲 ping-pong + 三段握手） |

## Tiling 参数（SWAT 自动计算 + 强制 l0cDB=2）

| 参数 | 值 | 说明 |
|------|-----|------|
| usedCoreNum | 32 | 实际启动核数 |
| baseM | 32 | L0 M 切分颗粒 |
| baseN | 64 | L0 N 切分颗粒 |
| baseK | 256 | L0 K 切分颗粒 |
| kL1 | 1024 | L1 K 方向窗口 |
| mL1 | 32 | L1 M 方向窗口 |
| nL1 | 64 | L1 N 方向窗口 |
| l0cDB | 2 | L0C 双缓冲（强制设置） |
| mTailCnt | 1 | M 尾块次数 |
| nTailCnt | 1 | N 尾块次数 |
| l1BufferNum | 2 | L1 双缓冲 |

## l0cDB=2 三段握手实现验证

### 实现变更

| 文件 | 变更内容 |
|------|---------|
| `include/utils/matmul_constant.h` | 新增 M_FIX(1) / FIX_M(2) unitFlag 常量 |
| `include/block/matmul_block_mmad.h` | l0cDB=2 三段握手核心实现：① MMAD unitFlag 首次=M_FIX/中间=FIX_M/最后=FINAL_ACCUMULATION ② Fixpipe 前 SetFlag<M_FIX>/WaitFlag<M_FIX> ③ Fixpipe 后 SetFlag<FIX_M> ④ 新 tile 开始前 WaitFlag<FIX_M> |
| `matmul_custom.cpp` | 函数名改为 `matmul_bf16_probe_l0cDB2`；强制设置 l0cDB=2 |
| `CMakeLists.txt` | 工程名/目标名改为 `matmul_bf16_probe_l0cDB2`；tensor_api 三层 include path |
| `run.sh` | OP_NAME 改为 `matmul_bf16_probe_l0cDB2` |
| `scripts/verify_result.py` | 容差改为 rtol=2e-2 / atol=2e-2（bf16 spec 标准） |

### 三段握手机制说明

l0cDB=2 时 L0C 使用双缓冲 ping-pong（上下半区交替），MMAD 和 Fixpipe 之间需要显式三段握手同步：

| 阶段 | unitFlag | HardEvent 同步 | 说明 |
|------|----------|---------------|------|
| 首次 K 迭代 | M_FIX (1) | WaitFlag<FIX_M> (新 tile 开始前) | 等上一 tile Fixpipe 读完 L0C 半区；首拍清零 L0C |
| 中间 K 迭代 | FIX_M (2) | 无额外同步 | 继续累加，Fixpipe 和 MMAD ping-pong 交替 |
| 最后 K 迭代 | FINAL_ACCUMULATION (3) | SetFlag<M_FIX>/WaitFlag<M_FIX> (Fixpipe 前) | 通知 Fixpipe L0C 半区写完，等待确认 |
| Fixpipe 写回 | FixpipeParams{FINAL_ACCUMULATION} | SetFlag<FIX_M> (Fixpipe 后) | 通知下一个 tile 的 MMAD L0C 半区已释放 |

**[PITFALL] 关键约束**：l0cDB=1 和 l0cDB=2 的 L0C 同步机制不能混用：
- l0cDB=1 → FINAL_ACCUMULATION unitFlag + 硬件串行
- l0cDB=2 → M_FIX/FIX_M/FINAL_ACCUMULATION 三段显式握手

### 关键发现

1. **三段握手实现可行**：256×256×256 多 tile 场景下 l0cDB=2 三段握手运行正常，精度达标
2. **多核多 tile 验证通过**：usedCoreNum=32，每个核处理多个 (32×64) tile，L0C ping-pong 切换正确
3. **M_FIX/FIX_M 事件预置**：构造函数中预置 SetFlag<M_FIX>/SetFlag<FIX_M> 使首 tile 不需特殊分支（与 MTE1_MTE2 预置模式一致）
4. **FixpipeParams 使用 CopyAtom::Call()**：不能作为通用 Copy() 的第4参数（IsCopyQuantParamV 不满足）

## 精度分析

- **逐元素对比**: NPU 输出与 CPU golden 在 bf16 容差范围内一致
- **max_abs_err**: 3.125000e-02
- **max_rel_err**: 7.407407e-03
- **BF16 rtol=2e-2 / atol=2e-2**: PASS
- **MERE**: 5.340183e-07 (阈值: 0.00781) ✅
- **MARE**: 7.407407e-03 (阈值: 0.0781) ✅
- **参考**: spec.yaml numerical_tolerance.per_dtype.bf16 = {rtol:2e-2, atol:2e-2}