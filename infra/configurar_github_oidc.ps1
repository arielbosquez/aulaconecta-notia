<#
.SYNOPSIS
NotIA · Identidad de GitHub Actions para desplegar con OIDC (PR 5.2).

.DESCRIPTION
Crea (o reutiliza) en el grupo rg-notia:
  - la identidad administrada asignada por el usuario "id-notia-github-despliegue".
    Se usa una identidad administrada y no una app registration porque el
    tenant de INACAP no permite registrar aplicaciones en Entra ID. Para
    GitHub funciona igual: OIDC con credencial federada y sin secretos;
  - una credencial federada que acepta solo los tokens OIDC de GitHub emitidos
    para el repositorio arielbosquez/aulaconecta-notia en el entorno
    "produccion". Ningún otro repositorio, rama ni entorno puede usarla.
    GitHub emite el subject con los ID numéricos fijos del dueño y del
    repositorio: repo:<dueño>@<id>/<repo>@<id>:environment:produccion. Los ID
    se leen de la API pública de GitHub; como no cambian al renombrar, un
    repositorio recreado con el mismo nombre no puede usar la credencial.
    Si la credencial ya existe con otro subject (por ejemplo, el formato
    antiguo repo:<repo>:environment:produccion), se actualiza;
  - el rol Website Contributor solo sobre la Web App: puede desplegar código,
    pero no leer Key Vault, la base de datos ni el Storage, ni cambiar roles.

No hay secretos de cliente: el workflow no guarda contraseñas.
Al final muestra los cuatro valores que van como variables (no secretas) del
entorno "produccion" de GitHub.
#>
param(
    [string]$Repositorio = 'arielbosquez/aulaconecta-notia',
    [string]$Entorno = 'produccion'
)

. "$PSScriptRoot\comun.ps1"

$nombreIdentidad = 'id-notia-github-despliegue'
Invoke-Az account set --subscription $Suscripcion | Out-Null

Write-Paso "Identidad administrada $nombreIdentidad"
if (-not (Test-Az identity show -g $Grupo -n $nombreIdentidad)) {
    Invoke-Az identity create -g $Grupo -n $nombreIdentidad -l $Region -o none | Out-Null
}
$clientId = Invoke-Az identity show -g $Grupo -n $nombreIdentidad --query clientId -o tsv
$spId = Invoke-Az identity show -g $Grupo -n $nombreIdentidad --query principalId -o tsv
Write-Host "  clientId $clientId, sin secretos."

Write-Paso 'Credencial federada (OIDC de GitHub)'
$nombreCredencial = "github-$Entorno"
# Formato del subject con ID fijos (el que GitHub presenta en el token).
$datosRepo = Invoke-RestMethod -Uri "https://api.github.com/repos/$Repositorio" -Headers @{ 'User-Agent' = 'notia-infra' }
$dueno, $nombreRepo = $Repositorio -split '/', 2
$sujeto = "repo:${dueno}@$($datosRepo.owner.id)/${nombreRepo}@$($datosRepo.id):environment:$Entorno"
$credencial = @('-g', $Grupo, '--identity-name', $nombreIdentidad, '-n', $nombreCredencial,
    '--issuer', 'https://token.actions.githubusercontent.com', '--subject', $sujeto,
    '--audiences', 'api://AzureADTokenExchange', '-o', 'none')
if (-not (Test-Az identity federated-credential show -g $Grupo --identity-name $nombreIdentidad -n $nombreCredencial)) {
    Invoke-Az identity federated-credential create @credencial | Out-Null
} else {
    $sujetoActual = Invoke-Az identity federated-credential show -g $Grupo --identity-name $nombreIdentidad -n $nombreCredencial --query subject -o tsv
    if ($sujetoActual -ne $sujeto) {
        Write-Host "  Subject anterior $sujetoActual; se actualiza."
        Invoke-Az identity federated-credential update @credencial | Out-Null
    }
}
Write-Host "  subject $sujeto"

Write-Paso 'Rol Website Contributor solo sobre la Web App'
$idWebApp = Invoke-Az webapp show -g $Grupo -n $WebApp --query id -o tsv
$asignado = Invoke-Az role assignment list --assignee $spId --scope $idWebApp --role 'Website Contributor' --query 'length(@)' -o tsv
if ($asignado -eq '0') {
    Invoke-Az role assignment create --assignee-object-id $spId --assignee-principal-type ServicePrincipal `
        --role 'Website Contributor' --scope $idWebApp -o none | Out-Null
}
Write-Host "  Alcance: $WebApp"

Write-Paso 'Variables del entorno "produccion" en GitHub (no son secretos)'
Write-Host "  AZURE_CLIENT_ID        $clientId"
Write-Host "  AZURE_TENANT_ID        $(Invoke-Az account show --query tenantId -o tsv)"
Write-Host "  AZURE_SUBSCRIPTION_ID  $Suscripcion"
Write-Host "  AZURE_WEBAPP_NAME      $WebApp"
