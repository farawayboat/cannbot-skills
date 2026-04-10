# 过程卡片（上下文压缩后防遗忘）

> **核心指令**：长会话后或上下文压缩后，**禁止凭记忆执行关键流程**。必须先用 `/命令` 重新加载 skill，再执行。

<!-- @keywords: cannsim, 仿真, 编译流程, Install, Sync, binary_info_config.json, ASCEND_CUSTOM_OPP_PATH, 仿真步骤 -->
### cannsim 仿真流程
- 调用：`/cannsim`
- 关键步骤：Build → Install(`--install-path`) → **Sync 4 类文件** → Compile(链接 proto) → 执行(wrapper script)
- 致命陷阱：`ASCEND_CUSTOM_OPP_PATH` 不可含 `:`；`binary_info_config.json` key 必须 PascalCase

<!-- @keywords: 编译, build.sh, --pkg, --soc, --ops, build_out, kernel .o, 编译产物, j16 -->
### 编译流程
- 调用：`/compile`
- 关键步骤：`build.sh --pkg --soc=<soc> --ops=<op> -j16`
- 致命陷阱：build 报成功但 kernel .o 可能未生成；检查 `build_out/` 下实际产物

<!-- @keywords: TTK, 测试, CSV, op_api, api_name, .run包, STC_OPERATOR_NOT_FOUND, 精度测试, 测试用例 -->
### TTK 测试流程
- 调用：`/ttk`
- 关键步骤：搜索/生成 CSV → 安装 .run 包 → 执行 TTK → 解析结果
- 致命陷阱：CSV 必须 `op_api` 模式（含 `api_name` 列）；STC_OPERATOR_NOT_FOUND = 假通过

<!-- @keywords: 精度验证, golden.py, cos_sim, max_abs_err, cannsim输出, 全零输出, kernel未执行, precision-verify -->
### 精度验证流程
- 调用：`/precision-verify`
- 关键步骤：运行 golden.py → 对比 cannsim 输出 → 计算 cos_sim/max_abs_err
- 致命陷阱：输出全零 ≠ 精度差，是 kernel 未执行；golden 退出码非 0 时结果不可信

<!-- @keywords: gate check, 完整性门禁, test_integrity.py, pre-check, post-check, soc, cann, vendor, results-dir -->
### 测试完整性门禁
- 工具：`python3 scripts/fusion_ops/gate/test_integrity.py`
- 测试前：`--pre-check --op <op> --soc <soc> --cann $CANN --vendor <vendor>`
- 测试后：`--post-check --results-dir <dir>`

<!-- @keywords: 分步编译, Phase1, Phase2, host tiling, kernel骨架, compile_debugger, 两阶段, 禁止跨阶段修改 -->
### 分步编译流程
- Phase 1: host tiling + kernel 骨架 → compile 验证（compile_debugger phase=1 只修 host/骨架）
- Phase 2: kernel 计算逻辑 → compile 验证（compile_debugger phase=2 只修 kernel）
- 致命陷阱：Phase 1 debugger 禁止写计算逻辑；Phase 2 debugger 禁止改 tiling

<!-- @keywords: design_mode, delegated, inline, context.length, config.yaml, 上下文压缩, 设计模式恢复 -->
### design_mode 恢复
- **含义**：`context.length <= 200000` → `delegated`（设计委托子 agent）；`> 200000` 或缺失 → `inline`（MasterAgent 直接设计）
- **压缩后丢失**：Read `config.yaml` 重新读取 `context.length` 推断；用户有明确声明时优先尊重用户声明
- 恢复后向用户确认当前 design_mode，再继续设计步骤

<!-- @keywords: API行为, api_reference, regbase, membase, host, dag, sync, SetCtrlSpr, 文档依据, 禁止猜测 -->
### API 行为解释（关键规则 #9）
- 讨论任何 Ascend C API 语义前，**必须先 Read 对应 api_reference 文档**
- 文档位置：`teams/ascendc-fusion-ops-team/references/api_reference/{platform}/`
- 致命陷阱：凭代码模式推断 API 含义会得出相反结论（如 SetCtrlSpr<60> 的 0/1 含义）
- 子 Agent（precision_debugger / compile_debugger）已内置条件加载表，按 SoC 和错误上下文自动选文档
