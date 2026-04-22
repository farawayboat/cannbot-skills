# Static Checklist

## 目标

在 profiling 前先做代码静态预判，减少无效试错。

## 必查项

- 算子类型：逐元素、归约、归一化、融合多阶段
- `blockDim` 与核心使用策略
- `tilingData` 体积、字段数量、类型布局
- UB 预算是否完整
- `TPipe / TQue / TBuf` 使用方式
- load/store 粒度与对齐
- cast 链条是否冗余
- 归约是否使用专用 Reduce API
- barrier / sync 是否过多
- 热循环中的地址计算是否沉重

## 高风险模式

- 标量化归约
- 循环内大量小块搬运
- 重复地址重算
- barrier 过多
- 冗余 cast
- `tilingData` 过大
- 小任务满核执行
- 默认把所有问题都归因到 tiling

## 静态检查结果格式

每个风险点都记录：

- `代码位置`
- `风险类型`
- `为什么可疑`
- `需要什么 profiling 信号验证`

## 不建议做

- 不要在静态检查前直接开始 patch
- 不要把“代码复杂”当成瓶颈证据
- 不要跳过 UB 预算和 buffer 策略检查
