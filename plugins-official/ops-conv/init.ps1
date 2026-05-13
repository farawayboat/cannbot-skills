# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ----------------------------------------------------------------------------------------------------------

# Ascend C Convolution Operator Development Environment Installer for Windows
param(
    [Parameter(Position=0)]
    [ValidateSet("project", "global")]
    [string]$Level = "project",

    [Parameter(Position=1)]
    [ValidateSet("opencode", "claude")]
    [string]$Tool = "opencode",

    [switch]$Help
)

$ErrorActionPreference = "Stop"

# --- Team-specific filters ---
$IncludedAgentPattern = "ascendc-kernel-*"
$ExcludedSkillPattern = "pypto-*"
$ExtraExcludedSkills = @("ascendc-custom-op-template", "ascendc-registry-invoke-to-direct-invoke")

$Brand = "cannbot"
$Version = "1.0.0"

function Show-Banner {
    Write-Host ""
    Write-Host "  CANNBot - Ascend C Convolution Operator Dev Team" -ForegroundColor Cyan
    Write-Host ""
}

function Show-Help {
    Write-Host @"
CANNBot - Ascend C Convolution Operator Development Environment Installer

Usage: init.ps1 [level] [tool]

Arguments:
  level   - Installation level: "project" (default) or "global"
  tool    - Target tool: "opencode" (default) or "claude"

Options:
  -Help  - Show this help message

Examples:
  .\init.ps1                      # Project-level, OpenCode
  .\init.ps1 project opencode     # Project-level, OpenCode
  .\init.ps1 global claude        # Global-level, Claude Code
  .\init.ps1 project claude       # Project-level, Claude Code

Installation paths (project paths resolve to current working directory):
  OpenCode project: .opencode\{skills,agents}\
  OpenCode global:  `$env:USERPROFILE\.config\opencode\{skills,agents}\
  Claude project:   .claude\{skills,agents}\
  Claude global:    `$env:USERPROFILE\.claude\{skills,agents}\
"@
}

function Test-SkillExcluded {
    param([string]$Name)
    if ($Name -like $ExcludedSkillPattern) { return $true }
    if ($ExtraExcludedSkills -contains $Name) { return $true }
    return $false
}

function Copy-Dir {
    # Copy a directory tree (replacing any existing target).
    param(
        [string]$Path,
        [string]$Target
    )
    if (Test-Path $Path) {
        Remove-Item -Path $Path -Recurse -Force
    }
    Copy-Item -Path $Target -Destination $Path -Recurse -Force
}

function Copy-File {
    # Copy a single file (replacing any existing target).
    param(
        [string]$Path,
        [string]$Target
    )
    if (Test-Path $Path) {
        Remove-Item -Path $Path -Force
    }
    Copy-Item -Path $Target -Destination $Path -Force
}

if ($Help) {
    Show-Help
    exit 0
}

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ProjectRoot = $ScriptDir
# ops/teams/ops-conv -> ops/
$AscendAgentRoot = Split-Path -Parent (Split-Path -Parent $ScriptDir)

# Project-level installs to the caller's working directory, not the script's directory.
if ($Level -eq "project") {
    $ProjectBase = (Get-Location).Path
} else {
    $ProjectBase = $env:USERPROFILE
}

# Determine config root directory
if ($Level -eq "global") {
    if ($Tool -eq "opencode") {
        $ConfigRoot = Join-Path $env:USERPROFILE ".config\opencode"
    } else {
        $ConfigRoot = Join-Path $env:USERPROFILE ".claude"
    }
} else {
    if ($Tool -eq "opencode") {
        $ConfigRoot = Join-Path $ProjectBase ".opencode"
    } else {
        $ConfigRoot = Join-Path $ProjectBase ".claude"
    }
}

$CannbotDir = $ConfigRoot

# Clean up legacy cannbot subdirectory from previous installations
$LegacyBrand = Join-Path $ConfigRoot $Brand
if (Test-Path $LegacyBrand) { Remove-Item -Path $LegacyBrand -Recurse -Force }

