# cann-recipes-infer — NPU 推理优化

cann-recipes-infer 是基于 CANN 平台的 LLM/多模态模型离线推理优化样例库，面向昇腾 Atlas A2/A3 硬件。支持 TP/EP/DP 并行策略组合，提供 `ge_graph` 和 `eager` 两种执行模式。核心特性包括多流并行、融合算子、FBCache/TeaCache 等加速算法、W8A8/W4A16/W8A8C8 量化等。

---

## 代码库结构

```
executor/       # 执行器框架：ModelRunner、模型加载、推理脚本
models/         # 各模型实现（modeling_*.py, runner_*.py, config/）
module/         # 共享基础模块：Linear、MoE GMM、量化、序列并行
ops/            # 自定义算子：AscendC、PyPTO、TileLang
accelerator/    # 加速组件
docs/           # 设计文档、模型文档
dataset/        # 数据集和默认 prompt
contrib/        # 社区贡献模型
scripts/        # 工具脚本
```

---

## 优化技术选择指南

| 场景 | 推荐技术 | 配置参数 |
|-----|---------|---------|
| 高吞吐 Decode | 大 EP + 量化 | moe_tp_size=1, embed_tp_size=world_size |
| 低时延 Prefill | 大 TP + 多流 | attn_tp_size=dense_tp_size=world_size/2 |
| 超长序列（256K+） | SP + KVP | `dataset: "LongBench"`, kvp_size>1 |
| 显存受限 | 量化 + MoE Chunk | `quant_mode: "W8A8"`, `moe_chunk_max_len: 1024` |
| MoE 负载不均 | Perfect EPLB | `perfect_eplb: True` |

---

## 参考模型速查

| 模型特性 | 参考模型 |
|---------|---------|
| 大语言模型（普通） | deepseek-r1, gpt-oss |
| MoE 架构 | deepseek-v3.2-exp, qwen3-moe |
| 长序列（256K+） | kimi-k2-thinking, longcat-flash |
| 视频生成 | hunyuan-video, wan2.2-i2v |
| 图像生成 | hunyuan-image-3.0 |

---

## 常用命令

```bash
# 环境设置
source /usr/local/Ascend/ascend-toolkit/latest/bin/setenv.bash
pip3 install -r models/{model_name}/requirements.txt

# 推理执行
cd models/{model_name} && bash infer.sh

# 权重转换
bash utils/weight_convert.sh --input_fp8_hf_path /path/to/origin \
    --output_hf_path /path/to/output --quant_mode w8a8

# 性能分析：YAML 中设 enable_profiler: True，结果在 prof/ 目录

# CI 测试
bash executor/scripts/test_all_case.sh
```

---

## Skill 路由

| 场景 | Skill |
|------|-------|
| 端到端模型优化 | model-infer-optimize（编排入口） |
| KVCache 静态化 / FA 替换 | model-infer-kvcache |
| 融合算子分析与替换 | model-infer-fusion |
| 图模式适配 | model-infer-graph-mode |
| KVCache/FA 精度问题 | model-infer-kvcache-debug |
| 并行策略分析 | model-infer-parallel-analysis |
| 并行策略实施 | model-infer-parallel-impl |
| 多流并行优化 | model-infer-multi-stream |
| 权重预取 | model-infer-prefetch |
| SuperKernel | model-infer-superkernel |

---

## 行为约束

- **先理解再行动**：分析或修改模型代码前，先读懂当前实现和模型架构，参考对应 skill 的分析流程，不要基于猜测行动
- **失败时回到 skill**：修复失败后不盲目重试，重新读取对应 skill 的排查流程，按步骤定位根因再动手
- **调用而非重建**：需要 skill 覆盖的工作流，调用对应 skill 按步骤执行，不要凭记忆重建步骤
- **及时持久化**：长任务中关键结论、设计决策、调试发现要及时写入文件（如 progress.md），上下文压缩会丢失未保存的信息

---

## 注意事项

- **LICENSE**：新增模型请确保 LICENSE 合规，建议 Apache 2.0 或 MIT
- **代码规范**：提交前执行 `pre-commit run --all-files`
- **OOM 缓解**：减 batch_size → enable_prefill_multi_cycle → moe_chunk_max_len（MoE）→ kvp_size（长序列）→ 换更高压缩量化
