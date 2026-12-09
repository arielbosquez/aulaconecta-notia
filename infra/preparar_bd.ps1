<#
.SYNOPSIS
NotIA · Roles, permisos y migraciones en Azure Database for PostgreSQL (PR 5.2).

.DESCRIPTION
Se ejecuta una vez desde un computador con Docker, después de
configurar_app.ps1 y mientras exista la regla temporal de firewall para su IP
(crear_recursos.ps1 -IpTemporal ...). Es idempotente.

1. Ejecuta backend/db/roles.sql (que incluye db/permisos/base_de_datos.sql)
   con psql desde un contenedor temporal de postgres de la misma versión que
   el servidor, conectado como administrador y con TLS obligatorio.
2. Aplica las migraciones de Django con notia_owner y la configuración de
   producción.
3. Verifica que notia_app tenga solo los privilegios mínimos: filas de las
   tablas de la aplicación, solo SELECT e INSERT en la bitácora y nada de
   crear objetos, bases ni roles.

Las claves se leen de Key Vault a variables de este proceso y llegan a psql y
a Django como variables de entorno (docker -e NOMBRE, sin valor en la línea de
comando). Nunca se muestran y se borran del proceso al terminar.

Particularidad de Azure: el administrador del servidor no es superusuario. En
PostgreSQL 16 o superior, quien crea un rol recibe sobre él solo la opción
ADMIN, y roles.sql necesita además poder actuar como notia_owner (crear la
base con ese dueño y fijar sus privilegios por omisión). Por eso psql se
conecta con createrole_self_grant=set,inherit, una opción de la sesión que no
cambia la configuración del servidor ni el script.
#>

. "$PSScriptRoot\comun.ps1"

$raiz = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $raiz 'backend'
$python = Join-Path $backend '.venv\Scripts\python.exe'

Invoke-Az account set --subscription $Suscripcion | Out-Null
$hostBd = Invoke-Az postgres flexible-server show -g $Grupo -n $ServidorBd --query fullyQualifiedDomainName -o tsv
$versionBd = Invoke-Az postgres flexible-server show -g $Grupo -n $ServidorBd --query version -o tsv
$imagen = "postgres:$versionBd-alpine"

# Nombres de las variables que este script pone en su propio entorno.
$variablesTemporales = @(
    'PGPASSWORD', 'PGSSLMODE', 'PGOPTIONS', 'DB_NAME', 'DB_OWNER_PASSWORD', 'DB_PASSWORD',
    'DJANGO_SETTINGS_MODULE', 'DJANGO_SECRET_KEY', 'JWT_SIGNING_KEY', 'MFA_ENCRYPTION_KEY',
    'ALLOWED_HOSTS', 'DB_HOST', 'DB_PORT', 'DB_USER', 'DB_SSLMODE',
    'AZURE_STORAGE_ACCOUNT_NAME', 'AZURE_STORAGE_CONTAINER', 'PROVEEDOR_VOZ'
)

function Invoke-Psql([string[]]$ArgumentosPsql, [string]$Montaje = '') {
    # docker -e NOMBRE (sin "=valor") copia la variable de este proceso al contenedor.
    $docker = @('run', '--rm', '-e', 'PGPASSWORD', '-e', 'PGSSLMODE', '-e', 'PGOPTIONS',
        '-e', 'DB_NAME', '-e', 'DB_OWNER_PASSWORD', '-e', 'DB_PASSWORD')
    if ($Montaje) { $docker += @('-v', "${Montaje}:/db:ro", '-w', '/db') }
    $docker += @($imagen, 'psql', '-h', $hostBd, '-U', $AdminBd, '-d', 'postgres', '-v', 'ON_ERROR_STOP=1')
    & docker @docker @ArgumentosPsql
    if ($LASTEXITCODE -ne 0) { throw "psql terminó con error (código $LASTEXITCODE)." }
}