Show-Banner
Write-Host "  Tool:      $Tool"
Write-Host "  Level:     $Level"
Write-Host "  Path:      $ConfigRoot"
Write-Host ""

# --- Step 1: Link skills & agents ---
Write-Host "[1/5] Setting up CANNBot directory..." -ForegroundColor DarkGray
New-Item -ItemType Directory -Path $CannbotDir -Force | Out-Null

$skillCount = 0
$agentCount = 0

if ($Tool -eq "opencode") {
    # OpenCode: copy each skill (shared skills + team-local skills)
    $SkillsDst = Join-Path $CannbotDir "skills"
    New-Item -ItemType Directory -Path $SkillsDst -Force | Out-Null

    $SharedSkillsSrc = Join-Path $AscendAgentRoot "ops"
    if (Test-Path $SharedSkillsSrc) {
        Get-ChildItem -Path $SharedSkillsSrc -Directory | ForEach-Object {
            if (Test-SkillExcluded $_.Name) { return }
            $target = Join-Path $SkillsDst $_.Name
            Copy-Dir -Path $target -Target $_.FullName | Out-Null
            $skillCount++
        }
    }
    # Team-local skills
    $TeamSkillsSrc = Join-Path $ScriptDir "skills"
    if (Test-Path $TeamSkillsSrc) {
        Get-ChildItem -Path $TeamSkillsSrc -Directory | ForEach-Object {
            $target = Join-Path $SkillsDst $_.Name
            Copy-Dir -Path $target -Target $_.FullName | Out-Null
            $skillCount++
        }
    }

    # OpenCode: copy each agent (whitelist filtered)
    $AgentsDst = Join-Path $CannbotDir "agents"
    New-Item -ItemType Directory -Path $AgentsDst -Force | Out-Null
    $SharedAgentsSrc = Join-Path $AscendAgentRoot "agents"
    if (Test-Path $SharedAgentsSrc) {
        Get-ChildItem -Path $SharedAgentsSrc -Filter "*.md" -File | ForEach-Object {
            $base = [System.IO.Path]::GetFileNameWithoutExtension($_.Name)
            if ($base -notlike $IncludedAgentPattern) { return }
            $target = Join-Path $AgentsDst $_.Name
            Copy-File -Path $target -Target $_.FullName | Out-Null
            $agentCount++
        }
    }
    Write-Host "  v Copied: skills($skillCount) agents($agentCount)" -ForegroundColor Green
} else {
    # Claude: create directories (per-item copies handled in Step 3)
    New-Item -ItemType Directory -Path (Join-Path $ConfigRoot "skills") -Force | Out-Null
    New-Item -ItemType Directory -Path (Join-Path $ConfigRoot "agents") -Force | Out-Null
    Write-Host "  v Prepared: skills/, agents/" -ForegroundColor Green
}
Write-Host ""

# --- Step 2: Install AGENTS.md / CLAUDE.md ---
Write-Host "[2/5] Installing configuration..." -ForegroundColor DarkGray
New-Item -ItemType Directory -Path $ConfigRoot -Force | Out-Null

$SrcAgents = Join-Path $ProjectRoot "AGENTS.md"
if ($Tool -eq "opencode") {
    $DstAgents = Join-Path $ConfigRoot "AGENTS.md"
    Copy-Item -Path $SrcAgents -Destination $DstAgents -Force
    Write-Host "  v AGENTS.md" -ForegroundColor Green
} else {
    $DstClaude = Join-Path $ConfigRoot "CLAUDE.md"
    Copy-Item -Path $SrcAgents -Destination $DstClaude -Force
    Write-Host "  v CLAUDE.md" -ForegroundColor Green
}
Write-Host ""

# --- Step 3: Configure tool discovery (Claude only) ---
Write-Host "[3/5] Configuring tool discovery..." -ForegroundColor DarkGray

