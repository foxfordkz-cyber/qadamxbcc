# Saq Bol: build the share-target APK, install it on the connected Android phone (Honor)
# and record the screen while you share a WhatsApp and a Telegram message to Saq Bol.
# Windows PowerShell 5.1+. Run: powershell -ExecutionPolicy Bypass -File honor-share-record.ps1
param(
  [string]$Branch = "feature/client-bank-polish-mule-share",
  [string]$Work = (Join-Path $env:USERPROFILE "saqbol-share-build"),
  [switch]$SkipBuild,
  # No prompts: waits for the phone, records for $Seconds, leaves the video next to this script.
  [switch]$Auto,
  [int]$Seconds = 150
)
$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
Start-Transcript -Path (Join-Path $here "honor-share-record.log") -Force | Out-Null

function Step($text) { Write-Host ""; Write-Host "==> $text" -ForegroundColor Cyan }
function Ask($text) { if ($Auto) { return "" } return Read-Host $text }
function Need($ok, $message) { if (-not $ok) { Write-Host $message -ForegroundColor Red; Stop-Transcript | Out-Null; Ask "Enter — закрыть" | Out-Null; exit 1 } }
function Run($exe, [string[]]$arguments) { & $exe @arguments; if ($LASTEXITCODE -ne 0) { Need $false "Команда завершилась с ошибкой: $exe $($arguments -join ' ')" } }

