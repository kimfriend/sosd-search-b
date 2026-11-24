param([string]$VsDevCmd)
$ErrorActionPreference = 'Stop'
$project = Split-Path -Parent $PSScriptRoot
if (-not $VsDevCmd) {
    $vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\Installer\vswhere.exe'
    if (Test-Path -LiteralPath $vswhere) {
        $install = & $vswhere -latest -prerelease -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
        if ($install) { $VsDevCmd = Join-Path $install 'Common7\Tools\VsDevCmd.bat' }
    }
}
if (-not $VsDevCmd -or -not (Test-Path -LiteralPath $VsDevCmd)) { throw 'Visual Studio C++ x64 tools not found. Supply -VsDevCmd.' }
New-Item -ItemType Directory -Force -Path (Join-Path $project 'bin') | Out-Null
$batch = @'
@echo off
call "%SOSD_VSDEVCMD%" -no_logo -arch=x64 -host_arch=x64
if errorlevel 1 exit /b %errorlevel%
cl /nologo /std:c++17 /O2 /DNDEBUG /EHsc /W4 /utf-8 /MT /Fo"%~dp0sosd.obj" /Fe"%~dp0sosd.exe" "%~dp0..\src\main.cpp" /link /INCREMENTAL:NO
'@
$batchPath = Join-Path $project 'bin\build.cmd'
Set-Content -LiteralPath $batchPath -Value ($batch -replace "`r?`n", "`r`n") -Encoding ascii
$previousVsCommand = $env:SOSD_VSDEVCMD
try {
    $env:SOSD_VSDEVCMD = $VsDevCmd
    & cmd.exe /d /c "`"$batchPath`""
    if ($LASTEXITCODE -ne 0) { throw "C++ build failed: $LASTEXITCODE" }
} finally { $env:SOSD_VSDEVCMD = $previousVsCommand }
