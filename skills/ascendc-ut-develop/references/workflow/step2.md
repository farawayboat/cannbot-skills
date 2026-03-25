## Step 2 检查算子现有 UT 框架

### Step 2.1 查看算子目录结构

```bash
# 确认算子目录位置
find ${repo_path} -maxdepth 2 -type d -name ${op_name}
```

```bash
# 使用 tree 一次性查看算子完整目录结构
tree ${op_path}
```

**确认：**
- [ ] 算子是否存在 UT 框架（`ut` 目录是否存在）
- [ ] `${test_model}` 模块的 UT 框架是否存在（`ut/${test_model}` 目录是否存在）

### Step 2.2 编译运行现有用例

> UT 框架不存在时，跳过本步骤，其它任何情况不得跳过！**即使用户要求"重构 UT 框架"，也必须先确认旧框架是否正常。**

如果算子已有 UT 框架，编译、运行 `${test_model}` 模块并获取覆盖率，确认：
- [ ] 编译通过
- [ ] 已有用例全部 PASS
- [ ] 可以获取到覆盖率数据
如果出现异常，**立即**使用 `question` 工具向用户询问策略，内容使用 `assets/workflow/ut_env_invalid.json`，替换其中 `{{error}}` 部分的内容，**除此之外不得有任何修改**
