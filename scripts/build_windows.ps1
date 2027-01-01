[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$VCRuntimeDirectory,
    [string]$FFprobeDirectory,
    [string]$OutputRoot = "build\windows-x64",
    [switch]$SkipArchive
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'

function Invoke-BuildCommand {
    param([string]$Program, [string[]]$Arguments)

    & $Program @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "$Program exited with code $LASTEXITCODE"
    }
}

function Wait-ForFile {
    param([string]$Path, [int]$Seconds = 30)

    $deadline = (Get-Date).AddSeconds($Seconds)
    while ((Get-Date) -lt $deadline) {
        if (Test-Path -LiteralPath $Path) {
            return
        }
        Start-Sleep -Milliseconds 200
    }
    throw "Timed out waiting for $Path"
}

if ($env:OS -ne 'Windows_NT') {
    throw 'Run this script on Windows.'
}

$project = Split-Path -Parent $PSScriptRoot
$python = Join-Path $project '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) {
    throw 'Missing .venv. Install the project with -e ".[dev,desktop]" first.'
}

$requiredDlls = @(
    'msvcp140.dll',
    'msvcp140_1.dll',
    'msvcp140_2.dll',
    'msvcp140_atomic_wait.dll',
    'msvcp140_codecvt_ids.dll',
    'vccorlib140.dll',
    'vcruntime140.dll',
    'vcruntime140_1.dll',
    'vcruntime140_threads.dll',
    'concrt140.dll'
)
foreach ($dll in $requiredDlls) {
    if (-not (Test-Path -LiteralPath (Join-Path $VCRuntimeDirectory $dll))) {
        throw "Missing $dll in $VCRuntimeDirectory"
    }
}

if (-not $FFprobeDirectory) {
    $FFprobeDirectory = Join-Path $project 'build\ffmpeg\bin'
}
$FFprobeDirectory = (Resolve-Path -LiteralPath $FFprobeDirectory).Path
$ffprobeSource = Join-Path $FFprobeDirectory 'ffprobe.exe'
if (-not (Test-Path -LiteralPath $ffprobeSource)) {
    throw "Missing ffprobe.exe in $FFprobeDirectory"
}

