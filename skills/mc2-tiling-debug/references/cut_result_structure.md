# CutResult 结构体详解

CutResult 是MC2算子tiling的核心输出结构，定义在 `mc2/common/op_host/op_tiling/formulaic_tiling_datatype.h`

## 结构体定义

```
struct CutResult {
    bool shortTileAtBack;      // 短块位置标记
    uint64_t totalTileCnt;     // 总切分轮次
    uint64_t numLongTile;      // 长块个数
    uint64_t numShortTile;     // 短块个数
    uint64_t longTileLen;      // 长块长度
    uint64_t shortTileLen;     // 短块长度
};
```

## 字段详解

### shortTileAtBack
| 属性 | 说明 |
|------|------|
| 类型 | bool |
| 含义 | 短块是否后置。决定流水线中短块的执行顺序 |
| true | 短块在后。表示**计算Bound**（matmul耗时 > 通信耗时） |
| false | 短块在前。表示**通信Bound**（通信耗时 > matmul耗时） |
| 来源 | `EstimateMMCommTime()` 中比较 totalMatmulTime vs totalTpTime |
| 影响 | 影响流水线重叠效率 |

**判定逻辑**:
- AllGatherMatmul: 默认true
- MatmulAllReduce/MatmulReduceScatter: 动态比较 `totalMatmulTime >= totalTpTime` 时为true

### totalTileCnt
| 属性 | 说明 |
|------|------|
| 类型 | uint64_t |
| 含义 | 总切分轮次数 = numLongTile + numShortTile |
| 约束 | ≤ MAX_TILE_CNT (16)，受FFTS队列限制 |
| 来源 | 由切分逻辑计算 |

### numLongTile
| 属性 | 说明 |
|------|------|
| 类型 | uint64_t |
| 含义 | 长块的个数 |
| 约束 | ≥ 1 |
| 计算公式 | `(totalLen - shortTileLen × numShortTile) / longTileLen` 向下取整 |

### numShortTile
| 属性 | 说明 |
|------|------|
| 类型 | uint64_t |
| 含义 | 短块（尾块）的个数 |
| 取值 | 通常为0或1。为0表示均匀切分（无尾块） |
| 归零条件 | 当 shortTileLen == longTileLen 时归0，同时 numLongTile++ |

### longTileLen
| 属性 | 说明 |
|------|------|
| 类型 | uint64_t |
| 含义 | 长块沿M轴的长度（元素数） |
| 约束 | 对齐到 baseM（SOC950上为256） |
| 约束 | ≥ shortTileLen |
| 约束 | ≤ totalLen |
| 来源 | 由性能配平计算得到 |
| 计算逻辑 | 见 [tiling_algorithm.md](tiling_algorithm.md) |

### shortTileLen
| 属性 | 说明 |
|------|------|
| 类型 | uint64_t |
| 含义 | 短块沿M轴的长度（元素数） |
| 约束 | 可能为0（无短块时）或对齐到 baseM |
| 取值 | totalLen - numLongTile × longTileLen（剩余长度） |

## 关键约束关系
```
M = numLongTile × longTileLen + numShortTile × shortTileLen
totalTileCnt = numLongTile + numShortTile
totalTileCnt ≤ 16
longTileLen ≥ shortTileLen
longTileLen 对齐到 baseM (SOC950上为256)
```

## CutResult → RCSTiling 映射
在 `DoSplitMTiling()` 中将 CutResult 映射到 RCSTiling：

### shortTileAtBack = true (计算Bound)
| CutResult字段 | RCSTiling字段 | 说明 |
|---------------|---------------|------|
| numLongTile | tileCnt | 长块作为主块 |
| numShortTile | tailCnt | 短块作为尾块 |
| longTileLen | tileMValue | 主块M值，传入matmul tiling |
| shortTileLen | tailMValue | 尾块M值，传入matmul tiling |
| shortTileLen | tailM | RCSTiling.tailM |

执行顺序: 先执行 tileCnt 个长块，再执行 tailCnt 个短块

### shortTileAtBack = false (通信Bound)
| CutResult字段 | RCSTiling字段 | 说明 |
|---------------|---------------|------|
| numShortTile | tileCnt | 短块作为主块（此时通常为1） |
| numLongTile | tailCnt | 长块作为尾块 |
| shortTileLen | tileMValue | 短块M值，传入matmul tiling |
| longTileLen | tailMValue | 长块M值，传入matmul tiling |

执行顺序: 先执行 tileCnt 个短块，再执行 tailCnt 个长块

## 流水线行为

### 计算Bound (shortTileAtBack=true)
```
[长块MM]→[长块Comm]  [长块MM]→[长块Comm]  ...  [短块MM]→[短块Comm]
  ↑通信计算重叠      ↑通信计算重叠          ↑最后一块
```

### 通信Bound (shortTileAtBack=false)
```
[短块MM]→[短块Comm]  [长块MM]→[长块Comm]  ...  [长块MM]→[长块Comm]
  ↑最先执行        ↑通信计算重叠          ↑通信计算重叠
```

## 调试要点
1. **检查totalTileCnt**: 过大（>8）可能导致流水线效率下降
2. **检查longTileLen/shortTileLen比值**: 差异过大说明切分不均
3. **检查shortTileAtBack**: 与预期不符可能导致流水线方向错误
4. **检查shortTileLen**: 过小（<baseM）可能导致对齐问题
