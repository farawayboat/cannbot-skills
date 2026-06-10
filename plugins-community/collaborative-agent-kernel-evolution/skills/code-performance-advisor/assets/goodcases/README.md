# goodcases —— 优质算子案例库（按需获取，不随仓库分发）

> ⚠️ 本目录原先内置 KernelStorm 优质算子案例库（`kernelstorm_cases/level{1,2,3}/<Category>/<OpName>/`，含大量 `.cpp/.h` 算子代码与 CANN-1.0 许可证头）。
> 为保持社区插件轻量与许可证合规，**该案例库已不再随仓库提交**，改为「按需在本地放置」。
> `code-performance-advisor` 的 `suggest` / `algorithm_redesign` 流程在缺少本目录时会优雅降级（跳过「搜相似优质案例」环节，仅依据规则库给建议）。

## 如何按需启用

1. 获取 KernelStorm 案例库，按原目录形态放到本目录：
   `kernelstorm_cases/level{1,2,3}/<Category>/<OpName>/api_desc.md`
2. 放置前请确保引入文件的许可证头符合本仓库 `CANN-2.0` 要求（参见仓库根 `OAT.xml`），并去除任何二进制资产。
3. 放置后无需额外配置,skill 会自动发现并在需要时检索本目录。
