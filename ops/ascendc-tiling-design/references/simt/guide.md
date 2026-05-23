# 切分策略设计

## 核数切分

```
总核数 = ceil(输出元素总数 / 单核最少处理元素数)
单核最少处理元素数建议 1024
单核最少处理元素需要对 warp (即 32) 进行对齐
```

- 通过 tiling 侧 `SetBlockDim` 设置核数
- 合理设置 `perCoreElements` 避免负载不均
- 避免总数据量少但启动核数多的场景

## 线程数设置

- 默认值: 1024
- 最大值: 2048
- 必须是 `constexpr` 编译期常量
- `LAUNCH_BOUND(N)` 和 `Simt::Dim3(N)` 必须使用同一个常量

### 按算子类型选择

| 算子类型 | 建议线程数 | 原因 |
|---------|-----------|------|
| 搬运类算子 | 2048 / 1024 | 更多线程隐藏内存延迟 |
| 计算类算子 | 512 / 1024 | 寄存器压力大，需平衡 |

### 正确写法

```cpp
constexpr uint32_t THREAD_NUM = 512;

// VF 函数声明
__simt_vf__ __aicore__ LAUNCH_BOUND(THREAD_NUM) inline void OpComputeSimt(...);

// VF 调用
Simt::VF_CALL<OpComputeSimt<T>>(Simt::Dim3(THREAD_NUM), args...);
```

### 错误写法（严禁）

```cpp
// ❌ 线程数从 tiling 数据获取（运行时变量）
int32_t threadNum = static_cast<int32_t>(tilingData_->threadNum);
Simt::VF_CALL<OpComputeSimt<T>>(Simt::Dim3(threadNum), args...);
```

> 如果数据量较小导致线程空转过多，应通过调整**核数**（`SetBlockDim`）来适配，而不是减少线程数。