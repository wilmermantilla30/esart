<#
.SYNOPSIS
    Ejecuta Alembic con ESART_MIGRACIONES_URL definida solo durante el proceso.

.DESCRIPTION
    Pide la clave de esart_migrador sin eco, arma la URL asyncpg escapada y la
    elimina del entorno al terminar. No escribe nada en .env ni en el historial.

.EXAMPLE
    .\herramientas\alembic_seguro.ps1                  # alembic current -v
    .\herramientas\alembic_seguro.ps1 upgrade head
    .\herramientas\alembic_seguro.ps1 history -r current:head
#>
param(
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$Argumentos = @('current', '-v'),
    [string]$Usuario = 'esart_migrador',
    [string]$Servidor = '127.0.0.1',
    [int]$Puerto = 5432,
    [string]$Base = 'esart_db'
)

$ErrorActionPreference = 'Stop'
$backend = Split-Path -Parent $PSScriptRoot
$python = Join-Path $backend '.venv\Scripts\python.exe'
if (-not (Test-Path $python)) { throw "No se encontró $python" }

$claveProtegida = Read-Host "Clave de $Usuario en $Servidor`:$Puerto/$Base" -AsSecureString
$clave = [System.Net.NetworkCredential]::new('', $claveProtegida).Password
try {
    $env:ESART_MIGRACIONES_URL = 'postgresql+asyncpg://' +
        [uri]::EscapeDataString($Usuario) + ':' + [uri]::EscapeDataString($clave) +
        "@$Servidor`:$Puerto/$Base"
    Push-Location $backend
    try {
        & $python -m alembic @Argumentos
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    } finally {
        Pop-Location
    }
} finally {
    Remove-Item Env:ESART_MIGRACIONES_URL -ErrorAction SilentlyContinue
    $clave = $null
}
