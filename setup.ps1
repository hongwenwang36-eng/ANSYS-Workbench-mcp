[CmdletBinding()]
param(
    [string]$AnsysRoot,
    [string]$ConfigPath,
    [switch]$CheckLicense,
    [switch]$QwenRag,
    [switch]$UsePyPI,
    [string]$Python
)
$ErrorActionPreference = 'Stop'
$venvPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
Push-Location -LiteralPath $PSScriptRoot
try {
    if (!(Test-Path -LiteralPath $venvPython -PathType Leaf)) {
        if ($Python) { & $Python -m venv .venv }
        elseif (Get-Command py -ErrorAction SilentlyContinue) { & py -3 -m venv .venv }
        elseif (Get-Command python -ErrorAction SilentlyContinue) { & python -m venv .venv }
        else { throw 'Install 64-bit Python 3.13 for Windows, then run setup.ps1 again.' }
        if ($LASTEXITCODE) { throw 'Could not create .venv. Install Python 3.13 or pass -Python with its full path.' }
    }
    & $venvPython -c "import sys; sys.exit(0 if sys.version_info >= (3,11) and sys.maxsize > 2**32 else 1)"
    if ($LASTEXITCODE) { throw 'Use a 64-bit Python 3.11+ virtual environment. Python 3.13 is tested.' }
    $installArgs = @('-r', 'requirements.txt')
    if ((& $venvPython -c "import sys; print(sys.version_info[:2] == (3,13))") -eq 'True') {
        $installArgs += @('-c', 'constraints-win-py313.txt')
    }
    if ($UsePyPI) { $installArgs += @('--index-url', 'https://pypi.org/simple') }
    if ($QwenRag) { $installArgs += @('-r', 'requirements-rag.txt') }
    & $venvPython -m pip install @installArgs
    if ($LASTEXITCODE) { throw 'Dependency installation failed. If your mirror rejected a download, run setup.cmd -UsePyPI to use the public index.' }
    & $venvPython -m pip check
    if ($LASTEXITCODE) { throw 'Incompatible Python dependencies. See the pip check output above.' }
    $setupArgs = @()
    if ($AnsysRoot) { $setupArgs += @('--ansys-root', $AnsysRoot) }
    if ($ConfigPath) { $setupArgs += @('--config', $ConfigPath) }
    if ($CheckLicense) { $setupArgs += '--check-license' }
    if ($QwenRag) { $setupArgs += '--qwen-rag' }
    & $venvPython -m ansys_mcp.setup @setupArgs
    if ($LASTEXITCODE) { throw 'Setup did not complete. See the diagnosis above.' }
} finally {
    Pop-Location
}
