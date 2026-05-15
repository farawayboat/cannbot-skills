#!/usr/bin/env bash
set -euo pipefail

# Usage:
#   bash scripts/setup_ascend_env.sh \
#     --cann-env /usr/local/Ascend/ascend-toolkit/set_env.sh \
#     --requirements requirements.txt \
#     --data-dir /path/to/data \
#     --venv-dir .venv \
#     --skip-pip \
#     --refresh-env-md
#
# Notes:
# - Ensures Log_docs/ and mig_docs/ exist at startup (mkdir -p).
# - env.md is always written to mig_docs/env.md; Log_docs/ is for Log_error.md etc.
# - Creates/uses a Python virtualenv (default: .venv) and installs deps into it.
# - It only prepares/checks environment. It does NOT compile or run model inference.
# - If --skip-pip is set, dependency installation is skipped.
#
# 交叉引用（与交付文档对齐）:
# - --data-dir: 应与目标仓库 mig_docs/Mig_Readme.md §3.1「本地路径」一致（短测/冒烟/数据就绪自检常用根目录）。
# - 数据集用途与下载过程: 写在 mig_docs/Mig_Readme.md §3.1 / §3.2；报告摘要见 Mig_report.md §2.1；对比表见 Compare.md §2.4。
# - 命令模板: skill/part-08-commands.md「一键环境配置脚本」「部署/基准测试」。
# - 沙箱: 在 Cursor/IDE 沙箱内 npu-smi info、atc --version 常检测不到或不稳定；须在本机终端（沙箱外）用同一命令复检（skill/part-03-environment.md §4.0.1）。

SCRIPT_NAME="$(basename "$0")"
REQUIREMENTS_FILE="requirements.txt"
CANN_ENV_FILE=""
DATA_DIR=""
VENV_DIR=".venv"
SKIP_PIP=0
ERROR_LOG_PATH="Log_docs/Log_error.md"
ENV_MD_PATH=""
REFRESH_ENV_MD=0
NEED_GENERATE_ENV_MD=0
SET_ENV_USED=""
NPU_SMI_OUT=""
ATC_VER_OUT=""
SYSTEM_PY_VER=""

PASS_COUNT=0
FAIL_COUNT=0

green() { printf '\033[0;32m%s\033[0m\n' "$*"; }
red()   { printf '\033[0;31m%s\033[0m\n' "$*"; }
yellow(){ printf '\033[1;33m%s\033[0m\n' "$*"; }

