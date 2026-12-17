# Genera el instalador de Windows de evaluación (7 días desde la primera ejecución)
# sin alterar jamás la versión completa de Detectame.
param(
    [int]$Dias = 7
)

$ErrorActionPreference = "Stop"
$Raiz = Split-Path -Parent $PSScriptRoot
$Marca = Join-Path $Raiz "detectame\_evaluacion.json"
$Python = Join-Path $Raiz ".venv\Scripts\python.exe"
$Iscc = @(
    "${env:LOCALAPPDATA}\Programs\Inno Setup 7\ISCC.exe",
    "${env:LOCALAPPDATA}\Programs\Inno Setup 6\ISCC.exe",
    "C:\Program Files (x86)\Inno Setup 7\ISCC.exe",
    "C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1

try {
    @{ dias = $Dias } | ConvertTo-Json | Set-Content -Path $Marca -Encoding UTF8
    Set-Location $Raiz
    & $Python -m PyInstaller --noconfirm --clean empaquetado\detectame.spec
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller falló con código $LASTEXITCODE" }

    & $Iscc empaquetado\instalador.iss
    if ($LASTEXITCODE -ne 0) { throw "Inno Setup falló con código $LASTEXITCODE" }

    $ultimoExe = Get-ChildItem (Join-Path $Raiz "dist\instalador\Detectame-Instalador-*.exe") |
        Sort-Object LastWriteTime -Descending | Select-Object -First 1
    if (-not $ultimoExe) { throw "No se encontró el instalador generado." }

    $version = ($ultimoExe.BaseName -replace '^Detectame-Instalador-', '')
    $destino = Join-Path $Raiz "dist\instalador\Detectame-Prueba-${Dias}dias-${version}.exe"
    Copy-Item $ultimoExe.FullName $destino -Force
    Copy-Item $destino (Join-Path $env:USERPROFILE "Downloads\Detectame-Prueba-${Dias}dias-${version}.exe") -Force
    Write-Host "Instalador de prueba listo: $destino"
} finally {
    Remove-Item -Force -ErrorAction SilentlyContinue $Marca
}
