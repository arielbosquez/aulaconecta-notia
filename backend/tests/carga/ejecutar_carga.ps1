# NotIA · Prueba de carga local: 400 alumnos rindiendo a la vez (PR 5.3).
#
# Desde backend/, con Docker Desktop encendido y el build del frontend hecho
# (npm run build en frontend/):
#
#   .\tests\carga\ejecutar_carga.ps1
#   .\tests\carga\ejecutar_carga.ps1 -Alumnos 50 -Duracion 2m     (ensayo corto)
#   .\tests\carga\ejecutar_carga.ps1 -CpusApp 4 -MemoriaApp 7g -Workers 9 -Nombre carga-local-4cpu
#
# Qué hace:
#   1. Genera al azar, en la memoria de esta terminal, todas las contraseñas y
#      llaves de esta ejecución. Nunca se escriben en archivos ni se muestran.
#   2. Crea un certificado autofirmado para PostgreSQL en una carpeta temporal.
#   3. Levanta tests/carga/compose.yml (proyecto aparte "notia-carga": no toca
#      la base de desarrollo): PostgreSQL 17 con TLS, migraciones, datos
#      sintéticos, la app con arranque.sh y gunicorn, y el proxy HTTPS.
#   4. Ejecuta Locust sin interfaz y, en paralelo, anota cada 5 segundos el uso
#      de CPU y memoria de cada contenedor (docker stats).
#   5. Copia los reportes a docs/reportes/, baja el entorno (sin -v: no hay
#      volúmenes con nombre, los datos estaban en memoria) y borra las
#      variables y el certificado.

[CmdletBinding()]
param(
    [ValidateRange(1, 2000)] [int] $Alumnos = 400,
    [ValidateRange(1, 100)] [int] $Ritmo = 4,
    [ValidatePattern('^[0-9]+[smh]$')] [string] $Duracion = '9m',
    [ValidatePattern('^[a-z0-9-]+$')] [string] $Nombre = 'carga-local-b1-400',
    # Recursos de la app: por omisión, los de App Service B1 (1 núcleo, 1,75 GB,
    # 3 workers). Cambiarlos simula un plan mayor, nunca cambia Azure.
    [ValidateRange(0.5, 8)] [double] $CpusApp = 1.0,
    [ValidatePattern('^[0-9]+[mg]$')] [string] $MemoriaApp = '1792m',
    [ValidateRange(1, 32)] [int] $Workers = 3
)

# 'Continue': docker escribe su progreso en stderr, y con 'Stop' Windows
# PowerShell 5.1 lo trataría como error. Cada paso revisa $LASTEXITCODE.
$ErrorActionPreference = 'Continue'
$carga = $PSScriptRoot
$backend = Resolve-Path (Join-Path $carga '..\..')
$raiz = Resolve-Path (Join-Path $backend '..')
$reportes = Join-Path $raiz 'docs\reportes'
$compose = Join-Path $carga 'compose.yml'

foreach ($archivo in @('frontend\dist\index.html', 'frontend\csp-hashes.json')) {
    if (-not (Test-Path (Join-Path $raiz $archivo))) {
        throw "Falta $archivo. Ejecuta antes: npm run build (en frontend/)."
    }
}

function New-Aleatorio([int] $bytes) {
    $datos = New-Object byte[] $bytes
    $generador = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try { $generador.GetBytes($datos) } finally { $generador.Dispose() }
    return $datos
}
function New-Hexadecimal([int] $bytes) {
    return -join ((New-Aleatorio $bytes) | ForEach-Object { $_.ToString('x2') })
}
function New-Base64Url([int] $bytes, [switch] $ConRelleno) {
    $texto = [Convert]::ToBase64String((New-Aleatorio $bytes)).Replace('+', '-').Replace('/', '_')
    if ($ConRelleno) { return $texto }
    return $texto.TrimEnd('=')
}

