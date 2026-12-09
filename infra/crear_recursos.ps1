<#
.SYNOPSIS
NotIA · Crea la infraestructura de Azure (PR 5.2).

.DESCRIPTION
Script idempotente: si un recurso ya existe, no falla ni lo recrea; solo
vuelve a aplicar su configuración de seguridad. No contiene ningún secreto.
La única clave que necesita (la del administrador de PostgreSQL) se genera en
memoria la primera vez y va directo a Key Vault; nunca se muestra.

Crea, en la suscripción "Azure for Students" y la región brazilsouth:
  - grupo de recursos rg-notia;
  - Log Analytics (pago por uso, 30 días de retención);
  - Key Vault con RBAC, soft delete y purge protection;
  - PostgreSQL Flexible Server B1ms, 32 GB, TLS obligatorio, respaldo de 7 días,
    sin alta disponibilidad y abierto solo a los servicios de Azure;
  - Storage privado (sin acceso anónimo ni llaves compartidas, TLS 1.2) con el
    contenedor "privado" para audios e imágenes;
  - App Service Plan Linux B1 y Web App Python 3.12 con identidad administrada,
    solo HTTPS, TLS 1.2, sin FTP ni autenticación básica, siempre activa y con
    registros de aplicación y HTTP;
  - roles de la identidad administrada: Key Vault Secrets User sobre el Key
    Vault y Storage Blob Data Contributor solo sobre el contenedor;
  - configuración de diagnóstico de la Web App y de PostgreSQL hacia Log Analytics.

.PARAMETER IpTemporal
IP pública de este computador. Si se indica, agrega una regla de firewall
temporal en PostgreSQL para cargar roles, migraciones y datos de demostración.
Se quita al terminar con:
  az postgres flexible-server firewall-rule delete -g rg-notia -s <servidor> -n ip-temporal-instalacion --yes

.EXAMPLE
.\infra\crear_recursos.ps1
.\infra\crear_recursos.ps1 -IpTemporal 203.0.113.10
#>
param(
    [string]$IpTemporal = ''
)

. "$PSScriptRoot\comun.ps1"

Write-Paso 'Suscripción'
Invoke-Az account set --subscription $Suscripcion | Out-Null
Write-Host "  Suscripción: $(Invoke-Az account show --query name -o tsv)"

Write-Paso 'Proveedores de recursos (registro sin costo)'
foreach ($proveedor in 'Microsoft.DBforPostgreSQL', 'Microsoft.Web', 'Microsoft.KeyVault',
    'Microsoft.Storage', 'Microsoft.OperationalInsights', 'Microsoft.Insights') {
    $estado = Invoke-Az provider show -n $proveedor --query registrationState -o tsv
    if ($estado -ne 'Registered') {
        Invoke-Az provider register -n $proveedor --wait -o none | Out-Null
    }
    Write-Host "  · $proveedor registrado."
}

Write-Paso "Grupo de recursos $Grupo"
if (-not (Test-Az group show -n $Grupo)) {
    Invoke-Az group create -n $Grupo -l $Region -o none | Out-Null
}
Write-Host '  Listo.'