log_info() { printf '[INFO] %s\n' "$*"; }
log_pass() { PASS_COUNT=$((PASS_COUNT + 1)); green "[PASS] $*"; }
get_error_suggestion() {
  case "$1" in
    *"Python not found"*)
      echo "请确认已安装 Python（建议 3.8+）并加入 PATH，然后重新运行脚本。"
      ;;
    *"Failed to create virtual environment"*)
      echo "检查 Python venv 模块是否可用，以及对虚拟环境目录是否有写权限。"
      ;;
    *"Python not found in venv"*)
      echo "虚拟环境目录可能损坏，建议删除 ${VENV_DIR} 后重新运行脚本创建 venv。"
      ;;
    *"pip install failed"*)
      echo "检查 requirements.txt 内容、网络/代理与 PyPI 源配置，必要时手动逐个模块安装。"
      ;;
    *"requirements file not found"*)
      echo "确认 requirements.txt 路径无误，或通过 --requirements 显式指定文件路径。"
      ;;
    *"CANN env script not found"*)
      echo "请检查 set_env.sh 路径是否正确，或根据实际 Ascend 安装路径更新 --cann-env 参数。"
      ;;
    *"CANN env loaded"*)
      echo ""
      ;;
    *"Ascend toolkit env variables"*)
      echo "执行 set_env 后应设置 ASCEND_TOOLKIT_HOME/ASCEND_INSTALL_PATH，若未设置请检查 Ascend 安装与 set_env 内容。"
      ;;
    *"npu-smi not found in PATH"*)
      echo "npu-smi 未在 PATH 中，可能驱动未正确安装或 set_env 未生效，请按驱动安装手册检查。若在 Cursor/IDE 沙箱等受限会话中执行，请在本机终端（沙箱外）重跑 npu-smi info 后再下结论（skill part-03 §4.0.1）。"
      ;;
    *"npu-smi exists but 'npu-smi info' failed"*)
      echo "设备不可见或驱动异常，建议检查板卡连接、驱动状态及系统日志。若在沙箱内失败，请在本机终端（沙箱外）重跑 npu-smi info 对比；沙箱内常无设备信息。"
      ;;
    *"atc not found in PATH"*)
      echo "未找到 atc，请检查 CANN/ascend-toolkit 是否安装完整，并确认 set_env 已正确配置 PATH。若在沙箱内检测不到，请在本机终端（沙箱外）执行 atc --version 与 command -v atc 后再下结论。"
      ;;
    *"atc exists but '--version' failed"*)
      echo "atc 执行失败，建议单独运行 'atc --version' 查看详细错误，并按 CANN 文档排查。若在沙箱内失败，请到沙箱外重跑 atc --version 查看真实报错。"
      ;;
    *"Python module self-check failed"*)
      echo "虚拟环境中的依赖不完整，建议重新安装 requirements.txt 或逐个模块检查导入。"
      ;;
    *"data dir not found"*)
      echo "请确认数据目录路径正确且可访问，或在命令中更新 --data-dir 参数。"
      ;;
    *)
      echo "请根据上述错误信息检查配置与环境，或结合 CANN/Ascend 官方文档进一步排查。"
      ;;
  esac
}

log_error_to_file() {
  local msg="$1"
  local suggest
  suggest="$(get_error_suggestion "$msg")"
  local log_dir
  log_dir="$(dirname "$ERROR_LOG_PATH")"
  if [[ ! -d "$log_dir" ]]; then
    mkdir -p "$log_dir"
  fi
  {
    printf '### Error Report - %s\n\n' "$(date '+%Y-%m-%d %H:%M:%S')"
    printf '-- **ERROR**: %s\n' "$msg"
    printf '-- **POSSIBLE_CAUSE**: %s\n' "$suggest"
    printf '-- **TRY_STEPS**: %s\n' "请根据 POSSIBLE_CAUSE 先尝试：检查配置/路径/环境变量，并在终端单独执行相关命令(如 \`atc --version\`、\`npu-smi info\`、\`python -m pip ...\`) 观察详细报错。若当前在沙箱内且 npu-smi/atc 检测不到信息：到沙箱外（本机）用同一命令复检后再写入 env.md。"
    printf '-- **FINAL_SOLUTION**: %s\n\n' "（解决后请在此补充最终有效的处理方式，便于后续复用。）"
    printf '---\n\n'
  } >>"$ERROR_LOG_PATH"
}

log_fail() { FAIL_COUNT=$((FAIL_COUNT + 1)); red "[FAIL] $*"; log_error_to_file "$*"; }

usage() {
  cat <<EOF
${SCRIPT_NAME} - Ascend environment one-click setup/check

Options:
  --cann-env <path>      Path to CANN set_env.sh (optional, auto-detect if omitted)
  --requirements <path>  pip requirements file (default: requirements.txt)
  --data-dir <path>      Data directory for test-readiness check (optional)
  --venv-dir <path>      Path to Python virtualenv (default: .venv)
  --skip-pip             Skip pip install
  --refresh-env-md       Force regenerate env.md after checks (always under mig_docs/)
  -h, --help             Show this help
EOF
}

