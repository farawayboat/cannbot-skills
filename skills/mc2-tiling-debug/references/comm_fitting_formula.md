# 通信时间拟合公式

通信时间预测是MC2 tiling的核心，拟合公式位于 `mc2/common/op_host/op_tiling/hccl_performance_arch35.cpp`。

## HCCLFittingParameters 结构体
```
struct HCCLFittingParameters {
    double sizeToTimeBoundary1;       // size→time的边界1 (MB)
    double sizeToTimeBoundary2;       // size→time的边界2 (MB)
    double sizeToTimeLinearGradient;  // 线性段梯度 (us/MB)
    double sizeToTimeLinearOffset;    // 线性段偏移 (us)
    double sizeToTimeParabolicPar1;   // 抛物线参数a (us/MB²)
    double sizeToTimeParabolicPar2;   // 抛物线参数b (us/MB)
    double sizeToTimeParabolicPar3;   // 抛物线参数c (us)
    double timeToSizeBoundary1;       // time→size的边界1 (us)
    double timeToSizeBoundary2;       // time→size的边界2 (us)
    double timeToSizeParabolicPar1;   // 反抛物线参数a'
    double timeToSizeParabolicPar2;   // 反抛物线参数b'
    double timeToSizeParabolicPar3;   // 反抛物线参数c'
};
```

## CommTime() 计算逻辑

### 输入
- mSize: M轴长度（元素数）

### 计算步骤
1. **计算通信数据量(MB)**:
   ```
   commDataSize = mSize × commMatrixLen × lookUpTileNum × dtypeSize / ONE_MBYTE
   ```

2. **选择拟合段**:
   
   **小数据量段** (commDataSize ≤ boundary1):
   ```
   time = boundary1的固定值（启动开销）
   ```
   
   **中等数据量段** (boundary1 < commDataSize ≤ boundary2):
   ```
   time = a × commDataSize² + b × commDataSize + c
   ```
   其中 a、b、c 为抛物线参数
   
   **大数据量段** (commDataSize > boundary2):
   ```
   time = gradient × commDataSize + offset
   ```

3. **归一化**:
   ```
   finalTime = time / commTimeFactor_
   ```

### 各算子参数设置
| 算子 | commMatrixLen | commDtypeSize | lookUpTileNum |
|------|---------------|---------------|---------------|
| AllGatherMatmul | K轴长度 | 输入A的dtypeSize | rankDim |
| MatmulAllReduce | N轴长度 | 输出C的dtypeSize | 1 |
| MatmulReduceScatter | N轴长度 | 输出C的dtypeSize | rankDim |

### commTimeFactor_ 的作用
- 拟合参数基于8卡测量得到
- 实际时间 = 预测时间 / commTimeFactor_
- commTimeFactor_ = FITTING_RANK(8) / 实际rankDim × 其他因子

## InverseCommTime() 计算逻辑
### 输入
- targetTime: 目标通信时间 (us)

### 计算步骤
1. **反向归一化**:
   ```
   targetTime *= commTimeFactor_
   ```

2. **选择反推公式**:
   
   **小时间段** (targetTime ≤ timeToSizeBoundary1):
   ```
   size = boundary1 (返回最小值)
   ```
   
   **中等时间段** (timeToSizeBoundary1 < targetTime ≤ timeToSizeBoundary2):
   
   SOC950:
   ```
   size = (targetTime - c) / b
   ```
   （线性反推）
   
   其他芯片:
   ```
   size = -√(a' × (targetTime + b')) + c' 或 +√(a' × (targetTime + b')) + c'
   ```
   （抛物线反推）
   
   **大时间段** (targetTime > timeToSizeBoundary2):
   ```
   size = (targetTime - offset) / gradient
   ```
   （线性反推）

3. **转换为M轴长度**:
   ```
   mSize = size × ONE_MBYTE / (commMatrixLen × lookUpTileNum × dtypeSize)
   ```

## SOC950专用拟合参数表
定义在 `hccl_performance_arch35.cpp` 的 `ARCH35_FITTING_PARAMETER_MAP`:
参数key格式: `{socVersion}_{kernelType}_{topoType}_{rankDim}`

| key | 算子场景 | 拟合类型 | 关键参数 |
|-----|---------|---------|---------|
| `4_1_0_4` | AllGather (standard_card 4P) | 纯线性 | gradient=5.84, offset=8.59 |
| `4_4_0_4` | ReduceScatter (4P) | 纯线性 | gradient=5.81, offset=5.68 |
| `4_5_0_4` | AllReduce via TwoShot (4P) | 纯线性 | gradient=13.33, offset=36.20 |
| DEFAULT | 默认 | 抛物线+线性 | 三段拟合 |

默认参数值:
- sizeToTimeBoundary1 = 0.032 MB
- sizeToTimeBoundary2 = 1.371 MB
- sizeToTimeLinearGradient = 2.59568 us/MB
- sizeToTimeLinearOffset = 5.8887 us
- sizeToTimeParabolicPar1 = 0
- sizeToTimeParabolicPar2 = 2.86702 us/MB
- sizeToTimeParabolicPar3 = 5.608 us

- timeToSizeBoundary1 = 5.6997 us
- timeToSizeBoundary2 = 9.448 us

## 调优指南
### 修改拟合参数
**文件**: `mc2/common/op_host/op_tiling/hccl_performance_arch35.cpp`

**场景**:
- 实测通信时间与预测不符
- 需要提高预测精度

**方法**:
1. 实测不同数据量下的通信时间
2. 拟合得到新参数
3. 更新 `ARCH35_FITTING_PARAMETER_MAP`

### 验证拟合参数
1. 打印 `CommTime(mSize)` 的输入输出
2. 对比预测值与实测值
3. 调整参数直到误差可接受
