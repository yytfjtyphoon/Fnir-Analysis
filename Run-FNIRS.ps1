param([switch]$SetupOnly, [switch]$Console)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$root = $PSScriptRoot
Set-Location -LiteralPath $root
$cache = Join-Path $root '.runtime'
New-Item -ItemType Directory -Path $cache -Force | Out-Null
$env:TEMP = $env:TMP = $cache
$env:PYTHONUTF8 = '1'
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:PIP_DISABLE_PIP_VERSION_CHECK = '1'
$env:PIP_CACHE_DIR = Join-Path $cache 'pip-cache'
$python = Join-Path $root '.venv\Scripts\python.exe'
function Invoke-Native([string]$executable, [string[]]$arguments) {
    # Native stderr is not a terminating exception in Windows PowerShell 5.1.
    $ErrorActionPreference = 'Continue'
    & $executable @arguments
    $global:LASTEXITCODE = $LASTEXITCODE
}
function Find-Python {
    $probe = 'import sys; ok=(3,10)<=sys.version_info[:2]<=(3,13) and sys.maxsize>2**32; print(sys.executable) if ok else None; sys.exit(0 if ok else 1)'
    $py = Get-Command py.exe -ErrorAction SilentlyContinue
    if ($py) {
        foreach ($version in @('-3.11','-3.12','-3.10','-3.13')) {
            $found = Invoke-Native $py.Source @($version,'-c',$probe) 2>$null
            if ($LASTEXITCODE -eq 0 -and $found) { return ([string]$found).Trim() }
        }
    }
    $candidates = @()
    $command = Get-Command python.exe -ErrorAction SilentlyContinue
    if ($command -and $command.Source -notlike '*WindowsApps*') { $candidates += $command.Source }
    foreach ($version in @('311','312','310','313')) {
        $candidates += Join-Path $env:LOCALAPPDATA ('Programs\Python\Python' + $version + '\python.exe')
    }
    foreach ($candidate in $candidates) {
        if (Test-Path -LiteralPath $candidate) {
            $found = Invoke-Native $candidate @('-c',$probe) 2>$null
            if ($LASTEXITCODE -eq 0 -and $found) { return ([string]$found).Trim() }
        }
    }
    throw 'Python not found. Install 64-bit Python 3.11 from python.org and select Add python.exe to PATH. Then run this BAT again.'
}
try {
    if (-not (Test-Path -LiteralPath $python)) {
        $basePython = Find-Python
        Write-Host '[Setup] Creating the local Python environment...'
        Invoke-Native $basePython @('-m','venv',(Join-Path $root '.venv'))
        if ($LASTEXITCODE -ne 0) { throw 'Could not create .venv. Check Python installation and folder permissions.' }
    }
    $main = Join-Path $root 'main.py'
    Invoke-Native $python @('-B',$main,'--check-env')
    if ($LASTEXITCODE -ne 0) {
        Write-Host '[Setup] Installing required packages. Internet is needed on the first run...'
        Invoke-Native $python @('-m','ensurepip','--upgrade')
        if ($LASTEXITCODE -ne 0) { throw 'Could not prepare pip.' }
        Invoke-Native $python @('-m','pip','install','--only-binary=:all:','--retries','3','--timeout','45','-r',(Join-Path $root 'requirements.txt'))
        if ($LASTEXITCODE -ne 0) { throw 'Installation failed. Check the Internet connection and run the BAT again.' }
        Invoke-Native $python @('-m','pip','check')
        if ($LASTEXITCODE -ne 0) { throw 'Dependency consistency check failed.' }
        Invoke-Native $python @('-B',$main,'--check-env')
        if ($LASTEXITCODE -ne 0) { throw 'Environment verification failed. See README.md.' }
    }
    Write-Host '[Ready] Dependencies installed. Analysis works offline.'
    if ($SetupOnly) { exit 0 }
    $entry = if ($Console) { $main } else { Join-Path $root 'local_gui.py' }
    Invoke-Native $python @('-B',$entry)
    exit $LASTEXITCODE
} catch {
    Write-Host ('STARTUP FAILED: ' + $_.Exception.Message) -ForegroundColor Red
    exit 1
}
