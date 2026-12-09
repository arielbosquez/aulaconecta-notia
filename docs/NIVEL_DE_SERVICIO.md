# NotIA · Acuerdo de nivel de servicio (SLA)

Acuerdo entre el equipo de NotIA y el colegio AulaConecta para el despliegue actual en Azure (sección 18 de `docs/ARQUITECTURA.md`). Cada meta sale de algo que ya existe: los SLA publicados por Microsoft para los servicios contratados, la prueba de restauración (`docs/RESPALDO.md`) y la prueba de carga (`docs/PRUEBA_DE_CARGA.md`). Cada una dice cómo se mide. Vigente desde el 09-12-2026 (PR 5.3, AB#70); se revisa cuando cambie el plan de Azure.

## 1. Alcance

| Incluido | Excluido |
| --- | --- |
| La aplicación en `https://app-notia-515e00.azurewebsites.net` (pantallas y API), su base de datos y los audios | Fallas de la red del colegio o del alumno, navegadores sin soporte, Azure AI Speech al publicar (los audios se generan antes de la prueba), ventanas de mantenimiento avisadas y los periodos en que el servicio está apagado a propósito para no gastar crédito (sección 18.4 de la arquitectura) |

## 2. Disponibilidad

### Qué garantiza Azure

SLA de Microsoft para los servicios en línea, versión del **1 de diciembre de 2026** (documento consolidado de [Service Level Agreements for Online Services](https://www.microsoft.com/licensing/docs/view/Service-Level-Agreements-SLA-for-Online-Services)):

| Servicio contratado | Configuración | SLA mensual de Microsoft |
| --- | --- | --- |
| App Service, plan B1, una instancia | Sin zonas de disponibilidad | **99,95 %** ("Apps that don't use Availability Zones"; con dos o más zonas sería 99,99 %) |
| Azure Database for PostgreSQL Flexible Server, B1ms | **Sin alta disponibilidad** | **99,9 %** ("not configured in High Availability mode"; con HA en la misma zona, 99,95 %; con HA entre zonas, 99,99 %). El SLA excluye la degradación de rendimiento propia del nivel Burstable |
| Key Vault y Blob Storage | Estándar | Mayor que los dos anteriores; no son el eslabón débil |

NotIA necesita la app **y** la base a la vez, así que su disponibilidad máxima es el producto: 0,9995 × 0,999 = **99,85 %**, es decir, hasta unos **65 minutos** sin servicio en un mes de 30 días sin incumplir a Microsoft.

### Lo que comprometemos

| Meta | Valor | Por qué este valor |
| --- | --- | --- |
| Disponibilidad mensual | **99,5 %** (hasta 3 h 36 min sin servicio al mes) | No se puede prometer más que el 99,85 % de Azure. Además, el plan tiene una sola instancia: cada despliegue y cada reinicio de la plataforma deja la app sin servicio unos 2 o 3 minutos mientras corre `arranque.sh` (migraciones y arranque de gunicorn), y una restauración de la base toma 8 minutos o más (sección 4). |
| Disponibilidad durante una evaluación programada | Sin despliegues ni mantenimiento: **ningún despliegue a `main`** entre 1 hora antes y 1 hora después de una ventana de evaluación | El aviso se coordina con el docente; el workflow de despliegue exige aprobación manual (entorno `produccion`), así que se puede retener |

**Cómo se mide.** En Log Analytics (`log-notia`), con los registros HTTP de App Service. Cuenta como disponible cada petición que no termina en error del servidor (5xx); los minutos sin ninguna petición no cuentan en contra:

```kusto
AppServiceHTTPLogs
| where TimeGenerated between (startofmonth(now()) .. now())
| summarize total = count(), errores_servidor = countif(ScStatus >= 500)
| extend disponibilidad = round(100.0 * (total - errores_servidor) / total, 3)
```

Se complementa con el historial de **Resource Health** de la Web App y de PostgreSQL en el portal (que registra las caídas de la plataforma aunque no haya tráfico). Limitación conocida: sin una prueba de disponibilidad sintética (Application Insights, con costo), un corte en un horario sin uso no se detecta en los registros HTTP; por eso se revisa también Resource Health.

## 3. Tiempos de respuesta

| Meta | Valor | Respaldo medido |
| --- | --- | --- |
| Pantallas y endpoints públicos, sin carga | p95 **≤ 500 ms** | Prueba contra Azure: p50 79 ms, p95 160 ms, 0 errores (20 visitantes, 2 minutos) |
| API del alumno (`actual`, `responder`, `audio`) durante una evaluación | p95 **≤ 3 s** (meta de la arquitectura) **hasta la capacidad del plan** | Ver la fila siguiente |
| **Capacidad del plan actual (B1 + B1ms)** | **Hasta 40 alumnos (un curso) rindiendo a la vez** | Prueba de carga local con los recursos de B1: con 40 alumnos, p95 de 170 ms en `actual`, 240 ms en `responder` y 110 ms en `audio`, 0 errores y la app al 16 % de CPU de media. Con 100 alumnos sincronizados el p95 sube a 5,9 s (sin errores); con 400, a 19 s y el 26 % de las respuestas llega tarde |
| Evaluaciones de 100 a 400 alumnos simultáneos | Solo con el plan escalado antes de la evaluación (App Service Premium v3 con 2 o más instancias y PostgreSQL de uso general) y con los cambios 3 y 4 de `docs/PRUEBA_DE_CARGA.md` | Con 4 CPU la app deja de ser el cuello de botella, pero la base B1ms se satura en los picos |

**Cómo se mide.** Durante cada evaluación, en Log Analytics:

```kusto
AppServiceHTTPLogs
| where TimeGenerated between (datetime(<inicio>) .. datetime(<fin>))
| where CsUriStem matches regex @"^/api/alumno/(intentos/[^/]+/(actual|responder)|respuestas/[^/]+/audio)$"
| summarize peticiones = count(), p95_ms = percentile(TimeTaken, 95) by bin(TimeGenerated, 5m)
```

Y antes de cada evaluación grande, con `backend/tests/carga/ejecutar_carga.ps1` contra el plan que se vaya a usar.

## 4. Respaldo y recuperación

| Meta | Valor | Respaldo medido |
| --- | --- | --- |
| **RPO** (datos que se pueden perder) | **≤ 5 minutos** | Respaldo automático de PostgreSQL con copia continua del registro de transacciones; Microsoft documenta un RPO de hasta 5 minutos. En la prueba del 09-12-2026 no se perdió ningún registro |
| **RTO técnico** (base restaurada) | **≤ 15 minutos** | Restauración a un punto en el tiempo medida en **8 min 11 s** (`docs/RESPALDO.md`), con margen porque con más datos tarda más |
| **RTO del servicio** (NotIA funcionando de nuevo) | **≤ 30 minutos** en horario hábil | Restauración, más el cambio de `DB_HOST` y el reinicio de la app (procedimiento en `docs/RESPALDO.md`) |
| Retención | 7 días | Configuración del servidor (`backupRetentionDays = 7`), sin geo-redundancia |

**Cómo se mide.** `az postgres flexible-server show ... --query backup` (retención y punto más antiguo restaurable) y una prueba de restauración por semestre, con sus tiempos anotados en `docs/RESPALDO.md`.

## 5. Corrección de vulnerabilidades

Plazos desde que se confirma el hallazgo (el mismo criterio de `SECURITY.md`). La severidad se asigna con CVSS 3.1 o 4.0 si el aviso la trae, y se ajusta según el impacto en los datos de los alumnos y en la integridad de las evaluaciones.

| Severidad | Ejemplos en NotIA | Mitigación | Corrección en `main` y desplegada |
| --- | --- | --- | --- |
| **Crítica** (CVSS ≥ 9,0) | Ejecución remota de código, un secreto publicado, ver las respuestas correctas durante una prueba | **24 horas**: rotar el secreto, desactivar la función o detener el servicio | **7 días corridos** |
| **Alta** (7,0 a 8,9) | IDOR sobre resultados de otro alumno, saltarse el 2FA | Si hay una evaluación próxima, antes de ella | **7 días corridos** |
| **Media** (4,0 a 6,9) | Cabecera de seguridad faltante con impacto, dependencia con una vulnerabilidad media alcanzable | — | **30 días corridos** |
| **Baja** (< 4,0) | Información de versión expuesta, mejoras de endurecimiento | — | **90 días corridos** (en el backlog) |

**Cómo se mide cada uno.**

| Fuente | Qué detecta | Cómo se mide el plazo |
| --- | --- | --- |
| **Dependabot** (alertas de seguridad y PR semanales de pip, npm y GitHub Actions, `.github/dependabot.yml`) | Dependencias con CVE publicados | Fecha de apertura y de cierre de la alerta en la pestaña *Security* de GitHub; las actualizaciones de seguridad no esperan el `cooldown` de 7 días |
| **CI** (`ci.yml`: `pip-audit`, `audit-ci`, Bandit, `ruff` con reglas S, Semgrep y gitleaks; los 4 trabajos son checks obligatorios de `main`) | Vulnerabilidades en dependencias, código inseguro y secretos, **antes** de integrar | Un hallazgo bloquea el merge (demostrado con `demo/cambio-inseguro`, AB#71); si una dependencia ya integrada pasa a ser vulnerable, el CI de `main` queda en rojo y el plazo cuenta desde ese día |
| **Reportes privados** (`SECURITY.md`) y análisis de seguridad (`docs/HALLAZGOS.md`) | Hallazgos manuales y de ZAP | El Bug en Azure Boards guarda la fecha de creación y la de cierre; `docs/HALLAZGOS.md` registra la verificación |

Indicador mensual: porcentaje de vulnerabilidades corregidas dentro de su plazo (meta 100 % en críticas y altas, 90 % en medias).

## 6. Soporte y comunicación

| Meta | Valor |
| --- | --- |
| Confirmación de un reporte de seguridad | 2 días hábiles (`SECURITY.md`) |
| Aviso al colegio ante una caída durante una evaluación | Dentro de 30 minutos, con el plan de reapertura (el docente puede reabrir las preguntas no respondidas con su tiempo completo, CU-14) |
| Aviso de un mantenimiento | 48 horas antes, fuera de las ventanas de evaluación |

## 7. Revisión

Cada mes, el Scrum Master revisa las consultas de las secciones 2 y 3, el estado de las alertas de Dependabot y el CI de `main`, y anota el resultado en el registro de ejecuciones de `docs/TRAZABILIDAD.md`. Si una meta se incumple dos meses seguidos, se revisa el plan de Azure o la meta.
