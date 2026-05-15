param(
    [string]$CannEnv,
    [string]$Requirements = "requirements.txt",
    [string]$DataDir,
    [string]$VenvPath = ".venv",
    [switch]$SkipPip,
    [switch]$RefreshEnvMd
)

# 交叉引用（与交付文档对齐）:
# - -DataDir: 应与目标仓库 mig_docs/Mig_Readme.md §3.1「本地路径」一致（短测/冒烟/数据就绪自检常用根目录）。
# - 数据集用途与下载过程: mig_docs/Mig_Readme.md §3.1 / §3.2；报告摘要 Mig_report.md §2.1；对比表 Compare.md §2.4。
# - 命令模板: skill/part-08-commands.md
# - 沙箱: 在 Cursor/IDE 沙箱内 npu-smi info、atc --version 常检测不到或不稳定；须在本机终端（沙箱外）用同一命令复检（skill/part-03-environment.md §4.0.1）。

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

function Write-Info([string]$msg)  { Write-Host "[INFO] $msg" -ForegroundColor Cyan }
function Write-Pass([string]$msg)  { Write-Host "[PASS] $msg" -ForegroundColor Green }
function Write-Fail([string]$msg)  { Write-Host "[FAIL] $msg" -ForegroundColor Red }
function Write-Warn([string]$msg)  { Write-Host "[WARN] $msg" -ForegroundColor Yellow }

$script:PassCount = 0
$script:FailCount = 0
$script:PythonExe = $null
$script:ErrorLogPath = "Log_docs\Log_error.md"
$script:EnvMdPath = ""
$script:NeedGenerateEnvMd = $false
$script:SetEnvPathUsed = ""
$script:NpuSmiCapture = ""
$script:AtcVersionCapture = ""
$script:SystemPythonVer = ""

function Get-ErrorSuggestion([string]$msg) {
    switch -Regex ($msg) {
        "Python not found" {
            "可能未安装 Python 或未加入 PATH。"
        }
        "Failed to create virtual environment" {
            "可能是 venv 模块不可用或目录无写权限。"
        }
        "Python not found in venv" {
            "虚拟环境目录可能损坏或未正确创建。"
        }
        "pip install failed" {
            "requirements.txt 中某些依赖安装失败，或网络/代理/PyPI 源异常。"
        }
        "requirements file not found" {
            "未找到 requirements.txt 或路径配置错误。"
        }
        "CANN env script not found" {
            "set_env.ps1 路径错误或 Ascend 安装路径未按预期。"
        }
        "CANN env script execution failed" {
            "set_env.ps1 执行过程中发生异常，环境变量可能未完整配置。"
        }
        "Ascend toolkit env variables" {
            "ASCEND_TOOLKIT_HOME/ASCEND_INSTALL_PATH 未设置或目录不存在。"
        }
        "npu-smi not found in PATH" {
            "npu-smi 未加入 PATH，或驱动安装不完整。若在 Cursor/IDE 沙箱等受限会话中执行，请在本机终端（沙箱外）重跑 npu-smi info 后再下结论（skill part-03 §4.0.1）。"
        }
        "npu-smi exists but 'npu-smi info' failed" {
            "设备不可见或驱动/固件异常。若在沙箱内失败，请在本机终端（沙箱外）重跑 npu-smi info 对比；沙箱内常无设备信息。"
        }
        "atc not found in PATH" {
            "atc 未加入 PATH 或 CANN/ascend-toolkit 未正确安装。若在沙箱内检测不到，请在本机终端（沙箱外）执行 atc --version 与 where atc 后再下结论。"
        }
        "atc exists but '--version' failed" {
            "atc 可执行文件存在但运行异常，可能为版本或依赖问题。若在沙箱内失败，请到沙箱外重跑 atc --version 查看真实报错。"
        }
        "Python module self-check failed" {
            "虚拟环境中 Python 依赖不完整或版本不兼容。"
        }
        "data dir not found" {
            "数据目录路径配置错误或目录不存在。"
        }
        default {
            "需要结合具体报错与环境进一步排查。"
        }
    }
}

