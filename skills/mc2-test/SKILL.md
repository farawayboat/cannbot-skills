---
name: mc2-test
description: |
  昇腾NPU上MC2融合算子测试框架的使用指南。覆盖四大场景：单算子精度测试（npu）、
  CPU golden生成（cpu）、单算子性能测试（performance）、多用例批跑（one_hccl系列：
  one_hccl_npu批跑NPU精度、one_hccl_cpu批跑CPU golden、one_hccl批跑性能）。
  当用户提到mc2测试、融合算子测试、NPU精度对比、MC2性能profiling、one_hccl批跑、
  CPU golden生成、MatmulAllReduce测试、ReduceScatter测试等关键词时，使用此skill。
  即使用户只说"跑一下测试"或"验证精度"，只要上下文与昇腾NPU融合算子相关，也应触发。
---

# MC2 Test 使用指南

mc2_test.py 是昇腾NPU上MC2（Matmul + Communication融合）系列算子的测试框架入口。
通过 `--scene` 参数切换不同测试场景，用例参数从Excel文件读取。

## 四大测试场景总览

| 场景 | --scene | 用例数 | 说明 |
|------|---------|--------|------|
| 单算子精度 | `npu` | 单个 | 构造golden → 执行MC2融合算子 → 精度对比 |
| CPU golden | `cpu` | 单个 | gloo后端CPU计算golden并对比 |
| 单算子性能 | `performance` | 单个 | profiling采集MC2和小算子级联的内存与耗时 |
| 多用例批跑NPU精度 | `one_hccl_npu` | 范围 | 共享HCCL通信域批量跑NPU精度 |
| 多用例批跑CPU golden | `one_hccl_cpu` | 范围 | 共享gloo通信域批量跑CPU golden |
| 多用例批跑性能 | `one_hccl` | 范围 | 共享HCCL通信域批量跑性能profiling |

---

## 通用规则

### 工作目录

所有命令必须在 `mc2_test/` 项目根目录下执行。

### 必选参数

| 参数 | 说明 |
|------|------|
| `--xlsx` | 用例Excel路径，如 `david_excel/aclnnMatmulAllReduce.xlsx` |
| `--sheet` | Excel中的Sheet页名，通常为 `Sheet1` |
| `--num` | 用例编号。单用例场景传1个数字如 `--num 3`；批跑场景传范围如 `--num 1 50` |
| `--scene` | 运行场景，取值见上表 |

### 常用可选参数

| 参数 | 默认值 | 说明 |
|------|--------|------|
| `--world_size` | 8 | 通信域卡数。批跑场景必须显式指定 |
| `--soc` | 自动检测 | 芯片型号 910B/910C/910D，一般不需要手动指定 |
| `--weight_same` | 0 | 设为1时各卡权重一致，用于allgather场景校验md5 |
| `--ep` | 0 | EP通信域大小，双通信域场景需要 |
| `--tp` | 0 | TP通信域大小，双通信域场景需要 |

### torchrun 启动方式

所有场景通过 `torchrun` 启动多进程，`--nproc_per_node` 应等于参与测试的NPU卡数：

```bash
torchrun --nproc_per_node=<卡数> mc2_test.py \
    --xlsx <xlsx_path> --sheet <sheet> --num <num> --scene <scene> [options]
```

### 输出文件

| 文件 | 说明 |
|------|------|
| `{op_name}_result.csv` | 精度结果，每行：case_name, rank, PASS/FAIL |
| `{op_name}_performance_result.csv` | 性能结果，含mc2内存/耗时、golden内存/耗时、覆盖率 |
| `mc2_{op_name}_pro_result.csv` | MC2融合算子profiling中间数据 |
| `hccl_mm_{op_name}_pro_result.csv` | 小算子级联profiling中间数据 |
| `bin_path/{case_name}/` | 各用例输入/输出bin数据 |
| `Profiling_Result_*` | Profiling原始采集数据 |
| `case_name.csv` | 已执行的用例名列表 |

其中 `{op_name}` 从 `--xlsx` 文件名自动提取（去掉路径和扩展名），例如 `david_excel/aclnnMatmulAllReduce.xlsx` 的 op_name 为 `aclnnMatmulAllReduce`。

---

## 场景 1：单算子精度测试（npu）

执行流程：每张卡独立初始化HCCL → 生成输入数据 → 构造golden（mm + hccl通信小算子级联）→ 执行MC2融合算子 → 精度对比。