$linkCount = 0
$agentLinkCount = 0
if ($Tool -eq "opencode") {
    Write-Host "  v Auto-scan: skills/, agents/" -ForegroundColor Green
} else {
    $SkillsDiscovery = Join-Path $ConfigRoot "skills"
    $SharedSkillsSrc = Join-Path $AscendAgentRoot "ops"
    if (Test-Path $SharedSkillsSrc) {
        Get-ChildItem -Path $SharedSkillsSrc -Directory | ForEach-Object {
            if (Test-SkillExcluded $_.Name) { return }
            $target = Join-Path $SkillsDiscovery $_.Name
            Copy-Dir -Path $target -Target $_.FullName | Out-Null
            $linkCount++
        }
    }
    $TeamSkillsSrc = Join-Path $ScriptDir "skills"
    if (Test-Path $TeamSkillsSrc) {
        Get-ChildItem -Path $TeamSkillsSrc -Directory | ForEach-Object {
            $target = Join-Path $SkillsDiscovery $_.Name
            Copy-Dir -Path $target -Target $_.FullName | Out-Null
            $linkCount++
        }
    }
    Write-Host "  v Skills: $linkCount copied" -ForegroundColor Green

    $AgentsDiscovery = Join-Path $ConfigRoot "agents"
    $SharedAgentsSrc = Join-Path $AscendAgentRoot "agents"
    if (Test-Path $SharedAgentsSrc) {
        Get-ChildItem -Path $SharedAgentsSrc -Filter "*.md" -File | ForEach-Object {
            $base = [System.IO.Path]::GetFileNameWithoutExtension($_.Name)
            if ($base -notlike $IncludedAgentPattern) { return }
            $target = Join-Path $AgentsDiscovery $_.Name
            Copy-File -Path $target -Target $_.FullName | Out-Null
            $agentLinkCount++
        }
    }
    Write-Host "  v Agents: $agentLinkCount copied" -ForegroundColor Green
}
Write-Host ""

# --- Step 4: Setup asc-devkit ---
Write-Host "[4/5] Setting up asc-devkit..." -ForegroundColor DarkGray
$AscDevkitDir = Join-Path $ScriptDir "asc-devkit"

if (Test-Path $AscDevkitDir) {
    Push-Location $AscDevkitDir
    try {
        git checkout . 2>$null | Out-Null
        git pull --quiet 2>$null | Out-Null
        if ($LASTEXITCODE -ne 0) {
            Write-Host "  ! git pull failed, using existing version" -ForegroundColor Yellow
        }
    } finally {
        Pop-Location
    }
    Write-Host "  v asc-devkit updated" -ForegroundColor Green
} else {
    git clone --quiet https://gitcode.com/cann/asc-devkit.git $AscDevkitDir 2>$null | Out-Null
    if (Test-Path $AscDevkitDir) {
        Write-Host "  v asc-devkit cloned" -ForegroundColor Green
    } else {
        Write-Host "  ! git clone failed, skipping asc-devkit" -ForegroundColor Yellow
    }
}

if (Test-Path $AscDevkitDir) {
    $cleanScript = Join-Path $AscendAgentRoot "ops/ascendc-docs-search/scripts/clean_markdown.py"
    if (Test-Path $cleanScript) {
        try {
            python3 $cleanScript --dir $AscDevkitDir --no-backup --quiet 2>$null | Out-Null
        } catch {
            Write-Host "  ! markdown cleanup failed" -ForegroundColor Yellow
        }
    }
}

# For global mode: also copy asc-devkit reference into CONFIG_ROOT (Windows: copy, not symlink)
if ($Level -eq "global" -and (Test-Path $AscDevkitDir)) {
    $GlobalAscDevkit = Join-Path $ConfigRoot "asc-devkit"
    if (Test-Path $GlobalAscDevkit) { Remove-Item -Path $GlobalAscDevkit -Recurse -Force }
    Copy-Item -Path $AscDevkitDir -Destination $GlobalAscDevkit -Recurse -Force
    Write-Host "  v asc-devkit -> $ConfigRoot\" -ForegroundColor Green
}
Write-Host ""

