param(
    [ValidateSet("All", "FilmCraft", "EffectCraft")]
    [string]$App = "All",
    [int]$FilmCraftPort = 9876,
    [int]$EffectCraftPort = 9877,
    [string]$FilmCraftToken = "",
    [string]$ProjectPath = "",
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"

$CacheEnv = "E:\ferramentas\.cache_env\env_cache.ps1"
if (Test-Path $CacheEnv) {
    . $CacheEnv
}

function New-HexToken64 {
    $bytes = New-Object byte[] 32
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try {
        $rng.GetBytes($bytes)
    } finally {
        $rng.Dispose()
    }
    return ([System.BitConverter]::ToString($bytes)).Replace("-", "").ToLowerInvariant()
}

if ($FilmCraftPort -lt 1 -or $FilmCraftPort -gt 65535 -or $EffectCraftPort -lt 1 -or $EffectCraftPort -gt 65535) {
    throw "Portas inválidas: FilmCraft=$FilmCraftPort EffectCraft=$EffectCraftPort (use 1..65535)."
}
if ($FilmCraftPort -eq $EffectCraftPort) {
    throw "Portas de bridge não podem colidir: $FilmCraftPort."
}

$FilmCraftExe = "E:\ferramentas\filmcraft\filmcraft.exe"
$EffectCraftExe = "E:\ferramentas\effectcraft\effectcraft.exe"

$Plan = @()

if ($App -in @("All", "FilmCraft")) {
    if (-not (Test-Path $FilmCraftExe)) {
        throw "Executável não encontrado: $FilmCraftExe"
    }
    if ([string]::IsNullOrWhiteSpace($FilmCraftToken)) {
        if (-not [string]::IsNullOrWhiteSpace($env:FILMCRAFT_CONTROL_TOKEN)) {
            $FilmCraftToken = $env:FILMCRAFT_CONTROL_TOKEN
        } else {
            $FilmCraftToken = New-HexToken64
        }
    }
    if ($FilmCraftToken -notmatch "^[0-9a-fA-F]{64}$") {
        throw "FILMCRAFT_CONTROL_TOKEN deve conter exatamente 64 caracteres hexadecimais."
    }
    $env:FILMCRAFT_CONTROL_TOKEN = $FilmCraftToken
    $fcArgs = @("--control", "$FilmCraftPort")
    if (-not [string]::IsNullOrWhiteSpace($ProjectPath)) {
        $fcArgs += $ProjectPath
    }
    $Plan += [pscustomobject]@{
        App = "FilmCraft"
        Exe = $FilmCraftExe
        Args = ($fcArgs -join " ")
        Port = $FilmCraftPort
    }
    if (-not $DryRun) {
        Start-Process -FilePath $FilmCraftExe -ArgumentList $fcArgs -WorkingDirectory "E:\ferramentas\filmcraft"
    }
}

if ($App -in @("All", "EffectCraft")) {
    if (-not (Test-Path $EffectCraftExe)) {
        throw "Executável não encontrado: $EffectCraftExe"
    }
    $ecArgs = @("--control", "$EffectCraftPort")
    $Plan += [pscustomobject]@{
        App = "EffectCraft"
        Exe = $EffectCraftExe
        Args = ($ecArgs -join " ")
        Port = $EffectCraftPort
    }
    if (-not $DryRun) {
        Start-Process -FilePath $EffectCraftExe -ArgumentList $ecArgs -WorkingDirectory "E:\ferramentas\effectcraft"
    }
}

$Plan | ConvertTo-Json -Depth 3