### 命令模板

```bash
torchrun --nproc_per_node=8 mc2_test.py \
    --xlsx david_excel/<算子名>.xlsx \
    --sheet Sheet1 \
    --num <用例编号> \
    --scene npu
```

### 示例

测试 aclnnMatmulAllReduce 第3个用例：

```bash
torchrun --nproc_per_node=8 mc2_test.py \
    --xlsx david_excel/aclnnMatmulAllReduce.xlsx \
    --sheet Sheet1 \
    --num 3 \
    --scene npu
```

测试 aclnnWeightQuantMatmulAllReduce 第5个用例，各卡权重一致：

```bash
torchrun --nproc_per_node=8 mc2_test.py \
    --xlsx david_excel/aclnnWeightQuantMatmulAllReduce.xlsx \
    --sheet Sheet1 \
    --num 5 \
    --scene npu \
    --weight_same 1
```

### 结果查看

```bash
cat aclnnMatmulAllReduce_result.csv
```

每行格式：`case_name,rank,PASS` 或 `case_name,rank,FAIL`。所有rank均为PASS时用例通过。

---

## 场景 2：CPU golden 生成（cpu）

使用gloo后端在CPU上计算golden结果并对比。适用于无法使用NPU的场景，或需要CPU参考值的场景。

### 命令模板

```bash
torchrun --nproc_per_node=8 mc2_test.py \
    --xlsx david_excel/<算子名>.xlsx \
    --sheet Sheet1 \
    --num <用例编号> \
    --scene cpu
```

### 示例

```bash
torchrun --nproc_per_node=8 mc2_test.py \
    --xlsx david_excel/aclnnMatmulAllReduce.xlsx \
    --sheet Sheet1 \
    --num 3 \
    --scene cpu
```

CPU模式不需要torch_npu和HCCL，用gloo后端完成进程间通信。精度结果同样写入 `{op_name}_result.csv`。

注意：部分量化算子（如 aclnnQuantMatmulAllReduceV3）在CPU模式下需要共享内存获取量化系数，框架会自动处理。

---

## 场景 3：单算子性能测试（performance）

分别profiling小算子级联（golden）和MC2融合算子，采集内存使用和执行耗时，计算性能覆盖率。

### 命令模板

```bash
torchrun --nproc_per_node=8 mc2_test.py \
    --xlsx david_excel/<算子名>.xlsx \
    --sheet Sheet1 \
    --num <用例编号> \
    --scene performance
```

### 示例

```bash
torchrun --nproc_per_node=8 mc2_test.py \
    --xlsx david_excel/aclnnMatmulAllReduce.xlsx \
    --sheet Sheet1 \
    --num 3 \
    --scene performance
```

### 性能输出解读

执行完成后查看：

```bash
cat aclnnMatmulAllReduce_performance_result.csv
```

关键指标：

| 指标 | 含义 |
|------|------|
| `mc2_memory` | MC2融合算子内存占用（MB） |
| `golden_memory` | 小算子级联内存占用（MB） |
| `memory_rate` | 内存比 = mc2_memory / golden_memory |
| `mc2_prof` | MC2融合算子执行耗时（us） |
| `golden_prof` | 小算子级联执行耗时（us） |
| `prof_rate` | 性能覆盖率 = golden_prof / mc2_prof，>1 说明融合算子更快 |

prof_rate 越大说明MC2融合算子相对小算子级联的性能优势越明显。

---

## 场景 4：多用例批跑（one_hccl 系列）

批跑场景的核心优势：一次初始化HCCL通信域后顺序执行所有用例，避免每个用例重复建链的开销。

### 共同规则

- `--num` 必须传两个值指定范围，如 `--num 1 50` 表示第1到第50个用例
- `--world_size` 必须显式指定，通常等于 `--nproc_per_node` 的值
- 工作目录下不能有残留的 `case_name.csv`，否则会追加

### 4.1 批跑 NPU 精度（one_hccl_npu）

共享HCCL通信域，批量跑多个用例的NPU精度测试。

#### 命令模板

```bash
torchrun --nproc_per_node=8 mc2_test.py \
    --xlsx david_excel/<算子名>.xlsx \
    --sheet Sheet1 \
    --num <起始> <结束> \
    --scene one_hccl_npu \
    --world_size 8
```