# ---------------------------------------------------------------------------
# Log Analytics: destino de los registros de la Web App y de PostgreSQL.
# ---------------------------------------------------------------------------
Write-Paso "Log Analytics $LogAnalytics"
if (-not (Test-Az monitor log-analytics workspace show -g $Grupo -n $LogAnalytics)) {
    Invoke-Az monitor log-analytics workspace create -g $Grupo -n $LogAnalytics -l $Region `
        --sku PerGB2018 --retention-time 30 -o none | Out-Null
}
# Se vuelve a fijar la retención por si alguien la cambió a mano.
Invoke-Az monitor log-analytics workspace update -g $Grupo -n $LogAnalytics --retention-time 30 -o none | Out-Null
$idLogs = Invoke-Az monitor log-analytics workspace show -g $Grupo -n $LogAnalytics --query id -o tsv
Write-Host '  Pago por uso, 30 días de retención.'

# ---------------------------------------------------------------------------
# Key Vault con RBAC (sin access policies), soft delete y purge protection.
# ---------------------------------------------------------------------------
Write-Paso "Key Vault $KeyVault"
if (-not (Test-Az keyvault show -n $KeyVault -g $Grupo)) {
    Invoke-Az keyvault create -n $KeyVault -g $Grupo -l $Region `
        --enable-rbac-authorization true --enable-purge-protection true `
        --retention-days 90 --sku standard -o none | Out-Null
}
$idKeyVault = Invoke-Az keyvault show -n $KeyVault -g $Grupo --query id -o tsv
Write-Host '  RBAC, soft delete (90 días) y purge protection.'

# Quien ejecuta el script necesita escribir secretos (solo secretos, no llaves
# ni certificados). La identidad de la Web App recibe más abajo solo lectura.
$miUsuario = Invoke-Az ad signed-in-user show --query id -o tsv
$asignado = Invoke-Az role assignment list --assignee $miUsuario --scope $idKeyVault `
    --role 'Key Vault Secrets Officer' --query 'length(@)' -o tsv
if ($asignado -eq '0') {
    Invoke-Az role assignment create --assignee-object-id $miUsuario --assignee-principal-type User `
        --role 'Key Vault Secrets Officer' --scope $idKeyVault -o none | Out-Null
    Write-Host '  Rol Key Vault Secrets Officer asignado a quien ejecuta el script. Esperando que se propague...'
    Start-Sleep -Seconds 45
}

# La clave del administrador de PostgreSQL se crea aquí porque el servidor la
# pide al nacer. Va directo a Key Vault.
Set-SecretoSiFalta 'bd-admin-password' { New-ClaveAleatoria 40 }

# ---------------------------------------------------------------------------
# PostgreSQL Flexible Server.
# ---------------------------------------------------------------------------
Write-Paso "PostgreSQL $ServidorBd"
if (-not (Test-Az postgres flexible-server show -g $Grupo -n $ServidorBd)) {
    $claveAdmin = Get-SecretoDeKeyVault 'bd-admin-password'
    $creado = $false
    foreach ($version in '17', '16') {
        Write-Host "  Creando con PostgreSQL $version (tarda varios minutos)..."
        $anterior = $ErrorActionPreference
        $ErrorActionPreference = 'Continue'
        & $AzPython @AzPrefijo postgres flexible-server create -g $Grupo -n $ServidorBd -l $Region `
            --tier Burstable --sku-name Standard_B1ms --storage-size 32 --version $version `
            --admin-user $AdminBd --admin-password $claveAdmin `
            --public-access Enabled --backup-retention 7 --geo-redundant-backup Disabled `
            --zonal-resiliency Disabled --storage-auto-grow Disabled --yes -o none 2>&1 |
            Where-Object { $_ -notmatch 'password|contraseña' } | ForEach-Object { Write-Host "    $_" }
        $codigo = $LASTEXITCODE
        $ErrorActionPreference = $anterior
        if ($codigo -eq 0) { $creado = $true; break }
        Write-Host "  PostgreSQL $version no se pudo crear; se prueba la versión siguiente."
    }
    Remove-Variable claveAdmin
    if (-not $creado) { throw 'No se pudo crear el servidor PostgreSQL.' }
}
# TLS obligatorio, mínimo 1.2.
Invoke-Az postgres flexible-server parameter set -g $Grupo -s $ServidorBd `
    --name require_secure_transport --value on -o none | Out-Null
Invoke-Az postgres flexible-server parameter set -g $Grupo -s $ServidorBd `
    --name ssl_min_protocol_version --value TLSv1.2 -o none | Out-Null
# Respaldo automático de 7 días (se vuelve a fijar por si cambió).
Invoke-Az postgres flexible-server update -g $Grupo -n $ServidorBd --backup-retention 7 -o none | Out-Null

# Red: acceso público habilitado, pero el firewall de PostgreSQL rechaza todo
# lo que no esté en una regla. Sin regla para internet: solo "servicios de
# Azure" (la regla 0.0.0.0–0.0.0.0, que es la forma que tiene Azure de
# nombrarlos; no abre internet) y, durante la instalación, la IP temporal.
# Sin red pública ("Disabled") Azure no admite reglas de firewall y App
# Service no podría conectarse sin una red virtual privada, que cuesta más.
Invoke-Az postgres flexible-server update -g $Grupo -n $ServidorBd --public-access Enabled -o none | Out-Null
if (-not (Test-Az postgres flexible-server firewall-rule show -g $Grupo -s $ServidorBd -n servicios-azure)) {
    Invoke-Az postgres flexible-server firewall-rule create -g $Grupo -s $ServidorBd `
        -n servicios-azure --start-ip-address 0.0.0.0 --end-ip-address 0.0.0.0 -o none | Out-Null
}
if ($IpTemporal) {
    if ($IpTemporal -notmatch '^\d{1,3}(\.\d{1,3}){3}$' -or $IpTemporal -eq '0.0.0.0') {
        throw 'IpTemporal debe ser una sola dirección IPv4 pública.'
    }
    Invoke-Az postgres flexible-server firewall-rule create -g $Grupo -s $ServidorBd `
        -n ip-temporal-instalacion --start-ip-address $IpTemporal --end-ip-address $IpTemporal -o none | Out-Null
    Write-Host '  Regla temporal para este computador agregada (se borra al terminar la carga).'
}
# La base de datos "notia" la crea roles.sql con notia_owner como dueño.
$hostBd = Invoke-Az postgres flexible-server show -g $Grupo -n $ServidorBd --query fullyQualifiedDomainName -o tsv
$versionBd = Invoke-Az postgres flexible-server show -g $Grupo -n $ServidorBd --query version -o tsv
Write-Host "  PostgreSQL $versionBd en $hostBd, TLS 1.2 obligatorio, respaldo de 7 días."

# ---------------------------------------------------------------------------
# Storage privado para audios e imágenes de las preguntas.
# ---------------------------------------------------------------------------
Write-Paso "Storage $Storage"
if (-not (Test-Az storage account show -g $Grupo -n $Storage)) {
    Invoke-Az storage account create -g $Grupo -n $Storage -l $Region `
        --sku Standard_LRS --kind StorageV2 --access-tier Hot `
        --min-tls-version TLS1_2 --https-only true `
        --allow-blob-public-access false --allow-shared-key-access false -o none | Out-Null
}
# Se vuelven a aplicar las opciones de seguridad: sin acceso anónimo ni llaves
# compartidas (solo identidades de Entra ID), TLS 1.2 y solo HTTPS.
Invoke-Az storage account update -g $Grupo -n $Storage `
    --min-tls-version TLS1_2 --https-only true `
    --allow-blob-public-access false --allow-shared-key-access false -o none | Out-Null
if (-not (Test-Az storage container-rm show --storage-account $Storage -g $Grupo -n $Contenedor)) {
    Invoke-Az storage container-rm create --storage-account $Storage -g $Grupo -n $Contenedor `
        --public-access off -o none | Out-Null
}
$idStorage = Invoke-Az storage account show -g $Grupo -n $Storage --query id -o tsv
$idContenedor = "$idStorage/blobServices/default/containers/$Contenedor"
Write-Host "  Contenedor '$Contenedor' privado, sin llaves compartidas, TLS 1.2."

# ---------------------------------------------------------------------------
# App Service Plan y Web App.
# ---------------------------------------------------------------------------
Write-Paso "App Service $Plan / $WebApp"
if (-not (Test-Az appservice plan show -g $Grupo -n $Plan)) {
    Invoke-Az appservice plan create -g $Grupo -n $Plan -l $Region --is-linux --sku B1 -o none | Out-Null
}
if (-not (Test-Az webapp show -g $Grupo -n $WebApp)) {
    Invoke-Az webapp create -g $Grupo -p $Plan -n $WebApp --runtime 'PYTHON:3.12' `
        --https-only true --assign-identity '[system]' -o none | Out-Null
}
# Identidad administrada del sistema (si ya existía, no cambia).
Invoke-Az webapp identity assign -g $Grupo -n $WebApp -o none | Out-Null
$idIdentidad = Invoke-Az webapp identity show -g $Grupo -n $WebApp --query principalId -o tsv

# Solo HTTPS, TLS 1.2 mínimo, FTP deshabilitado, siempre activa y HTTP/2.
# Sin afinidad de sesión (cookies ARRAffinity, con SameSite=None): hay una sola
# instancia y la sesión de NotIA vive en sus propias cookies.
Invoke-Az webapp update -g $Grupo -n $WebApp --https-only true --client-affinity-enabled false -o none | Out-Null
Invoke-Az webapp config set -g $Grupo -n $WebApp --min-tls-version 1.2 --ftps-state Disabled `
    --always-on true --http20-enabled true --remote-debugging-enabled false -o none | Out-Null

# Sin autenticación básica de publicación: ni FTP ni SCM (Kudu). Se despliega
# con Entra ID (az CLI o la identidad federada de GitHub Actions).
foreach ($credencial in 'ftp', 'scm') {
    Invoke-Az resource update -g $Grupo --namespace Microsoft.Web --resource-type basicPublishingCredentialsPolicies `
        --parent "sites/$WebApp" --name $credencial --set properties.allow=false -o none | Out-Null
}

