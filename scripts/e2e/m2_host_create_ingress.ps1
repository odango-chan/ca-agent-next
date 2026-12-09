#!/usr/bin/env pwsh
# SR-010 / issue #94 Phase-1 evidence: run the real ca-openamsm-plugin through
# the merged Host PluginManager -> AgentHost -> Resolver -> ProcedureRunner path
# with a fake Provider/Owner (lab-free).
#
# The plugin commit is extracted with `git archive` (the plugin checkout is never
# modified), the real plugin.yaml/schemas are used unchanged, and the binary is
# built with `go build -trimpath`.
#
# This is NOT a real Owner/5GC E2E. See scripts/e2e/m2_host_create_ingress.py.
[CmdletBinding()]
param(
    [string]$PluginRepo = "",
    [string]$PluginCommit = "c821f4e027a1ac0dff599367e0b694a577d8f25b",
    [string]$OutDir = "",
    [string]$ProviderBindings = $env:CA_PROVIDER_BINDINGS,
    [string]$RealArtifact = $env:CA_REAL_ARTIFACT,
    [string]$Go = "go",
    [switch]$Keep
)

$ErrorActionPreference = "Stop"

$repoRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
if (-not $PluginRepo) {
    $PluginRepo = Join-Path (Split-Path -Parent $repoRoot) "ca-openamsm-plugin"
}
if (-not $OutDir) {
    $OutDir = Join-Path $repoRoot ".agent-tmp\m2-host-create-ingress"
}
if (-not (Test-Path (Join-Path $PluginRepo ".git"))) {
    throw "plugin repo not found at '$PluginRepo'; pass -PluginRepo"
}

$work = Join-Path ([System.IO.Path]::GetTempPath()) ("m2-plugin-" + [guid]::NewGuid().ToString("N"))
$tar = Join-Path $work "plugin.tar"
New-Item -ItemType Directory -Force -Path $work | Out-Null
try {
    Write-Host "extracting $PluginRepo @ $PluginCommit"
    git -C $PluginRepo archive --format=tar --output=$tar $PluginCommit
    if ($LASTEXITCODE -ne 0) { throw "git archive failed for $PluginCommit" }
    tar -xf $tar -C $work
    if ($LASTEXITCODE -ne 0) { throw "tar extract failed" }

    $arguments = @(
        "run", "--no-sync", "--locked", "--with", "h2", "python",
        (Join-Path $repoRoot "scripts\e2e\m2_host_create_ingress.py"),
        "--plugin-source", $work,
        "--expected-plugin-commit", $PluginCommit,
        "--out", $OutDir,
        "--go", $Go
    )
    if ($ProviderBindings) {
        $arguments += @("--provider-bindings", $ProviderBindings)
    }
    if ($RealArtifact) {
        $arguments += @("--real-artifact", $RealArtifact)
    }
    if ($Keep) {
        $arguments += "--keep"
    }
    Push-Location $repoRoot
    try {
        uv @arguments
        exit $LASTEXITCODE
    }
    finally {
        Pop-Location
    }
}
finally {
    if (-not $Keep) {
        Remove-Item -Recurse -Force $work -ErrorAction SilentlyContinue
    }
    else {
        Write-Host "kept plugin source at $work"
    }
}

