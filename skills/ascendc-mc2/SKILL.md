---
name: ascendc-mc2
description: 昇腾NPU上MC2融合算子编译安装与测试技能。自动探测CANN环境，执行mc2算子编译（build.sh --pkg）、安装、环境配置、mc2_test测试（精度/性能），默认针对Ascend 950。触发：编译mc2算子、安装算子包、部署算子、运行算子测试。仅处理mc2目录，不涉及examples/experimental。
---

# ops-transformer mc2 算子编译安装与测试

本技能负责 ops-transformer 项目中 mc2 类算子的编译、安装和测试。

mc2 是标准算子类别，编译时不需要 `--experimental` 标志。

默认目标设备为 **Ascend 950**（ascend950）。

**本技能仅处理 mc2 目录下的算子，不涉及 examples、experimental 目录。**

## ⛔️ 强制执行规则

> **每个步骤必须通过 Task 工具调度 subagent 执行，主 Agent 禁止直接执行 bash 命令。**

1. **必须**使用 Task 工具，`subagent_type="general"`，将每步的具体操作委托给 subagent
2. **必须**按步骤顺序执行：步骤1 → 步骤2 → 步骤3，上一步完成后再执行下一步
3. **必须**将前一步的输出（如环境探测 JSON）作为参数传递给下一步的 subagent
4. **禁止**主 Agent 直接运行 bash 命令（如 `bash build.sh`、`python mc2_test.py`）
5. **禁止**跳过任何步骤

### 主 Agent 自检表

每执行一步前，主 Agent 必须确认：

- [ ] 我准备使用 Task 工具调度 general Agent（不是自己直接执行命令）
- [ ] 我已经将前一步的输出注入到当前步骤的 prompt 中
- [ ] 我的 prompt 中包含完整的 subagent 指令（不是简单一句话）

## mc2 目录下的算子列表

```
mc2/
├── all_gather_matmul/
├── all_gather_matmul_v2/
├── allto_all_all_gather_batch_mat_mul/
├── allto_all_matmul/
├── allto_allv_grouped_mat_mul/
├── allto_allv_quant_grouped_mat_mul/
├── attention_to_ffn/
├── batch_mat_mul_reduce_scatter_allto_all/
├── distribute_barrier/
├── ffn_to_attention/
├── grouped_mat_mul_all_reduce/
├── grouped_mat_mul_allto_allv/
├── inplace_matmul_all_reduce_add_rms_norm/
├── matmul_all_reduce/
├── matmul_all_reduce_add_rms_norm/
├── matmul_allto_all/
├── matmul_reduce_scatter/
├── matmul_reduce_scatter_v2/
├── quant_all_reduce/
├── quant_grouped_mat_mul_allto_allv/
├── quant_reduce_scatter/
└── tools/
```

## 工作流程总览

```
步骤1: 环境探测 ← Task(subagent_type="general")
  │  运行 scripts/detect_env.sh（输出结构化 JSON）
  │  备选：ascendc-env-check/scripts/check_env.sh（人类可读）
  │
  ▼
步骤2: 编译安装 ← Task(subagent_type="general")
  │  读取 references/build_and_install.md
  │  依次执行：环境准备 → 编译 → 安装
  │
  ▼
步骤3: mc2_test 测试 ← Task(subagent_type="general")
  │  调用 mc2-test skill
  │  执行精度测试 / 性能测试 / 批跑
```

---

## 步骤 1：环境探测

### ⛔️ 强制：必须使用 Task 工具调度 subagent

主 Agent **必须**使用如下方式调度 subagent 执行环境探测：

