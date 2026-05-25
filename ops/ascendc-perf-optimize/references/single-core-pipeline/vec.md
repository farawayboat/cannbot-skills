# Vec Bound 优化策略

## 判定条件

- Vector 单元利用率高
- Vector 指令占据主要执行时间
- MTE2 和 Cube 单元相对空闲

## 仿真图分析要点

- 识别 Vector 指令密集区
- 检查 Vector 指令间的数据依赖性，寻找可并行执行的机会

---

## 策略 1：RegBase

| 操作 | 说明 |
|------|------|
| 数据布局调整为 RegBase 友好 | 连续读取、对齐访问 |
| 使用 RegBase 加载指令 | 减少地址计算开销 |
| 减少 vload/vstore 次数 | RegBase 大粒度搬移优势 |

## 策略 2：Vec 算子融合

| 操作 | 说明 |
|------|------|
| 识别可融合的相邻 Vector 操作 | 消除中间搬移和暂存 |
| 链式 Vector 操作合并 | Mul+Add → MulAdd, 多个激活函数链式处理 |
| 减少中间结果写回 UB | 融合后在寄存器内完成传递 |

## Tiling 修正建议

- 调整 UB 布局以支持更高效的 RegBase 访问模式
- 调整 tile 粒度匹配 Vector 融合窗口