# --- Step 5: Manifest + health check ---
$Manifest = Join-Path $ConfigRoot "cannbot-manifest.json"

$SkillsJson = "[]"
$SkillsDst = Join-Path $CannbotDir "skills"
if (Test-Path $SkillsDst) {
    $names = Get-ChildItem -Path $SkillsDst -Directory -Force | ForEach-Object { $_.Name }
    $SkillsJson = ConvertTo-Json -Compress -InputObject @($names)
}

$AgentsJson = "[]"
$AgentsDst = Join-Path $CannbotDir "agents"
if (Test-Path $AgentsDst) {
    $names = Get-ChildItem -Path $AgentsDst -Filter "*.md" -File -Force | ForEach-Object { $_.Name }
    $AgentsJson = ConvertTo-Json -Compress -InputObject @($names)
}

$team = Split-Path -Leaf $ScriptDir
$installTime = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
$manifestJson = @"
{
  "brand": "CANNBot",
  "version": "$Version",
  "team": "$team",
  "level": "$Level",
  "tool": "$Tool",
  "installed_skills": $SkillsJson,
  "installed_agents": $AgentsJson,
  "brand_dir": "$($ConfigRoot -replace '\\','\\')",
  "install_time": "$installTime"
}
"@
Set-Content -Path $Manifest -Value $manifestJson -Encoding utf8

Write-Host "[5/5] Running health check..." -ForegroundColor DarkGray
$healthOk = $true
$healthWarnings = @()
$healthErrors = @()

foreach ($sub in @("skills", "agents")) {
    $target = Join-Path $CannbotDir $sub
    if (Test-Path $target) {
        if ($sub -eq "agents") {
            $count = (Get-ChildItem -Path $target -Filter "*.md" -File -Force -ErrorAction SilentlyContinue | Measure-Object).Count
        } else {
            $count = (Get-ChildItem -Path $target -Directory -Force -ErrorAction SilentlyContinue | Measure-Object).Count
        }
        if ($count -eq 0) { $healthWarnings += "$sub/ is empty" }
    } else {
        $healthErrors += "$sub/ missing"
        $healthOk = $false
    }
}

# Check asc-devkit
if (-not (Test-Path $AscDevkitDir)) {
    $healthWarnings += "asc-devkit not available"
}
if ($Level -eq "global" -and -not (Test-Path (Join-Path $ConfigRoot "asc-devkit"))) {
    $healthWarnings += "asc-devkit missing in $ConfigRoot"
}

if ($Tool -eq "opencode") {
    if (-not (Test-Path (Join-Path $ConfigRoot "AGENTS.md"))) {
        $healthErrors += "AGENTS.md missing"; $healthOk = $false
    }
} else {
    if (-not (Test-Path (Join-Path $ConfigRoot "CLAUDE.md"))) {
        $healthErrors += "CLAUDE.md missing"; $healthOk = $false
    }
}
if (-not (Test-Path $Manifest)) {
    $healthErrors += "Manifest generation failed"; $healthOk = $false
}

if ($healthOk -and $healthWarnings.Count -eq 0) {
    Write-Host "  v All checks passed" -ForegroundColor Green
} else {
    foreach ($w in $healthWarnings) { Write-Host "  ! $w" -ForegroundColor Yellow }
    foreach ($e in $healthErrors) { Write-Host "  x $e" -ForegroundColor Red }
}

Write-Host ""
Write-Host "  CANNBot (ops-conv) installed successfully!" -ForegroundColor Green
Write-Host ""
Write-Host "  Quick Start:" -ForegroundColor White
if ($Tool -eq "opencode") {
    Write-Host "  1. Launch CLI: opencode" -ForegroundColor Cyan
} else {
    Write-Host "  1. Launch CLI: claude" -ForegroundColor Cyan
}
Write-Host "  2. Try: 帮我为 Conv3dBackpropInputV2 新增一组 padding=VALID 的 Tiling UT 用例" -ForegroundColor Cyan
Write-Host ""
