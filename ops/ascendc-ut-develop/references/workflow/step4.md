## Step 4 补全用例，提升覆盖率

**如果用户没有明确说明跳过本步骤，不得跳过**

> **本步骤使用 Task 工具调用子 Agent 进行调试，避免污染上下文**

### Step 4.1: 获取当前覆盖率

```bash
# 编译并生成覆盖率
cd ${repo_path} && bash build.sh -u --ops=${op_name} --soc=${soc_type} --cov
```

### Step 4.2: 阅读算子文档

```bash
# 查找并阅读算子目录下的 md 文档
find ${op_path} -name "*.md" -exec cat {} \;
```

### Step 4.3: 判断覆盖率类型

编译后需要先判断是**全局覆盖率**还是**单算子覆盖率**：

```bash
# 查看覆盖率报告包含的文件路径
lcov --list ops.info_filtered | head -50
```

| 覆盖率类型 | 文件路径特征 | 处理方式 |
|-----------|-------------|---------|
| 单算子覆盖率 | 仅包含当前算子路径 | 直接使用 |
| 全局覆盖率 | 包含多个算子路径 | 需要使用 `lcov --extract` 提取 |

详细提取方法见 [coverage-extraction.md](../coverage-guide/coverage-extraction.md)

### Step 4.4: 分析未覆盖代码

根据 `${interactive_mode}` 选择不同的分析方式：

#### 4.4a 交互模式

当 `${interactive_mode} == "interactive"` 时：

> **⚠️ 强制交互步骤 — 必须向用户询问，禁止跳过**
>
> 在交互模式下，**必须**通过 `question` 工具与用户确认目标文件，**不得**自动决定处理范围或直接生成报告。
>
> - 本步骤是交互模式的核心特征，跳过此步骤违背了用户选择交互模式的意图
> - 即使用户dismiss问卷，也必须记录用户的选择（包括"无选择"），不得自行假设处理范围

1. **获取文件覆盖率清单**
   ```bash
   # 提取每个文件的覆盖率，按覆盖率升序排列（未覆盖优先）
   lcov --list ops.info_filtered | grep -E "^\s*.+\.(cpp|h)$" | awk '{print $1, $NF}' | sort -t: -k2 -n
   ```

2. **存储文件覆盖率清单**
   ```bash
   # 存储到临时文件
   lcov --list ops.info_filtered | grep -E "^\s*.+\.(cpp|h)$" > /tmp/cannbot_${op_name}/coverage_files.txt
   ```

3. **⚠️ 询问用户选择目标文件（强制步骤，不可跳过）**
   
   **立即**使用 `question` 工具询问用户选择要提升覆盖率的文件：
   - 问卷配置参考 `assets/coverage_files_question.json`
   - 将不满足覆盖率标准的文件作为选项列出
   - 每个选项显示文件名和覆盖率
   - 用户选择的文件存储到 `/tmp/cannbot_${op_name}/target_files.txt`
   
   **如果用户 dismiss 问卷或选择"不处理"**：
   - 明确记录用户的选择状态（如"用户未选择目标文件，结束覆盖率提升流程"）
   - **不得**自行假设处理全部文件或继续后续步骤
   - 可询问用户是否只需生成报告或结束流程

4. **获取选中文件的未覆盖代码**
   ```bash
   # 针对每个目标文件提取未覆盖行
   for file in $(cat /tmp/cannbot_${op_name}/target_files.txt); do
     lcov --list ops.info_filtered | grep "${file}" | grep ":0"
   done
   ```

5. **分析分支条件** — 识别进入该分支需要的参数组合
6. **设计测试用例** — 参考 [test-implementation.md](../coverage-guide/test-implementation.md)

#### 4.4b 自动模式

当 `${interactive_mode} == "auto"` 时：

1. **获取未覆盖代码清单**
   ```bash
   lcov --list ops.info_filtered | grep ":0"
   ```
   
2. **分析分支条件** — 识别进入该分支需要的参数组合
3. **设计测试用例** — 参考 [test-implementation.md](../coverage-guide/test-implementation.md)

### Step 4.4.5: Dtype 排列组合校验（仅 op_api）

**当 `${test_model}` 包含 `opapi` 时，执行本步骤**

本步骤用于确保所有支持的 dtype 组合都被覆盖，通过解析算子定义文件自动生成 dtype 组合测试用例。

#### 4.4.5.1 定位算子定义文件

```bash
# 在算子目录下查找 def 文件
find ${op_path}/op_host -name "*_def.cpp"
```

典型路径：`${op_path}/op_host/${op_name}_def.cpp`

#### 4.4.5.2 分析 def 文件获取 dtype 组合

**使用子 Agent 执行分析任务**：

