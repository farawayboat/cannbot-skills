# Convolution 卷积类 Tiling 建模

> 当前为占位文档，内容待补充。

## 适用算子

Conv2D, DepthwiseConv

## 待补充内容

- 多核切分策略（沿 Batch / H_out 维度切分）
- Im2Col 转换后按 MatMul 处理的可选路径
- Buffer 规划（输入 feature map 窗口 / 权重 / 输出）
- 分支覆盖

---

> 当前返回：「Convolution Tiling 建模暂未收录。」