# Registros de la aplicación (stdout del contenedor) y del servidor web (HTTP).
Invoke-Az webapp log config -g $Grupo -n $WebApp --application-logging filesystem `
    --docker-container-logging filesystem --web-server-logging filesystem --level information -o none | Out-Null
$hostApp = Invoke-Az webapp show -g $Grupo -n $WebApp --query defaultHostName -o tsv
Write-Host "  https://$hostApp con identidad administrada, solo HTTPS, TLS 1.2, sin FTP ni autenticación básica."

# ---------------------------------------------------------------------------
# Roles de la identidad administrada: solo lo justo.
# ---------------------------------------------------------------------------
Write-Paso 'Roles de la identidad administrada'
function Set-RolSiFalta([string]$Rol, [string]$Alcance) {
    $existe = Invoke-Az role assignment list --assignee $idIdentidad --scope $Alcance --role $Rol --query 'length(@)' -o tsv
    if ($existe -eq '0') {
        Invoke-Az role assignment create --assignee-object-id $idIdentidad --assignee-principal-type ServicePrincipal `
            --role $Rol --scope $Alcance -o none | Out-Null
    }
    Write-Host "  · $Rol sobre $($Alcance.Split('/')[-1])"
}
Set-RolSiFalta 'Key Vault Secrets User' $idKeyVault
Set-RolSiFalta 'Storage Blob Data Contributor' $idContenedor

