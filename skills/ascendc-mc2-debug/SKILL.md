---
name: ascendc-mc2-debug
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
2. **必须**按步骤顺序执行：步骤1 → 步骤2 → 步骤3 → 步骤4，上一步完成后再执行下一步
3. **必须**将前一步的输出（如环境探测 JSON）作为参数传递给下一步的 subagent
4. **禁止**主 Agent 直接运行 bash 命令（如 `bash build.sh`、`python mc2_test.py`）
5. **禁止**跳过任何步骤（步骤2 除外：用户可主动选择跳过 HCCL 验证）
6. **必须**在遇到不确定情况或问题时暂停，向用户展示问题摘要和 3 个可选解决方案，等待用户选择后再继续。禁止自行假设或猜测解决方案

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
   │  输出：ascend_home_path、npu_count 等环境信息
   │  ⚠ 遇异常 → 暂停，向用户提供 3 个方案
   │
   ▼
步骤2: HCCL 通信验证 ← Task(subagent_type="general")
   │  依赖：步骤1的 ascend_home_path（INSTALL_DIR）、npu_count（进程数）
   │  检查 MPI 可用性 → 编译 hccl_test → AllReduce 快速功能验证
   │  确保多卡 HCCL 通信链路正常，避免后续 mc2_test 因通信问题失败
   │  ⚠ MPI 不可用 → 暂停，向用户提供 3 个方案
   │  ⚠ HCCL 验证失败 → 暂停，向用户提供 3 个方案
   │
   ▼
步骤3: 编译安装 ← Task(subagent_type="general")
   │  读取 references/build_and_install.md
   │  依次执行：环境准备 → 编译 → 安装
   │  ⚠ 遇异常 → 暂停，向用户提供 3 个方案
   │
   ▼
步骤4: mc2_test 测试 ← Task(subagent_type="general")
   │  调用 mc2-test skill
   │  ⛔ 强制项A: --world_size 使用步骤1的 npu_count
   │  ⛔ 强制项B: 校验并修正 xlsx 中 world_size 为 npu_count
   │  ⚠ 遇异常 → 暂停，向用户提供 3 个方案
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

异常处理：如果探测过程中遇到不确定情况或错误（如 ASCEND_HOME_PATH 未设置、
npu-smi 不可用、SoC 版本无法判定、npu_count 为 0），不要自行假设或猜测，
必须返回异常报告交由用户决策。

执行步骤（按顺序）：

1. 运行本技能自带的结构化探测脚本：
   bash scripts/detect_env.sh（相对于 ascendc-mc2 技能目录）
   该脚本直接输出 JSON，包含所有需要的字段。

2. 如果 detect_env.sh 执行失败，手动采集以下信息：
    - echo $ASCEND_HOME_PATH
    - echo $ASCEND_OPP_PATH
    - 如果 npu-smi 可用，运行 npu-smi info 获取设备型号
    - 如果 npu-smi 可用，统计 npu-smi info 输出中 NPU 设备数量（即卡数）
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
  "npu_count": <NPU卡数，npu-smi不可用时为1>,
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

NPU 卡数获取:
- npu-smi 可用时：统计 npu-smi info 输出中 NPU 设备条目数
- npu-smi 不可用时：默认 1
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
| `npu_count` | 当前环境可用 NPU 卡数（步骤4 测试时 world_size 必须等于此值） |
| `ld_library_configured` | LD_LIBRARY_PATH 是否已包含 vendor lib 路径 |
| `env_ok` | 总体环境是否就绪 |
| `errors` | 错误信息列表 |
| `warnings` | 警告信息列表 |

### 环境不可用时的处理

- `ASCEND_HOME_PATH` 未设置且 `set_env_path` 找不到 → 停止，提示用户安装 CANN 并 source
- `env_ok` 为 false → 列出 errors，让用户修复后重试

---

## 步骤 2：HCCL 通信验证

### 背景

mc2 算子涉及多卡 HCCL 集合通信（AllReduce、ReduceScatter 等）。在编译安装 mc2 算子之前，先验证 HCCL 通信链路是否正常，可以提前发现环境问题（如 MPI 缺失、HCCL 初始化超时、网卡配置错误），避免后续 mc2_test 因通信问题大面积失败后难以定位根因。

### ⛔️ 强制：必须使用 Task 工具调度 subagent

主 Agent **必须**使用如下方式调度 subagent 执行 HCCL 通信验证。注意 prompt 中需替换 `${...}` 占位符（来自步骤1的输出）：

> **自动跳过条件**：如果步骤1返回的 `npu_count <= 1`（单卡环境），HCCL 不涉及跨卡通信，步骤2无意义，主 Agent 应自动跳过步骤2，直接进入步骤3。跳过时需向用户说明：「当前为单卡环境（npu_count=1），跳过 HCCL 通信验证。」

