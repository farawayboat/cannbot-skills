# 精度问题常见根因模式库

## 失败模式分类

### 模式 1: 输出全零
- 判定条件: >95% 输出元素为 0（或与 memset 初始值相同）
- 可能根因（按概率排序）:
  1. OPC 编译静默失败 — build.sh 报 success 但 kernel binary 未更新，运行的是旧代码
  2. DataCopy VECIN→GM 缺 pipeline 同步 — 910b membase 下从 VECIN buffer 直接 DataCopy 到 GM 需要 V_MTE3 同步
  3. GM 地址映射错误 — kernel 入口参数顺序与 _def.cpp 不一致
  4. kernel 未进入正确的 TILING_KEY_IS 分支 — binary 选择了错误的 dtype kernel
- 首选调试路径: Step 0（OPC 检查）→ Step 2（GM 地址）→ Step 5（CopyOut pipeline）
- 实际案例: PadBlock 开发中，从 inQueue(VECIN) DeQue 后直接 DataCopy 到 GM 输出全零，根因是 MTE2→MTE3 无同步。修复为 3-stage pipeline（VECIN→UB copy→VECOUT→GM）

### 模式 2: 系统偏移
- 判定条件: 每个元素 diff 接近常数（std(diff) 小）
- 可能根因:
  1. Attr 枚举值传错（如 dtype 编号、mode 值）
  2. Scale/offset 参数计算错误
  3. Tiling 中 blockSize/sPrime 等参数算错导致输出基址偏移
- 首选调试路径: Step 1（tiling dump）→ 检查 attr 值
- 备注: 常见于量化算子（FP8、MXFP8）

### 模式 3: 部分正确部分错位
- 判定条件: 前 N 个元素精确匹配，从某位置开始全部错误
- 可能根因:
  1. Tiling 边界计算错误（winsPerCore、tailWins）
  2. 多行搬运时 offset 累加错误（rowsDone、outSeqStart）
  3. DataCopy totalElements 超出 UB buffer 大小
  4. 多核写入区域重叠或间隙
- 首选调试路径: Step 1（tiling 边界参数）→ Step 4（CopyOut offset）
- 实际案例: 找到错位的精确位置（哪一行、哪一列开始错），对应 tiling 的 win 边界或 rowsPerLoop 边界

### 模式 4: 随机垃圾值
- 判定条件: diff 极大（>1e10）且无规律分布
- 可能根因:
  1. nnopbase binary 选择了错误 dtype 的 kernel（如 bf16 kernel 解释 fp32 数据）
  2. Tiling data 字段在 host/kernel 之间错位（中间增删了字段）
  3. UB buffer 未初始化就被读取
  4. GET_TILING_DATA_WITH_STRUCT 解析失败（tiling data 全零）
- 首选调试路径: Step 0（OPC 检查）→ Step 1（tiling dump 验证字段一致性）
- 实际案例: PadBlock 中 OPTIONAL 输入导致 simplifiedKey hash 冲突，nnopbase 总是选择 bf16 binary 处理 fp32 数据

### 模式 5: 非确定性结果
- 判定条件: 相同输入多次运行结果不同
- 可能根因:
  1. OPC 编译静默失败 — 每次运行的 kernel binary 版本取决于缓存状态
  2. Pipeline 同步缺失 — MTE2 写入未完成就被 MTE3 读取
  3. 多核竞态 — 不同核写入同一 GM 区域
  4. PipeBarrier 位置错误 — DataCopy 后 FreeTensor 前缺少 barrier
- 首选调试路径: Step 0（OPC 检查 + binary 时间戳）→ 多次运行对比 diff 位置是否固定
- 关键判断: 如果 diff 位置每次不同 → pipeline 同步；如果 diff 位置固定但值不同 → 可能是未初始化内存

### 模式 6: 微小差异（1-2 ULP）
- 判定条件: max_diff 在 dtype 精度范围的数倍内
- 可能根因:
  1. BF16 truncation vs round-to-nearest-even — 硬件用截断，numpy/pytorch 用舍入
  2. FP16 精度累积误差
  3. Golden reference 计算精度不够（用了 fp32 但应该用 fp64）
  4. 运算顺序差异（结合律不满足）
- 处理: 通常非 bug，调整精度判定阈值。如需 bit-exact 对比，golden 必须模拟硬件的截断行为
- 参考: precision_methodology.md 中的 BF16 truncation 模拟方法

## 平台特有问题

### ascend910b membase
- DataCopy(UB→GM) 必须从 VECOUT buffer 发起，或使用 HardEvent 同步
- 三种合法纯搬运模式：
  1. 3-stage pipeline: inQueue(VECIN) → DataCopy(outLocal, inLocal) → outQueue(VECOUT) → DataCopy(gmOut, outLocal)
  2. TQueBind<VECIN, VECOUT>: 零拷贝，EnQue/DeQue 带类型参数
  3. HardEvent: V_MTE3 + MTE3_MTE2 手动同步（参考 foreach_copy）
- CompileInfo 在 nnopbase 路径下可能为 nullptr，需 fallback 到 GetPlatformInfo()
- OPTIONAL 输入导致 simplifiedKey hash 冲突，建议 REQUIRED 输入放 input[0]
- _def.cpp 所有 Input/Output 的 DataType 数组长度必须一致

### ascend950 regbase
- regbase 与 membase API 不可混用
- arch35 目录结构下的 kernel 文件组织
- cannsim 仿真器路径和 LD_LIBRARY_PATH 配置（详见 cannsim skill）

## OPC 编译检查清单

1. build 日志中是否包含 `Build binary success`（不仅仅是 `Build package success`）
2. kernel .o 文件时间戳是否晚于 kernel 源码（.h/.cpp）的修改时间
3. kernel .o 文件大小是否合理变化（修改代码后大小应有变化）
4. AICore 不支持的语法检查：
   - `static_cast<float>(uint32_t)` 或反向 cast → 编译失败但可能静默
   - 未定义的宏或头文件 → 编译失败
5. 完整清理方法: `rm -rf build build_out` 后重新编译
