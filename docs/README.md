# cann-bench-report

内部存放快速测评数据集和评测报告的仓库

## 快速评测数据集
为方便各工作流快速测评，从全量数据集中抽出部分算子作为快速评测验证数据集

| 算子 | Level | 核心范式 | 热点路径价值 |
|------|-------|----------|-------------|
| SwiGLU | L1 | 门控激活(P2) | LLaMA/DeepSeek FFN |
| ForeachAddcdivScalar | L1 | TensorList 批量调度(P3) | 优化器基元 / 批量 kernel 发射 |
| RmsNorm | L2 | 简单归约→归一化(P4) | LLM pre-norm |
| Softmax | L2 | 复杂归约→归一化(P5) | 所有 Transformer attention |
| ApplyRotaryPosEmb | L2 | 旋转位置编码(P6) | RoPE 推理路径 |
| Cummin | L2 | 前缀扫描归约(P24) | 顺序依赖链独特范式 |
| Scatter | L2 | 随机索引写(P10) | 写端随机访存 |
| Gather | L2 | 随机索引读(P9) | 读端随机访存 |
| GroupedMatmul | L3 | 批量 float Cube 核调度(P11) | MoE dispatch |
| QuantMatmul | L3 | INT8 Cube 核 + 输出反量化(P28) | INT8 量化推理核心 |
| DequantSwigluQuant | L3 | 反量化→激活→量化融合(P12) | MoE 量化推理出口 |
| AddRmsNormDynamicQuant | L3 | Add+Norm+Quant 三域融合(P13) | DeepSeek-V3 decode |
| TopK | L3 | 排序+TopK 选择(P14) | MoE gating + sampling |
| Transpose | L3 | 跨步数据搬运(P15) | 访存重排基线 |
| MlaProlog | L4 | 9-input 多步前处理编排(P35a) | DeepSeek-V3 decode 前处理 |
| MLA | L4 | KV 低秩解压+注意力计算(P35) | DeepSeek-V2/V3 核心注意力 |


## 评测报告存放目录结构

| 目录 | 子目录 | 负责人 |
|------|--------|--------|
| workflow_results | CAKE | 高雪健 / 杜斌 | 
| workflow_results | direct_invoke | 金炯 |
| workflow_results | direct_invoke_flash | 张子杰 |
| workflow_results | SIMT | 管宏伟 / 上官秦南 |