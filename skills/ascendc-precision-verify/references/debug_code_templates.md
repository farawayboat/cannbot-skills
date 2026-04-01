# 调试代码模板

本文档定义精度调试 Phase 2 中每个 Step 的代码模板。skill 自动生成这些代码、插入 kernel、编译运行、解析结果后还原。

## 通用规则

1. 所有调试写入使用 `GlobalTensor<uint32_t>.SetValue()` — 这是 nnopbase vendor 算子路径下唯一可靠的 kernel 输出方式
2. **禁止** `static_cast<T>(uint32_t)` 或 `static_cast<uint32_t>(float)` — AICore 不允许浮点与整数之间的 cast
3. 读 UB 中的浮点值：用 `LocalTensor<T>.ReinterpretCast<uint32_t>().GetValue(i)` 获取 bit pattern
4. 每步必须 `return;` 隔离后续代码（避免 debug 写入被正常流程覆盖）
5. 调试完成后**必须还原所有修改**
6. 每次修改后**必须确认 `Build binary success`**（不仅仅是 `Build package success`）

## Step 0: OPC 编译检查

不需要修改 kernel 代码。在 host 侧检查：

```bash
# 检查 1: build 日志是否有 Build binary success
grep "Build binary success" <build_log>

# 检查 2: kernel .o 时间戳 vs 源码修改时间
ls -la $ASCEND_HOME_PATH/vendors/<vendor>/op_impl/ai_core/tbe/kernel/<soc>/<op_name>/*.o
stat <op_kernel_dir>/*.h <op_kernel_dir>/*.cpp

# 检查 3: 完整清理重编
rm -rf build build_out
bash build.sh --pkg --soc=<soc> --ops=<op_name> -j16
# 确认输出中有: [SUCCESS] Build binary success!
```

## Step 1: Tiling Data Dump

### 插入位置
`<op_name>.cpp` 中 `GET_TILING_DATA_WITH_STRUCT` 之后、`TILING_KEY_IS` 之前

### 代码模板

```cpp
// === PRECISION DEBUG: Step 1 — Tiling Data Dump ===
if (GetBlockIdx() == 0) {
    GlobalTensor<uint32_t> __dbg;
    __dbg.SetGlobalBuffer(reinterpret_cast<__gm__ uint32_t*>(output), {NUM_FIELDS} + 1);
    // {AUTO_GENERATED_SETVALUE_LINES}
    // 例如：
    // __dbg.SetValue(0, td.n);
    // __dbg.SetValue(1, td.winNum);
    // ...
    __dbg.SetValue({NUM_FIELDS}, 0xDEADBEEF);  // marker
    return;
}
// === END PRECISION DEBUG ===
```

### 自动生成规则
1. 读取 `<op_name>_struct.h`，解析 struct 中所有 `uint32_t` 字段名
2. 为每个字段生成 `__dbg.SetValue(i, td.<field_name>);`
3. NUM_FIELDS = 字段总数

### Host 侧解析

```python
# 读取 output 前 NUM_FIELDS+1 个 uint32
import struct
with open("output.bin", "rb") as f:
    data = struct.unpack(f"<{NUM_FIELDS+1}I", f.read((NUM_FIELDS+1)*4))
# 对比每个字段与 tiling.cpp 中设置的期望值
# data[-1] 应该是 0xDEADBEEF（marker 确认 kernel 执行到了此处）
```

## Step 2: GM 地址验证

### 插入位置
同 Step 1（`GET_TILING_DATA_WITH_STRUCT` 之后）

### 代码模板

```cpp
// === PRECISION DEBUG: Step 2 — GM Address Dump ===
if (GetBlockIdx() == 0) {
    GlobalTensor<uint32_t> __dbg;
    __dbg.SetGlobalBuffer(reinterpret_cast<__gm__ uint32_t*>(output), 16);
    // 低 32 位地址
    __dbg.SetValue(0, static_cast<uint32_t>(reinterpret_cast<uintptr_t>({INPUT0_NAME}) & 0xFFFFFFFF));
    __dbg.SetValue(1, static_cast<uint32_t>(reinterpret_cast<uintptr_t>({INPUT1_NAME}) & 0xFFFFFFFF));
    __dbg.SetValue(2, static_cast<uint32_t>(reinterpret_cast<uintptr_t>(output) & 0xFFFFFFFF));
    __dbg.SetValue(3, static_cast<uint32_t>(reinterpret_cast<uintptr_t>(tiling) & 0xFFFFFFFF));
    // 各输入首元素 bit pattern
    GlobalTensor<uint32_t> __gmIn0;
    __gmIn0.SetGlobalBuffer(reinterpret_cast<__gm__ uint32_t*>({INPUT0_NAME}), 4);
    __dbg.SetValue(4, __gmIn0.GetValue(0));
    // ... 其他输入
    __dbg.SetValue({LAST_IDX}, 0xCAFEBABE);  // marker
    return;
}
// === END PRECISION DEBUG ===
```

### 自动生成规则
1. 读取 `<op_name>.cpp` 的 kernel 入口函数参数列表
2. 为每个 GM_ADDR 参数生成地址 dump + 首元素读取
3. 替换模板中的 {INPUT0_NAME} 等占位符

### Host 侧解析
对比 host 侧 `aclrtMalloc` 返回的 device pointer 与 kernel 读到的地址。

## Step 3: CopyIn UB 数据验证

