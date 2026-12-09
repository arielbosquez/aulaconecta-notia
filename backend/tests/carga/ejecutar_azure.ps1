# NotIA · Prueba corta y suave contra Azure (PR 5.3).
#
# Desde backend/, con Docker Desktop encendido:
#
#   .\tests\carga\ejecutar_azure.ps1
#
# 20 visitantes durante 2 minutos en la portada, /ingresar/ y el token CSRF,
# sin iniciar sesión (tests/carga/locust_azure.py). Mide la latencia real
# desde este computador hasta App Service en brazilsouth. No usa cuentas ni
# contraseñas, no escribe en la base y no choca con el límite de login.
# App Service B1 cobra por hora, no por petición: no agrega costo.

[CmdletBinding()]
param(
    [ValidatePattern('^https://[a-z0-9.-]+$')] [string] $Url = 'https://app-notia-515e00.azurewebsites.net',
    [ValidateRange(1, 30)] [int] $Usuarios = 20,
    [ValidatePattern('^[0-9]+[sm]$')] [string] $Duracion = '2m',
    [ValidatePattern('^[a-z0-9-]+$')] [string] $Nombre = 'carga-azure'
)

$ErrorActionPreference = 'Continue'
$carga = $PSScriptRoot
$reportes = Resolve-Path (Join-Path $carga '..\..\..\docs\reportes')
$imagen = 'locustio/locust:2.48.0@sha256:9dd87640cce4fb863828f2a0c743edc8165ad5e13a1690f7ba2a71fc4c9e1081'

Write-Host "Locust contra $Url : $Usuarios visitantes durante $Duracion."
docker run --rm `
    --volume "${carga}:/carga:ro" --volume "${reportes}:/resultados" `
    $imagen -f /carga/locust_azure.py --headless --host $Url `
    -u $Usuarios -r 2 -t $Duracion --stop-timeout 10 `
    --csv "/resultados/$Nombre" --html "/resultados/$Nombre.html" --only-summary
Write-Host "Reportes en docs/reportes/ ($Nombre.*). Locust terminó con código $LASTEXITCODE."