```
Task(
  description="HCCL通信验证",
  subagent_type="general",
  prompt="""
执行 HCCL 通信验证，确保多卡集合通信链路正常。

异常处理：如果验证过程中遇到不确定情况或错误（如 MPI 不可用、
编译失败、HCCL 超时、校验结果 failed），不要自行假设或跳过，
必须返回异常报告交由用户决策。

输入参数（来自步骤1环境探测）：
- CANN 安装路径: ${ascend_home_path}
  hccl_test 工具位于该路径下的 tools/hccl_test/ 目录
  （对应 hccl-test skill 中的 INSTALL_DIR）
- NPU 卡数: ${npu_count}

执行步骤（按顺序）：

1. 确认 hccl_test 工具目录存在
   ls ${ascend_home_path}/tools/hccl_test
   如果目录不存在，返回异常报告并跳过后续步骤。

2. 检查 MPI 可用性
   - 运行 which mpirun 和 mpirun --version
   - 如果 mpirun 不存在，返回异常报告，告知用户需要安装 MPI，
     并提供以下信息供主 Agent 向用户展示 3 个方案：
     方案A: 安装 MPICH（推荐，仅 IPv4 场景）
     方案B: 安装 Open MPI（支持 IPv6）
     方案C: 跳过 HCCL 验证，直接进入后续步骤（风险：mc2_test 可能因通信问题失败）

3. 设置环境变量
   export INSTALL_DIR=${ascend_home_path}
   将 MPI 的 bin 目录加入 PATH
   将 MPI 的 lib 目录和 ${INSTALL_DIR}/lib64 加入 LD_LIBRARY_PATH

4. 编译 hccl_test 工具
   - cd ${INSTALL_DIR}/tools/hccl_test
   - 执行 make MPI_HOME=<MPI安装根目录> ASCEND_DIR=${INSTALL_DIR}
   - 确认编译成功：检查 bin/all_reduce_test 是否生成
   - 如果编译失败，返回异常报告（检查 MPI_HOME 和 ASCEND_DIR 是否正确）

5. 执行 AllReduce 快速功能验证
   在 ${INSTALL_DIR}/tools/hccl_test 目录下执行：

   mpirun -n ${npu_count} ./bin/all_reduce_test -b 8K -e 8K -c 1 -n 1 -w 0

   注意：mpirun 的 -n 指定进程数（等于NPU卡数），all_reduce_test 的 -n 指定迭代次数（1次）。
   如果以 root 用户执行且使用 Open MPI，需要追加 --allow-run-as-root 参数：
   mpirun --allow-run-as-root -n ${npu_count} ./bin/all_reduce_test -b 8K -e 8K -c 1 -n 1 -w 0

6. 检查验证结果
   - 如果输出中 check_result 为 success → HCCL 通信正常
   - 如果 check_result 为 failed → 返回异常报告
   - 如果执行超时或报错（如 HCCL 初始化超时）→ 返回异常报告

   HCCL 验证失败时提供以下信息供主 Agent 向用户展示 3 个方案：
   方案A: 检查 HCCL 环境变量（HCCL_SOCKET_IFNAME、HCCL_CONNECT_TIMEOUT）
   方案B: 检查网络连通性（ping 对端、防火墙状态）
   方案C: 跳过 HCCL 验证，继续后续步骤（风险自负）

最终返回：
{
  "mpi_available": true或false,
  "mpi_path": "<MPI路径>",
  "hccl_compiled": true或false,
  "hccl_test_passed": true或false,
  "hccl_test_output": "<测试输出的最后几行>",
  "skipped": true或false,
  "skip_reason": "<跳过原因，如未跳过则为空>",
  "errors": ["<错误信息列表>"]
}
"""
)
```

### HCCL 验证结果处理

| 结果 | 处理方式 |
|------|---------|
| `npu_count <= 1` | 自动跳过步骤2，直接进入步骤3（单卡环境无需 HCCL 验证） |
| `hccl_test_passed` 为 true | 继续步骤3编译安装 |
| MPI 不可用 | 暂停，向用户提供 3 个方案（安装MPICH / 安装Open MPI / 跳过验证） |
| `hccl_test_passed` 为 false | 暂停，向用户提供 3 个方案（检查环境变量 / 检查网络 / 跳过验证） |
| 用户选择跳过 | 记录警告，继续步骤3编译安装 |

---

## 步骤 3：编译安装

### ⛔️ 强制：必须使用 Task 工具调度 subagent

主 Agent **必须**使用如下方式调度 subagent 执行编译安装。注意 prompt 中需替换 `${...}` 占位符（来自步骤1的输出）：