### 插入位置
`<op_name>.h` 中 CopyInRows 函数的 `DataCopy(inLocal, gm...)` 之后、`EnQue` 之前

### 代码模板

```cpp
// === PRECISION DEBUG: Step 3 — UB Data After CopyIn ===
if (GetBlockIdx() == 0 && {FIRST_CALL_CONDITION}) {
    PipeBarrier<PIPE_MTE2>();  // 等待 MTE2 完成
    LocalTensor<uint32_t> __ubDbg = inLocal.ReinterpretCast<uint32_t>();
    GlobalTensor<uint32_t> __dbg;
    __dbg.SetGlobalBuffer(reinterpret_cast<__gm__ uint32_t*>({OUTPUT_ADDR}), 16);
    __dbg.SetValue(0, 0xAAAAAAAA);  // Step 3 marker
    __dbg.SetValue(1, __ubDbg.GetValue(0));  // UB[0] bit pattern
    __dbg.SetValue(2, __ubDbg.GetValue(1));  // UB[1]
    __dbg.SetValue(3, __ubDbg.GetValue(2));  // UB[2]
    __dbg.SetValue(4, __ubDbg.GetValue(3));  // UB[3]
    __dbg.SetValue(5, {GLOBAL_SEQ_START});   // offset 参数
    __dbg.SetValue(6, {NUM_ROWS});           // 行数参数
    __dbg.SetValue(7, {TOTAL_ELEMENTS});     // 总元素数
}
// === END PRECISION DEBUG ===
```

### 注意
- 必须在 `PipeBarrier<PIPE_MTE2>()` 之后才能读 UB — 否则 MTE2 DMA 可能未完成
- `ReinterpretCast<uint32_t>()` 不是 `static_cast` — 它是 LocalTensor 的 reinterpret 方法，合法
- `{FIRST_CALL_CONDITION}` 通常是 `globalSeqStart == 0`（只 dump 第一次 CopyIn）
- 这一步**不加 early return** — 让 CopyIn 正常 EnQue，便于后续 Step 4 继续验证

## Step 4: CopyOut 写入验证

### 插入位置
`<op_name>.h` 中 CopyOutRows 函数的 `DataCopy(gmOutput, ...)` 前后

### 代码模板

```cpp
// === PRECISION DEBUG: Step 4 — Pre/Post CopyOut ===
// 写入前：确认 outLocal 的数据（从 DeQue 拿到的）
if (GetBlockIdx() == 0 && {FIRST_CALL_CONDITION}) {
    LocalTensor<uint32_t> __outDbg = {OUT_LOCAL}.ReinterpretCast<uint32_t>();
    // 写到 output 尾部（不干扰 CopyOut 的目标区域）
    GlobalTensor<uint32_t> __dbg;
    __dbg.SetGlobalBuffer(reinterpret_cast<__gm__ uint32_t*>({OUTPUT_ADDR}), {OUT_SIZE});
    uint32_t __off = {DEBUG_AREA_OFFSET};
    __dbg.SetValue(__off + 0, 0xBBBBBBBB);  // Step 4 marker
    __dbg.SetValue(__off + 1, __outDbg.GetValue(0));
    __dbg.SetValue(__off + 2, __outDbg.GetValue(1));
    __dbg.SetValue(__off + 3, {OUT_SEQ_START});
    __dbg.SetValue(__off + 4, {NUM_ROWS});
}
// 正常 DataCopy 在这里执行
// DataCopy(gmOutput[...], {OUT_LOCAL}, ...);
// === END PRECISION DEBUG ===
```

### 关键检查
- 如果 Step 3（UB 数据）正确但 Step 4（output）仍全零 → **pipeline 同步问题**
  - 检查 DataCopy 的 source buffer 是 VECIN 还是 VECOUT
  - VECIN → GM 需要 HardEvent 同步或 3-stage pipeline
- 如果 Step 4 pre-CopyOut 数据正确但 post-CopyOut GM 读回是旧值 → **SetValue 与 DataCopy 竞态**
  - SetValue（scalar write）可能晚于 DataCopy（DMA write）刷到 GM
  - 解决：debug 数据写到不同的 GM 区域

## 代码自动生成流程

```
1. 确定 Step（根据失败模式分析选择起始 Step）

2. 读取源码文件
   - <op_name>_struct.h → 解析 TilingData 字段列表
   - <op_name>.cpp → 定位 GET_TILING_DATA_WITH_STRUCT 行号 + kernel 入口参数
   - <op_name>.h → 定位 DataCopy 调用行号

3. 生成调试代码
   - 选择对应 Step 的模板
   - 替换占位符（字段名、GM_ADDR 参数名、条件表达式等）
   - 语法检查：grep 禁止的 pattern（static_cast<float>, static_cast<uint32_t>(float)）

4. 插入代码
   - 在目标行号插入生成的调试代码
   - 保存原文件备份（<file>.debug_backup）

5. 编译安装
   - rm -rf build build_out
   - bash build.sh --pkg --soc=<soc> --ops=<op_name> -j16
   - 确认 "Build binary success"
   - 安装 .run 包

6. 运行算子
   - 执行测试 binary 或调用 cannsim/ttk
   - 读取 output 的 debug 区域

7. 解析结果
   - 检查 marker 是否存在（确认 kernel 执行到了调试点）
   - 对比 dump 的值与期望值
   - 标记异常字段

8. 还原代码
   - 从备份恢复原文件
   - 删除备份
```