Push-Location $project
try {
    New-Item -ItemType Directory -Force $OutputRoot | Out-Null
    $OutputRoot = (Resolve-Path -LiteralPath $OutputRoot).Path
    $dist = Join-Path $OutputRoot 'dist'
    $work = Join-Path $OutputRoot 'pyinstaller-work'
    New-Item -ItemType Directory -Force $dist, $work | Out-Null

    $ffmpeg = Join-Path $FFprobeDirectory 'ffmpeg.exe'
    if (-not (Test-Path -LiteralPath $ffmpeg)) {
        $ffmpeg = & $python -c "import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())"
    }

    Invoke-BuildCommand $python @('scripts\generate_logo.py')
    $specArgs = @(
        '--noconfirm',
        '--clean',
        '--onefile',
        '--windowed',
        '--name', 'FreeDocumentaryStudio',
        '--icon', (Join-Path $project 'build\icon.ico'),
        '--distpath', $dist,
        '--workpath', $work,
        '--specpath', $OutputRoot,
        '--add-data', ((Join-Path $project 'app\static') + ';app\static'),
        '--add-data', ((Join-Path $project 'app\templates') + ';app\templates'),
        '--add-binary', ($ffmpeg + ';tools'),
        '--add-binary', ($ffprobeSource + ';tools'),
        '--collect-all', 'webview',
        '--collect-all', 'playwright',
        '--collect-all', 'googleapiclient',
        '--collect-all', 'sqlalchemy',
        '--collect-all', 'tzdata',
        (Join-Path $project 'backend.py')
    )
    $pyInstallerArgs = @('-m', 'PyInstaller') + $specArgs
    Invoke-BuildCommand $python $pyInstallerArgs

    $builtExe = Join-Path $dist 'FreeDocumentaryStudio.exe'
    if (-not (Test-Path -LiteralPath $builtExe)) {
        throw 'PyInstaller did not produce the single-file executable.'
    }
    $bundle = Join-Path $dist 'FreeDocumentaryStudio'
    $licenses = Join-Path $bundle 'licenses'
    New-Item -ItemType Directory -Force $bundle, $licenses | Out-Null
    Copy-Item -LiteralPath $builtExe -Destination (Join-Path $bundle 'FreeDocumentaryStudio.exe') -Force

    Copy-Item (Join-Path $VCRuntimeDirectory '*.dll') -Destination $bundle -Force
    Copy-Item (Join-Path $project 'backend.py') -Destination $bundle -Force
    Copy-Item (Join-Path $project 'app\static\logo.png') -Destination $bundle -Force
    Copy-Item (Join-Path $project 'THIRD_PARTY_NOTICES.md') -Destination $bundle -Force
    Copy-Item (Join-Path $project 'LICENSE') -Destination $licenses -Force

    $ffmpegLicense = Join-Path (Split-Path -Parent $FFprobeDirectory) 'LICENSE'
    if (Test-Path -LiteralPath $ffmpegLicense) {
        Copy-Item -LiteralPath $ffmpegLicense -Destination (Join-Path $licenses 'FFmpeg-LICENSE.txt') -Force
    }

    $isolated = Join-Path $OutputRoot 'isolated-smoke'
    if (Test-Path -LiteralPath $isolated) {
        Remove-Item -LiteralPath $isolated -Recurse -Force
    }
    New-Item -ItemType Directory -Force $isolated | Out-Null
    Copy-Item -LiteralPath (Join-Path $bundle 'FreeDocumentaryStudio.exe') -Destination $isolated -Force
    if (Test-Path -LiteralPath (Join-Path $isolated '_internal')) {
        throw 'Isolated smoke test unexpectedly contains an _internal directory.'
    }

    $smokeLog = Join-Path $OutputRoot 'smoke-test.log'
    $env:MPT_HOME = Join-Path $OutputRoot 'smoke-data'
    if (Test-Path -LiteralPath $env:MPT_HOME) {
        Remove-Item -LiteralPath $env:MPT_HOME -Recurse -Force
    }
    & (Join-Path $isolated 'FreeDocumentaryStudio.exe') --check-tools *> $smokeLog
    if ($LASTEXITCODE -ne 0) {
        throw "Embedded tool check failed. See $smokeLog"
    }
    $toolReport = Join-Path $env:MPT_HOME 'tool-check.json'
    Wait-ForFile $toolReport
    $toolData = Get-Content -LiteralPath $toolReport -Raw | ConvertFrom-Json
    if (-not $toolData.ffmpeg_exists -or -not $toolData.ffprobe_exists) {
        throw 'Embedded FFmpeg or ffprobe check failed.'
    }
    & (Join-Path $isolated 'FreeDocumentaryStudio.exe') --smoke-test *>> $smokeLog
    if ($LASTEXITCODE -ne 0) {
        throw "Desktop smoke test failed. See $smokeLog"
    }
    $startupReport = Join-Path $env:MPT_HOME 'smoke-test.json'
    Wait-ForFile $startupReport
    $startupData = Get-Content -LiteralPath $startupReport -Raw | ConvertFrom-Json
    if ($startupData.status -ne 'ok') {
        throw 'Desktop smoke test did not report a successful startup.'
    }
    & (Join-Path $isolated 'FreeDocumentaryStudio.exe') --no-console-test *>> $smokeLog
    if ($LASTEXITCODE -ne 0) {
        throw "No-console desktop test failed. See $smokeLog"
    }
    $noConsoleReport = Join-Path $env:MPT_HOME 'no-console-test.json'
    Wait-ForFile $noConsoleReport
    $noConsoleData = Get-Content -LiteralPath $noConsoleReport -Raw | ConvertFrom-Json
    if ($noConsoleData.status -ne 'ok') {
        throw 'No-console desktop test did not report a successful startup.'
    }

    $checksums = Get-ChildItem -LiteralPath $bundle -File -Recurse |
        Where-Object { $_.Name -ne 'SHA256SUMS.txt' } |
        ForEach-Object {
            $hash = (Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
            $relative = $_.FullName.Substring($bundle.Length + 1).Replace('\', '/')
            "$hash  $relative"
        }
    $checksums | Sort-Object | Set-Content -LiteralPath (Join-Path $bundle 'SHA256SUMS.txt') -Encoding ascii

    if (-not $SkipArchive) {
        $archive = Join-Path $OutputRoot 'FreeDocumentaryStudio-windows-x64.zip'
        if (Test-Path -LiteralPath $archive) {
            Remove-Item -LiteralPath $archive -Force
        }
        Compress-Archive -LiteralPath $bundle -DestinationPath $archive -CompressionLevel Optimal
        Write-Output "ZIP=$archive"
    }
    Write-Output "APP=$bundle\FreeDocumentaryStudio.exe"
} finally {
    Pop-Location
}