$variables = @(
    'CARGA_POSTGRES_PASSWORD', 'CARGA_DB_OWNER_PASSWORD', 'CARGA_DB_PASSWORD',
    'CARGA_DJANGO_SECRET_KEY', 'CARGA_JWT_SIGNING_KEY', 'CARGA_MFA_ENCRYPTION_KEY',
    'CARGA_CONTRASENA_ALUMNOS', 'CARGA_ALUMNOS', 'CARGA_CARPETA_CERTIFICADOS',
    'CARGA_CARPETA_RESULTADOS', 'CARGA_CARPETA_PRIVADA_LOCAL',
    'CARGA_CPUS_APP', 'CARGA_MEMORIA_APP', 'CARGA_WORKERS'
)
$temporal = Join-Path ([System.IO.Path]::GetTempPath()) ("notia-carga-" + (New-Hexadecimal 4))
$muestreo = $null
try {
    # 1. Secretos de esta ejecución, solo en el entorno de este proceso.
    $env:CARGA_POSTGRES_PASSWORD = New-Hexadecimal 24
    $env:CARGA_DB_OWNER_PASSWORD = New-Hexadecimal 24
    $env:CARGA_DB_PASSWORD = New-Hexadecimal 24
    $env:CARGA_DJANGO_SECRET_KEY = New-Base64Url 64
    $env:CARGA_JWT_SIGNING_KEY = New-Base64Url 64
    $env:CARGA_MFA_ENCRYPTION_KEY = New-Base64Url 32 -ConRelleno
    $env:CARGA_CONTRASENA_ALUMNOS = 'Carga-' + (New-Hexadecimal 16)
    $env:CARGA_ALUMNOS = "$Alumnos"
    $env:CARGA_CPUS_APP = $CpusApp.ToString([System.Globalization.CultureInfo]::InvariantCulture)
    $env:CARGA_MEMORIA_APP = $MemoriaApp
    $env:CARGA_WORKERS = "$Workers"

    # 2. Certificado de PostgreSQL, audios y resultados, fuera del repositorio.
    $env:CARGA_CARPETA_CERTIFICADOS = Join-Path $temporal 'certificados'
    $env:CARGA_CARPETA_RESULTADOS = Join-Path $temporal 'resultados'
    $env:CARGA_CARPETA_PRIVADA_LOCAL = Join-Path $temporal 'privado'
    New-Item -ItemType Directory -Force $env:CARGA_CARPETA_RESULTADOS | Out-Null
    New-Item -ItemType Directory -Force $env:CARGA_CARPETA_PRIVADA_LOCAL | Out-Null
    & (Join-Path $backend '.venv\Scripts\python.exe') (Join-Path $carga 'certificado.py') $env:CARGA_CARPETA_CERTIFICADOS
    if ($LASTEXITCODE -ne 0) { throw 'No se pudo generar el certificado de PostgreSQL.' }

    # 3. Entorno. --wait espera a que la app responda por el proxy interno.
    Write-Host "Levantando el entorno de carga ($Alumnos alumnos; app con $CpusApp CPU, $MemoriaApp y $Workers workers)..."
    docker compose -f $compose up -d --build --wait carga-db carga-preparar carga-app carga-proxy
    if ($LASTEXITCODE -ne 0) {
        docker compose -f $compose logs --no-color carga-preparar carga-app | Select-Object -Last 40
        throw 'El entorno de carga no arrancó.'
    }
    docker compose -f $compose logs --no-color carga-preparar | Select-String 'Datos de carga|ya existen'

    # 4. Muestreo de recursos en segundo plano y Locust.
    $archivoRecursos = Join-Path $env:CARGA_CARPETA_RESULTADOS "$Nombre-recursos.csv"
    $muestreo = Start-Job -ArgumentList $archivoRecursos -ScriptBlock {
        param($destino)
        'momento,contenedor,cpu,memoria' | Out-File -Encoding utf8 $destino
        while ($true) {
            $momento = (Get-Date).ToString('HH:mm:ss')
            docker stats --no-stream --format '{{.Name}},{{.CPUPerc}},{{.MemUsage}}' |
                Where-Object { $_ -like 'notia-carga-*' } |
                ForEach-Object { "$momento,$_" | Out-File -Append -Encoding utf8 $destino }
            Start-Sleep -Seconds 5
        }
    }

    Write-Host "Locust: $Alumnos alumnos, $Ritmo por segundo, durante $Duracion."
    docker compose -f $compose --profile locust run --rm carga-locust `
        -f /carga/locustfile.py --headless --host https://carga-proxy `
        -u $Alumnos -r $Ritmo -t $Duracion --stop-timeout 30 `
        --csv "/resultados/$Nombre" --csv-full-history --html "/resultados/$Nombre.html" `
        --only-summary
    $codigoLocust = $LASTEXITCODE

    # 5. Reportes.
    Stop-Job $muestreo; Remove-Job $muestreo; $muestreo = $null
    New-Item -ItemType Directory -Force $reportes | Out-Null
    foreach ($archivo in @("$Nombre.html", "${Nombre}_stats.csv", "${Nombre}_failures.csv",
            "${Nombre}_stats_history.csv", "$Nombre-recursos.csv")) {
        $origen = Join-Path $env:CARGA_CARPETA_RESULTADOS $archivo
        if (Test-Path $origen) { Copy-Item $origen $reportes -Force }
    }
    docker compose -f $compose logs --no-color carga-app |
        Select-String -Pattern 'Traceback|CRITICAL|WORKER TIMEOUT|Booting worker|exited' |
        Select-Object -Last 20
    Write-Host "Reportes en docs/reportes/ ($Nombre.*). Locust terminó con código $codigoLocust."
}
finally {
    if ($muestreo) { Stop-Job $muestreo; Remove-Job $muestreo }
    docker compose -f $compose --profile locust down --remove-orphans | Out-Null
    foreach ($nombreVariable in $variables) { Remove-Item "Env:$nombreVariable" -ErrorAction SilentlyContinue }
    if (Test-Path $temporal) { Remove-Item -Recurse -Force $temporal }
}
