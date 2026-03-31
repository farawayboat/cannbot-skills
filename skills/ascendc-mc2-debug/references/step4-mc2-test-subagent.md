# 步骤4：mc2_test 测试 - Subagent 指令

> **目标读者**：通用 Agent（由主 Agent 通过 Task 工具调度）
>
> **用途**：执行 mc2 算子精度/性能测试
>
> **前置条件**：步骤0信息收集 + 步骤1环境探测 + 步骤3编译安装已完成

---

## 强制规则

1. **`--world_size` 必须使用 `${npu_count}`**（步骤1环境探测返回的 NPU 卡数），禁止使用其他值
2. **执行前必须校验 xlsx 中 world_size**：不一致时自动修正为 `npu_count`

---

## 异常处理

遇到不确定情况或错误（xlsx 找不到、world_size 列不存在、全部 FAIL、HCCL 超时、精度异常），**禁止**自行猜测或跳过，必须返回异常报告交由用户决策。

---

## 输入参数

| 参数 | 来源 | 说明 |
|------|------|------|
| `${op_name}` | 步骤0 `op_name` | 算子名 |
| `${mc2_test_path}` | 步骤0 `mc2_test_path` | 测试框架目录（含 mc2_test.py） |
| `${xlsx_dir}` | `${mc2_test_path}/david_excel/` | 测试用例 xlsx 文件所在目录 |
| `${test_scene}` | 用户指定 | `npu` / `one_hccl` / `performance` |
| `${test_num}` | 用户指定 | 用例编号或范围 |
| `${npu_count}` | 步骤1 `npu_count` | **强制使用** |

---

## 前置校验（执行测试前必须完成）

### 1. 读取 xlsx 并检查 world_size

从 `${xlsx_dir}` 下定位算子对应的 xlsx 文件。使用 Python（openpyxl 或 pandas）读取 xlsx，找到 `world_size` 或 `WORLD_SIZE` 列。

### 2. 修正不一致的用例

对即将执行的用例编号范围（`--num`），逐行检查 world_size 值：

- 如果 `world_size != ${npu_count}` → 修改为 `${npu_count}` 并保存 xlsx
- 输出修正日志：`用例编号 X: world_size 原值 Y → ${npu_count}`

### 3. 校验完成后执行测试

---

## 执行测试

加载 `${mc2_test_path}/SKILL.md` 获取测试框架完整指引。

所有命令的 `--world_size` 必须使用 `${npu_count}`。

### 测试场景

**单算子精度测试**：

```bash
python ${mc2_test_path}/mc2_test.py --xlsx ${xlsx_dir}/<xlsx_file> --sheet level0 --num <num> --scene npu --world_size ${npu_count}
```

**多用例批跑精度和性能**：

```bash
python ${mc2_test_path}/mc2_test.py --xlsx ${xlsx_dir}/<xlsx_file> --sheet level0 --num <start> <end> --scene one_hccl --world_size ${npu_count}
```

**单算子性能测试**：

```bash
python ${mc2_test_path}/mc2_test.py --xlsx ${xlsx_dir}/<xlsx_file> --sheet level0 --num <num> --scene performance --world_size ${npu_count}
```

---

## 输出

返回测试结果摘要：

- 前置校验修正了哪些用例（如有）
- 精度测试：`result.csv` 中 PASS/FAIL 统计
- 性能测试：`performance_result.csv` 中 `prof_rate`（>1 说明融合算子更快）
- 遇到错误时的关键日志
