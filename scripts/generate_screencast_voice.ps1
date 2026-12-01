# Генерирует озвучку сегментов скринкаста русским голосом Windows.
#
# Источник текста: docs/screencast_narration.md
# Результат:       reports/screencast/audio/<segment_id>.wav
#
# Запуск:
#   powershell -ExecutionPolicy Bypass -File scripts/generate_screencast_voice.ps1
#   powershell -ExecutionPolicy Bypass -File scripts/generate_screencast_voice.ps1 -Voice "Microsoft Irina Desktop" -Rate -1
#
# Любой WAV можно заменить своей записью с тем же именем и пересобрать
# видео скриптом scripts/build_screencast.py.

param(
    [string]$Voice = "Microsoft Irina Desktop",
    [int]$Rate = -1,
    [string]$TextPath = "docs\screencast_narration.md",
    [string]$OutDir = "reports\screencast\audio"
)

$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Speech

$root = Split-Path -Parent $PSScriptRoot
$textFile = Join-Path $root $TextPath
if (-not (Test-Path $textFile)) {
    throw "Не найден файл с текстом: $textFile"
}
$outPath = Join-Path $root $OutDir
New-Item -ItemType Directory -Force $outPath | Out-Null

$raw = Get-Content -LiteralPath $textFile -Raw -Encoding UTF8
# Сегмент: "## 01_intro — ..." до следующего "## " или конца файла.
$pattern = "(?ms)^##\s+(\d{2}_[a-z_]+)\b.*?\r?\n(.*?)(?=^##\s|\z)"
$matches = [regex]::Matches($raw, $pattern)
if ($matches.Count -eq 0) {
    throw "В тексте не найдены сегменты вида '## 01_intro ...'"
}

$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
try {
    $installed = $synth.GetInstalledVoices() | ForEach-Object { $_.VoiceInfo.Name }
    if ($installed -notcontains $Voice) {
        $ru = $synth.GetInstalledVoices() |
            Where-Object { $_.VoiceInfo.Culture.Name -eq "ru-RU" } |
            Select-Object -First 1
        if (-not $ru) {
            throw "Нет русского голоса. Доступны: $($installed -join ', ')"
        }
        $Voice = $ru.VoiceInfo.Name
        Write-Host "[warn] голос не найден, использую $Voice"
    }
    $synth.SelectVoice($Voice)
    $synth.Rate = $Rate
    $synth.Volume = 100

    foreach ($match in $matches) {
        $id = $match.Groups[1].Value
        $body = $match.Groups[2].Value
        $lines = $body -split "\r?\n" | ForEach-Object {
            $line = $_.Trim()
            if ($line -match '^>\s?') { $line = $line -replace '^>\s?', '' }
            $line = $line -replace '\*\*', '' -replace '`', ''
            $line
        }
        $text = ($lines -join " ").Trim()
        $text = $text -replace '\s+', ' '
        if (-not $text) { continue }
        $file = Join-Path $outPath "$id.wav"
        $synth.SetOutputToWaveFile($file)
        $synth.Speak($text)
        $synth.SetOutputToNull()
        Write-Host "[ok] $id -> $file"
    }
}
finally {
    $synth.Dispose()
}

Write-Host ""
Write-Host "Готово. Замените любой WAV своей записью и запустите:"
Write-Host "  .venv\Scripts\python.exe scripts\build_screencast.py"