parse_args() {
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --cann-env)
        CANN_ENV_FILE="${2:-}"
        shift 2
        ;;
      --requirements)
        REQUIREMENTS_FILE="${2:-}"
        shift 2
        ;;
      --data-dir)
        DATA_DIR="${2:-}"
        shift 2
        ;;
      --venv-dir)
        VENV_DIR="${2:-}"
        shift 2
        ;;
      --skip-pip)
        SKIP_PIP=1
        shift
        ;;
      --refresh-env-md)
        REFRESH_ENV_MD=1
        shift
        ;;
      -h|--help)
        usage
        exit 0
        ;;
      *)
        log_fail "Unknown argument: $1"
        usage
        exit 2
        ;;
    esac
  done
}

ensure_migration_dirs() {
  mkdir -p Log_docs mig_docs
}

resolve_env_md_path() {
  ENV_MD_PATH="mig_docs/env.md"
}

ensure_env_md_parent() {
  mkdir -p "$(dirname "$ENV_MD_PATH")"
}

step_env_md_first() {
  ensure_env_md_parent
  if [[ "$REFRESH_ENV_MD" -eq 1 ]]; then
    log_info "--refresh-env-md: will regenerate ${ENV_MD_PATH} after environment checks."
    NEED_GENERATE_ENV_MD=1
    return 0
  fi
  if [[ -f "$ENV_MD_PATH" ]]; then
    log_info "Found ${ENV_MD_PATH} — reading existing snapshot (preview):"
    head -n 40 "$ENV_MD_PATH" | sed 's/^/  | /'
    local rest
    rest="$(($(wc -l < "$ENV_MD_PATH" 2>/dev/null || echo 0) - 40))"
    if [[ "$rest" -gt 0 ]]; then
      log_info "  | ... (${rest} more lines; open file for full content)"
    fi
    NEED_GENERATE_ENV_MD=0
    log_info "Using existing env.md; it will not be overwritten. Use --refresh-env-md to regenerate."
  else
    log_info "env.md not found — will run checks and write ${ENV_MD_PATH}."
    NEED_GENERATE_ENV_MD=1
  fi
}

write_env_md_snapshot() {
  if [[ "$NEED_GENERATE_ENV_MD" -ne 1 ]]; then
    return 0
  fi
  ensure_env_md_parent
  local ts th ip venv_py sys_py set_env summary
  ts="$(date '+%Y-%m-%d %H:%M:%S')"
  th="${ASCEND_TOOLKIT_HOME:-}"
  ip="${ASCEND_INSTALL_PATH:-}"
  venv_py="${PYTHON_BIN:-}"
  sys_py="${SYSTEM_PY_VER:-}"
  set_env="${SET_ENV_USED:-}"
  summary="PASS=${PASS_COUNT} FAIL=${FAIL_COUNT}"
  [[ -n "$venv_py" ]] || venv_py="(venv python not resolved)"
  [[ -n "$sys_py" ]] || sys_py="(not captured)"
  [[ -n "$set_env" ]] || set_env="(not loaded)"

  {
    echo "# 环境快照（env.md）"
    echo ""
    echo "> 由 \`scripts/setup_ascend_env.sh\` 根据本机检测生成/更新。可人工补充说明；勿提交敏感信息。"
    echo ""
    echo "## 元信息"
    echo ""
    echo "- **generated_at**: ${ts}"
    echo "- **check_summary**: ${summary}"
    echo "- **set_env**: \`${set_env}\`"
    echo "- **requirements**: \`${REQUIREMENTS_FILE}\`"
    echo "- **venv_dir**: \`${VENV_DIR}\`"
    if [[ -n "$DATA_DIR" ]]; then
      echo "- **data_dir**: \`${DATA_DIR}\`"
    else
      echo "- **data_dir**: *(未指定)*"
    fi
    echo ""
    echo "## Ascend / CANN（set_env 后）"
    echo ""
    if [[ -n "$th" ]]; then
      echo "- **ASCEND_TOOLKIT_HOME**: \`${th}\`"
    else
      echo "- **ASCEND_TOOLKIT_HOME**: *(未设置)*"
    fi
    if [[ -n "$ip" ]]; then
      echo "- **ASCEND_INSTALL_PATH**: \`${ip}\`"
    else
      echo "- **ASCEND_INSTALL_PATH**: *(未设置)*"
    fi
    echo ""
    echo "## Python"
    echo ""
    echo "- **system_python**: ${sys_py}"
    echo "- **venv_python**: \`${venv_py}\`"
    echo ""
    echo "## npu-smi info（原始输出）"
    echo ""
    echo '```text'
    echo "${NPU_SMI_OUT:-(not captured)}"
    echo '```'
    echo ""
    echo "## atc --version（原始输出）"
    echo ""
    echo '```text'
    echo "${ATC_VER_OUT:-(not captured)}"
    echo '```'
    echo ""
  } >"$ENV_MD_PATH"
  log_info "Wrote environment snapshot to ${ENV_MD_PATH}"
}

