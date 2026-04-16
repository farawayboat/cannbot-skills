# computation-stream-modeling

该目录收集各个算子理论建模的参考文档。理论建模需要针对"输入用例"输出一套"kernel 计算流程"以及"kernel 计算流程中的 TilingData 字段"。由 `ascendc-perf-modeling-expert` 专家在理论建模阶段加载。

## 建模方式

支持两种建模方式：

### 方式一：确定性 Tiling 思路驱动

提供一个确定性的 Tiling 思路，用其生成具体用例的计算流程和流程中的 TilingData 字段。

适用于已有成熟 Tiling 策略的算子，将策略编码为生成器脚本，输入 Shape 等参数即可得到完整的计算流程与 TilingData。

### 方式二：优化目标 + 探索框架驱动

提供一个优化目标、一个优化路径、一些探索限制，让模型自动推导出具体用例的计算流程和流程中的 TilingData 字段。

适用于策略空间较大、需要模型参与搜索与推理的算子。

## 目录结构

不同算子的理论建模过程放到 `reference/` 目录下，按具体算子名称收入：

```
computation-stream-modeling/
├── README.md              ← 本文件
├── SKILL.md               ← Skill 定义与工作流程
├── reference/
│   └── <op_id>/           ← 每个算子一个子目录
│       └── modeling_reference.md  ← 理论建模五要素权威入口
└── scripts/
    └── <op_id>/           ← 每个算子的生成器脚本
        └── tiling_gen.py
```

## 已支持算子

| `op_id` | 建模方式 | 说明 |
|---------|---------|------|
| `matmul_mxfp4` | 方式一（确定性 Tiling 思路） | [reference/matmul_mxfp4/modeling_reference.md](reference/matmul_mxfp4/modeling_reference.md) |

## 扩展新算子

1. 创建 `reference/<op_id>/` 目录
2. 编写 `modeling_reference.md`，包含五要素
3. 放入可复现的生成器代码到 `scripts/<op_id>/`（如有）
4. 更新本 README 和 SKILL.md 的支持列表
