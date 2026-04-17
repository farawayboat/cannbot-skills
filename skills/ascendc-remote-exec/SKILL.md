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

## Script Layer

`skills/ascendc-remote-exec/scripts/remote_ops.py` 是共享入口，`remote_lib.py` 提供 SSH 传输原语，profile 模块负责把 `hc_pre` 这类项目特有流程映射到统一执行模型。

推荐的职责分层：

- `remote_lib.py` 负责 `ssh` / `scp` / `rsync`
- `remote_ops.py` 负责 `probe` / `prepare` / `run` / `collect` / `cycle` / `exec`
- `scripts/profiles/` 负责不同算子的目录、阶段和命令定义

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

## Legacy hc_pre Path

`output/hc_pre/scripts/remote_exec.py` 和 `output/hc_pre/scripts/remote_build_run.py` 保留为 `hc_pre` 专用历史路径。它们有价值的地方是记录了旧的实现细节和迁移过程，但它们不再是推荐入口。

如果要继续看旧流程，请把它当成 legacy 参考，而不是当前标准。

## Notes

- 宿主机负责准备和编译，容器负责运行和验证
- profile 机制是为了让后续算子复用同一套 SSH 工具层
- 推荐命令始终以 `skills/ascendc-remote-exec/scripts/remote_ops.py` 为准