detect_cann_env() {
  if [[ -n "$CANN_ENV_FILE" ]]; then
    return
  fi
  local candidates=(
    "/usr/local/Ascend/ascend-toolkit/set_env.sh"
    "/usr/local/Ascend/nnae/set_env.sh"
    "/usr/local/Ascend/latest/set_env.sh"
  )
  for f in "${candidates[@]}"; do
    if [[ -f "$f" ]]; then
      CANN_ENV_FILE="$f"
      break
    fi
  done
}

setup_python_and_pip() {
  if command -v python3 >/dev/null 2>&1; then
    PYTHON_BIN="python3"
  elif command -v python >/dev/null 2>&1; then
    PYTHON_BIN="python"
  else
    log_fail "Python not found"
    return
  fi
  SYSTEM_PY_VER="$($PYTHON_BIN --version 2>&1)"
  log_pass "System Python found: ${SYSTEM_PY_VER}"

  # create/use venv
  if [[ -n "$VENV_DIR" ]]; then
    if [[ ! -d "$VENV_DIR" ]]; then
      log_info "Creating virtual environment at '${VENV_DIR}' ..."
      if "$PYTHON_BIN" -m venv "$VENV_DIR"; then
        log_pass "Virtual environment created: ${VENV_DIR}"
      else
        log_fail "Failed to create virtual environment at '${VENV_DIR}'"
        return
      fi
    else
      log_info "Using existing virtual environment: ${VENV_DIR}"
    fi

    if [[ -x "${VENV_DIR}/bin/python" ]]; then
      PYTHON_BIN="${VENV_DIR}/bin/python"
      log_pass "Use venv Python: ${PYTHON_BIN}"
      log_info "Activate command (manual shells): source ${VENV_DIR}/bin/activate"
    else
      log_fail "Python not found in venv: ${VENV_DIR}/bin/python"
      return
    fi
  fi

  if [[ "$SKIP_PIP" -eq 1 ]]; then
    yellow "[WARN] Skip pip install by --skip-pip"
    return
  fi

  if [[ -f "$REQUIREMENTS_FILE" ]]; then
    log_info "Installing dependencies from ${REQUIREMENTS_FILE} ..."
    if "$PYTHON_BIN" -m pip install -r "$REQUIREMENTS_FILE"; then
      log_pass "pip dependencies installed"
    else
      log_fail "pip install failed: ${REQUIREMENTS_FILE}"
    fi
  else
    yellow "[WARN] requirements file not found: ${REQUIREMENTS_FILE} (skip install)"
  fi
}

load_cann_env() {
  detect_cann_env
  if [[ -n "$CANN_ENV_FILE" && -f "$CANN_ENV_FILE" ]]; then
    # shellcheck disable=SC1090
    source "$CANN_ENV_FILE"
    SET_ENV_USED="$CANN_ENV_FILE"
    log_pass "CANN env loaded: ${CANN_ENV_FILE}"
  else
    log_fail "CANN env script not found. Use --cann-env to specify set_env.sh"
  fi
}

