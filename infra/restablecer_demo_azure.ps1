<#
.SYNOPSIS
NotIA · Restablece las contraseñas de las cuentas demo en Azure (PR 5.2).

.DESCRIPTION
Lo ejecuta una persona en su propia ventana de PowerShell, porque el comando
pide las contraseñas con getpass: se escriben en la terminal, no se ven y no
quedan en ningún archivo, registro ni historial.

    powershell -ExecutionPolicy Bypass -File infra\restablecer_demo_azure.ps1

Qué hace:
1. Agrega una regla temporal en el firewall de PostgreSQL solo para la IP
   pública de este computador.
2. Lee de Key Vault, a variables de este proceso, lo que necesita la
   configuración de producción. La base se usa con notia_app, como la app.
3. Ejecuta: python manage.py restablecer_demo (solo cuentas .demo@: contraseña
   nueva, sin cambio obligatorio, desbloqueadas, con registro en la bitácora y
   sin tocar el 2FA).
4. Al terminar (bien o mal), borra la regla temporal y las variables.

.PARAMETER ArchivoEstado
Opcional. Al terminar escribe ahí solo "ok" o "error" (nunca una contraseña),
para que quien lanzó la ventana sepa cómo terminó.
#>
param([string]$ArchivoEstado = '')

. "$PSScriptRoot\comun.ps1"

$raiz = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $raiz 'backend'
$python = Join-Path $backend '.venv\Scripts\python.exe'
$regla = 'ip-temporal-restablecer'

$variablesTemporales = @(
    'DJANGO_SETTINGS_MODULE', 'DJANGO_SECRET_KEY', 'JWT_SIGNING_KEY', 'MFA_ENCRYPTION_KEY',
    'ALLOWED_HOSTS', 'DB_HOST', 'DB_PORT', 'DB_NAME', 'DB_USER', 'DB_PASSWORD', 'DB_SSLMODE',
    'AZURE_STORAGE_ACCOUNT_NAME', 'AZURE_STORAGE_CONTAINER', 'PROVEEDOR_VOZ'
)

Invoke-Az account set --subscription $Suscripcion | Out-Null
$reglaCreada = $false
$terminoBien = $false

try {
    Write-Paso 'Regla temporal de firewall para este computador'
    $ip = (Invoke-RestMethod -Uri 'https://api.ipify.org' -TimeoutSec 15).Trim()
    if ($ip -notmatch '^\d{1,3}(\.\d{1,3}){3}$') { throw 'No se pudo obtener la IP pública de este computador.' }
    Invoke-Az postgres flexible-server firewall-rule create -g $Grupo -s $ServidorBd `
        -n $regla --start-ip-address $ip --end-ip-address $ip -o none | Out-Null
    $reglaCreada = $true
    Write-Host '  Agregada (solo esta IP).'

    Write-Paso 'Configuración de producción desde Key Vault'
    $env:DJANGO_SETTINGS_MODULE = 'config.settings.prod'
    $env:DJANGO_SECRET_KEY = Get-SecretoDeKeyVault 'django-secret-key'
    $env:JWT_SIGNING_KEY = Get-SecretoDeKeyVault 'jwt-signing-key'
    $env:MFA_ENCRYPTION_KEY = Get-SecretoDeKeyVault 'mfa-encryption-key'
    $env:ALLOWED_HOSTS = Invoke-Az webapp show -g $Grupo -n $WebApp --query defaultHostName -o tsv
    $env:DB_HOST = Invoke-Az postgres flexible-server show -g $Grupo -n $ServidorBd --query fullyQualifiedDomainName -o tsv
    $env:DB_PORT = '5432'
    $env:DB_NAME = $NombreBd
    $env:DB_USER = 'notia_app'
    $env:DB_PASSWORD = Get-SecretoDeKeyVault 'bd-app-password'
    $env:DB_SSLMODE = 'require'
    $env:AZURE_STORAGE_ACCOUNT_NAME = $Storage
    $env:AZURE_STORAGE_CONTAINER = $Contenedor
    # Restablecer contraseñas no genera audios.
    $env:PROVEEDOR_VOZ = 'prueba'
    Write-Host '  Listo (no se muestra ningún valor).'

    Write-Paso 'Contraseñas nuevas de las cuentas demo'
    Write-Host '  Escribe una contraseña para cada grupo. No se verá mientras la escribes.'
    Write-Host '  Administración y docentes: al menos 12 caracteres. Alumnos: al menos 10.'
    Push-Location $backend
    try {
        & $python manage.py restablecer_demo
        if ($LASTEXITCODE -ne 0) { throw 'restablecer_demo no terminó bien. No se cambió nada.' }
        $terminoBien = $true
    }
    finally { Pop-Location }
}
finally {
    if ($reglaCreada) {
        Invoke-Az postgres flexible-server firewall-rule delete -g $Grupo -s $ServidorBd -n $regla --yes -o none | Out-Null
        Write-Host '  Regla temporal de firewall borrada.'
    }
    foreach ($nombre in $variablesTemporales) { Remove-Item "Env:$nombre" -ErrorAction SilentlyContinue }
    if ($ArchivoEstado) {
        $(if ($terminoBien) { 'ok' } else { 'error' }) | Set-Content -Path $ArchivoEstado -Encoding ascii
    }
}