# ---------------------------------------------------------------------------
# Diagnóstico hacia Log Analytics.
# ---------------------------------------------------------------------------
Write-Paso 'Configuración de diagnóstico'
function Set-Diagnostico([string]$IdRecurso, [string[]]$Categorias) {
    $registros = @($Categorias | ForEach-Object { @{ category = $_; enabled = $true } })
    $archivo = New-TemporaryFile
    ConvertTo-Json -InputObject $registros -Compress | Set-Content -Path $archivo -Encoding ascii
    Invoke-Az monitor diagnostic-settings create --name diag-notia --resource $IdRecurso `
        --workspace $idLogs --logs "@$archivo" -o none | Out-Null
    Remove-Item $archivo
    Write-Host "  · $($IdRecurso.Split('/')[-1]): $($Categorias -join ', ')"
}
$idWebApp = Invoke-Az webapp show -g $Grupo -n $WebApp --query id -o tsv
$idServidorBd = Invoke-Az postgres flexible-server show -g $Grupo -n $ServidorBd --query id -o tsv
Set-Diagnostico $idWebApp @('AppServiceHTTPLogs', 'AppServiceConsoleLogs', 'AppServiceAppLogs', 'AppServicePlatformLogs')
Set-Diagnostico $idServidorBd @('PostgreSQLLogs')

Write-Paso 'Resumen'
Write-Host "  Web App:     https://$hostApp"
Write-Host "  PostgreSQL:  $hostBd"
Write-Host "  Key Vault:   $KeyVault"
Write-Host "  Storage:     $Storage/$Contenedor"
Write-Host "  Logs:        $LogAnalytics"
