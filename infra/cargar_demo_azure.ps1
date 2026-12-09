<#
.SYNOPSIS
NotIA · Carga los datos de demostración en Azure (PR 5.2).

.DESCRIPTION
Lo ejecuta una persona en su propia ventana de PowerShell, porque el comando
pide las contraseñas de las cuentas demo con getpass: se escriben en la
terminal, no se ven y no quedan en ningún archivo, registro ni historial.

    powershell -ExecutionPolicy Bypass -File infra\cargar_demo_azure.ps1

Requisitos: haber ejecutado preparar_bd.ps1 y que exista la regla temporal
de firewall de PostgreSQL para este computador.

Qué hace:
1. Da a quien lo ejecuta, solo mientras dura la carga, el rol Storage Blob
   Data Contributor sobre el contenedor privado: los audios de la demo se
   generan aquí con Azure AI Speech y se guardan en Blob Storage con su
   sesión de az (sin llaves de la cuenta de almacenamiento).
2. Lee de Key Vault, a variables de este proceso, lo que necesita la
   configuración de producción. La base se usa con notia_app, como la app.
3. Ejecuta: python manage.py cargar_demo --pedir-contrasenas
4. Al terminar (bien o mal), quita el rol temporal y borra las variables.
#>

. "$PSScriptRoot\comun.ps1"

$raiz = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $raiz 'backend'
$python = Join-Path $backend '.venv\Scripts\python.exe'

# La credencial de Azure de Python (AzureCliCredential) busca "az" en el PATH.
$env:PATH = "$(Split-Path -Parent $Az);$env:PATH"

$variablesTemporales = @(
    'DJANGO_SETTINGS_MODULE', 'DJANGO_SECRET_KEY', 'JWT_SIGNING_KEY', 'MFA_ENCRYPTION_KEY',
    'ALLOWED_HOSTS', 'DB_HOST', 'DB_PORT', 'DB_NAME', 'DB_USER', 'DB_PASSWORD', 'DB_SSLMODE',
    'AZURE_STORAGE_ACCOUNT_NAME', 'AZURE_STORAGE_CONTAINER', 'PROVEEDOR_VOZ',
    'AZURE_SPEECH_KEY', 'AZURE_SPEECH_REGION', 'VOCES_DISPONIBLES'
)

Invoke-Az account set --subscription $Suscripcion | Out-Null
$idStorage = Invoke-Az storage account show -g $Grupo -n $Storage --query id -o tsv
$idContenedor = "$idStorage/blobServices/default/containers/$Contenedor"
$miUsuario = Invoke-Az ad signed-in-user show --query id -o tsv
$rolTemporal = $false

try {
    Write-Paso 'Rol temporal sobre el contenedor privado'
    $existe = Invoke-Az role assignment list --assignee $miUsuario --scope $idContenedor `
        --role 'Storage Blob Data Contributor' --query 'length(@)' -o tsv
    if ($existe -eq '0') {
        Invoke-Az role assignment create --assignee-object-id $miUsuario --assignee-principal-type User `
            --role 'Storage Blob Data Contributor' --scope $idContenedor -o none | Out-Null
        $rolTemporal = $true
        Write-Host '  Asignado. Esperando 90 segundos a que Azure lo propague...'
        Start-Sleep -Seconds 90
    }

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
    $env:PROVEEDOR_VOZ = 'azure'
    $env:AZURE_SPEECH_KEY = Get-SecretoDeKeyVault 'azure-speech-key'
    $env:AZURE_SPEECH_REGION = Invoke-Az webapp config appsettings list -g $Grupo -n $WebApp `
        --query "[?name=='AZURE_SPEECH_REGION'].value | [0]" -o tsv
    $env:VOCES_DISPONIBLES = 'es-CL-CatalinaNeural,es-CL-LorenzoNeural'
    Write-Host '  Listo (no se muestra ningún valor).'

    Write-Paso 'Datos de demostración'
    Write-Host '  Escribe una contraseña para cada grupo. No se verá mientras la escribes.'
    Write-Host '  Administración y docentes: al menos 12 caracteres. Alumnos: al menos 10.'
    Push-Location $backend
    try {
        & $python manage.py cargar_demo --pedir-contrasenas
        if ($LASTEXITCODE -ne 0) { throw 'cargar_demo no terminó bien. No se cargó nada.' }
    }
    finally { Pop-Location }
}
finally {
    if ($rolTemporal) {
        Invoke-Az role assignment delete --assignee $miUsuario --scope $idContenedor `
            --role 'Storage Blob Data Contributor' -o none | Out-Null
        Write-Host '  Rol temporal sobre el contenedor quitado.'
    }
    foreach ($nombre in $variablesTemporales) { Remove-Item "Env:$nombre" -ErrorAction SilentlyContinue }
}
