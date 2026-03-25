# White-box Pytest Test Generation Workflow

## 流程全景

```
Step 1  用户输入算子路径、平台、覆盖档位、输出目录
           │
Step 2  子 agent 并行分析源码（A: tiling, B: kernel, C: 接口, D: 网络 shape）
           ├─→ dimensions.json    （维度定义 + constraints + low_configs）
           └─→ test_design.md     （人可读设计文档）
           │
        ──── 如有未确认项，向用户提问（一次性问完）────
           │
Step 3  test-design-checker 子 agent 交叉验证
           └─→ verification_report.json
           │    fail → 回 Step 2 修正，最多 3 轮
           │
        ──── 向用户展示 test_design.md 摘要，确认后继续 ────
           │
Step 4  run.py 调用 enumerator（消费 dimensions + constraints + low_configs）
           └─→ params.json
           │
Step 5  result-checker 子 agent 审查 params.json
           └─→ review_report.json
           │    fail → 回 Step 2 或 Step 4 修正
           │
Step 6  主 Claude 生成 pytest（验证 py_compile + collect-only）
           └─→ test_{op_name}.py
```

---

## Step 1：输入收集

从用户消息中提取以下信息。缺失项**主动询问**（一次性问完）：

- **算子源码路径**（必选）
- **目标平台**（默认 ascend950）
- **覆盖档位**（默认 medium）
- **输出目录**（默认 `./whitebox_result/{op_name}/`）

确认平台后声明：

> "目标平台 ascend950，将使用 64 核 (AIV)、240KB UB。结果输出到 ./whitebox_result/{op_name}/。如需修改请告知。"

```
IF 用户消息中包含算子路径 + 平台 + 档位:
    直接进入 Step 2
ELSE:
    询问缺失项（一次性问完）
    等用户回复后再进入 Step 2
```

---

## Step 2：并行分析源码

**执行方式**：派子 agent 并行，每个 agent 读一类源码文件，返回结构化分析结果。

- Agent A：读 tiling 代码 → 阈值、分支、key 编码、分核/UB/指令轴映射
- Agent B：读 kernel 代码 → 内部分支、dtype 处理、quantIsOne 等派生分支
- Agent C：读 torch 接口或 _def → dtype 组合、属性、shape 规则
- Agent D：用 WebSearch 搜索该算子常见网络 shape → low_configs。搜不到则由主 Claude 推断

**主 Claude 合并后输出**：`dimensions.json` + `test_design.md`

**如果分析中有未确认项**，在这一步向用户提问（准备好所有问题一次性问完）：

> "源码分析完成，生成了 {N} 个测试 group，预估 ~{M} 组参数。
>
> 以下问题需要您确认：
> 1. {问题}——建议：{处理方式}
> 2. {问题}——建议：{处理方式}
>
> 请逐条回复，或回复'全部忽略'继续。"

用户回复后调整 dimensions.json，然后进入 Step 3。

参考提示词：`references/prompts/code-analyzer.md`

---

## Step 3：交叉验证

**执行方式**：派 1 个独立子 agent（不复用 Step 2 的 agent，确保独立视角）。

输入：dimensions.json + test_design.md + 源码路径
输出：`verification_report.json`

**处理验证结果**：
1. **fail 项**：必须修正，回 Step 2 重新分析，最多 3 轮
2. **warn 项**：逐条判断是否需要修正，将结论写入 test_design.md 的"验证结论"节
3. **pass 项**：无需处理

验证通过后，向用户展示 test_design.md 摘要，确认后进入 Step 4。

参考提示词：`references/prompts/test-design-checker.md`

---

## Step 4：枚举参数组合

**执行方式**：主 Claude 直接调用 Bash 运行脚本。

```bash
python scripts/run.py \
  --dimensions <output_dir>/dimensions.json \
  --output_dir <output_dir>/ \
  --coverage medium --seed 42
```

引擎读取 dimensions + constraints + low_configs，展开后自动过滤不合法组合。

输出：`params.json`

---

## Step 5：审查参数组合

**执行方式**：派 1 个独立子 agent。

输入：params.json + dimensions.json + 源码路径
输出：`review_report.json`

检查：约束合规性、覆盖完整性、low_configs 包含、源码交叉验证。

fail 时检查 constraints 是否遗漏，回 Step 2 或 Step 4 修正。

参考提示词：`references/prompts/result-checker.md`

---

## Step 6：生成 pytest

**执行方式**：主 Claude 直接执行（需要完整上下文来写代码）。

输入：params.json + reference 实现 + 接口信息
输出：`test_{op_name}.py`

生成后验证：
1. `python -m py_compile test_{op_name}.py` — 语法检查
2. `pytest --collect-only test_{op_name}.py` — 收集检查（区分语法错误 vs 环境缺依赖）

参考提示词：`references/prompts/pytest-generator.md`

---

## 最终产物

```
whitebox_result/{op_name}/
├── dimensions.json          # Step 2
├── test_design.md           # Step 2 + Step 3 验证结论
├── verification_report.json # Step 3
├── params.json              # Step 4
├── review_report.json       # Step 5
└── test_{op_name}.py        # Step 6
```

## 参考提示词索引

| Step | 提示词 | 执行方式 |
|------|--------|---------|
| 2 | `references/prompts/code-analyzer.md` | 子 agent 并行 |
| 3 | `references/prompts/test-design-checker.md` | 独立子 agent |
| 5 | `references/prompts/result-checker.md` | 独立子 agent |
| 6 | `references/prompts/pytest-generator.md` | 主 Claude |