check_ascend_toolkit() {
  local toolkit_home="${ASCEND_TOOLKIT_HOME:-}"
  local install_path="${ASCEND_INSTALL_PATH:-}"

  if [[ -n "$toolkit_home" && -d "$toolkit_home" ]]; then
    log_pass "ASCEND_TOOLKIT_HOME set: ${toolkit_home}"
  elif [[ -n "$install_path" && -d "$install_path" ]]; then
    log_pass "ASCEND_INSTALL_PATH set: ${install_path}"
  else
    log_fail "Ascend toolkit env variables (ASCEND_TOOLKIT_HOME/ASCEND_INSTALL_PATH) not set or path not found. Please check set_env."
  fi

  # best-effort search for atc under toolkit home
  if [[ -n "$toolkit_home" && -d "$toolkit_home" ]]; then
    local atc_path
    atc_path="$(find "$toolkit_home" -name atc -type f 2>/dev/null | head -n 1 || true)"
    if [[ -n "$atc_path" ]]; then
      log_pass "Detected atc under ASCEND_TOOLKIT_HOME: ${atc_path}"
    else
      yellow "[WARN] Cannot find 'atc' under ASCEND_TOOLKIT_HOME (best-effort check)."
    fi
  fi
}

check_npu_smi() {
  if command -v npu-smi >/dev/null 2>&1; then
    set +e
    NPU_SMI_OUT="$(npu-smi info 2>&1)"
    local rc=$?
    set -e
    if [[ $rc -eq 0 ]]; then
      log_pass "npu-smi info ok"
    else
      log_fail "npu-smi exists but 'npu-smi info' failed"
    fi
  else
    NPU_SMI_OUT="npu-smi not found in PATH"
    log_fail "npu-smi not found in PATH"
  fi
}

check_atc() {
  if command -v atc >/dev/null 2>&1; then
    set +e
    ATC_VER_OUT="$(atc --version 2>&1)"
    local rc=$?
    set -e
    if [[ $rc -eq 0 ]]; then
      log_pass "atc --version ok"
    else
      log_fail "atc exists but '--version' failed"
    fi
  else
    ATC_VER_OUT="atc not found in PATH"
    log_fail "atc not found in PATH"
  fi
}

check_python_imports() {
  if "${PYTHON_BIN:-python}" - <<'PY'
import importlib
modules = ["numpy"]
for m in modules:
    importlib.import_module(m)
print("ok")
PY
  then
    log_pass "Python module self-check ok (numpy)"
  else
    log_fail "Python module self-check failed"
  fi
}

check_data_dir() {
  if [[ -z "$DATA_DIR" ]]; then
    yellow "[WARN] --data-dir not provided, skip data readiness check"
    return
  fi
  if [[ -d "$DATA_DIR" ]]; then
    log_pass "data dir exists: ${DATA_DIR}"
  else
    log_fail "data dir not found: ${DATA_DIR}"
  fi
}

print_summary() {
  echo
  echo "================ Summary ================"
  echo "PASS: ${PASS_COUNT}"
  echo "FAIL: ${FAIL_COUNT}"
  if [[ "$FAIL_COUNT" -eq 0 ]]; then
    green "Environment is ready for direct test."
    exit 0
  else
    red "Environment is NOT fully ready."
    echo "Next actions:"
    echo "1) Fix FAIL items above"
    echo "2) Re-run ${SCRIPT_NAME}"
    exit 1
  fi
}

main() {
  parse_args "$@"
  ensure_migration_dirs
  resolve_env_md_path
  step_env_md_first
  load_cann_env
  check_ascend_toolkit
  setup_python_and_pip
  check_npu_smi
  check_atc
  check_python_imports
  check_data_dir
  write_env_md_snapshot
  print_summary
}

main "$@"
