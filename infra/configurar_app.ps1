<#
.SYNOPSIS
NotIA · Secretos en Key Vault y configuración de la Web App (PR 5.2).

.DESCRIPTION
Se ejecuta después de crear_recursos.ps1. Es idempotente y no contiene ningún
secreto:

1. Genera en memoria los secretos que todavía no existen y los guarda directo
   en Key Vault: claves de notia_owner y notia_app, DJANGO_SECRET_KEY,
   JWT_SIGNING_KEY y la llave Fernet del 2FA. Los que ya existen no se tocan.
2. Copia la llave del recurso de Azure AI Speech a Key Vault, leída con az y
   enviada sin mostrarla. Busca el recurso en la suscripción de NotIA y, si no
   está, en las demás suscripciones habilitadas (solo lo lee).
3. Configura la Web App: los secretos como referencias de Key Vault
   (@Microsoft.KeyVault(...)), que App Service resuelve con su identidad
   administrada, y el resto de las variables, que no son secretas.
4. Fija el comando de arranque (bash arranque.sh) y comprueba que todas las
   referencias de Key Vault se resuelven.

Nunca imprime un secreto: az se ejecuta con -o none o con --query, y los
valores solo pasan por variables del proceso.
#>

. "$PSScriptRoot\comun.ps1"

Invoke-Az account set --subscription $Suscripcion | Out-Null

# Nombre del secreto en Key Vault → variable de entorno de la aplicación.
$referencias = [ordered]@{
    DJANGO_SECRET_KEY  = 'django-secret-key'
    JWT_SIGNING_KEY    = 'jwt-signing-key'
    MFA_ENCRYPTION_KEY = 'mfa-encryption-key'
    DB_PASSWORD        = 'bd-app-password'
    DB_OWNER_PASSWORD  = 'bd-owner-password'
    AZURE_SPEECH_KEY   = 'azure-speech-key'
}

Write-Paso "Secretos en $KeyVault"
Set-SecretoSiFalta 'bd-owner-password' { New-ClaveAleatoria 40 }
Set-SecretoSiFalta 'bd-app-password' { New-ClaveAleatoria 40 }
Set-SecretoSiFalta 'django-secret-key' { New-ClaveAleatoria 64 }
Set-SecretoSiFalta 'jwt-signing-key' { New-ClaveAleatoria 64 }
Set-SecretoSiFalta 'mfa-encryption-key' { New-LlaveFernet }

