param([string]$Python = 'python', [string]$DataDir = (Join-Path (Split-Path -Parent $PSScriptRoot) 'data'))
$ErrorActionPreference = 'Stop'
$project = Split-Path -Parent $PSScriptRoot
& (Join-Path $PSScriptRoot 'build.ps1')
& $Python (Join-Path $PSScriptRoot 'test.py')
if ($LASTEXITCODE -ne 0) { throw 'B regression tests failed' }
& $Python (Join-Path $PSScriptRoot 'benchmark.py') --data-dir $DataDir
if ($LASTEXITCODE -ne 0) { throw 'B benchmark failed' }
& $Python (Join-Path $PSScriptRoot 'report.py')
if ($LASTEXITCODE -ne 0) { throw 'B report failed' }
