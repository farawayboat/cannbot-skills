---
name: ascendc-remote-exec
description: Execute AscendC operator build/run/test on a remote Ascend 950 NPU device over SSH using the shared remote_ops.py workflow.
---

# Remote Execution on Ascend Device

通过 SSH 在远程 Ascend 950 设备上编译、运行和验证算子。推荐使用共享脚本层 `skills/ascendc-remote-exec/scripts/remote_ops.py`，它封装了 `ssh` / `scp` / `rsync` 的统一流程。

## Recommended Workflow

1. `probe` - 检查 SSH、`project_base`、`cann_path` 和 Docker 是否可用。
2. `prepare` - 同步代码到远端工作区。
3. `run` - 执行 profile 定义的 build / run / verify 阶段。
4. `collect` - 拉回输出和报告。
5. `cycle` - 一次性完成 `prepare + run + collect`。
6. `exec` - 调试用的单次远端命令。

首选入口：

```bash
python3 skills/ascendc-remote-exec/scripts/remote_ops.py --profile hc_pre probe
python3 skills/ascendc-remote-exec/scripts/remote_ops.py --profile hc_pre prepare fragment compute_cube_mm_rms
python3 skills/ascendc-remote-exec/scripts/remote_ops.py --profile hc_pre run fragment compute_cube_mm_rms
python3 skills/ascendc-remote-exec/scripts/remote_ops.py --profile hc_pre collect fragment compute_cube_mm_rms
python3 skills/ascendc-remote-exec/scripts/remote_ops.py --profile hc_pre cycle fragment compute_cube_mm_rms
```

对于 `output/direct_probe_case_a` 这类直调目录，使用 `direct_invoke_dir`：

```bash
python3 skills/ascendc-remote-exec/scripts/remote_ops.py --profile direct_invoke_dir --project-root output/direct_probe_case_a prepare main direct_probe_case_a
python3 skills/ascendc-remote-exec/scripts/remote_ops.py --profile direct_invoke_dir --project-root output/direct_probe_case_a run main direct_probe_case_a
python3 skills/ascendc-remote-exec/scripts/remote_ops.py --profile direct_invoke_dir --project-root output/direct_probe_case_a collect main direct_probe_case_a
```

## Script Layer

`skills/ascendc-remote-exec/scripts/remote_ops.py` 是共享入口，`remote_lib.py` 提供 SSH 传输原语，profile 模块负责把 `hc_pre` 这类项目特有流程映射到统一执行模型。

推荐的职责分层：

- `remote_lib.py` 负责 `ssh` / `scp` / `rsync`
- `remote_ops.py` 负责 `probe` / `prepare` / `run` / `collect` / `cycle` / `exec`
- `scripts/profiles/` 负责不同算子的目录、阶段和命令定义

## Supported Profiles

- `hc_pre`
  - 继续用于现有 `hc_pre` 主工程和 fragment 目录
- `fragment_direct_invoke`
  - 保持 manifest-driven；依赖 `unit_manifest.json` 和 `case_registry.json`
- `direct_invoke_dir`
  - 面向已经存在的直调目录，不需要额外 manifest

## Direct-Directory Minimum Contract

`direct_invoke_dir` 消费的最小契约如下：

- 目录根下必须存在 `build.sh`
- 必须存在 `scripts/gen_data.py`
- 可选 `scripts/verify_result.py`
- 默认二进制路径为 `build/<目录名>`
- 默认输出目录为 `output/`
- 默认报告文件为 `output/remote_run_report.json`

如果现有目录还不满足这个最小契约，有两种推荐做法：

1. 参考 `ascendc-fragment-direct-invoke` 生成兼容目录结构
2. 对现有目录做轻量补齐，再交给 `direct_invoke_dir`

## Config

配置文件路径仍是 `skills/ascendc-remote-exec/remote-exec.json`，但当前 skill 只描述 SSH 目标和远端工作区参数，不再描述 relay / tunnel。

```json
{
  "ssh_target": "ascend950",
  "project_base": "/home/chendunyang",
  "cann_path": "/home/zhulei/ascend-toolkit/latest",
  "default_container": "chendunyang",
  "timeouts": {
    "probe": 15,
    "sync": 120,
    "build": 600,
    "run": 600,
    "verify": 120,
    "collect": 120
  }
}
```

`npu_arch` is not part of the shared SSH contract above. If a local wrapper still needs it, treat it as an optional wrapper-specific field rather than the canonical skill example.

## Notes

- 宿主机负责准备和编译，容器负责运行和验证
- profile 机制是为了让后续算子复用同一套 SSH 工具层
- 推荐命令始终以 `skills/ascendc-remote-exec/scripts/remote_ops.py` 为准
