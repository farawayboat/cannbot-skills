# Regbase Ops Direct Invoke Quickstart

如果你已经用过 `ops-direct-invoke`，这里主要有三处不同：

- 默认平台是 `ascend950 / regbase`
- 仍然保留 `ascend910b / membase`
- 融合任务先看 `./workflows/references/reference-ops/catalog.md`

启动方式和原模式一致：

```bash
cd ops/teams/regbase-ops-direct-invoke
bash init.sh project opencode
# 或
bash init.sh project claude
```

初始化后先读 [AGENTS.md](./AGENTS.md) 和 [development-guide.md](./workflows/development-guide.md)。
