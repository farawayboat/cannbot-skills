---
name: ops-transformer-mc2
description: ops-transformer 项目 mc2 类算子编译安装与测试技能。自动探测 Ascend CANN 环境信息，执行 mc2 算子编译（build.sh --pkg）、安装（run包）、配置环境变量、mc2_test 测试（精度/性能）。默认针对 Ascend 950（ascend950)。当用户需要编译 mc2 算子、安装算子包、部署算子、运行算子测试时触发。即使用户只是说"编译算子"、"跑一下算子"也应触发。
不要处理 examples 或 experimental 目录下的算子，仅处理 mc2 目录。
算子。
---

# ops-transformer mc2 算子编译安装与测试

本技能负责 ops-transformer 项目中 mc2 类算子的编译、安装和测试。

mc2 是标准算子类别，编译时不需要 `--experimental` 标志。

默认目标设备为 **Ascend 950**（ascend950）。

**本技能仅处理 mc2 目录下的算子，不涉及 examples、experimental 目录。**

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
步骤1: 环境探测（spawn subagent)
  │  调用 ascendc-env-check skill 的脚本
  │  输出结构化 JSON（ASCEND_HOME_PATH、SoC版本、vendors状态等）
  │
  ▼
步骤2: 编译安装（spawn subagent)
  │  读取 references/build_and_install.md
  │  依次执行：环境准备 → 编译 → 安装
  │
  ▼
步骤3: mc2_test 测试（spawn subagent)
  │  调用 mc2-test skill
  │  执行精度测试 / 性能测试 / 批跑
```

---

## 步骤 1：环境探测

### 执行方式

spawn 一个 subagent，让它读取 `ascendc-env-check` skill 后执行环境探测。

如果不想用 subagent，可以直接运行本 skill 附带的探测脚本：

```bash
bash scripts/detect_env.sh
```

输出结构化 JSON。

参考 `ascendc-env-check` skill 的 `references/env_config_guide.md` 了解环境配置详情。

检测脚本输出中包含：
- `ASCEND_HOME_PATH`：CANN Toolkit 路径
- `ASCEND_OPP_PATH`：CANN Ops 路径
- `set_env_path`：set_env.sh 路径
- `soc_version`：从 npu-smi 推断的 SoC 版本，不可用时为 ascend950
- `opp_path`：CANN opp 路径
- `vendors`：已安装的 vendor 目录名列表
- `env_ok`：总体是否就绪
- `errors`/`warnings`：错误和警告列表

**subagent 指令模板：**

```
读取 skill 路径 ../ascendc-env-check/SKILL.md，
然后执行该 skill 中提到的环境检查脚本：

1. 运行 bash ../ascendc-env-check/scripts/check_env.sh
2. 如果 npu-smi 可用，运行 npu-smi info 获取设备型号
3. 如果当前环境未 source set_env.sh,先尝试 source（常见路径见下方）
4. 运行 bash ../ops-transformer-build/scripts/detect_env.sh 作为备选探测方式
最终返回如下结构化 JSON 信息（不要返回其他内容）：
{
  "ascend_home_path": "CANN 安装路径,来自 $ASCEND_HOME_PATH",
  "set_env_path": "set_env.sh 的完整路径",
  "soc_version": "从 npu-smi 推断的 SoC 版本,不可用时为 ascend950",
  "opp_path": "CANN opp 路径",
  "vendors": ["已安装的 vendor 目录名列表"],
  "env_ok": true/false,
  "errors": ["错误信息列表"],
  "warnings": ["警告信息列表"]
}
set_env.sh 常见路径:
- /usr/local/Ascend/cann/set_env.sh（root 默认）
- $HOME/Ascend/cann/set_env.sh（非 root 默认）

SoC 版本映射:
- 设备名含 "910B" 或 "Atlas A2" → ascend910b
- 设备名含 "910" 且 "93" → ascend910_93
- 设备名含 "950" 或 "950PR" 或 "950DT" → ascend950
- npu-smi 不可用 → 默认 ascend950
```

### 环境不可用时的处理

- `ASCEND_HOME_PATH` 未设置且 `set_env.sh` 找不到 → 停止，提示用户安装 CANN 并 source
- `env_ok` 为 false → 列出 errors，让用户修复后重试

---

## 步骤 2：编译安装

### 执行方式

spawn 一个 subagent，让它读取 `references/build_and_install.md` 后依次执行环境准备、编译和安装。

**subagent 指令模板：**

```
读取文档 ../ops-transformer-build/references/build_and_install.md，
然后按照该文档的指引依次完成以下任务：

1. 环境准备
   - source set_env.sh（使用环境探测返回的 set_env_path）
   - 确认 ops-transformer 项目路径（应有 build.sh）
   - 确认 mc2/{op_name}/ 目录存在

2. 编译算子包
   - bash build.sh --pkg --soc=<soc_version> --ops=${op_name} -j16
   - 确认编译成功（检查 "successfully created" 字样）

3. 安装算子包
   - 执行 build_out/ 下的 .run 包
   - 验证安装（ls vendors/custom_transformer/）
   - 配置 LD_LIBRARY_PATH

最终返回：
- 编译是否成功（产物路径）
- 安装是否成功（vendor 目录状态）
- 遇到错误时的关键日志和排查建议

算子名: ${op_name}
SoC 版本: ${soc_version}
项目路径: ${ops_transformer_path}
```

---

## 步骤 3：mc2_test 测试

### 执行方式

编译安装完成后，spawn 一个 subagent 调用 `mc2-test` skill 执行精度和性能测试。

**subagent 指令模板：**

```
读取 skill 路径 ../mc2-test/SKILL.md，
然后按照该 skill 的指引执行 mc2 测试：

1. 确认 mc2_test 项目路径并进入（通常与 ops-transformer 同级或在仓库内）
2. 根据算子名找到对应的 xlsx 文件，算子映射见 mc2-test skill 的 references/operators.md。
3. 执行测试命令（根据用户需求选择场景）：
   - 单算子精度测试：
     python mc2_test.py \
         --xlsx <xlsx_path> --sheet Sheet1 --num <num> --scene npu
   - 多用例批跑精度：
     python mc2_test.py \
         --xlsx <xlsx_path> --sheet Sheet1 --num <start> <end> \
         --scene one_hccl_npu --world_size 8
   - 单算子性能测试：
     python mc2_test.py \
         --xlsx <xlsx_path> --sheet Sheet1 --num <num> --scene performance
4. 返回测试结果摘要：
   - 精度测试：result.csv 中 PASS/FAIL 统计
   - 性能测试：performance_result.csv 中 prof_rate（>1 说明融合算子更快）
   - 遇到错误时的关键日志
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
