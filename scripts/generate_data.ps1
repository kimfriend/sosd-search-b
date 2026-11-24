param([string]$Python = 'python', [string]$DataDir = (Join-Path (Split-Path -Parent $PSScriptRoot) 'data'))
$ErrorActionPreference = 'Stop'
& $Python -c 'import numpy; print("NumPy", numpy.__version__)'
if ($LASTEXITCODE -ne 0) { throw 'Install Python and NumPy first: python -m pip install numpy==2.2.6' }
$DataDir = [IO.Path]::GetFullPath($DataDir)
New-Item -ItemType Directory -Force -Path $DataDir | Out-Null
# The unmodified official script writes to data/ relative to its working folder.
# Use a temporary parent only when the requested final folder is not named data.
if ((Split-Path -Leaf $DataDir) -ne 'data') { throw 'The final directory must be named data for the official generator.' }
$generator = Join-Path $PSScriptRoot 'official_gen_uniform.py'
Push-Location (Split-Path -Parent $DataDir)
try {
    & $Python $generator --many --uint32
    if ($LASTEXITCODE -ne 0) { throw 'Dense generation failed' }
    & $Python $generator --many --sparse --uint32
    if ($LASTEXITCODE -ne 0) { throw 'Sparse generation failed' }
} finally { Pop-Location }