```
Task(
  description="mc2环境探测",
  subagent_type="general",
  prompt="""
执行环境探测，获取 CANN 编译所需的全部环境信息。

执行步骤（按顺序）：

1. 运行本技能自带的结构化探测脚本：
   bash scripts/detect_env.sh（相对于 ascendc-mc2 技能目录）
   该脚本直接输出 JSON，包含所有需要的字段。

2. 如果 detect_env.sh 执行失败，手动采集以下信息：
   - echo $ASCEND_HOME_PATH
   - echo $ASCEND_OPP_PATH
   - 如果 npu-smi 可用，运行 npu-smi info 获取设备型号
   - ls ${ASCEND_HOME_PATH:-/dummy}/opp/vendors/ 获取已安装的 vendor 目录
   - 按下方 JSON 格式组装结果

3. （可选）运行 ascendc-env-check skill 的可读检查作为辅助：
   bash ../ascendc-env-check/scripts/check_env.sh
   该脚本输出人类可读的环境状态，不用于 JSON 组装。

最终仅返回如下结构化 JSON（不要返回其他内容）：
{
  "ascend_home_path": "<CANN安装路径>",
  "set_env_path": "<set_env.sh完整路径>",
  "soc_version": "<从npu-smi推断的SoC版本，不可用时为ascend950>",
  "soc_source": "<npu-smi或default>",
  "opp_path": "<CANN opp路径>",
  "vendors": ["<已安装的vendor目录名列表>"],
  "vendor_name": "custom",
  "vendor_transformer": "custom_transformer",
  "ld_library_configured": true或false,
  "env_ok": true或false,
  "errors": ["<错误信息列表>"],
  "warnings": ["<警告信息列表>"]
}

set_env.sh 常见路径:
- /usr/local/Ascend/cann/set_env.sh（root 默认）
- $HOME/Ascend/cann/set_env.sh（非 root 默认）

SoC 版本映射:
- 设备名含 "910B" 或 "Atlas A2" → ascend910b
- 设备名含 "910" 且 "93" → ascend910_93
- 设备名含 "950" 或 "950PR" 或 "950DT" → ascend950
- npu-smi 不可用 → 默认 ascend950
"""
)
```

### 检测输出字段说明

| 字段 | 说明 |
|------|------|
| `ascend_home_path` | CANN Toolkit 安装路径（`$ASCEND_HOME_PATH`） |
| `set_env_path` | set_env.sh 完整路径 |
| `soc_version` | SoC 版本（ascend950/ascend910b/ascend910_93） |
| `soc_source` | SoC 来源（`npu-smi` 或 `default`） |
| `opp_path` | CANN opp 路径 |
| `vendors` | 已安装的 vendor 目录名列表 |
| `vendor_name` | 算子包 vendor 名称（默认 `custom`） |
| `vendor_transformer` | mc2 算子包 vendor 目录名（默认 `custom_transformer`） |
| `ld_library_configured` | LD_LIBRARY_PATH 是否已包含 vendor lib 路径 |
| `env_ok` | 总体环境是否就绪 |
| `errors` | 错误信息列表 |
| `warnings` | 警告信息列表 |

### 环境不可用时的处理

- `ASCEND_HOME_PATH` 未设置且 `set_env_path` 找不到 → 停止，提示用户安装 CANN 并 source
- `env_ok` 为 false → 列出 errors，让用户修复后重试

---

## 步骤 2：编译安装

### ⛔️ 强制：必须使用 Task 工具调度 subagent

主 Agent **必须**使用如下方式调度 subagent 执行编译安装。注意 prompt 中需替换 `${...}` 占位符（来自步骤1的输出）：

```
Task(
  description="mc2编译安装-{op_name}",
  subagent_type="general",
  prompt="""
读取文档 references/build_and_install.md（相对于 ascendc-mc2 技能目录），
然后按照该文档的指引依次完成以下任务：

1. 环境准备
   - source set_env.sh（路径: ${set_env_path}）
   - 确认 ops-transformer 项目路径（应有 build.sh）
   - 确认 mc2/${op_name}/ 目录存在

2. 编译算子包
   - bash build.sh --pkg --soc=${soc_version} --ops=${op_name} -j16
   - 确认编译成功（检查 "successfully created" 字样）

3. 安装算子包
   - 执行 build_out/ 下的 .run 包
   - 验证安装（ls vendors/custom_transformer/）
   - 配置 LD_LIBRARY_PATH

最终返回：
- 编译是否成功（产物路径）
- 安装是否成功（vendor 目录状态）
- 遇到错误时的关键日志和排查建议

参数:
- 算子名: ${op_name}
- SoC 版本: ${soc_version}
- CANN 路径: ${ascend_home_path}
- set_env.sh 路径: ${set_env_path}
"""
)
```

---

## 步骤 3：mc2_test 测试

### ⛔️ 强制：必须使用 Task 工具调度 subagent

编译安装成功后，主 Agent **必须**使用如下方式调度 subagent 执行测试：

