<#
.SYNOPSIS
NotIA · Compara la base restaurada con la de producción, sin datos personales (PR 5.3).

.DESCRIPTION
Después de una restauración a un punto en el tiempo (docs/RESPALDO.md):

    powershell -ExecutionPolicy Bypass -File infra\verificar_restauracion.ps1 -Restaurado psql-notia-restaurado

Qué hace:
1. Agrega una regla temporal de firewall, solo para la IP pública de este
   computador, en el servidor de producción y en el restaurado.
2. En cada uno, como notia_app (solo lectura de filas) y con TLS, cuenta las
   filas de las tablas principales y muestra la fecha del último registro de
   la bitácora. Nunca muestra correos, nombres, respuestas ni notas.
3. Al terminar (bien o mal), borra las reglas temporales y las variables.

La clave de notia_app se lee de Key Vault a una variable de este proceso y
llega a psql por el entorno del contenedor; nunca se muestra. El servidor
restaurado conserva las claves que tenían los roles en el punto restaurado.
#>
param(
    [Parameter(Mandatory = $true)]
    [ValidatePattern('^psql-notia-[a-z0-9-]+$')]
    [string]$Restaurado
)

. "$PSScriptRoot\comun.ps1"

$regla = 'ip-temporal-verificar-restauracion'
$variablesTemporales = @('PGPASSWORD', 'PGSSLMODE')

# Solo conteos y una fecha: ninguna columna con datos de personas.
$consulta = @"
SELECT 'cuentas_usuario (alumnos)' AS tabla, count(*) AS filas FROM cuentas_usuario WHERE rol = 'ALUMNO'
UNION ALL SELECT 'cuentas_usuario (personal)', count(*) FROM cuentas_usuario WHERE rol <> 'ALUMNO'
UNION ALL SELECT 'academico_curso', count(*) FROM academico_curso
UNION ALL SELECT 'evaluaciones_evaluacion', count(*) FROM evaluaciones_evaluacion
UNION ALL SELECT 'evaluaciones_pregunta', count(*) FROM evaluaciones_pregunta
UNION ALL SELECT 'evaluaciones_asignacionprueba', count(*) FROM evaluaciones_asignacionprueba
UNION ALL SELECT 'voz_audiopregunta', count(*) FROM voz_audiopregunta
UNION ALL SELECT 'rendicion_intento', count(*) FROM rendicion_intento
UNION ALL SELECT 'rendicion_respuesta', count(*) FROM rendicion_respuesta
UNION ALL SELECT 'resultados_resultado', count(*) FROM resultados_resultado
UNION ALL SELECT 'auditoria_registroauditoria', count(*) FROM auditoria_registroauditoria
ORDER BY 1;
SELECT to_char(max(ocurrido_en) AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS') || ' UTC' AS ultimo_registro_bitacora
FROM auditoria_registroauditoria;
"@

Invoke-Az account set --subscription $Suscripcion | Out-Null
$servidores = @($ServidorBd, $Restaurado)
$reglas = @()
try {
    $ip = (Invoke-RestMethod -Uri 'https://api.ipify.org' -TimeoutSec 15).Trim()
    if ($ip -notmatch '^\d{1,3}(\.\d{1,3}){3}$') { throw 'No se pudo obtener la IP pública de este computador.' }
    foreach ($servidor in $servidores) {
        Invoke-Az postgres flexible-server firewall-rule create -g $Grupo -s $servidor `
            -n $regla --start-ip-address $ip --end-ip-address $ip -o none | Out-Null
        $reglas += $servidor
    }
    Write-Host 'Reglas temporales de firewall agregadas (solo esta IP).'

    $env:PGPASSWORD = Get-SecretoDeKeyVault 'bd-app-password'
    $env:PGSSLMODE = 'require'
    foreach ($servidor in $servidores) {
        $hostBd = Invoke-Az postgres flexible-server show -g $Grupo -n $servidor --query fullyQualifiedDomainName -o tsv
        $version = Invoke-Az postgres flexible-server show -g $Grupo -n $servidor --query version -o tsv
        Write-Host ""
        Write-Host "== $servidor (PostgreSQL $version, conectado como notia_app con TLS) =="
        & docker run --rm -e PGPASSWORD -e PGSSLMODE "postgres:$version-alpine" `
            psql -h $hostBd -U notia_app -d $NombreBd -v ON_ERROR_STOP=1 -c $consulta
        if ($LASTEXITCODE -ne 0) { throw "psql terminó con error en $servidor (código $LASTEXITCODE)." }
    }
}
finally {
    foreach ($servidor in $reglas) {
        Invoke-Az postgres flexible-server firewall-rule delete -g $Grupo -s $servidor -n $regla --yes -o none | Out-Null
    }
    if ($reglas) { Write-Host ''; Write-Host 'Reglas temporales de firewall borradas.' }
    foreach ($nombre in $variablesTemporales) { Remove-Item "Env:$nombre" -ErrorAction SilentlyContinue }
}