# Llave de Azure AI Speech: se lee del recurso y va directo a Key Vault.
$idSpeech = ''
$suscripciones = @($Suscripcion) + @(Invoke-Az account list --query "[?state=='Enabled' && id!='$Suscripcion'].id" -o tsv)
foreach ($s in $suscripciones) {
    if (-not $s) { continue }
    $idSpeech = Invoke-Az cognitiveservices account list --subscription $s `
        --query "[?name=='$Speech'].id | [0]" -o tsv
    if ($idSpeech) { break }
}
if (-not $idSpeech) { throw "No se encontró el recurso de Azure AI Speech '$Speech'." }
# /subscriptions/<suscripción>/resourceGroups/<grupo>/providers/.../accounts/<nombre>
$partes = $idSpeech.Split('/')
$ubicacionSpeech = @('--subscription', $partes[2], '-g', $partes[4], '-n', $partes[8])
$regionSpeech = Invoke-Az cognitiveservices account show @ubicacionSpeech --query location -o tsv
$llaveSpeech = Invoke-Az cognitiveservices account keys list @ubicacionSpeech --query key1 -o tsv
Invoke-Az keyvault secret set --vault-name $KeyVault --name 'azure-speech-key' --value $llaveSpeech -o none | Out-Null
Remove-Variable llaveSpeech
Write-Host "  · azure-speech-key copiada desde $Speech ($regionSpeech)."

Write-Paso "Variables de la Web App $WebApp"
$hostApp = Invoke-Az webapp show -g $Grupo -n $WebApp --query defaultHostName -o tsv
$hostBd = Invoke-Az postgres flexible-server show -g $Grupo -n $ServidorBd --query fullyQualifiedDomainName -o tsv

$variables = [ordered]@{
    # Configuración de producción: DEBUG siempre apagado, HTTPS, HSTS y cookies Secure.
    DJANGO_SETTINGS_MODULE         = 'config.settings.prod'
    ALLOWED_HOSTS                  = $hostApp
    CSRF_TRUSTED_ORIGINS           = "https://$hostApp"
    # Un proxy propio delante de Django: el de App Service.
    PROXIES_DE_CONFIANZA           = '1'
    DOMINIO_INSTITUCIONAL          = 'aulaconecta.cl'
    # Base de datos con TLS obligatorio. La aplicación entra como notia_app;
    # solo arranque.sh usa notia_owner, para migrar.
    DB_HOST                        = $hostBd
    DB_PORT                        = '5432'
    DB_NAME                        = $NombreBd
    DB_USER                        = 'notia_app'
    DB_OWNER_USER                  = 'notia_owner'
    DB_SSLMODE                     = 'require'
    # Voz con Azure AI Speech, voces es-CL.
    PROVEEDOR_VOZ                  = 'azure'
    AZURE_SPEECH_REGION            = $regionSpeech
    VOCES_DISPONIBLES              = 'es-CL-CatalinaNeural,es-CL-LorenzoNeural'
    # Blob Storage privado, con la identidad administrada.
    AZURE_STORAGE_ACCOUNT_NAME     = $Storage
    AZURE_STORAGE_CONTAINER        = $Contenedor
    # Oryx instala requirements.txt (con hashes) en cada despliegue.
    SCM_DO_BUILD_DURING_DEPLOYMENT = 'true'
    WEBSITES_CONTAINER_START_TIME_LIMIT = '600'
}
foreach ($nombre in $referencias.Keys) {
    $variables[$nombre] = "@Microsoft.KeyVault(VaultName=$KeyVault;SecretName=$($referencias[$nombre]))"
}

# Se pasan en un archivo JSON temporal (solo nombres y referencias, ningún
# valor secreto): así cmd.exe no interpreta los ";" ni los paréntesis.
$lista = @($variables.Keys | ForEach-Object { @{ name = $_; value = $variables[$_]; slotSetting = $false } })
$archivo = New-TemporaryFile
ConvertTo-Json -InputObject $lista -Compress | Set-Content -Path $archivo -Encoding ascii
Invoke-Az webapp config appsettings set -g $Grupo -n $WebApp --settings "@$archivo" -o none | Out-Null
Remove-Item $archivo
Write-Host "  $($variables.Count) variables ($($referencias.Count) como referencias de Key Vault)."

Write-Paso 'Comando de arranque'
Invoke-Az webapp config set -g $Grupo -n $WebApp --startup-file 'bash arranque.sh' -o none | Out-Null
Write-Host '  bash arranque.sh'

Write-Paso 'Referencias de Key Vault'
# App Service informa el estado de cada referencia (sin el valor).
$idWebApp = Invoke-Az webapp show -g $Grupo -n $WebApp --query id -o tsv
$url = "https://management.azure.com$idWebApp/config/configreferences/appsettings?api-version=2023-12-01"
$pendientes = $true
for ($intento = 1; $intento -le 12 -and $pendientes; $intento++) {
    $estados = Invoke-Az rest --method get --url $url `
        --query 'value[].{variable:name, estado:properties.status}' -o json | ConvertFrom-Json
    $pendientes = @($estados | Where-Object { $_.estado -ne 'Resolved' }).Count -gt 0
    if ($pendientes) { Start-Sleep -Seconds 15 }
}
$estados | ForEach-Object { Write-Host ("  · {0,-20} {1}" -f $_.variable, $_.estado) }
if ($pendientes) { throw 'Hay referencias de Key Vault que no se resuelven.' }
