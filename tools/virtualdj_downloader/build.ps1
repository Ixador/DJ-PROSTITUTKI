param([string]$Python = "")
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
if (-not $Python) {
    if (-not (Test-Path ".venv\Scripts\python.exe")) {
        py -3 -m venv .venv
        if ($LASTEXITCODE -ne 0) { throw "Не удалось создать окружение." }
    }
    $Python = (Resolve-Path ".venv\Scripts\python.exe").Path
}
& $Python -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw "Ошибка установки зависимостей." }
$encoded = (& $Python -c "import imageio_ffmpeg,base64; print(base64.b64encode(imageio_ffmpeg.get_ffmpeg_exe().encode('utf-8')).decode('ascii'))").Trim()
if ($LASTEXITCODE -ne 0) { throw "FFmpeg не найден." }
$ffmpeg = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($encoded))
$deno = Join-Path (Split-Path -Parent $Python) "deno.exe"
if (-not (Test-Path $deno)) { throw "Deno не найден." }
New-Item -ItemType Directory -Force ".build-tools" | Out-Null
Copy-Item -LiteralPath $ffmpeg -Destination ".build-tools\ffmpeg.exe" -Force
Copy-Item -LiteralPath $deno -Destination ".build-tools\deno.exe" -Force
& $Python -m PyInstaller --noconfirm --clean --distpath dist_v1_2 --onefile --noconsole --name "VirtualDJ Music Downloader" --icon app.ico --add-data "app.ico;." --add-binary ".build-tools\ffmpeg.exe;bin" --add-binary ".build-tools\deno.exe;bin" --collect-all yt_dlp --collect-all yt_dlp_ejs --exclude-module imageio_ffmpeg main.py
if ($LASTEXITCODE -ne 0) { throw "Ошибка PyInstaller." }
Write-Host "Готово: $PSScriptRoot\dist_v1_2\VirtualDJ Music Downloader.exe"
