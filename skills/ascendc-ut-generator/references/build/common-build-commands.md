# 通用编译命令参考

> 以下为所有算子仓通用的编译命令模式。仓库特有命令见各仓库适配器。

---

## 通用 UT 编译

```bash
# 编译并运行所有 UT
bash build.sh -u

# 编译指定 SoC 的 UT
bash build.sh -u --soc=<soc_version>

# 编译指定算子的 UT
bash build.sh -u --soc=<soc_version> --ops=<op_name>
```

---

## 按层测试

```bash
# op_host 层
bash build.sh --ophost_test --soc=<soc> --ops=<op>

# op_api 层
bash build.sh --opapi_test --soc=<soc> --ops=<op>

# op_kernel 层
bash build.sh --opkernel_test --soc=<soc> --ops=<op>

# op_graph 层（如支持）
bash build.sh --opgraph_test --soc=<soc> --ops=<op>

# 组合测试
bash build.sh --ophost_test --opapi_test --soc=<soc> --ops=<op>
```

---

## 常用选项

| 选项 | 说明 |
|------|------|
| `--cov` | 启用覆盖率统计 |
| `--noexec` | 只编译不执行 |
| `--asan` | 启用 ASAN 内存检测 |
| `-O0` / `-O3` | 编译优化级别 |
| `-j8` / `-j16` | 并行编译线程数 |

**示例**：
```bash
# 启用覆盖率
bash build.sh -u --soc=ascend910b --ops=abs --cov

# 只编译不执行
bash build.sh -u --soc=ascend910b --ops=abs --noexec

# 调试级别编译
bash build.sh -u --ophost_test --noexec -O0 -j8
```

---

## 帮助命令

```bash
# 查看帮助
bash build.sh -h

# 查看测试相关帮助
bash build.sh --help test

# 查看打包相关帮助
bash build.sh --help pkg
```

---

## 覆盖率提取

> 详细说明见 [coverage-extraction-guide.md](../coverage-enhancement/coverage-extraction-guide.md)

---

## 常见 SoC 版本

| SoC 版本 | 芯片型号 | 架构目录 |
|----------|----------|----------|
| ascend910b | Ascend910B | arch32 |
| ascend910_93 | Ascend910_93 | arch32 |
| ascend950 | Ascend950DT | arch35 |
| ascend310b | Ascend310B | - |
| ascend310p | Ascend310P | - |

> 各仓库特有 SoC 版本见对应仓库适配器
