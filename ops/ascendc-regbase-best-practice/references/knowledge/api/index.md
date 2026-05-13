# RegBase API 索引

该子树是 RegBase 直接调用工作流的 API 权威入口。需要确认 API 能否用于 RegBase、VF 边界如何划分、同步如何选择或运行时护栏如何设置时，先读这里。

## 使用规则

- 先用本索引选择最小 API 文档集合。
- API 名、模板参数、枚举名和代码签名必须保持与源码/SDK 一致，不要翻译。
- 如果一个问题读 5 篇叶子文档仍无法关闭，应拆成 API、数据流、精度或同步子问题。

## API 文档表

| 文档 | 用途 | 何时阅读 | 不适用场景 | 关键词 |
|---|---|---|---|---|
| [RegBase API 参考](./regbase_api_reference.md) | 给出 RegBase 核心 API 家族和 VF 函数边界 | 需要确认 `RegTensor`、`MaskReg`、`LoadDist`、`StoreDist` 的基本语义 | 只做 Host tiling 设计 | API、VF、寄存器 |
| [RegBase API 白名单](./regbase_api_whitelist.md) | 提供可优先采用的 API 家族和验证要求 | 设计或审查需要确认 API 是否来自可信集合 | 只比较算法数学公式 | 白名单、API、header |
| [RegBase API 同步](./regbase_api_sync.md) | 按层区分队列交接、VF 有效通道控制、事件标志、barrier 和跨核同步 | 问题涉及同步、overlap 或 stage 交接 | 纯精度问题 | 同步、队列、flag |
| [DataCopy 最佳实践](./datacopy_best_practices.md) | 对比兼容 `DataCopy` 路径与 RegBase 默认数据流 | 需要描述 GM/UB 搬运、fallback 或兼容路径 | 纯 VF 算术选择 | DataCopy、GM、UB |
| [Pipeline 与 Buffer](./pipeline_and_buffer.md) | 解释 queue/buffer 作为兼容材料时如何与 RegBase 主路径对齐 | 对比 `TQue` / `TBuf` fallback 语义 | 默认 RegBase VF 内核语义 | 流水、buffer |
| [算术与归约](./arithmetic_and_reduce.md) | 选择算术、比较、broadcast、reduce API 家族 | 数学已定但 helper 家族不清楚 | 纯构建问题 | 算术、归约 |
| [精度与运行时](./precision_and_runtime.md) | 合并 cast、精度和 Host launch 护栏 | 精度和运行时顺序需要一起考虑 | 单个 API 拼写检查 | 精度、运行时 |

## 常见路径

- 需要 API 可用性、VF 函数边界和签名提醒：[[regbase_api_whitelist]] 与 [[regbase_api_reference]]。
- 需要 copy 和 fallback 兼容说明：[[datacopy_best_practices]]。
- 需要 buffering 和兼容说明：[[pipeline_and_buffer]] 与 [[regbase_api_sync]]。
- 需要 scalar、broadcast、reduce、compare 约束：[[arithmetic_and_reduce]]。
- 需要精度、Host init 和运行时护栏：[[precision_and_runtime]]。

## 相关文档

- [[../regbase_development_guide]]
- [[../patterns/index]]
- [[../pitfalls/index]]