function Write-ErrorLog([string]$msg) {
    $suggest = Get-ErrorSuggestion -msg $msg
    $timestamp = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
    $logDir = Split-Path -Path $script:ErrorLogPath -Parent
    if (-not (Test-Path $logDir)) {
        New-Item -ItemType Directory -Path $logDir -Force | Out-Null
    }
    $logBlock = @()
    $logBlock += "### Error Report - $timestamp"
    $logBlock += ""
    $logBlock += "- **ERROR**: $msg"
    $logBlock += "- **POSSIBLE_CAUSE**: $suggest"
    $logBlock += "- **TRY_STEPS**: 请根据 POSSIBLE_CAUSE 先尝试：检查配置/路径/环境变量，并在终端单独执行相关命令(如 \`atc --version\`、\`npu-smi info\`、\`python -m pip ...\`) 观察详细报错。若当前在沙箱内且 npu-smi/atc 检测不到信息：**到沙箱外（本机）用同一命令复检**后再写入 env.md。"
    $logBlock += "- **FINAL_SOLUTION**: （解决后请在此补充最终有效的处理方式，便于后续复用。）"
    $logBlock += ""
    $logBlock += "---"
    $logBlock += ""
    Add-Content -Path $script:ErrorLogPath -Value ($logBlock -join "`n")
}

function Mark-Pass([string]$msg) {
    $script:PassCount++
    Write-Pass $msg
}

function Mark-Fail([string]$msg) {
    $script:FailCount++
    Write-Fail $msg
    Write-ErrorLog $msg
}

function Test-CommandExists([string]$name) {
    return $null -ne (Get-Command $name -ErrorAction SilentlyContinue)
}

function Resolve-CannEnv {
    param([string]$InputPath)
    if ($InputPath -and (Test-Path $InputPath)) {
        return (Resolve-Path $InputPath).Path
    }
    $candidates = @(
        "C:\Ascend\ascend-toolkit\set_env.ps1",
        "C:\Ascend\latest\set_env.ps1",
        "C:\Program Files\Ascend\ascend-toolkit\set_env.ps1"
    )
    foreach ($p in $candidates) {
        if (Test-Path $p) { return (Resolve-Path $p).Path }
    }
    return $null
}

function Ensure-MigrationDirs {
    foreach ($d in @("Log_docs", "mig_docs")) {
        if (-not (Test-Path -LiteralPath $d -PathType Container)) {
            New-Item -ItemType Directory -Path $d -Force | Out-Null
            Write-Info "Created directory: $d"
        }
    }
}

function Initialize-EnvMdPath {
    $script:EnvMdPath = Join-Path "mig_docs" "env.md"
}

function Ensure-ParentDirForEnvMd {
    $dir = Split-Path -Path $script:EnvMdPath -Parent
    if (-not (Test-Path $dir)) {
        New-Item -ItemType Directory -Path $dir -Force | Out-Null
    }
}

function Step-EnvMd-First {
    Ensure-ParentDirForEnvMd
    if ($RefreshEnvMd) {
        Write-Info "RefreshEnvMd: will regenerate $($script:EnvMdPath) after environment checks."
        $script:NeedGenerateEnvMd = $true
        return
    }
    if (Test-Path $script:EnvMdPath) {
        Write-Info "Found $($script:EnvMdPath) — reading existing snapshot (preview):"
        $lines = Get-Content -LiteralPath $script:EnvMdPath -ErrorAction SilentlyContinue
        if ($null -eq $lines) { $lines = @() }
        if ($lines -is [string]) { $lines = @($lines) }
        $max = [Math]::Min(40, $lines.Count)
        for ($i = 0; $i -lt $max; $i++) {
            Write-Host ("  | " + $lines[$i])
        }
        if ($lines.Count -gt 40) {
            Write-Info "  | ... ($($lines.Count - 40) more lines; open file for full content)"
        }
        $script:NeedGenerateEnvMd = $false
        Write-Info "Using existing env.md; it will not be overwritten. Use -RefreshEnvMd to regenerate."
    } else {
        Write-Info "env.md not found — will run checks and write $($script:EnvMdPath)."
        $script:NeedGenerateEnvMd = $true
    }
}

