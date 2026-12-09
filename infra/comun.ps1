# NotIA · Valores y funciones comunes de los scripts de infra/
#
# Lo cargan crear_recursos.ps1 y configurar_secretos.ps1 con:  . "$PSScriptRoot\comun.ps1"
# Aquí no hay ningún secreto: solo nombres de recursos y funciones de ayuda.

$ErrorActionPreference = 'Stop'

# Azure CLI. En Windows, az.cmd es un archivo por lotes: cmd.exe interpretaría
# los paréntesis, "|" y "&&" de las consultas --query y las referencias de Key
# Vault. Por eso se llama directo al Python de la CLI, como hace az.cmd por
# dentro, sin pasar por cmd.exe. Si no está instalada ahí, se usa "az" del PATH.
$script:CarpetaAz = 'C:\Program Files\Microsoft SDKs\Azure\CLI2'
$script:Az = Join-Path $script:CarpetaAz 'wbin\az.cmd'
$script:AzPython = Join-Path $script:CarpetaAz 'python.exe'
if (Test-Path $script:AzPython) {
    $script:AzPrefijo = @('-IBm', 'azure.cli')
    $env:AZ_INSTALLER = 'MSI'
}
else {
    $script:Az = 'az'
    $script:AzPython = 'az'
    $script:AzPrefijo = @()
}

# Suscripción "Azure for Students". Ningún script crea nada en otra suscripción.
$script:Suscripcion = 'afaf03e0-1447-45a2-916d-017470f7964b'
$script:Grupo = 'rg-notia'
# Región permitida por la política de la suscripción y la más cercana a Chile.
$script:Region = 'brazilsouth'

# Sufijo fijo para los nombres que deben ser únicos en todo Azure. Sale del id
# de la suscripción, así que cada ejecución usa los mismos nombres (idempotencia).
$sha = [System.Security.Cryptography.SHA256]::Create()
$bytes = $sha.ComputeHash([System.Text.Encoding]::UTF8.GetBytes($script:Suscripcion))
$script:Sufijo = (-join ($bytes[0..2] | ForEach-Object { $_.ToString('x2') }))

$script:ServidorBd   = "psql-notia-$script:Sufijo"
$script:NombreBd     = 'notia'
$script:AdminBd      = 'notiaadmin'
$script:KeyVault     = "kv-notia-$script:Sufijo"
$script:Plan         = 'plan-notia'
$script:WebApp       = "app-notia-$script:Sufijo"
$script:Storage      = "stnotia$script:Sufijo"
$script:Contenedor   = 'privado'
$script:LogAnalytics = 'log-notia'
$script:Speech       = 'speech-notia'

function Invoke-Az {
    <#
    .SYNOPSIS
    Ejecuta az y detiene el script si falla. Nunca muestra la línea de comando,
    porque algunos parámetros pueden llevar un valor que no debe verse.
    #>
    $prefijo = $script:AzPrefijo
    $salida = & $script:AzPython @prefijo @args
    if ($LASTEXITCODE -ne 0) {
        throw "az $($args[0]) $($args[1]) $($args[2]) terminó con error (código $LASTEXITCODE)."
    }
    return $salida
}

function Test-Az {
    <#
    .SYNOPSIS
    Devuelve $true si el comando az termina bien (por ejemplo, un "show" de un
    recurso que existe). Descarta la salida y los errores.
    #>
    $anterior = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    $prefijo = $script:AzPrefijo
    $null = & $script:AzPython @prefijo @args 2>$null
    $ok = ($LASTEXITCODE -eq 0)
    $ErrorActionPreference = $anterior
    return $ok
}

function Test-SecretoEnKeyVault([string]$Nombre) {
    return (Test-Az keyvault secret show --vault-name $script:KeyVault --name $Nombre --query id -o none)
}

function New-ClaveAleatoria([int]$Largo = 40) {
    <#
    .SYNOPSIS
    Clave aleatoria de letras y números (sin símbolos, para que no haya que
    escaparla en psql ni en una cadena de conexión). Se genera con el
    generador criptográfico del sistema y nunca se muestra.
    #>
    $alfabeto = 'abcdefghijkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789'
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    $resultado = New-Object System.Text.StringBuilder
    $byte = New-Object byte[] 1
    while ($resultado.Length -lt $Largo) {
        $rng.GetBytes($byte)
        # Se descartan los valores que harían el reparto desigual.
        if ($byte[0] -lt (256 - (256 % $alfabeto.Length))) {
            [void]$resultado.Append($alfabeto[$byte[0] % $alfabeto.Length])
        }
    }
    return $resultado.ToString()
}

function New-LlaveFernet {
    <# 32 bytes aleatorios en base64 url-safe, el formato que exige Fernet. #>
    $bytes = New-Object byte[] 32
    [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    return [Convert]::ToBase64String($bytes).Replace('+', '-').Replace('/', '_')
}

function Set-SecretoSiFalta([string]$Nombre, [scriptblock]$Generar) {
    <#
    .SYNOPSIS
    Guarda un secreto nuevo en Key Vault solo si todavía no existe. El valor
    pasa de la memoria del proceso a Key Vault y no se muestra ni se escribe
    en disco. Si ya existe, no se toca (no se rota sin querer).
    #>
    if (Test-SecretoEnKeyVault $Nombre) {
        Write-Host "  · $Nombre ya existe en Key Vault; no se cambia."
        return
    }
    $valor = & $Generar
    Invoke-Az keyvault secret set --vault-name $script:KeyVault --name $Nombre --value $valor -o none | Out-Null
    Remove-Variable valor
    Write-Host "  · $Nombre generado y guardado en Key Vault."
}

function Get-SecretoDeKeyVault([string]$Nombre) {
    <# Lee un secreto para usarlo dentro del proceso. Nunca lo imprime. #>
    return (Invoke-Az keyvault secret show --vault-name $script:KeyVault --name $Nombre --query value -o tsv)
}

function Write-Paso([string]$Texto) {
    Write-Host ''
    Write-Host "== $Texto" -ForegroundColor Cyan
}