Step "Проверяю инструменты"
$git = (Get-Command git -ErrorAction SilentlyContinue).Source
$npm = (Get-Command npm.cmd -ErrorAction SilentlyContinue).Source
if (-not $env:ANDROID_HOME) { $env:ANDROID_HOME = Join-Path $env:LOCALAPPDATA "Android\Sdk" }
$env:ANDROID_SDK_ROOT = $env:ANDROID_HOME
$adb = (Get-Command adb -ErrorAction SilentlyContinue).Source
if (-not $adb) { $adb = Join-Path $env:ANDROID_HOME "platform-tools\adb.exe" }
# Capacitor 8 needs JDK 21+: take the first JDK whose "release" file says 21 or newer.
function JdkMajor($home_) {
  $release = Join-Path $home_ "release"
  if (-not (Test-Path (Join-Path $home_ "bin\java.exe")) -or -not (Test-Path $release)) { return 0 }
  $line = Select-String -Path $release -Pattern '^JAVA_VERSION="(\d+)' | Select-Object -First 1
  if ($line) { return [int]$line.Matches[0].Groups[1].Value } else { return 0 }
}
$candidates = @($env:JAVA_HOME, "C:\Program Files\Android\Android Studio\jbr", (Join-Path $env:LOCALAPPDATA "Programs\Android Studio\jbr"))
$jdks = Join-Path $env:USERPROFILE ".jdks"
if (Test-Path $jdks) { $candidates += @(Get-ChildItem $jdks -Directory | Sort-Object Name -Descending | ForEach-Object { $_.FullName }) }
$candidates += @(Get-ChildItem "C:\Program Files\Java", "C:\Program Files\Eclipse Adoptium", "C:\Program Files\Microsoft" -Directory -ErrorAction SilentlyContinue | Sort-Object Name -Descending | ForEach-Object { $_.FullName })
$env:JAVA_HOME = $null
foreach ($candidate in $candidates) { if ($candidate -and (JdkMajor $candidate) -ge 21) { $env:JAVA_HOME = $candidate.TrimEnd("\"); break } }
if ($env:JAVA_HOME) { $env:Path = (Join-Path $env:JAVA_HOME "bin") + ";" + $env:Path }
Need $git "Не найден git. Установите Git for Windows."
Need $npm "Не найден Node.js/npm (нужен Node 22+)."
Need (Test-Path $adb) "Не найден adb. Установите Android SDK Platform-Tools в Android Studio."
Need ($env:JAVA_HOME -and (Test-Path (Join-Path $env:JAVA_HOME "bin\java.exe"))) "Не найден JDK 21+. Установите его в Android Studio (Settings → Build Tools → Gradle → Gradle JDK)."
Write-Host "git: $git`nnpm: $npm`nadb: $adb`nJAVA_HOME: $env:JAVA_HOME`nANDROID_HOME: $env:ANDROID_HOME"

if (-not $SkipBuild) {
  Step "Получаю ветку $Branch в $Work"
  if (Test-Path (Join-Path $Work ".git")) {
    Run $git @("-C", $Work, "fetch", "--depth", "1", "origin", $Branch)
    Run $git @("-C", $Work, "checkout", "-B", $Branch, "FETCH_HEAD")
  } else {
    Run $git @("clone", "--depth", "1", "--branch", $Branch, "https://github.com/foxfordkz-cyber/qadamxbcc", $Work)
  }

  Step "Собираю APK (несколько минут)"
  Push-Location (Join-Path $Work "android-app")
  Run $npm @("ci", "--no-audit", "--no-fund")
  Run $npm @("run", "sync")
  Push-Location android
  Run ".\gradlew.bat" @("--no-daemon", "--max-workers=2", "assembleDebug")
  Pop-Location; Pop-Location
}
$apk = Join-Path $Work "android-app\android\app\build\outputs\apk\debug\app-debug.apk"
Need (Test-Path $apk) "APK не собран: $apk"

Step "Ищу телефон"
& $adb start-server | Out-Null
$devices = @(& $adb devices | Select-Object -Skip 1 | Where-Object { $_ -match "\tdevice$" })
$waited = 0
while ($devices.Count -ne 1) {
  Write-Host "Подключите Honor по USB, включите «Отладка по USB» и разрешите этот компьютер на телефоне. Найдено устройств: $($devices.Count)" -ForegroundColor Yellow
  if ($Auto) { Need ($waited -lt 900) "Телефон не подключён за 15 минут."; Start-Sleep -Seconds 5; $waited += 5 } else { Read-Host "Enter — проверить снова" }
  $devices = @(& $adb devices | Select-Object -Skip 1 | Where-Object { $_ -match "\tdevice$" })
}
Write-Host ("Телефон: " + (& $adb shell getprop ro.product.model))

Step "Устанавливаю Saq Bol (kz.qadamx.bccshield.dev)"
Run $adb @("install", "-r", $apk)

Write-Host ""
Write-Host "Перед записью: откройте на телефоне Saq Bol и войдите как клиент, затем откройте WhatsApp." -ForegroundColor Green
Write-Host "Во время записи (до 3 минут):" -ForegroundColor Green
Write-Host "  1. WhatsApp: удерживайте подозрительное сообщение → Поделиться → «Saq Bol · Проверить на обман»."
Write-Host "  2. Дождитесь вердикта и подсвеченных фраз."
Write-Host "  3. Telegram: удерживайте сообщение → Переслать/Поделиться → «Saq Bol · Проверить на обман»."
Write-Host "  4. (по желанию) Галерея: скриншот переписки → Поделиться → Saq Bol."
if ($Auto) {
  & $adb shell monkey -p kz.qadamx.bccshield.dev -c android.intent.category.LAUNCHER 1 | Out-Null
  Write-Host "Saq Bol открыт на телефоне. Войдите как клиент. Запись начнётся через 60 секунд." -ForegroundColor Yellow
  for ($i = 60; $i -gt 0; $i -= 10) { Write-Host "  … $i с"; Start-Sleep -Seconds 10 }
} else { Read-Host "Enter — начать запись" }

$remote = "/sdcard/saqbol-share.mp4"
$limit = if ($Auto) { [Math]::Min(180, $Seconds) } else { 180 }
$recorder = Start-Process -FilePath $adb -ArgumentList @("shell", "screenrecord", "--time-limit", "$limit", "--bit-rate", "6000000", $remote) -PassThru -WindowStyle Hidden
Write-Host "Идёт запись… Поделитесь сообщением из WhatsApp, затем из Telegram." -ForegroundColor Red
if ($Auto) { for ($i = $limit; $i -gt 0; $i -= 10) { Write-Host "  запись: осталось $i с"; Start-Sleep -Seconds 10 } } else { Read-Host "Enter — остановить запись" }
& $adb shell "pkill -INT screenrecord" 2>$null | Out-Null
Start-Sleep -Seconds 3
if (-not $recorder.HasExited) { $recorder | Stop-Process -Force -ErrorAction SilentlyContinue }
Start-Sleep -Seconds 1

$targetDir = Join-Path $Work "docs\screenshots\final"
New-Item -ItemType Directory -Force -Path $targetDir | Out-Null
$video = Join-Path $targetDir "honor-share-whatsapp-telegram.mp4"
Run $adb @("pull", $remote, $video)
& $adb shell rm $remote | Out-Null
Copy-Item $video (Join-Path $here "honor-share-whatsapp-telegram.mp4") -Force
Write-Host "Видео: $video" -ForegroundColor Green

$answer = Ask "Отправить видео в ветку $Branch на GitHub? (y/n)"
if ($answer -match "^[yYдД]") {
  Run $git @("-C", $Work, "add", "docs/screenshots/final/honor-share-whatsapp-telegram.mp4")
  Run $git @("-C", $Work, "commit", "-m", "Honor: share from WhatsApp and Telegram to the message check (screen recording)")
  Run $git @("-C", $Work, "push", "origin", "HEAD:$Branch")
  Write-Host "Готово: видео в ветке $Branch." -ForegroundColor Green
}
Write-Host "Готово." -ForegroundColor Green
Stop-Transcript | Out-Null
Ask "Enter — закрыть" | Out-Null
