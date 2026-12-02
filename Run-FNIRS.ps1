param([switch]$SetupOnly, [switch]$Console, [switch]$NoPythonInstall)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Console]::OutputEncoding = New-Object Text.UTF8Encoding($false)
$OutputEncoding = [Console]::OutputEncoding
$root = $PSScriptRoot
Set-Location -LiteralPath $root
$cache = Join-Path $root '.runtime'
New-Item -ItemType Directory -Path $cache -Force | Out-Null
$env:TEMP = $env:TMP = $cache
$env:PYTHONUTF8 = '1'
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:PYLAUNCHER_ALLOW_INSTALL = $null
$env:PYTHON_MANAGER_AUTOMATIC_INSTALL = 'false'
$probe = 'import sys,sysconfig; ok=(3,10)<=sys.version_info[:2]<=(3,13) and sys.maxsize>2**32 and not sysconfig.get_config_var(''Py_GIL_DISABLED''); print(sys.executable) if ok else None; sys.exit(0 if ok else 1)'
function Invoke-Native([string]$executable, [string[]]$arguments) {
    # Native stderr is not a terminating exception in Windows PowerShell 5.1.
    $ErrorActionPreference = 'Continue'
    & $executable @arguments
    $global:LASTEXITCODE = $LASTEXITCODE
}
function Test-Python([string]$candidate) {
    if (Test-Path -LiteralPath $candidate -PathType Leaf) {
        $found = Invoke-Native $candidate @('-I','-X','utf8','-c',$probe) 2>$null
        if ($LASTEXITCODE -eq 0 -and $found) { return ([string]$found).Trim() }
    }
}
function Find-Python {
    $found = Test-Python (Join-Path $root '.venv\Scripts\python.exe')
    if ($found) { return $found }
    foreach ($name in @('python.exe','python3.exe')) {
        $command = Get-Command $name -ErrorAction SilentlyContinue
        if ($command -and $command.Source -notlike '*WindowsApps*') {
            $found = Test-Python $command.Source
            if ($found) { return $found }
        }
    }
    $py = Get-Command py.exe -ErrorAction SilentlyContinue
    if ($py) {
        foreach ($version in @('-3.11','-3.12','-3.13','-3.10')) {
            $found = Invoke-Native $py.Source @($version,'-I','-X','utf8','-c',$probe) 2>$null
            if ($LASTEXITCODE -eq 0 -and $found) { return ([string]$found).Trim() }
        }
    }
    $candidates = @()
    foreach ($version in @('311','312','313','310')) {
        $candidates += Join-Path $env:LOCALAPPDATA ('Programs\Python\Python' + $version + '\python.exe')
        $candidates += Join-Path $env:ProgramFiles ('Python' + $version + '\python.exe')
    }
    foreach ($candidate in $candidates) {
        $found = Test-Python $candidate
        if ($found) { return $found }
    }
}
function Install-Python {
    if ($NoPythonInstall) { throw 'No compatible Python found. Install standard 64-bit Python 3.10-3.13, or rerun without -NoPythonInstall.' }
    if (-not [Environment]::Is64BitOperatingSystem -or $env:PROCESSOR_ARCHITECTURE -eq 'ARM64' -or $env:PROCESSOR_ARCHITEW6432 -eq 'ARM64') {
        throw 'Automatic Python setup supports Windows x64 (Intel/AMD). See README.md.'
    }
    # Last official Python 3.13 installer; hash published on python.org.
    $version = '3.13.17'
    $expectedHash = '5DA012101BA2E17113A9A1CD901E9CE1441086F2B7ECB5DE06EC94163899A190'
    $downloads = Join-Path $cache 'downloads'
    New-Item -ItemType Directory -Path $downloads -Force | Out-Null
    $installer = Join-Path $downloads "python-$version-amd64.exe"
    if (-not (Test-Path -LiteralPath $installer) -or (Get-FileHash -LiteralPath $installer -Algorithm SHA256).Hash -ne $expectedHash) {
        Write-Host "[Setup] Downloading Python $version from python.org..."
        [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
        Invoke-WebRequest -UseBasicParsing -Uri "https://www.python.org/ftp/python/$version/python-$version-amd64.exe" -OutFile $installer -TimeoutSec 180
    }
    if ((Get-FileHash -LiteralPath $installer -Algorithm SHA256).Hash -ne $expectedHash) { throw 'Python installer checksum mismatch. Nothing was installed.' }
    $signature = Get-AuthenticodeSignature -LiteralPath $installer
    if ($signature.Status -ne 'Valid' -or $signature.SignerCertificate.Subject -notmatch 'CN=Python Software Foundation(?:,|$)') {
        throw 'Python installer signature verification failed. Nothing was installed.'
    }
    Write-Host '[Setup] Installing Python for the current Windows user. Please wait...'
    $arguments = @('/quiet','InstallAllUsers=0','Include_launcher=0','InstallLauncherAllUsers=0',
                   'Include_test=0','Include_doc=0','Include_tcltk=0','Include_pip=1',
                   'PrependPath=0','AssociateFiles=0','Shortcuts=0')
    $process = Start-Process -FilePath $installer -ArgumentList $arguments -Wait -PassThru -WindowStyle Hidden
    if ($process.ExitCode -notin @(0,3010)) { throw "Python installer failed (exit $($process.ExitCode)). Install Python from python.org, then retry." }
    $found = Find-Python
    if (-not $found) { throw 'Python was installed but is not usable yet. Restart Windows and retry.' }
    return $found
}
try {
    $python = Find-Python
    if (-not $python) { $python = Install-Python }
    Write-Host "[Check] Python: $python"
    $arguments = @('-B',(Join-Path $root 'bootstrap.py'))
    if ($SetupOnly) { $arguments += '--setup-only' }
    if ($Console) { $arguments += '--console' }
    Invoke-Native $python $arguments
    exit $LASTEXITCODE
} catch {
    Write-Host ('STARTUP FAILED: ' + $_.Exception.Message) -ForegroundColor Red
    exit 1
}
