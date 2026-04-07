#!/usr/bin/env pwsh
# Ascend C Operator Development Environment Installer for Windows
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

function Show-Help {
    Write-Host @"
Ascend C Operator Development Environment Installer

Usage: init.ps1 [level] [tool]

Arguments:
  level   - Installation level: "project" (default) or "global"
  tool    - Target tool: "opencode" (default) or "claude"

Options:
  --help  - Show this help message

Examples:
  init.ps1                      # Project-level, OpenCode
  init.ps1 project opencode     # Project-level, OpenCode
  init.ps1 global claude        # Global-level, Claude Code
  init.ps1 project claude       # Project-level, Claude Code

Installation paths (project paths are relative to current working directory):
  OpenCode project: .opencode\skills\  .opencode\agents\
  OpenCode global:  $env:USERPROFILE\.config\opencode\skills\  $env:USERPROFILE\.config\opencode\agents\
  Claude project:   .claude\skills\  .claude\agents\
  Claude global:    $env:USERPROFILE\.claude\skills\  $env:USERPROFILE\.claude\agents\
"@
}

if ($Help) {
    Show-Help
    exit 0
}

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$CallerDir = Get-Location
$AscendAgentRoot = Split-Path -Parent (Split-Path -Parent $ScriptDir)

if ($Level -eq "global") {
    if ($Tool -eq "opencode") {
        $SkillsRootDir = Join-Path $env:USERPROFILE ".config\opencode\skills"
        $OpencodeConfigDir = Join-Path $env:USERPROFILE ".config\opencode"
    } else {
        $SkillsRootDir = Join-Path $env:USERPROFILE ".claude\skills"
        $OpencodeConfigDir = Join-Path $env:USERPROFILE ".claude"
    }
} else {
    if ($Tool -eq "opencode") {
        $SkillsRootDir = Join-Path $CallerDir ".opencode\skills"
        $OpencodeConfigDir = Join-Path $CallerDir ".opencode"
    } else {
        $SkillsRootDir = Join-Path $CallerDir ".claude\skills"
        $OpencodeConfigDir = Join-Path $CallerDir ".claude"
    }
}

Write-Host "Installing Ascend C Operator Development Environment..."
Write-Host "  Level: $Level"
Write-Host "  Tool: $Tool"
Write-Host "  Skills: $SkillsRootDir"
Write-Host "  Config: $OpencodeConfigDir"
Write-Host ""

Write-Host "Removing conflicting skill: ascendc-custom-op-template..."
$conflictingPaths = @(
    (Join-Path $CallerDir ".opencode\skills\ascendc-custom-op-template"),
    (Join-Path $CallerDir ".claude\skills\ascendc-custom-op-template"),
    (Join-Path $env:USERPROFILE ".config\opencode\skills\ascendc-custom-op-template"),
    (Join-Path $env:USERPROFILE ".claude\skills\ascendc-custom-op-template")
)
foreach ($conflictingSkill in $conflictingPaths) {
    if (Test-Path $conflictingSkill) {
        Remove-Item -Path $conflictingSkill -Recurse -Force
        Write-Host "  Removed: $conflictingSkill"
    }
}
Write-Host ""

$SourceSkillsDir = Join-Path $AscendAgentRoot "skills"
Write-Host "Installing skills from $SourceSkillsDir..."

if (Test-Path $SourceSkillsDir) {
    Get-ChildItem -Path $SourceSkillsDir -Directory | ForEach-Object {
        $skillName = $_.Name
        if ($skillName -eq "ascendc-custom-op-template") {
            Write-Host "  Skipping $skillName (excluded)"
            return
        }
        $targetDir = Join-Path $SkillsRootDir $skillName

        if (Test-Path $targetDir) {
            Remove-Item -Path $targetDir -Recurse -Force
            Write-Host "  Removed existing: $skillName"
        }

        New-Item -ItemType Directory -Path $SkillsRootDir -Force | Out-Null
        Copy-Item -Path $_.FullName -Destination $targetDir -Recurse -Force
        Write-Host "  Copied: $skillName"
    }
    Write-Host ""
    Write-Host "Skills installation complete!"
} else {
    Write-Host "  Warning: $SourceSkillsDir not found, skipping skills installation"
}

$AgentsRootDir = Join-Path (Split-Path -Parent $SkillsRootDir) "agents"
$SourceAgentsDir = Join-Path $AscendAgentRoot "agents"
Write-Host ""
Write-Host "Installing agents from $SourceAgentsDir..."

if (Test-Path $SourceAgentsDir) {
    Get-ChildItem -Path $SourceAgentsDir -Directory | ForEach-Object {
        $agentName = $_.Name
        $targetDir = Join-Path $AgentsRootDir $agentName

        if (Test-Path $targetDir) {
            Remove-Item -Path $targetDir -Recurse -Force
            Write-Host "  Removed existing: $agentName"
        }

        New-Item -ItemType Directory -Path $AgentsRootDir -Force | Out-Null
        Copy-Item -Path $_.FullName -Destination $targetDir -Recurse -Force
        Write-Host "  Copied: $agentName"
    }
    Write-Host ""
    Write-Host "Agents installation complete!"
} else {
    Write-Host "  Warning: $SourceAgentsDir not found, skipping agents installation"
}

Write-Host ""
New-Item -ItemType Directory -Path $OpencodeConfigDir -Force | Out-Null

if ($Tool -eq "opencode") {
    Write-Host "Installing AGENTS.md..."
    Copy-Item -Path (Join-Path $ScriptDir "AGENTS.md") -Destination (Join-Path $OpencodeConfigDir "AGENTS.md") -Force
    Write-Host "  Copied: AGENTS.md -> $OpencodeConfigDir\AGENTS.md"
} else {
    Write-Host "Installing CLAUDE.md..."
    Copy-Item -Path (Join-Path $ScriptDir "AGENTS.md") -Destination (Join-Path $OpencodeConfigDir "CLAUDE.md") -Force
    Write-Host "  Copied: AGENTS.md -> $OpencodeConfigDir\CLAUDE.md"
}

Write-Host ""
Write-Host "Cloning asc-devkit..."
$AscDevkitDir = Join-Path $ScriptDir "asc-devkit"

if (Test-Path $AscDevkitDir) {
    Write-Host "  asc-devkit already exists, pulling latest changes..."
    Push-Location $AscDevkitDir
    git pull
    Pop-Location
} else {
    git clone https://gitcode.com/cann/asc-devkit.git $AscDevkitDir
    Write-Host "  Cloned asc-devkit to $AscDevkitDir"
}

Write-Host ""
Write-Host "Linking asc-devkit to config directory..."
$AscDevkitLink = Join-Path $OpencodeConfigDir "asc-devkit"

if (Test-Path $AscDevkitLink -PathType Any) {
    $item = Get-Item $AscDevkitLink -Force
    if ($item.LinkType -eq "SymbolicLink" -or $item.Attributes -band [System.IO.FileAttributes]::ReparsePoint) {
        Remove-Item -Path $AscDevkitLink -Force
        Write-Host "  Removed existing junction/symlink: $AscDevkitLink"
    } else {
        Write-Host "  Warning: $AscDevkitLink already exists and is not a symlink, skipping."
        $AscDevkitLink = $null
    }
}

if ($AscDevkitLink) {
    New-Item -ItemType Junction -Path $AscDevkitLink -Target $AscDevkitDir | Out-Null
    Write-Host "  Linked: $AscDevkitDir -> $AscDevkitLink"
}

Write-Host ""
Write-Host "Installation complete!"
