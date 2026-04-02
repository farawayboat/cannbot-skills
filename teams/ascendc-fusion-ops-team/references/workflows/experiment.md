# 实验评测流程（Experiment Framework）

基于里程碑评分的算子生成质量评测框架，替代已废弃的超级迭代系统。

### 核心概念

- **实验清单**（experiment.json）：定义待评测的算子列表、测试矩阵、评分标准
- **里程碑评分**（M0-M6，满分 100）：spec → design → code → compile → precision → perf
- **端到端流程**：snapshot 原始代码 → AI 生成版本 → 编译/精度/性能多维评测

### 评分体系

| 里程碑 | 分值 | 条件 |
|--------|------|------|
| M0_spec | 5 | post_spec 门禁通过 |
| M1_design | 5 | post_design 门禁通过 |
| M2_code | 10 | post_implement 门禁通过 |
| M3_compile | 20 | post_compile 门禁通过，kernel .o 存在 |
| M4_precision | 35 | 所有测试用例 cos_sim ≥ 0.999 |
| M5_perf_ok | 15 | 平均 cycle ratio < 1.50x（vs 原始） |
| M6_perf_good | 10 | 平均 cycle ratio < 1.05x（vs 原始） |

### 命令参考

```bash
# 完整实验：生成 + 评测 + 报告
python -m scripts.experiment run scripts/experiment/experiment.json

# 仅评测（跳过生成，使用已有代码）
python -m scripts.experiment eval scripts/experiment/experiment.json [--op NAME]

# 重新生成汇总报告
python -m scripts.experiment report scripts/experiment/experiment.json

# 查看实验进度
python -m scripts.experiment status scripts/experiment/experiment.json
```

### 实验清单格式

```json
{
  "experiment_id": "simple5_v1",
  "description": "5 个 complexity-0 一元 elementwise 算子",
  "backend": "glm",
  "cann": "$ASCEND_HOME_PATH",
  "target_soc": "ascend950",
  "operators": [
    {"op_name": "rsqrt", "repo": "ops-math", "category": "math", "pattern": "elementwise", "complexity": 0, "kernel_mode": "regbase"}
  ],
  "test_matrix": {"shapes": [[1,256],[4,1024]], "dtypes": ["fp16","fp32"]},
  "scoring": {"milestones": {...}, "max_score": 100},
  "thresholds": {"experiment_pass": 60, "operator_pass": 40, "target_avg_score": 75}
}
```

### 产出

- 每算子报告：`output/<op_name>/experiment_report.json`（含分数、各里程碑通过状态）
- 实验汇总：`output/<experiment_id>/summary.json`（含平均分、通过率）
