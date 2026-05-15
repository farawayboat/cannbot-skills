# MatMul 融合 Epilogue 深度指南

> 适用范围：`mxfp8 × mxfp8 matmul + eltwise`（Div/Mul/Add/Relu/Cast/组合）。

## 1. 快速执行路径

最小改动步骤：

1. 复制 `include/epilogue/div_epilogue.h` 到 `<your>_epilogue.h`
2. 修改 `operator()` 中 Step c 的计算语句
3. 在 `src/matmul_fused_swat.cpp` 替换 `#include` 与 `using MyEpilogue = ...`
4. `scripts/gen_data.py` 同步改 `OUTPUT_DTYPE`、`gen_fusion_inputs()`、`compute_golden()`
5. 编译运行并精度验证

最小检查：
```bash
rg -c "void Init\(|auto GetTensor|void operator\(\)" include/epilogue/*_epilogue.h  # 期望 3
rg "CrossCoreWaitFlag" include/epilogue/                                              # 期望空
rg "__cube__" src/matmul_fused_*.cpp                                                  # 期望空
```

## 2. 强约束规范（契约 A-H）

| 契约 | 约束 | 核验方式 |
|---|---|---|
| A | Epilogue 提供 `Init/GetTensor/operator()`，签名兼容 | `rg` 三接口 |
| B | `matmul_kernel_fused.h` 的调用时机和流程不改 | 与参考模板对比 |
| C | L0C→UB 走 Fixpipe SPLIT_M；Epilogue 不允许 `CrossCoreWaitFlag` | 关键字检查 |
| D | Host 完整填充 `problemShape/mmadParams/l1Params/schParams/qbmmParams/epilogueParams` | 六字段检查 |
| E | Tiling 字段到 Host Params 映射完整 | 对照 `tiling_swat.h` |
| F | 数据链路闭环：脚本 → Host → Kernel → Epilogue | 输入文件名与读取链路核对 |
| G | dtype 一致 | `*DTYPE` 与 `sizeof(...)` 对照 |
| H | MIX 模式入口禁止 `__cube__` | 关键字检查 |

## 3. 机制说明

### 3.1 角色边界

| 层 | 文件 | 职责 |
|---|---|---|
| Kernel | `matmul_kernel_fused.h` | tile 循环、AIC/AIV 分发、CrossCore 协调 |
| BlockMmad | `block_mmad_swat.h` | AIC 侧 MMAD 与 Fixpipe（L0C→UB） |
| Epilogue | `*_epilogue.h` | AIV 侧融合计算、写回 GM、发送 `AIV→AIC` |

Epilogue **不负责**：`CrossCoreWaitFlag(AIC→AIV)`、`Fixpipe L0C→UB`、tile 主循环。

### 3.2 三接口合约

```cpp
class MyEpilogue {
public:
    struct Params {};
    using BlockShape = AscendC::Shape<int64_t, int64_t, int64_t, int64_t>;
    using ProblemShape = AscendC::Shape<int64_t, int64_t, int64_t, int64_t>;
    __aicore__ inline void Init(Params const&, int64_t, int64_t, ProblemShape&);
    __aicore__ inline auto GetTensor();
    __aicore__ inline void operator()(BlockShape const&, int64_t, int64_t);
};
```

### 3.3 UB 布局与 SPLIT_M

- `cLocal_`（matmul 输出）固定在 UB offset 0
- `stageSize_` 必须满足对齐与分 stage 约束
- SPLIT_M 场景追加：`offset += AscendC::GetSubBlockIdx() * halfM * N;`

### 3.4 CV 同步

- Kernel 负责 AIC→AIV 等待与通知
- Epilogue 仅末尾发送 `CrossCoreSetFlag(AIV→AIC)`
- AIV 内部：`MTE3_MTE2 → MTE2_V → V_MTE3` 顺序

### 3.5 DataCopyPad

`curN < N` 时必须用 `DataCopyPad + DataCopyExtParams` 设置 `srcGap/dstGap`（单位是字节，非元素数）。

## 4. 常见问题

| 现象 | 根因 | 修复 |
|---|---|---|
| AIV 卡死 | Epilogue 内错误执行 `CrossCoreWaitFlag` | 删除 Epilogue 内 Wait，保留 Kernel 同步 |
| M 后半区异常 | 漏写 `SubBlockIdx * halfM * N` 偏移 | 按 3.3 补齐 |
| 边缘 tile 错行 | 未用 `DataCopyPad` 处理 stride | 按 3.5 改造 |
| 随机值/越界 | `stageSize_` 计算或 stage 循环错误 | 重算并分 stage |
| drain 卡死 | 未发送 `AIV→AIC` flag | `operator()` 末尾补齐 |

## 附录 A：SAMPLE 重评清单

| 编号 | 样例项 | 风险 | 处理 |
|---|---|---|---|
| S1 | `UB_SIZE` | 跨芯片容量不同 | 按目标芯片重定义 |
| S2 | `using DataType = float` | dtype 迁移链路不一致 | 同步 alias 与 `sizeof` |
| S3 | `stageNum = 2` | 输入路数变化 | 按 1/2/3 路重设 |
| S4 | `ALIGN_ELEM = 32/sizeof(float)` | dtype 变后对齐错 | 改为 `sizeof(DataType)` |
| S5 | `rowBytes = ... * sizeof(float)` | stride 字节数错 | 按输出 dtype 重算 |
| S6 | `divisor*` 命名 | 语义漂移 | 按业务重命名 |
| S7 | batch=1 假设 | 批量不成立 | 超范围单独扩展 |
| S8 | RowMajor 假设 | 布局变更偏移错 | 保持或全链路调整 |
| S9 | `sizeD = m*n*sizeof(...)` | 广播输入不匹配 | 同步改 Host 与 Epilogue |
| S10 | `input_d.bin` 文件名 | 语义不匹配 | 按算子语义改名 |

## 附录 B：派生算子改动矩阵

常见场景：

| 场景 | 策略 |
|---|---|
| Mul/Add | 替换 Step c；保留双输入读取 |
| Relu | 删第二输入读取；`stageNum` 通常为 1 |
| Cast 输出 | 新增 cast 缓冲，同步 Host 与脚本 dtype |
| Div+Relu | 两步计算，保留必要 `PipeBarrier<PIPE_V>` |