try {
    Write-Paso "Roles y permisos con $imagen"
    $env:PGPASSWORD = Get-SecretoDeKeyVault 'bd-admin-password'
    $env:PGSSLMODE = 'require'
    $env:PGOPTIONS = '-c createrole_self_grant=set,inherit'
    $env:DB_NAME = $NombreBd
    $env:DB_OWNER_PASSWORD = Get-SecretoDeKeyVault 'bd-owner-password'
    $env:DB_PASSWORD = Get-SecretoDeKeyVault 'bd-app-password'
    Invoke-Psql @('-q', '-f', 'roles.sql') (Join-Path $backend 'db')
    Write-Host '  roles.sql y permisos/base_de_datos.sql aplicados.'

    Write-Paso 'Migraciones con notia_owner'
    $env:DJANGO_SETTINGS_MODULE = 'config.settings.prod'
    $env:DJANGO_SECRET_KEY = Get-SecretoDeKeyVault 'django-secret-key'
    $env:JWT_SIGNING_KEY = Get-SecretoDeKeyVault 'jwt-signing-key'
    $env:MFA_ENCRYPTION_KEY = Get-SecretoDeKeyVault 'mfa-encryption-key'
    $env:ALLOWED_HOSTS = Invoke-Az webapp show -g $Grupo -n $WebApp --query defaultHostName -o tsv
    $env:DB_HOST = $hostBd
    $env:DB_PORT = '5432'
    $env:DB_SSLMODE = 'require'
    $env:DB_USER = 'notia_owner'
    $env:DB_PASSWORD = $env:DB_OWNER_PASSWORD
    $env:AZURE_STORAGE_ACCOUNT_NAME = $Storage
    $env:AZURE_STORAGE_CONTAINER = $Contenedor
    $env:PROVEEDOR_VOZ = 'prueba'
    Push-Location $backend
    try {
        & $python manage.py migrate --no-input
        if ($LASTEXITCODE -ne 0) { throw 'Las migraciones fallaron.' }
    }
    finally { Pop-Location }

    Write-Paso 'Privilegios de notia_app'
    $env:DB_PASSWORD = Get-SecretoDeKeyVault 'bd-app-password'
    $consulta = @'
SELECT 'superusuario, crear bases o roles' AS revision,
       (NOT rolsuper AND NOT rolcreatedb AND NOT rolcreaterole)::text AS correcto
  FROM pg_roles WHERE rolname = 'notia_app'
UNION ALL
SELECT 'sin CREATE en el esquema public',
       (NOT has_schema_privilege('notia_app', 'public', 'CREATE'))::text
UNION ALL
SELECT 'bitacora: SELECT e INSERT',
       (has_table_privilege('notia_app', 'auditoria_registroauditoria', 'SELECT')
        AND has_table_privilege('notia_app', 'auditoria_registroauditoria', 'INSERT'))::text
UNION ALL
SELECT 'bitacora: sin UPDATE, DELETE ni TRUNCATE',
       (NOT has_table_privilege('notia_app', 'auditoria_registroauditoria', 'UPDATE')
        AND NOT has_table_privilege('notia_app', 'auditoria_registroauditoria', 'DELETE')
        AND NOT has_table_privilege('notia_app', 'auditoria_registroauditoria', 'TRUNCATE'))::text
UNION ALL
SELECT 'tablas de la app: solo SELECT, INSERT, UPDATE y DELETE',
       (count(*) = 0)::text
  FROM information_schema.role_table_grants
 WHERE grantee = 'notia_app' AND table_schema = 'public'
   AND privilege_type NOT IN ('SELECT', 'INSERT', 'UPDATE', 'DELETE')
UNION ALL
SELECT 'duenio de todas las tablas: notia_owner',
       (count(*) = 0)::text
  FROM pg_tables WHERE schemaname = 'public' AND tableowner <> 'notia_owner'
UNION ALL
SELECT 'EXECUTE en fn_calcular_resultado',
       bool_and(has_function_privilege('notia_app', p.oid, 'EXECUTE'))::text
  FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
 WHERE n.nspname = 'public' AND p.proname = 'fn_calcular_resultado';
'@
    $resultado = Invoke-Psql @('-d', $NombreBd, '-A', '-t', '-F', '|', '-c', $consulta)
    $fallas = 0
    foreach ($linea in $resultado) {
        if (-not $linea) { continue }
        $revision, $correcto = $linea.Split('|')
        Write-Host ("  {0} {1}" -f $(if ($correcto -eq 'true') { 'OK ' } else { 'MAL' }), $revision)
        if ($correcto -ne 'true') { $fallas++ }
    }
    if ($fallas) { throw "notia_app tiene privilegios de más o de menos ($fallas revisiones fallaron)." }
}
finally {
    foreach ($nombre in $variablesTemporales) { Remove-Item "Env:$nombre" -ErrorAction SilentlyContinue }
}
