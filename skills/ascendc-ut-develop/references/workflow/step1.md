## Step 1 了解当前仓库信息

### Step 1.1 阅读基础知识文档

如果文档 `references/${repo_type}/${repo_type}.md` 存在，立即阅读。

### Step 1.2 提取支持的 SoC 列表

```bash
grep "SUPPORT_COMPUTE_UNIT_SHORT" ${repo_path}/build.sh | sed 's/.*(\(.*\)).*/\1/' | tr -d '"' | tr ',' '\n'
```

soc 和 arch 对应关系
| soc | arch |
|-----|------|
| ascend310p | arch20 |
| ascend910b | arch32 |
| ascend910_93 | arch32 |
| ascend950 | arch35 |

当 `${arch_type}` 为 `all` 时，`soc=ascend310p,ascend910b,ascend910_93,ascend950`

### Step 1.3 学习编译命令

```bash
bash build.sh -h # 查看完整的输出，不要截断
```

UT 有两种模式：
1. 编译并运行：编译代码+导入运行时环境变量+执行可执行文件。适用于大部分情况，仅这种模式下可以统计覆盖率
2. 仅编译，不运行：编译代码。仅适用于框架整改后，快速验证代码是否有编译错误，需要验证用例是否通过、需要统计覆盖率时，不可采用这种模式

**明确以下场景的编译命令：**
- [ ] 单独编译并运行 `${arch_type}` 模块的用例
- [ ] 编译、运行并获取覆盖率
