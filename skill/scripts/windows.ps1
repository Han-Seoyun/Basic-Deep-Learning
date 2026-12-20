#requires -Version 5.1
# Run as a script, not by dot-sourcing. See ../references/windows-omx.md.
[CmdletBinding()]
param(
    [ValidateSet('Check','Install','Prepare','Verify','Start','Generate')]
    [string]$Action = 'Check',
    [string]$WorkDir = $env:DHODH_WINDOWS_HOME,
    [switch]$PromptForKey,
    [switch]$ConfigureOmx
)
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false
if ($env:OS -ne 'Windows_NT' -or -not [Environment]::Is64BitProcess) {
    throw 'Run from 64-bit Windows PowerShell or PowerShell 7 on Windows.'
}
if ($PromptForKey -and $Action -ne 'Start') { throw 'Use -PromptForKey only with Start in a private terminal.' }
if ($ConfigureOmx -and $Action -ne 'Install') { throw 'Use -ConfigureOmx only with Install.' }
$root = (Get-Item -LiteralPath "$PSScriptRoot\..\..").FullName
if (-not $WorkDir) { $WorkDir = Join-Path $env:LOCALAPPDATA 'DHODH-Replay' }
$work = [IO.Path]::GetFullPath($ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($WorkDir))
if (($work.TrimEnd('\') + '\').StartsWith($root + '\', [StringComparison]::OrdinalIgnoreCase)) {
    throw 'Use a WorkDir outside the repository.'
}
$venv = Join-Path $work 'py312'
$python = Join-Path $venv 'Scripts\python.exe'
$probe = Join-Path $PSScriptRoot 'windows_ready.py'
$lock = Join-Path $PSScriptRoot 'requirements-windows.lock.txt'

function Find-Program([string[]]$Names) {
    foreach ($name in $Names) {
        $app = Get-Command $name -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($app) { return $app.Source }
    }
}
function Find-ReportPython {
    $test = "import sys,struct; print(sys.executable if sys.version_info[:2]==(3,12) and struct.calcsize('P')==8 and sys.implementation.name=='cpython' else str())"
    $launcher = Find-Program 'py.exe'
    if ($launcher) {
        $ErrorActionPreference = 'Continue'
        $result = & $launcher -3.12 -I -B -c $test 2>$null
        $ErrorActionPreference = 'Stop'
        if ($LASTEXITCODE -eq 0 -and $result) { return $result }
    }
    foreach ($path in @("$env:LOCALAPPDATA\Programs\Python\Python312\python.exe",
                        "$env:ProgramFiles\Python312\python.exe", (Find-Program 'python.exe'))) {
        if ($path -and $path -notlike '*\Microsoft\WindowsApps\*' -and (Test-Path -LiteralPath $path)) {
            $result = & $path -I -B -c $test
            if ($LASTEXITCODE -eq 0 -and $result) { return $result }
        }
    }
}
function Invoke-Checked([string]$Program, [string[]]$Arguments) {
    & $Program @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Failed: $Program (exit $LASTEXITCODE). See skill/references/windows-omx.md." }
}
function Install-ReportTool([string]$Id) {
    $winget = Find-Program 'winget.exe'
    if (-not $winget) { throw "Install Microsoft App Installer (winget) or install $Id manually." }
    Invoke-Checked $winget @('install','--exact','--id',$Id,'--source','winget')
    $env:Path = [Environment]::GetEnvironmentVariable('Path','Machine') + ';' +
        [Environment]::GetEnvironmentVariable('Path','User') + ';' + $env:Path
}
function Get-ReportHost {
    $codex = Find-Program @('codex.cmd','codex.exe')
    $omx = Find-Program @('omx.cmd','omx.exe')
    $node = Find-Program 'node.exe'
    $npm = Find-Program 'npm.cmd'
    if (-not ($node -and $npm -and $codex -and $omx)) {
        throw 'Need Node.js LTS, npm, Codex CLI and oh-my-codex. Run Install, then reopen PowerShell.'
    }
    $major = & $node -p "parseInt(process.versions.node)"
    if ($LASTEXITCODE -ne 0 -or [int]$major -lt 20) { throw 'Use Node.js LTS (20 or newer) and reopen PowerShell.' }
    return @{Codex=$codex; Omx=$omx}
}
function Initialize-ReportTools {
    if (-not (Find-Program 'git.exe')) { Install-ReportTool 'Git.Git' }
    if (-not (Find-ReportPython)) { Install-ReportTool 'Python.Python.3.12' }
    if (-not (Find-Program 'node.exe')) { Install-ReportTool 'OpenJS.NodeJS.LTS' }
    if (-not (Test-Path "$env:ProgramFiles\LibreOffice\program\soffice.exe") -and
        -not (Find-Program @('soffice.exe','libreoffice.exe'))) { Install-ReportTool 'TheDocumentFoundation.LibreOffice' }
    if (-not (Find-Program 'pdftoppm.exe')) { Install-ReportTool 'oschwartz10612.Poppler' }
    $npm = Find-Program 'npm.cmd'
    $node = Find-Program 'node.exe'
    if (-not $npm -or -not $node) { throw 'Reopen PowerShell after Node.js installation and run Install again.' }
    if ([int](& $node -p "parseInt(process.versions.node)") -lt 20) { throw 'Upgrade Node.js to LTS before installing OMX.' }
    $env:Path += ";$env:APPDATA\npm"
    if (-not (Find-Program @('codex.cmd','codex.exe'))) {
        Invoke-Checked $npm @('install','-g','@openai/codex@0.179.0')
    }
    if (-not (Find-Program @('omx.cmd','omx.exe'))) {
        Invoke-Checked $npm @('install','-g','oh-my-codex@0.21.3')
    }
    $cli = Get-ReportHost
    if ($ConfigureOmx) {
        Push-Location -LiteralPath $work
        try { Invoke-Checked $cli.Omx @('setup','--scope','user') } finally { Pop-Location }
    }
}
function Show-ReportTools {
    foreach ($name in @('git.exe','winget.exe','node.exe','npm.cmd','codex.cmd|codex.exe','omx.cmd|omx.exe','pdftoppm.exe')) {
        $found = Find-Program ($name.Split('|'))
        Write-Host "$name available: $([bool]$found)"
    }
    Write-Host "Python 3.12 x64 available: $([bool](Find-ReportPython))"
    Write-Host "LibreOffice available: $((Test-Path "$env:ProgramFiles\LibreOffice\program\soffice.exe") -or [bool](Find-Program @('soffice.exe','libreoffice.exe')))"
    Write-Host "Desktop Word registered: $([bool][type]::GetTypeFromProgID('Word.Application'))"
    Write-Host "UPSTAGE_API_KEY present (not authenticated): $(-not [string]::IsNullOrWhiteSpace($env:UPSTAGE_API_KEY))"
    Write-Host "Report environment: $venv"
}

# Never pass the Solar credential to package installers or diagnostic commands.
$names = @('UPSTAGE_API_KEY','PATH','PYTHONPATH','PYTHONHOME','PYTHONUTF8','PYTHONDONTWRITEBYTECODE',
           'TMP','TEMP','TMPDIR','MPLCONFIGDIR','DHODH_WINDOWS_HOME','DHODH_HOST','DHODH_HOST_VERSION')
$prior = @{}
foreach ($name in $names) { $prior[$name] = [Environment]::GetEnvironmentVariable($name,'Process') }
Push-Location -LiteralPath $root
try {
    $env:Path += ";$env:LOCALAPPDATA\Microsoft\WinGet\Links;$env:APPDATA\npm"
    if ($Action -eq 'Check') { Show-ReportTools }
    $env:UPSTAGE_API_KEY = $null
    $env:PYTHONHOME = $null
    $env:PYTHONPATH = $null
    $env:PYTHONUTF8 = '1'
    $env:PYTHONDONTWRITEBYTECODE = '1'
    $env:DHODH_WINDOWS_HOME = $work
    if ($Action -eq 'Check' -and -not (Test-Path -LiteralPath $python)) {
        Write-Host 'No managed environment yet. Run Install or Prepare. No software was installed.'
        return
    }
    $env:TEMP = Join-Path $work 'tmp'
    $env:TMP = $env:TEMP
    $env:TMPDIR = $env:TEMP
    $env:MPLCONFIGDIR = Join-Path $work 'matplotlib'
    [void][IO.Directory]::CreateDirectory($env:TEMP)
    if ($Action -eq 'Install') { Initialize-ReportTools }
    if ((Test-Path -LiteralPath $python) -and -not (Test-Path -LiteralPath (Join-Path $venv 'pyvenv.cfg'))) {
        throw 'Invalid virtual environment. Choose a different -WorkDir.'
    }
    if ($Action -in @('Prepare','Install')) {
        if (-not (Test-Path -LiteralPath $python)) {
            $base = Find-ReportPython
            if (-not $base) { throw 'CPython 3.12 x64 missing. Run Install or reopen PowerShell.' }
            if (Test-Path -LiteralPath $venv) { throw 'Incomplete environment. Choose a different -WorkDir.' }
            Invoke-Checked $base @('-I','-B','-m','venv',$venv)
        }
        & $python -B $probe --packages-only
        if ($LASTEXITCODE -ne 0) {
            Invoke-Checked $python @('-B','-m','pip','--require-virtualenv','--disable-pip-version-check','install','--no-cache-dir','--only-binary=:all:','-r',$lock)
        }
    }
    if (-not (Test-Path -LiteralPath $python)) { throw 'Run Prepare or Install with the same -WorkDir first.' }
    Invoke-Checked $python @('-B','-m','pip','--require-virtualenv','--disable-pip-version-check','check')
    Invoke-Checked $python @('-B',$probe)
    if ($Action -eq 'Verify') {
        Invoke-Checked $python @('-B','skill/scripts/reproduce.py')
    } elseif ($Action -eq 'Start') {
        $cli = Get-ReportHost
        Invoke-Checked $cli.Codex @('login','status')
        $versionText = (& $cli.Omx --version | Out-String)
        if ($LASTEXITCODE -ne 0 -or $versionText -notmatch 'v?(\d+\.\d+\.\d+)') { throw 'Cannot identify OMX version.' }
        $env:DHODH_HOST_VERSION = $Matches[1]
        $env:DHODH_HOST = 'Oh-My-Codex'
        if ($PromptForKey) {
            $secret = Read-Host 'Upstage API key (masked, this session only)' -AsSecureString
            try { $env:UPSTAGE_API_KEY = [Net.NetworkCredential]::new('', $secret).Password }
            finally { $secret.Dispose() }
        } else { $env:UPSTAGE_API_KEY = $prior['UPSTAGE_API_KEY'] }
        if ([string]::IsNullOrWhiteSpace($env:UPSTAGE_API_KEY)) { throw 'Start again with -PromptForKey.' }
        Invoke-Checked $cli.Omx @('--direct')
    } elseif ($Action -eq 'Generate') {
        $env:UPSTAGE_API_KEY = $prior['UPSTAGE_API_KEY']
        if ([string]::IsNullOrWhiteSpace($env:UPSTAGE_API_KEY)) { throw 'Missing UPSTAGE_API_KEY in this process. No paid call.' }
        Invoke-Checked $python @('-B','skill/scripts/reproduce.py','--generate')
    } elseif ($Action -eq 'Install') {
        Write-Host 'Next: configure OMX for the current user, sign in to Codex, and run Verify. See skill/references/windows-omx.md.'
    }
} finally {
    Pop-Location
    foreach ($name in $names) { [Environment]::SetEnvironmentVariable($name,$prior[$name],'Process') }
}