function Write-EnvMd-Snapshot {
    if (-not $script:NeedGenerateEnvMd) {
        return
    }
    Ensure-ParentDirForEnvMd
    $ts = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
    $th = $env:ASCEND_TOOLKIT_HOME
    $ip = $env:ASCEND_INSTALL_PATH
    $venvPy = if ($script:PythonExe) { $script:PythonExe } else { "(venv python not resolved)" }
    $sysPy = if ($script:SystemPythonVer) { $script:SystemPythonVer } else { "(not captured)" }
    $setEnv = if ($script:SetEnvPathUsed) { $script:SetEnvPathUsed } else { "(not loaded)" }
    $npuBlock = if ($script:NpuSmiCapture) { $script:NpuSmiCapture.TrimEnd() } else { "(not captured)" }
    $atcBlock = if ($script:AtcVersionCapture) { $script:AtcVersionCapture.TrimEnd() } else { "(not captured)" }
    $summary = "PASS=$($script:PassCount) FAIL=$($script:FailCount)"

    $dataDirMd = if ($DataDir) { "``$DataDir``" } else { "*(未指定)*" }
    $toolkitHomeMd = if ($th) { "``$th``" } else { "*(未设置)*" }
    $installPathMd = if ($ip) { "``$ip``" } else { "*(未设置)*" }

    $content = @()
    $content += "# 环境快照（env.md）"
    $content += ""
    $content += '> 由 `scripts/setup_ascend_env.ps1` 根据本机检测生成/更新。可人工补充说明；勿提交敏感信息。'
    $content += ""
    $content += "## 元信息"
    $content += ""
    $content += "- **generated_at**: $ts"
    $content += "- **check_summary**: $summary"
    $content += "- **set_env**: ``$setEnv``"
    $content += "- **requirements**: ``$Requirements``"
    $content += "- **venv_path**: ``$VenvPath``"
    $content += "- **data_dir**: $dataDirMd"
    $content += ""
    $content += "## Ascend / CANN（set_env 后）"
    $content += ""
    $content += "- **ASCEND_TOOLKIT_HOME**: $toolkitHomeMd"
    $content += "- **ASCEND_INSTALL_PATH**: $installPathMd"
    $content += ""
    $content += "## Python"
    $content += ""
    $content += "- **system_python**: $sysPy"
    $content += "- **venv_python**: ``$venvPy``"
    $content += ""
    $content += "## npu-smi info（原始输出）"
    $content += ""
    $content += '```text'
    $content += $npuBlock
    $content += '```'
    $content += ""
    $content += "## atc --version（原始输出）"
    $content += ""
    $content += '```text'
    $content += $atcBlock
    $content += '```'
    $content += ""

    Set-Content -LiteralPath $script:EnvMdPath -Value ($content -join "`n") -Encoding UTF8
    Write-Info "Wrote environment snapshot to $($script:EnvMdPath)"
}

function Setup-PythonAndPip {
    if (Test-CommandExists "python") {
        $pyVer = & python --version 2>&1
        $script:SystemPythonVer = "$pyVer"
        Mark-Pass "System Python found: $pyVer"
    } else {
        Mark-Fail "Python not found"
        return
    }

    # Create or reuse venv
    if (-not [string]::IsNullOrWhiteSpace($VenvPath)) {
        $venvFull = (Resolve-Path -LiteralPath $VenvPath -ErrorAction SilentlyContinue)
        if (-not $venvFull) {
            Write-Info "Creating virtual environment at '$VenvPath' ..."
            try {
                & python -m venv $VenvPath
                Mark-Pass "Virtual environment created: $VenvPath"
            } catch {
                Mark-Fail "Failed to create virtual environment at '$VenvPath'"
                return
            }
            $venvFull = (Resolve-Path -LiteralPath $VenvPath -ErrorAction SilentlyContinue)
        } else {
            Write-Info "Using existing virtual environment: $($venvFull.Path)"
        }

        $pythonInVenv = Join-Path $venvFull.Path "Scripts\python.exe"
        if (Test-Path $pythonInVenv) {
            $script:PythonExe = $pythonInVenv
            Mark-Pass "Use venv Python: $pythonInVenv"
            Write-Info "Activate command (manual shells): `.` $($venvFull.Path)\Scripts\Activate.ps1"
        } else {
            Mark-Fail "Python not found in venv: $pythonInVenv"
            return
        }
    } else {
        $script:PythonExe = "python"
    }

    if ($SkipPip) {
        Write-Warn "Skip pip install by -SkipPip"
        return
    }

    if (Test-Path $Requirements) {
        Write-Info "Installing dependencies from $Requirements ..."
        try {
            & $script:PythonExe -m pip install -r $Requirements
            Mark-Pass "pip dependencies installed"
        } catch {
            Mark-Fail "pip install failed: $Requirements"
        }
    } else {
        Write-Warn "requirements file not found: $Requirements (skip install)"
    }
}

function Load-CannEnv {
    $resolved = Resolve-CannEnv -InputPath $CannEnv
    if ($resolved) {
        try {
            . $resolved
            $script:SetEnvPathUsed = $resolved
            Mark-Pass "CANN env loaded: $resolved"
        } catch {
            Mark-Fail "CANN env script execution failed: $resolved"
        }
    } else {
        Mark-Fail "CANN env script not found. Use -CannEnv to specify set_env.ps1"
    }
}

