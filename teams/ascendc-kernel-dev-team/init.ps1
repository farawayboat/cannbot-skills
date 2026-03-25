#!/usr/bin/env pwsh
# Ascend C Operator Development Environment Installer for Windows
param(
    [Parameter(Position=0)]
    [ValidateSet("project", "user")]
    [string]$Level = "project",
    
    [switch]$Help
)

$ErrorActionPreference = "Stop"

function Show-Help {
    Write-Host @"
Ascend C Operator Development Environment Installer

Usage: init.ps1 [level]

Arguments:
  level   - Installation level: "project" (default) or "user"

Options:
  --help  - Show this help message

Examples:
  init.ps1              # Project-level installation
  init.ps1 project      # Project-level installation
  init.ps1 user         # User-level installation

Installation paths:
  Project: .opencode\skills\
  User:    $env:USERPROFILE\.config\opencode\skills\
"@
}

if ($Help) {
    Show-Help
    exit 0
}

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ProjectRoot = $ScriptDir
$AscendAgentRoot = Split-Path -Parent (Split-Path -Parent $ScriptDir)

if ($Level -eq "user") {
    $SkillsRootDir = Join-Path $env:USERPROFILE ".config\opencode\skills"
    $OpencodeConfigDir = Join-Path $env:USERPROFILE ".config\opencode"
} else {
    $SkillsRootDir = Join-Path $ProjectRoot ".opencode\skills"
    $OpencodeConfigDir = Join-Path $ProjectRoot ".opencode"
}

Write-Host "Installing Ascend C Operator Development Environment..."
Write-Host "  Level: $Level"
Write-Host "  Skills: $SkillsRootDir"
Write-Host "  Config: $OpencodeConfigDir"
Write-Host ""

$SourceSkillsDir = Join-Path $AscendAgentRoot "skills"
Write-Host "Installing skills from $SourceSkillsDir..."

if (Test-Path $SourceSkillsDir) {
    Get-ChildItem -Path $SourceSkillsDir -Directory | ForEach-Object {
        $skillName = $_.Name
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

Write-Host ""
Write-Host "Installing AGENTS.md..."
New-Item -ItemType Directory -Path $OpencodeConfigDir -Force | Out-Null
Copy-Item -Path (Join-Path $ProjectRoot "AGENTS.md") -Destination (Join-Path $OpencodeConfigDir "AGENTS.md") -Force
Write-Host "  Copied: AGENTS.md -> $OpencodeConfigDir\AGENTS.md"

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
Write-Host "Installation complete!"