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

    Invoke-BuildCommand $python @('scripts\generate_logo.py')
    $specArgs = @(
        '--noconfirm',
        '--clean',
        '--onedir',
        '--windowed',
        '--name', 'FreeDocumentaryStudio',
        '--icon', (Join-Path $project 'build\icon.ico'),
        '--distpath', $dist,
        '--workpath', $work,
        '--specpath', $OutputRoot,
        '--add-data', ((Join-Path $project 'app\static') + ';app\static'),
        '--add-data', ((Join-Path $project 'app\templates') + ';app\templates'),
        '--collect-all', 'webview',
        '--collect-all', 'playwright',
        '--collect-all', 'googleapiclient',
        '--collect-all', 'sqlalchemy',
        '--collect-all', 'tzdata',
        (Join-Path $project 'backend.py')
    )
    $pyInstallerArgs = @('-m', 'PyInstaller') + $specArgs
    Invoke-BuildCommand $python $pyInstallerArgs

    $bundle = Join-Path $dist 'FreeDocumentaryStudio'
    $tools = Join-Path $bundle 'tools'
    $licenses = Join-Path $bundle 'licenses'
    New-Item -ItemType Directory -Force $tools, $licenses | Out-Null

    Copy-Item (Join-Path $VCRuntimeDirectory '*.dll') -Destination $bundle -Force
    Copy-Item (Join-Path $VCRuntimeDirectory '*.dll') -Destination (Join-Path $bundle '_internal') -Force
    Copy-Item (Join-Path $project 'backend.py') -Destination $bundle -Force
    Copy-Item (Join-Path $project 'app\static\logo.png') -Destination $bundle -Force
    Copy-Item (Join-Path $project 'THIRD_PARTY_NOTICES.md') -Destination $bundle -Force
    Copy-Item (Join-Path $project 'LICENSE') -Destination $licenses -Force

    $ffmpeg = Join-Path $FFprobeDirectory 'ffmpeg.exe'
    if (-not (Test-Path -LiteralPath $ffmpeg)) {
        $ffmpeg = & $python -c "import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())"
    }
    Copy-Item -LiteralPath $ffmpeg -Destination (Join-Path $tools 'ffmpeg.exe') -Force
    Copy-Item -LiteralPath $ffprobeSource -Destination (Join-Path $tools 'ffprobe.exe') -Force
    $ffmpegLicense = Join-Path (Split-Path -Parent $FFprobeDirectory) 'LICENSE'
    if (Test-Path -LiteralPath $ffmpegLicense) {
        Copy-Item -LiteralPath $ffmpegLicense -Destination (Join-Path $licenses 'FFmpeg-LICENSE.txt') -Force
    }

    Copy-Item -LiteralPath (Join-Path $bundle 'FreeDocumentaryStudio.exe') -Destination (Join-Path $bundle 'MoneyPrinterTurbo.exe') -Force

    $smokeLog = Join-Path $OutputRoot 'smoke-test.log'
    $env:MPT_HOME = Join-Path $OutputRoot 'smoke-data'
    & (Join-Path $bundle 'FreeDocumentaryStudio.exe') --smoke-test *> $smokeLog
    if ($LASTEXITCODE -ne 0) {
        throw "Desktop smoke test failed. See $smokeLog"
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
