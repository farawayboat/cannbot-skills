# Tiling算法流程
GetTiling() 是MC2 tiling的入口函数，定义在 `mc2/common/op_host/op_tiling/mc2_fit_based_balance_tiling.cpp`。

## GetTiling() 四步流程

```
CutResult GetTiling() {
    Step1: EstimateMMCommTime()    // 估算通信和计算时间
    step2: SetShortTileLen()         // 确定短块长度
    if (mValue < shortTileLen * 2) {
        NoCutTiling();               // 不切分
        return;
    }
    step3: setLongTileLen()          // 确定长块长度
    step4: adjustLongShortTileLen() // 调整和对齐
}
```

## Step1: EstimateMMCommTime()
### 功能
1. 预测总Matmul时间和
2. 预测总通信时间
3. 判断Bound类型
4. 计算时间比值 ratioCalcComm_

### bound类型判定
```
if (totalMatmulTime >= totalTpTime) {
    shortTileAtBack = true;   // 计算Bound
} else {
    shortTileAtBack = false;  // 通信Bound
}
```

### 关键计算
1. **cubeUtil**: 通过 FindCubeUtil() 计算
2. **MatmulTime**: Matmul = matmulGradient_) × mValue
3. **CommTime**: 通过 CommTime() 计算
4. **ratioCalcComm**: max(totalMatmulTime, totalTpTime) / min(...)

### 关键输出
- cubeUtil_: Cube利用率
- totalMatmulTime / totalCommTime
- ratioCalcComm_: 时间比值

- sizeOfComm: 通信数据量

## 步骤2: setShortTileLen()
### 功能
确定短块（最小块)的长度。作为流水线中需要被其他操作"等待"的块。

### 计算逻辑
1. 建立最小长度约束（通信最小有效长度、 matmul最小有效长度、 L2 Cache约束)
2. 取所有约束的最大值作为 shortTileLen
3. 设置 numShortTile = 1

### 各算子实现差异
| 算子 | 额外处理 |
|------|---------|
| AllGather | 无额外处理 |
| AllReduce | L2 Cache影响、COMM_EXPANSION_TIME 阈值调整 |
| ReduceScatter | L2 Cache影响，量化场景特殊处理 |

### 关键阈值
| 算子 | 参数 | 默认值 | 作用 |
|------|------|--------|------|
| AllGather | MM_EXPANSION_TIME | 40us | matmul最小有效时间 |
| AllGather | COMM_EXPANSION_TIME | 40us | 通信最小有效时间 |
| AllReduce | MM_EXPANSION_TIME | 60us | matmul最小有效时间 |
| AllReduce | COMM_EXPANSION_TIME | 100us | 通信最小有效时间 |
| ReduceScatter | L2_CACHE_SIZE | 128MB | L2缓存阈值 |

## 步骤3: setLongTileLen()
### 功能
基于流水线配平确定长块长度，让长块的通信/计算时间与短块的计算/通信时间匹配。

### 计算逻辑

**计算Bound** (shortTileAtBack = true):
```
targetTime = MatmulTime(shortTileLen, rankTileNum)
longTileLen = InverseCommTime(targetTime)
```
目的: 让长块的通信时间 = 短块的计算时间

**通信Bound** (shortTileAtBack = false):
```
targetTime = CommTime(shortTileLen)
longTileLen = InverseMatmulTime(targetTime, rankTileNum)
```
目的: 让长块的计算时间 = 短块的通信时间

### 配平原理
```
计算Bound: [长块MM]→[长块Comm] ... [短块MM]→[短块Comm]
                     ↑ 长块Comm时间应 与 短块MM时间
                     让二者相等实现流水线重叠

通信Bound: [短块MM]→[短块Comm] ... [长块MM]→[长块Comm]
                     ↑ 短块Comm时间   与 长块MM时间
                     让二者相等实现流水线重叠
```

### 调整
如果切分轮次过多（≥4），会加倍 longTileLen 以减少轮次:
```
if (mValue - shortTileLen) / longTileLen >= COMM_EXPANSION_TILENUM {
    longTileLen *= 2
    minTileLen *= 2
}
```

## 步骤4: adjustLongShortTileLen()
### 功能
1. 对齐调整（离散/连续）
2. 处理长短块相等的情况
3. 约束检查

### 对齐方式
| 算子 | 方法 | 说明 |
|------|------|------|
| AllGather | FitTileLengthDiscrete | 离散对齐，短块在后 |
| ReduceScatter | FitTileLengthDiscrete | 离散对齐，短块在后 |
| AllReduce | FitTileLengthContinuous | 连续对齐，短块在前/后 |

### FitTileLengthDiscrete 流程
1. **GenerateInitialPartition**: 生成初始切分
   - 对齐 longTileLen
   - 计算长块个数
   - 计算总轮次

2. **处理剩余长度**: 
   - 计算剩余长度
   - 决定是否重新均匀切分
   - 决定是否增加长块个数

3. **约束检查**:
   - 检查 totalTileCnt ≤ maxTileCnt
   - 超过则调整

4. **对齐调整**:
   - AlignTileLarge 或 AlignTileSmall
   - 确保满足对齐要求

5. **归一化**:
   - 如果 longTileLen == shortTileLen:
     - numShortTile = 0
     - numLongTile++
     - shortTileLen = 0

### FitTileLengthContinuous 流程
1. **RedistributeTile**: 重新分配剩余长度
2. **SmallFrontTileCheck**: 检查并调整前端小块
3. **MaxTileCntUniform**: 轮次约束归一化
4. **LargeBackTileCheck**: 检查并调整后端大块
5. **CommBoundShortAlign**: 通信bound时的短块对齐
6. **归一化**: 同 Discrete

### 关键参数
| 参数 | 值 | 说明 |
|------|------|------|
| maxTileCnt | 16 | 最大轮次，受FFTS队列限制 |
| backTileRatio | 0.75 | 计算长块个数时的比例 |
| baseM | 256 | 切分对齐单位 |
| LARGE_NK_BAR_BASE | 32 | N×K阈值 |