#### 示例

跑 aclnnMatmulAllReduce 第1到第20个用例：

```bash
torchrun --nproc_per_node=8 mc2_test.py \
    --xlsx david_excel/aclnnMatmulAllReduce.xlsx \
    --sheet Sheet1 \
    --num 1 20 \
    --scene one_hccl_npu \
    --world_size 8
```

### 4.2 批跑 CPU golden（one_hccl_cpu）

共享gloo通信域，批量跑多个用例的CPU golden计算。

#### 命令模板

```bash
torchrun --nproc_per_node=8 mc2_test.py \
    --xlsx david_excel/<算子名>.xlsx \
    --sheet Sheet1 \
    --num <起始> <结束> \
    --scene one_hccl_cpu \
    --world_size 8
```

#### 示例

```bash
torchrun --nproc_per_node=8 mc2_test.py \
    --xlsx david_excel/aclnnMatmulAllReduce.xlsx \
    --sheet Sheet1 \
    --num 1 20 \
    --scene one_hccl_cpu \
    --world_size 8
```

CPU批跑不需要NPU设备，用gloo后端。适合在无卡环境或需要快速生成CPU参考数据的场景。

### 4.3 批跑性能测试（one_hccl）

共享HCCL通信域，批量跑多个用例的性能profiling。

#### 命令模板

```bash
torchrun --nproc_per_node=8 mc2_test.py \
    --xlsx david_excel/<算子名>.xlsx \
    --sheet Sheet1 \
    --num <起始> <结束> \
    --scene one_hccl \
    --world_size 8
```

#### 示例

```bash
torchrun --nproc_per_node=8 mc2_test.py \
    --xlsx david_excel/aclnnMatmulAllReduce.xlsx \
    --sheet Sheet1 \
    --num 1 20 \
    --scene one_hccl \
    --world_size 8
```

### 双通信域（EP+TP）扩展

部分算子（如 aclnnGroupedMatMulAlltoAllv、aclnnAlltoAllvGroupedMatMul）需要EP+TP双通信域。此时需要指定 `--ep` 和 `--tp` 参数，且 `--nproc_per_node` 应等于 `ep * tp`：

```bash
torchrun --nproc_per_node=16 mc2_test.py \
    --xlsx david_excel/aclnnGroupedMatMulAlltoAllv.xlsx \
    --sheet Sheet1 \
    --num 1 10 \
    --scene one_hccl_npu \
    --world_size 16 \
    --ep 8 \
    --tp 2
```

---

## 如何选择 xlsx 文件

不同算子对应不同的Excel文件。用户提到算子名时，需要找到正确的 `--xlsx` 参数值。

详细映射关系见 `references/operators.md`。

常用算子速查：

| 用户提到的算子 | --xlsx 参数 |
|---------------|-------------|
| MatmulAllReduce | `david_excel/aclnnMatmulAllReduce.xlsx` |
| MatmulReduceScatter | `david_excel/aclnnMatmulReduceScatter.xlsx` |
| AllGatherMatmul | `david_excel/aclnnAllGatherMatmul.xlsx` |
| WeightQuantMatmulAllReduce | `david_excel/aclnnWeightQuantMatmulAllReduce.xlsx` |
| QuantMatmulAllReduce | `david_excel/aclnnQuantMatmulAllReduce.xlsx` |
| GroupedMatMulAlltoAllv | `david_excel/aclnnGroupedMatMulAlltoAllv.xlsx` |

---

## 常见问题排查

**Q: 报错 "op func is None, check op_name"**
A: Excel文件名必须与注册的算子名一致。检查 `--xlsx` 路径是否正确，框架从文件名提取 op_name。

**Q: HCCL 初始化超时**
A: 检查 `--nproc_per_node` 是否等于实际可用卡数。用 `npu-smi info` 确认可用卡数。

**Q: --num 传了两个值但 scene 不是 one_hccl**
A: 范围用例编号（`--num 1 10`）仅支持 one_hccl 系列场景。单用例场景请传单个数字。

**Q: 精度全部 FAIL**
A: 检查 `bin_path/` 下是否有残留数据文件，尝试清理后重跑：`rm -rf bin_path/`。

**Q: 性能数据异常大**
A: performance 场景会在循环中插入重型算子防止 host bound，首次迭代数据会偏高，框架自动剔除前半部分不稳定数据。