```
Task(
  description="mc2测试-{op_name}",
  subagent_type="general",
  prompt="""
读取 skill 路径 ../mc2-test/SKILL.md，
然后按照该 skill 的指引执行 mc2 测试：

1. 确认 mc2_test 项目路径并进入（通常与 ops-transformer 同级或在仓库内）
2. 根据算子名找到对应的 xlsx 文件，算子映射见 mc2-test skill 的 references/operators.md
3. 执行测试命令（根据用户需求选择场景）：
   - 单算子精度测试：
     python mc2_test.py --xlsx <xlsx_path> --sheet Sheet1 --num <num> --scene npu --world_size 8
   - 多用例批跑精度：
     python mc2_test.py --xlsx <xlsx_path> --sheet Sheet1 --num <start> <end> --scene one_hccl_npu --world_size 8
   - 单算子性能测试：
     python mc2_test.py --xlsx <xlsx_path> --sheet Sheet1 --num <num> --scene performance --world_size 8
4. 返回测试结果摘要：
   - 精度测试：result.csv 中 PASS/FAIL 统计
   - 性能测试：performance_result.csv 中 prof_rate（>1 说明融合算子更快）
   - 遇到错误时的关键日志

参数:
- 算子名: ${op_name}
- 测试场景: ${test_scene}（npu / one_hccl_npu / performance）
- 用例编号: ${test_num}
- world_size: ${world_size}
"""
)
```

---

## 常见问题速查

| 问题 | 原因 | 解决 |
|------|------|------|
| `ASCEND_HOME_PATH` 未设置 | 未 source set_env.sh | `source /usr/local/Ascend/cann/set_env.sh` |
| 编译找不到头文件 | 环境变量未生效 | 重新 source set_env.sh |
| `npu-smi` 不可用 | 当前环境无 NPU | 正常，默认使用 ascend950 |
| run 包安装失败 | 权限或路径问题 | 检查执行权限和 CANN 路径 |
| 运行时找不到算子 | LD_LIBRARY_PATH 缺失 | export LD_LIBRARY_PATH=... |
| 编译内存不足 | -j 并行数过大 | 改用 `-j4` |
| mc2_test "op func is None" | xlsx 文件名与算子名不一致 | 检查 --xlsx 路径 |
| mc2_test HCCL 超时 | world_size 不等于可用卡数 | 检查实际卡数 |
| mc2_test 全部 FAIL | 残留 bin_path 数据 | `rm -rf bin_path/` |

---

### 性能采集

使用 mc2_test 框架的性能测试场景采集 mc2 算子性能数据：

```bash
python mc2_test.py \
    --xlsx david_excel/<算子名>.xlsx \
    --sheet Sheet1 \
    --num <num> \
    --scene performance
```

性能结果输出：
- `{op_name}_performance_result.csv`：含 mc2 内存/耗时、golden 内存/耗时、prof_rate
- `mc2_{op_name}_pro_result.csv`：MC2 融合算子 profiling 中间数据
- `hccl_mm_{op_name}_pro_result.csv`：小算子级联 profiling 中间数据

`prof_rate` = golden_prof / mc2_prof，>1 说明融合算子更快。

### 通信类算子的特殊处理

mc2 算子涉及多卡间通信（如 AllReduce、AllGather、ReduceScatter 等），编译和安装需要确保 HCCL 通信域正确配置。测试需要在多卡环境下进行：

```bash
python mc2_test.py \
    --xlsx david_excel/<算子名>.xlsx \
    --sheet Sheet1 \
    --num <num> --scene npu
```

如果单卡验证通过但多卡失败，检查 HCCL 配置和通信域设置。

---

## 删除算子包（可选）

自定义算子包不支持卸载，需要手动删除：

```bash
rm -rf ${ASCEND_HOME_PATH}/opp/vendors/custom_transformer
# 编辑 ${ASCEND_HOME_PATH}/opp/vendors/config.ini, 移除 load_priority 中 custom 对应的行
```

---

## 与其他技能的协作

- **ops-transformer-develop**: mc2 算子代码编写（Tiling、Kernel、def.cpp 等）
- **ascendc-env-check**: 环境探测，本 skill 步骤 1 会调用它
- **mc2-test**: mc2 算子精度/性能测试框架，步骤 3 会调用它
- **ascendc-precision-debug**: 测试阶段精度异常时使用
- **ascendc-runtime-debug**: 运行时错误调试（aclnn 错误码等）
