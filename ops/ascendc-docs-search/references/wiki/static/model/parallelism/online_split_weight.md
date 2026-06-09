---
title: 权重在线切分
ID: wiki_static_model_parallelism_online_split_weight
tags: [weight-split, column-parallel, row-parallel, vocab-parallel, moe-gmm]
sources: ["raw/static/model/cann-recipes-infer/docs/common/online_split_weight_guide.md"]
created: 2026-06-03
updated: 2026-06-03
---

# 权重在线切分

权重在线切分是指模型加载时，系统自动将权重值分发到各 Device，无需预先离线处理，避免额外磁盘存储开销，提升调试效率并降低磁盘空间占用。cann-recipes-infer 仓提供了权重在线切分功能的代码实现。

## 切分流程总览

模型初始化及权重加载流程：每个相关模块加载权重时需获取当前 device 的权重切片位置。涉及权重切分的 Linear、MoEGMM 等类在量化与非量化场景中的继承与调用关系由 `module/Linear.py` 和 `module/fuse_moe_gmm.py` 定义。

## Linear 类替换

矩阵乘公式：Y = XW + B，其中 X shape (M, K)，W shape (K, N)，Y shape (M, N)。根据不同切分策略替换模型脚本中的 Linear 类：

| 类名 | 切分策略 | 说明 |
|------|---------|------|
| ReplicatedLinear | 不切分 | 不涉及 TP 切分的 Linear 模块 |
| ColumnParallelLinear | N 轴切分 | TP 切分时切权重 N 轴 |
| MergedColumnParallelLinear | N 轴切分+合并 | 多权重与同一 input_activations 做矩阵乘且切 N 轴，先 slice 再 concat（如 DeepSeek dense MLP 的 up/gate 权重） |
| RowParallelLinear | K 轴切分 | TP 切分时切权重 K 轴 |
| VocabParallelEmbedding | vocab 切分 | VocabEmbedding 对 vocab size 做切分 |

## MoEGMM 类替换

若模型涉及 MoE 模块，需替换为 `module/fuse_moe_gmm.py` 中的 `FusedMoEGMM` 类，当前支持纯 TP 或纯 EP 切分。

## 修改 modeling 文件

在模型类中增加 `load_weights(self, weights: Iterable[Tuple[str, torch.Tensor]])` 函数：

1. 遍历权重文件所有权重
2. 将权重 name 层级与模型 param 层级匹配
3. 匹配成功后调用模块的 `weight_loader()` 加载权重
4. 若模块未定义 `weight_loader()`，则调用 `default_weight_loader()`

部分权重需特殊处理或额外传参时（如 MergedColumnParallelLinear），可通过定义 map 方式在函数中匹配并处理。

## 适配 _process_weight_after_loading()

基类 modelrunner 通过遍历子模块调用 `process_weights_after_loading()` 方法，默认对所有 Linear 及 GroupedMatmul 权重做转置并转 NZ 格式。

若部分特殊 Linear 权重不需要转置或转 NZ，需重写 `_process_weight_after_loading()` 修改对应子模块的传参。量化场景下需改变 scale 或 smooth scale 数据类型时，给 `scales_dtype` 传 dict，格式为 `{"scale名称": "target数据类型"}`。

## 配置 YAML

在对应 YAML 配置文件的 model_config 中设置：

```yaml
enable_online_split_weight: True
```

## 参考文档

- [权重在线切分适配指导（原始文档）](raw/static/model/cann-recipes-infer/docs/common/online_split_weight_guide.md)
- 相关框架页面：[[wiki/static/model/modules/linear_parallel.md]]（ColumnParallelLinear / RowParallelLinear 实现）
- 相关框架页面：[[wiki/static/model/modules/fuse_moe_gmm.md]]（FusedMoEGMM 实现）
- 相关框架页面：[[wiki/static/model/framework/modelrunner.md]]（modelrunner 基类权重加载流程）