```
任务：分析 ${op_name}_def.cpp 生成 dtype 排列组合

输入：${op_path}/op_host/${op_name}_def.cpp

执行步骤：
1. 提取所有输入 Tensor 的名称和 DataType 列表
2. 根据 def 文件中的约束关系，判断 dtype 约束类型：
   - consistent：所有输入 dtype 必须一致（如 Add/Sub/Mul）
   - independent：输入 dtype 可独立选择（如 MatMul 量化场景）
   - single：单输入算子
3. 生成所有合法 dtype 组合
4. 识别非法 dtype 组合（dtype 不一致、不支持的数据类型）
5. 输出结果格式：
   - JSON 格式的 dtype 组合列表
   - 测试用例代码片段模板

输出到：/tmp/cannbot_${op_name}/dtype_analysis.json
```

子 Agent 完成后检查：
- [ ] dtype 组合列表完整
- [ ] 约束类型判断正确
- [ ] 测试用例模板符合规范

#### 4.4.5.3 分析 dtype 组合结果

查看生成的 JSON 文件，确认：

```bash
cat /tmp/cannbot_${op_name}/${op_name}_dtype_combinations.json
```

关键信息：
- `constraint_type`: dtype 约束类型（`consistent`/`independent`/`single`）
- `valid_combinations`: 合法的 dtype 组合列表
- `invalid_combinations`: 非法的 dtype 组合列表（用于异常用例）

#### 4.4.5.4 补充 dtype 组合测试用例

根据生成的测试用例模板，补充到 `test_aclnn_${op_name}.cpp`：

**补充原则**：
- 合法组合：添加 `EXPECT_EQ(..., ACL_SUCCESS)` 用例
- 非法组合：添加 `EXPECT_EQ(..., ACLNN_ERR_PARAM_INVALID)` 用例
- 每种 dtype 组合至少一个测试用例
- 优先补充覆盖率报告中标记为 `:0` 的 dtype 分支

**示例**：

```cpp
// 合法 dtype 组合
TEST_F(l2_add_test, case_add_float) {
    auto x = TensorDesc({2, 3}, ACL_FLOAT, ACL_FORMAT_ND);
    auto y = TensorDesc({2, 3}, ACL_FLOAT, ACL_FORMAT_ND);
    auto out = TensorDesc({2, 3}, ACL_FLOAT, ACL_FORMAT_ND);
    auto ut = OP_API_UT(aclnnAdd, INPUT(x, y), OUTPUT(out));
    uint64_t workspace_size = 0;
    EXPECT_EQ(ut.TestGetWorkspaceSize(&workspace_size), ACL_SUCCESS);
}

// 非法 dtype 组合
TEST_F(l2_add_test, case_add_dtype_mismatch) {
    auto x = TensorDesc({2, 3}, ACL_FLOAT, ACL_FORMAT_ND);
    auto y = TensorDesc({2, 3}, ACL_FLOAT16, ACL_FORMAT_ND);
    auto out = TensorDesc({2, 3}, ACL_FLOAT, ACL_FORMAT_ND);
    auto ut = OP_API_UT(aclnnAdd, INPUT(x, y), OUTPUT(out));
    uint64_t workspace_size = 0;
    EXPECT_EQ(ut.TestGetWorkspaceSize(&workspace_size), ACLNN_ERR_PARAM_INVALID);
}
```

#### 4.4.5.5 验证 dtype 覆盖率

补充用例后，重新编译并验证 dtype 相关分支覆盖率：

```bash
# 编译并生成覆盖率
bash build.sh -u --opapi --ops=${op_name} --soc=${soc_type} --cov

# 检查 dtype 相关分支覆盖率
lcov --list ops.info_filtered | grep -E "dtype|DataType|GetDataType"
```

**覆盖率目标**：
- dtype 分支覆盖率 ≥ 90%
- 所有支持的数据类型都有对应的测试用例

详细指南见 [op-api-ut-guide.md](../ut-guide/op-api-ut-guide.md#dtype-排列组合校验)

### Step 4.5: 迭代补充用例

**用例来源**：
- 已有算子文档中的示例
- 重构前的旧用例
- 算子其它组件的用例
- 未覆盖代码分析结果

**迭代策略**：

| 缺口类型 | 补充策略 |
|---------|---------|
| 异常分支 | 添加 ACLNN_ERR_*/GRAPH_FAILED 用例 |
| dtype分支 | 确保每个 dtype 都有测试 |
| 边界条件 | 添加空tensor、大shape用例 |
| 格式分支 | 添加各 format 的测试用例 |

**完成检查**：
- [ ] 所有新增测例通过
- [ ] 行覆盖率 >= 80%
- [ ] 函数覆盖率 >= 80%