function Check-AscendToolkit {
    # Ascend/ascend-toolkit environment variables and paths
    $toolkitHome = $env:ASCEND_TOOLKIT_HOME
    $installPath = $env:ASCEND_INSTALL_PATH

    if (-not [string]::IsNullOrWhiteSpace($toolkitHome) -and (Test-Path $toolkitHome)) {
        Mark-Pass "ASCEND_TOOLKIT_HOME set: $toolkitHome"
    } elseif (-not [string]::IsNullOrWhiteSpace($installPath) -and (Test-Path $installPath)) {
        Mark-Pass "ASCEND_INSTALL_PATH set: $installPath"
    } else {
        Mark-Fail "Ascend toolkit env variables (ASCEND_TOOLKIT_HOME/ASCEND_INSTALL_PATH) not set or path not found. Please check set_env."
    }

    # atc path under toolkit (best-effort)
    if ($toolkitHome) {
        $atcPath = Get-ChildItem -Path $toolkitHome -Recurse -Filter "atc.exe" -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($atcPath) {
            Mark-Pass "Detected atc under ASCEND_TOOLKIT_HOME: $($atcPath.FullName)"
        } else {
            Write-Warn "Cannot find atc.exe under ASCEND_TOOLKIT_HOME (best-effort check)."
        }
    }
}

function Check-NpuSmi {
    if (Test-CommandExists "npu-smi") {
        $script:NpuSmiCapture = (& npu-smi info 2>&1 | Out-String).TrimEnd()
        $code = $LASTEXITCODE
        if ($null -eq $code -or $code -eq 0) {
            Mark-Pass "npu-smi info ok"
        } else {
            Mark-Fail "npu-smi exists but 'npu-smi info' failed"
        }
    } else {
        $script:NpuSmiCapture = "npu-smi not found in PATH"
        Mark-Fail "npu-smi not found in PATH"
    }
}

function Check-Atc {
    if (Test-CommandExists "atc") {
        $script:AtcVersionCapture = (& atc --version 2>&1 | Out-String).TrimEnd()
        $code = $LASTEXITCODE
        if ($null -eq $code -or $code -eq 0) {
            Mark-Pass "atc --version ok"
        } else {
            Mark-Fail "atc exists but '--version' failed"
        }
    } else {
        $script:AtcVersionCapture = "atc not found in PATH"
        Mark-Fail "atc not found in PATH"
    }
}

function Check-PythonImports {
    $code = @"
import importlib
modules = ["numpy"]
for m in modules:
    importlib.import_module(m)
print("ok")
"@
    try {
        $tmp = New-TemporaryFile
        Set-Content -Path $tmp.FullName -Value $code -Encoding UTF8
        & $script:PythonExe $tmp.FullName | Out-Null
        Mark-Pass "Python module self-check ok (numpy)"
    } catch {
        Mark-Fail "Python module self-check failed"
    } finally {
        if ($tmp -and (Test-Path $tmp.FullName)) {
            Remove-Item $tmp.FullName -Force
        }
    }
}

function Check-DataDir {
    if ([string]::IsNullOrWhiteSpace($DataDir)) {
        Write-Warn "-DataDir not provided, skip data readiness check"
        return
    }
    if (Test-Path $DataDir) {
        Mark-Pass "data dir exists: $DataDir"
    } else {
        Mark-Fail "data dir not found: $DataDir"
    }
}

function Print-SummaryAndExit {
    Write-Host ""
    Write-Host "================ Summary ================"
    Write-Host "PASS: $($script:PassCount)"
    Write-Host "FAIL: $($script:FailCount)"

    if ($script:FailCount -eq 0) {
        Write-Pass "Environment is ready for direct test."
        exit 0
    } else {
        Write-Fail "Environment is NOT fully ready."
        Write-Host "Next actions:"
        Write-Host "1) Fix FAIL items above"
        Write-Host "2) Re-run setup_ascend_env.ps1"
        exit 1
    }
}

Write-Info "Ascend environment one-click setup/check started."
Ensure-MigrationDirs
Initialize-EnvMdPath
Step-EnvMd-First
Load-CannEnv
Check-AscendToolkit
Setup-PythonAndPip
Check-NpuSmi
Check-Atc
Check-PythonImports
Check-DataDir
Write-EnvMd-Snapshot
Print-SummaryAndExit
