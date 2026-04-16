# MatMul Tiling 实现框架

本文描述 matmul tiling 的泛化实现框架，重点是策略的组织形式和执行流程。具体类名、结构体字段由工程框架决定，不做绑定。

## 执行流程

```
ComputeTiling(m, n, k, dtype, transA, transB) → TilingData
  ├── 1. InitPlatformInfo()  — 通过平台接口获取硬件参数（含 fallback，见 constraints.md）
  ├── 2. InitShapeArgs()     — 输入预处理（CeilAlign 到 CUBE_UNIT、推导转置标志等）
  ├── 3. SelectStrategy()    — 按优先级遍历注册策略，选择适用策略
  └── 4. Strategy.Execute()  — 选定策略执行 tiling 计算：
          ├── SetDefaults()          — 设置芯片默认 baseM/baseN/baseK
          ├── SearchBaseBlock()      — (baseM, baseN, baseK) 搜索 + 双缓冲决策
          ├── CalcTailBalance()      — 尾轮负载均衡
          └── CalcL1Tiling()         — kL1 / stepK 计算
```

## 策略工厂模式

策略按优先级注册到统一的工厂中。输入 shape 后按优先级从高到低遍历，命中第一个适用策略后执行计算。

```
StrategyFactory (单例)
  ├── Register(priority, strategyCreator)    // 数值越小优先级越高
  ├── ComputeTiling(m, n, k, ...) → TilingData
  │     for strategy in sortedByPriority:
  │         if strategy.IsCapable(args):
  │             return strategy.Execute(args)
  └── 策略列表：
        ├── [priority=10]  SpecializedStrategy   // 特定 shape 优化
        ├── [priority=50]  AdvancedStrategy       // 进阶策略
        └── [priority=100] BasicStrategy          // 保底策略（见 algorithms.md）
```

Basic 策略 priority 最低，保证任何合法输入都有 tiling data 返回。

## 策略接口

每个策略需实现以下接口：

| 接口 | 职责 |
|------|------|
| `IsCapable(args)` | 判断本策略是否适用于当前输入（shape/dtype/转置等） |
| `Execute(args)` | 执行 tiling 计算，返回策略推导结果 |

Basic 策略的 `IsCapable` 始终返回 true。

## 输入与输出

### 输入

| 分类 | 参数 |
|------|------|
| Shape | m, n, k（原始值，预处理后得到 mAligned/nAligned/kAligned） |
| 数据类型 | aDtype, bDtype（决定 dtypeSize） |
| 转置标志 | isATrans, isBTrans |
| 硬件参数 | aicNum, l1Size, l0aSize, l0bSize, l0cSize, ubSize（平台接口获取） |
| 性能参数 | hbmBW, l2BW, coreFreq, singleCorePowerCoeff（可配置，见 constraints.md） |

### 输出

策略推导结果（由算法步骤 1-6 确定，具体序列化为什么结构体由工程框架决定）：

| 推导结果 | 含义 | 确定步骤 |
|---------|------|---------|
| baseM, baseN | L0 层 M/N 基本块大小 | 步骤 2 |
| baseK | L0 层 K 基本块大小 | 步骤 3 |
| kL1 | L1 层 K 切分大小（= baseK * stepK） | 步骤 4 |
| mL1, nL1 | L1 层 M/N 切分大小（Basic 策略 = baseM, baseN） | 步骤 6 |
| usedCoreNum | 实际使用核数 | 步骤 6 |
| tailMCnt, tailNCnt | 尾轮每核合并块数 | 步骤 5 |
| dbL0C | L0C 双缓冲标记 | 步骤 6 |
| ubDB | UB 双缓冲标记 | 步骤 6 |

> TilingData 结构体的具体字段命名和布局由工程框架决定，可根据上述推导结果自动生成。策略只负责计算这些值，不关心序列化格式。
