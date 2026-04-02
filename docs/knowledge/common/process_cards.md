# 过程卡片（上下文压缩后防遗忘）

> **核心指令**：长会话后或上下文压缩后，**禁止凭记忆执行关键流程**。必须先用 `/命令` 重新加载 skill，再执行。

### cannsim 仿真流程
- 调用：`/cannsim`
- 关键步骤：Build → Install(`--install-path`) → **Sync 4 类文件** → Compile(链接 proto) → 执行(wrapper script)
- 致命陷阱：`ASCEND_CUSTOM_OPP_PATH` 不可含 `:`；`binary_info_config.json` key 必须 PascalCase

### 编译流程
- 调用：`/compile`
- 关键步骤：`build.sh --pkg --soc=<soc> --ops=<op> -j16`
- 致命陷阱：build 报成功但 kernel .o 可能未生成；检查 `build_out/` 下实际产物

### TTK 测试流程
- 调用：`/ttk`
- 关键步骤：搜索/生成 CSV → 安装 .run 包 → 执行 TTK → 解析结果
- 致命陷阱：CSV 必须 `op_api` 模式（含 `api_name` 列）；STC_OPERATOR_NOT_FOUND = 假通过

### 精度验证流程
- 调用：`/precision-verify`
- 关键步骤：运行 golden.py → 对比 cannsim 输出 → 计算 cos_sim/max_abs_err
- 致命陷阱：输出全零 ≠ 精度差，是 kernel 未执行；golden 退出码非 0 时结果不可信

### 测试完整性门禁
- 工具：`python3 scripts/fusion_ops/gate/test_integrity.py`
- 测试前：`--pre-check --op <op> --soc <soc> --cann $CANN --vendor <vendor>`
- 测试后：`--post-check --results-dir <dir>`

### 分步编译流程
- Phase 1: host tiling + kernel 骨架 → compile 验证（compile_debugger phase=1 只修 host/骨架）
- Phase 2: kernel 计算逻辑 → compile 验证（compile_debugger phase=2 只修 kernel）
- 致命陷阱：Phase 1 debugger 禁止写计算逻辑；Phase 2 debugger 禁止改 tiling

### API 行为解释（关键规则 #9）
- 讨论任何 Ascend C API 语义前，**必须先 Read 对应 api_reference 文档**
- 文档位置：`docs/knowledge/api_reference_{regbase,membase,host,dag,sync}.md`
- 致命陷阱：凭代码模式推断 API 含义会得出相反结论（如 SetCtrlSpr<60> 的 0/1 含义）
- 子 Agent（precision_debugger / compile_debugger）已内置条件加载表，按 SoC 和错误上下文自动选文档
