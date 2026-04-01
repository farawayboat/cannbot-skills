---
name: compile
description: Build an Ascend C operator using build.sh. Use when the user wants to compile, build, or package an operator. Triggers on keywords like "compile", "编译", "build", "构建", "打包".
---

# 编译算子

编译 Ascend C 算子，生成算子包。

## Usage

```bash
/compile <op_name> [--soc <soc>] [--repo <repo_path>]
```

## Workflow

### Step 1: Locate operator

Find the operator directory in the target repo:

```bash
# Search in all repos
ls {workspace_root}/ops-math/*/<op_name>/ 2>/dev/null
ls {workspace_root}/ops-nn/*/<op_name>/ 2>/dev/null
ls {workspace_root}/ops-cv/*/<op_name>/ 2>/dev/null
ls {workspace_root}/ops-transformer/*/<op_name>/ 2>/dev/null
```

### Step 2: Set CANN environment

Read `config.yaml` to get the CANN path (`cann.home` field), then:

```bash
# Read CANN path from config.yaml (do NOT hardcode)
CANN_HOME=$(python3 -c "import yaml; print(yaml.safe_load(open('config.yaml'))['cann']['home'])")
export ASCEND_HOME_PATH="$CANN_HOME"
source "$ASCEND_HOME_PATH/set_env.sh"
```

**Important**: Use `set_env.sh` (root-level), NOT `bin/setenv.bash`. The root-level script sets all required env vars (ASCEND_OPP_PATH, TOOLCHAIN_HOME, PYTHONPATH etc.) needed by the OPC kernel compiler.

### Step 3: Build

```bash
cd <repo_path> && bash build.sh --pkg --soc=<target_soc> --ops=<op_name> -j16
```

Default SoC is `ascend950`. Override with `--soc ascend910b` if needed.

### Step 4: Report result

- On success: Report build output location and package path
- On failure: Show the relevant compiler error and suggest fixes

## Common Options

| Option | Description |
|--------|-------------|
| `--pkg` | Build operator package |
| `--soc=<soc>` | Target SoC (ascend950, ascend910b) |
| `--ops=<name>` | Specific operator to build |
| `-j16` | Parallel build threads |
| `--ophost_test` | Build and run host-side unit tests |
| `--opkernel_test` | Build and run kernel-side unit tests |

## Build Types

```bash
# Full package build
bash build.sh --pkg --soc=ascend950 --ops=<op_name> -j16

# Host unit tests (InferShape + Tiling)
bash build.sh --ophost_test --soc=ascend950 --ops=<op_name>

# Kernel unit tests
bash build.sh --opkernel_test --soc=ascend950 --ops=<op_name>
```
