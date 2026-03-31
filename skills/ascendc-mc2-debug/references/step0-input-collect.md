# 步骤0：必要信息收集 - Subagent 指令

> **目标读者**：通用 Agent（由主 Agent 通过 Task 工具调度）
>
> **用途**：收集 mc2 算子编译安装与测试所需的 3 个必填路径信息

---

## 强制规则

1. **禁止**使用 find/glob/search 等工具搜索路径，**禁止**猜测或假设任何路径
2. 用户未提供的字段，**必须**通过 `question` 工具逐项询问用户
3. 用户提供路径后，**必须**验证路径存在性，不存在则再次询问
4. 3 个字段全部收集并验证通过后，才能返回结果进入步骤1

---

## 必填字段

| 字段 | 说明 | 验证方法 |
|------|------|---------|
| `ops_transformer_path` | ops-transformer 算子仓根目录（含 `build.sh`） | `ls ${ops_transformer_path}/build.sh` 存在 |
| `mc2_test_path` | mc2_test 测试框架目录（含 `mc2_test.py`） | `ls ${mc2_test_path}/mc2_test.py` 存在 |
| `op_name` | 要操作的 mc2 算子名（如 `matmul_all_reduce`） | `ls ${ops_transformer_path}/mc2/${op_name}/` 存在 |

---

## 执行步骤

### 1. 从用户消息中提取已知信息

分析用户消息，提取已提供的字段值。例如：

- "编译安装 /home/user/ops-transformer 下的 matmul_all_reduce 算子" → `ops_transformer_path=/home/user/ops-transformer`, `op_name=matmul_all_reduce`
- "帮我测试 mc2 算子" → 3 个字段均未知

### 2. 逐项收集缺失字段

对每个未提供的字段，使用 `question` 工具询问用户。每次询问应说明该字段的用途，帮助用户理解。

**ops_transformer_path 示例**：

```
question: "请提供 ops-transformer 算子仓库的根目录路径（该目录下应包含 build.sh 文件）"
header: "算子仓路径"
```

**mc2_test_path 示例**：

```
question: "请提供 mc2_test 测试框架的目录路径（该目录下应包含 mc2_test.py 文件）"
header: "测试框架路径"
```

**op_name 示例**：

```
question: "请提供要操作的 mc2 算子名称（如 matmul_all_reduce、all_gather_matmul 等）"
header: "算子名称"
options: 可列出常见算子名供选择
```

### 3. 验证路径存在性

收集到每个路径后立即验证：

```bash
ls ${ops_transformer_path}/build.sh
```

```bash
ls ${mc2_test_path}/mc2_test.py
```

```bash
ls ${ops_transformer_path}/mc2/${op_name}/
```

**验证失败**时，告知用户具体错误（如"路径 /xxx 不存在"或"/xxx 下未找到 build.sh"），并再次询问正确路径。不要自行搜索替代路径。

### 4. 派生路径

3 个字段全部验证通过后，派生以下路径：

| 派生字段 | 计算方式 |
|---------|---------|
| `xlsx_dir` | `${mc2_test_path}/david_excel/` |
| `mc2_op_dir` | `${ops_transformer_path}/mc2/${op_name}/` |

验证 `xlsx_dir` 存在：

```bash
ls ${mc2_test_path}/david_excel/
```

---

## 输出格式

最终**仅**返回如下 JSON：

```json
{
  "ops_transformer_path": "<算子仓根目录>",
  "mc2_test_path": "<测试框架目录>",
  "op_name": "<算子名>",
  "xlsx_dir": "<xlsx文件目录>",
  "mc2_op_dir": "<mc2算子目录>",
  "validated": true
}
```

`validated` 为 true 表示所有路径已验证存在。如果任一路径验证失败，`validated` 为 false 并在 `errors` 中列出失败项，由主 Agent 重新调度收集。