```
Task(
  description="mc2编译安装-{op_name}",
  subagent_type="general",
  prompt="""
读取文档 references/build_and_install.md（相对于 ascendc-mc2 技能目录），
然后按照该文档的指引依次完成以下任务：

异常处理：如果编译或安装过程中遇到错误（如编译失败、依赖缺失、安装权限不足、
产物校验不通过），不要自行猜测原因或反复重试，必须返回异常报告交由用户决策。

任务：

1. 环境准备
   - source set_env.sh（路径: ${set_env_path}）
   - 确认 ops-transformer 项目路径（应有 build.sh）
   - 确认 mc2/${op_name}/ 目录存在

2. 编译算子包
   - bash build.sh --pkg --soc=${soc_version} --ops=${op_name} -j64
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

## 步骤 4：mc2_test 测试

### ⛔ 强制：必须使用 Task 工具调度 subagent

编译安装成功后，主 Agent **必须**使用如下方式调度 subagent 执行测试。

### ⛔ 强制项 A：world_size 必须使用步骤 1 返回的 npu_count

执行测试命令时，`--world_size` 参数**一律使用步骤 1 环境探测返回的 `npu_count` 值**，禁止使用用户指定的其他值或硬编码值。

mc2 算子涉及多卡 HCCL 通信，world_size 与实际卡数不一致会导致 HCCL 初始化超时或通信失败。

### ⛔ 强制项 B：执行前校验并修正 xlsx 中的 world_size

执行测试命令前，subagent **必须**先读取 xlsx 用例文件，检查用例中的 world_size 列值是否与 `npu_count` 一致。如果存在不一致的用例，自动将该用例的 world_size 修改为 `npu_count`，并输出修正日志。

具体校验流程：
1. 使用 Python（openpyxl 或 pandas）读取 xlsx 文件
2. 找到 world_size 所在列（列名可能为 `world_size` 或 `WORLD_SIZE`）
3. 对即将执行的用例编号（`--num` 范围），逐行检查 world_size 值
4. 如果值与 `npu_count` 不一致，将其修改为 `npu_count` 并保存 xlsx
5. 输出修正日志：哪些用例编号被修正、原值→新值

### subagent 调度模板

```
Task(
  description="mc2测试-{op_name}",
  subagent_type="general",
  prompt="""
读取 skill 路径 ../mc2-test/SKILL.md，
然后按照该 skill 的指引执行 mc2 测试。

异常处理：如果测试过程中遇到不确定情况或错误（如 xlsx 文件找不到、
world_size 列不存在、用例全部 FAIL、HCCL 超时、精度异常等），
不要自行猜测原因或跳过，必须返回异常报告交由用户决策。

执行测试前必须完成以下前置校验（按顺序）：

前置校验步骤：

1. 使用 Python 读取 xlsx 用例文件（路径: ${xlsx_path}），
   找到 world_size 列（列名可能为 world_size 或 WORLD_SIZE）。

2. 检查即将执行的用例编号范围（${test_num}）中每行的 world_size 值，
   是否等于 ${npu_count}（步骤1环境探测返回的NPU卡数）。

3. 如果存在 world_size != ${npu_count} 的用例：
   - 将这些用例的 world_size 修改为 ${npu_count}
   - 保存 xlsx 文件
   - 输出修正日志，格式：用例编号 X: world_size 原值 Y → ${npu_count}

4. 校验和修正完成后，执行测试命令。

执行测试（根据用户需求选择场景）：
   所有命令的 --world_size 必须使用 ${npu_count}，禁止使用其他值。

   - 单算子精度测试：
     python mc2_test.py --xlsx <xlsx_path> --sheet level0 --num <num> --scene npu --world_size ${npu_count}
   - 多用例批跑精度和性能：
     python mc2_test.py --xlsx <xlsx_path> --sheet level0 --num <start> <end> --scene one_hccl --world_size ${npu_count}
   - 单算子性能测试：
     python mc2_test.py --xlsx <xlsx_path> --sheet level0 --num <num> --scene performance --world_size ${npu_count}

5. 返回测试结果摘要：
   - 前置校验修正了哪些用例（如有）
   - 精度测试：result.csv 中 PASS/FAIL 统计
   - 性能测试：performance_result.csv 中 prof_rate（>1 说明融合算子更快）
   - 遇到错误时的关键日志

参数:
- 算子名: ${op_name}
- xlsx 路径: ${xlsx_path}
- 测试场景: ${test_scene}（npu / one_hccl / performance）
- 用例编号: ${test_num}
- world_size: ${npu_count}（必须使用此值，来自步骤1环境探测的NPU卡数）
"""
)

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
| mc2_test HCCL 超时 | world_size 不等于可用卡数 | 步骤4已自动校验修正xlsx中world_size为npu_count |
| mc2_test 全部 FAIL | 残留 bin_path 数据 | `rm -rf bin_path/` |
| 步骤2 MPI 不可用 | 系统未安装 MPI | 安装 MPICH 或 Open MPI，或跳过 HCCL 验证 |
| 步骤2 HCCL 编译失败 | MPI_HOME 或 ASCEND_DIR 路径错误 | 检查环境变量，确认路径存在 |
| 步骤2 HCCL 校验 failed | 通信链路异常或卡数超限 | 检查 HCCL_SOCKET_IFNAME、网络连通性 |
| 步骤2 HCCL 初始化超时 | 网卡配置错误或网络不通 | 检查 HCCL_CONNECT_TIMEOUT、ping 对端 |
| 步骤2 自动跳过 | npu_count <= 1（单卡环境） | 正常行为，单卡无需 HCCL 验证 |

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
- **hccl-test**: HCCL 集合通信测试，本 skill 步骤 2 会参考它
- **mc2-test**: mc2 算子精度/性能测试框架，步骤 4 会调用它
- **ascendc-precision-debug**: 测试阶段精度异常时使用
- **ascendc-runtime-debug**: 运行时错误调试（aclnn 错误码等）
