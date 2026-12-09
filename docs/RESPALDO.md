# NotIA · Respaldo y restauración de la base de datos

Prueba real del respaldo de PostgreSQL en Azure, hecha el 09-12-2026 (PR 5.3, AB#70). Sus tiempos son los que usa `docs/NIVEL_DE_SERVICIO.md` como RPO y RTO.

## Qué está respaldado

| Elemento | Respaldo | Configuración |
| --- | --- | --- |
| Base `notia` en `psql-notia-515e00` (PostgreSQL 17, B1ms) | Automático de Azure: una instantánea diaria (la primera completa, las siguientes diferenciales) y copia continua del registro de transacciones (WAL) | Retención de **7 días**, almacenamiento con redundancia local (sin geo-redundancia, por costo), cifrado en reposo con llaves de Microsoft (sección 18.5 de la arquitectura) |
| Secretos (claves de la base, llaves de Django, JWT y Fernet, llave de Speech) | Key Vault con soft delete de 90 días y purge protection | Un secreto borrado por error se recupera; nadie puede purgarlo antes de 90 días |
| Audios de las preguntas (Blob Storage) | No se respaldan aparte | Se regeneran desde la base con Azure AI Speech (`audio_de_pregunta`) |
| Infraestructura | Como código | `infra/crear_recursos.ps1`, `configurar_app.ps1` y `preparar_bd.ps1` recrean todo |

Según la documentación de Microsoft ([Backup and restore in Azure Database for PostgreSQL](https://learn.microsoft.com/azure/postgresql/flexible-server/concepts-backup-restore), actualizada el 17-11-2026): *"The recovery point objective (RPO) can be up to five minutes"* y *"The overall recovery time usually takes from few minutes up to a few hours"*. El nivel Burstable no permite respaldos a pedido (*on-demand*); los automáticos sí funcionan.

## Prueba de restauración a un punto en el tiempo

### 1. Respaldos disponibles

```powershell
az postgres flexible-server show -g rg-notia -n psql-notia-515e00 --query "{retencionDias:backup.backupRetentionDays, georedundante:backup.geoRedundantBackup, restauracionMasAntigua:backup.earliestRestoreDate}"
az postgres flexible-server backup list -g rg-notia --server-name psql-notia-515e00 -o table
```

Resultado: retención de 7 días, sin geo-redundancia, alta disponibilidad deshabilitada; un respaldo `Full` automático terminado el 09-12-2026 a las 00:20:50 UTC, que también es el punto restaurable más antiguo. Captura: "Azure - Respaldos automáticos de PostgreSQL listados con az".

### 2. Restauración hacia un servidor temporal

Se restauró al estado de **10 minutos antes** de ejecutar el comando, hacia un servidor nuevo en `rg-notia` (producción no se toca):

```powershell
$punto = (Get-Date).ToUniversalTime().AddMinutes(-10).ToString("yyyy-MM-ddTHH:mm:ssZ")
az postgres flexible-server restore -g rg-notia --name psql-notia-restaurado `
    --source-server psql-notia-515e00 --restore-time $punto
```

| Hito | Hora (UTC) |
| --- | --- |
| Punto restaurado | 17:38:07 |
| Inicio del comando | 17:48:07 |
| Servidor `psql-notia-restaurado` en estado `Ready` (PostgreSQL 17, B1ms) | 17:56:17 |
| **Duración de la restauración** | **491 s (8 min 11 s)** |

El servidor restaurado nace **sin reglas de firewall**: nadie puede conectarse hasta que se agreguen. Captura: "Azure - Restauración a un punto en el tiempo hacia psql-notia-restaurado (8 min 11 s)".

### 3. Verificación de los datos

`infra/verificar_restauracion.ps1` agrega una regla de firewall temporal solo para la IP de quien lo ejecuta, se conecta a los dos servidores como `notia_app` con TLS (clave leída de Key Vault, nunca mostrada), cuenta filas de las tablas principales sin mostrar ningún dato personal y borra las reglas al terminar:

```powershell
powershell -ExecutionPolicy Bypass -File infra\verificar_restauracion.ps1 -Restaurado psql-notia-restaurado
```

| Tabla | Producción | Restaurada |
| --- | --- | --- |
| `cuentas_usuario` (alumnos) | 10 | 10 |
| `cuentas_usuario` (personal) | 3 | 3 |
| `academico_curso` | 1 | 1 |
| `evaluaciones_evaluacion` | 1 | 1 |
| `evaluaciones_pregunta` | 5 | 5 |
| `evaluaciones_asignacionprueba` | 10 | 10 |
| `voz_audiopregunta` | 10 | 10 |
| `rendicion_intento` | 1 | 1 |
| `rendicion_respuesta` | 5 | 5 |
| `resultados_resultado` | 1 | 1 |
| `auditoria_registroauditoria` | 52 | 52 |
| Último registro de la bitácora | 17:01:09 UTC | 17:01:09 UTC |

Coinciden todas las tablas: el último cambio en producción (17:01:09) era anterior al punto restaurado (17:38:07), así que no se perdió nada. También quedó comprobado que la base restaurada conserva los roles y los permisos: `notia_app` entra con su clave y TLS y lee las filas. Captura: "Terminal - Conteo de tablas en producción y en la base restaurada sin datos personales".

### 4. Limpieza

Con la autorización de Ariel, el servidor temporal se borró apenas terminó la verificación (`az postgres flexible-server delete -g rg-notia -n psql-notia-restaurado --yes`). En `rg-notia` quedó solo `psql-notia-515e00`. Estuvo encendido unos 20 minutos (costo menor a USD 0,05).

## RPO y RTO

| Medida | Valor | De dónde sale |
| --- | --- | --- |
| **RPO** (cuántos datos se pueden perder) | **≤ 5 minutos** | Garantía documentada de Azure para la restauración a un punto en el tiempo con el registro de transacciones copiado de forma continua. En la prueba se perdió 0: los conteos y el último registro de la bitácora coinciden |
| **RTO técnico** (base restaurada y lista) | **8 min 11 s medidos** | Desde el comando `restore` hasta `Ready`, con una base de pocos MB. Microsoft advierte que con más datos o más registro que reproducir puede tardar más (de minutos a horas) |
| **RTO del servicio** (NotIA funcionando de nuevo) | **≤ 30 minutos** (objetivo) | Los 8 min de la restauración, más apuntar la app al servidor restaurado: cambiar `DB_HOST` en la configuración de App Service (o restaurar con el nombre original después de borrar el dañado), agregar la regla de firewall "servicios de Azure" y reiniciar la app (unos 2 a 3 minutos de arranque con `arranque.sh`). Con margen para diagnosticar y decidir el punto de restauración |

## Procedimiento ante una pérdida o corrupción de datos

1. **Decidir el punto.** Con la bitácora (`auditoria_registroauditoria`) y Log Analytics (sección 18.6 de la arquitectura), elegir la hora UTC justo antes del problema. Debe estar dentro de los últimos 7 días.
2. **Restaurar** hacia un servidor nuevo con el comando del paso 2. No se sobrescribe producción: así se puede comparar.
3. **Verificar** con `infra/verificar_restauracion.ps1`.
4. **Cambiar** la app al servidor restaurado: regla de firewall "servicios de Azure", `DB_HOST` en App Service y reinicio. Las claves de los roles son las del punto restaurado (las de Key Vault, si no se rotaron después).
5. **Registrar** el incidente según `SECURITY.md` y borrar el servidor que ya no se use.

## Mejoras si NotIA pasara a producción real

- Respaldo **geo-redundante** (permite restaurar en otra región si cae `brazilsouth`); hoy está apagado por costo.
- Retención de **35 días** en vez de 7, para detectar a tiempo una corrupción silenciosa.
- **Alta disponibilidad** con zona redundante: sube el SLA de PostgreSQL de 99,9 % a 99,99 % y, ante una falla del servidor, cambia solo al servidor de reserva en pocos minutos en vez de esperar una restauración, pero duplica el costo de cómputo y no existe en el nivel Burstable.
- Repetir esta prueba de restauración cada semestre y anotar sus tiempos aquí.
