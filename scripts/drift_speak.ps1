# Optional local preview voice for Windows. A human recording can replace each numbered file.
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$OutputDirectory,
    [string]$VoiceName = 'Microsoft Yaoyao',
    [ValidateRange(-10, 10)][int]$Rate = 0
)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$source = Join-Path (Split-Path -Parent $PSScriptRoot) 'references/drift-lines.json'
$lines = Get-Content -Raw -LiteralPath $source -Encoding UTF8 | ConvertFrom-Json
$voice = New-Object System.Speech.Synthesis.SpeechSynthesizer
try {
    $names = @($voice.GetInstalledVoices() | Where-Object { $_.Enabled } | ForEach-Object { $_.VoiceInfo.Name })
    if ($VoiceName -notin $names) {
        throw ("Select an installed voice with -VoiceName. Available voices: " + ($names -join ', '))
    }
    $voice.SelectVoice($VoiceName)
    $voice.Rate = $Rate
    if (Test-Path -LiteralPath $OutputDirectory) {
        throw 'Use a new directory for the ten WAV files.'
    }
    $folder = New-Item -ItemType Directory -Path $OutputDirectory
    foreach ($line in $lines) {
        $number = [int]$line[0]
        $file = Join-Path $folder.FullName ($number.ToString() + '.wav')
        if (Test-Path -LiteralPath $file) {
            throw 'Repeated cue or existing file.'
        }
        $voice.SetOutputToWaveFile($file)
        $voice.Speak([string]$line[2])
        $voice.SetOutputToNull()
    }
    Write-Output ("Wrote " + $lines.Count + " local speech files to " + $folder.FullName)
}
finally {
    $voice.Dispose()
}
