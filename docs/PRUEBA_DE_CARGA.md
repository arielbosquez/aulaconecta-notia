# NotIA · Prueba de carga

PR 5.3 (AB#70), 09-12-2026. Meta de la arquitectura (sección 15): **400 alumnos rindiendo a la vez, con el percentil 95 bajo 3 segundos en `actual`, `responder` y `audio`.**

**Resultado:** el despliegue actual (App Service B1 con PostgreSQL B1ms) cumple la meta con un curso (40 alumnos: p95 de 240 ms al responder), pero **no soporta 400 alumnos a la vez**: con 400, una de cada cuatro respuestas llega después de que se acabó el tiempo de la pregunta. El cuello de botella es la CPU de la app, y en los picos también la de la base. Para una evaluación real de 400 alumnos hay que escalar los dos servicios y hacer los cambios de la sección 6.

## 1. Escenario

`backend/tests/carga/locustfile.py` (Locust 2.48). Cada usuario simulado es un alumno distinto (`alumno.carga001@aulaconecta.cl` a `alumno.carga400@...`, datos sintéticos) y hace lo mismo que el navegador con las pantallas reales:

1. Abre `/ingresar/`, pide el token CSRF e inicia sesión (Argon2id en el servidor).
2. Abre su lista de pruebas, abre `/alumno/preparar/` e inicia la primera disponible con una voz.
3. Abre `/alumno/prueba/` y pide `actual`.
4. Por cada pregunta: descarga el audio, "escucha y piensa" entre 3 y 15 segundos (sin pasarse del tiempo que da el servidor), pide `actual` cada 10 segundos como el reloj del navegador, envía eventos de integridad en el 20 % de las preguntas y responde una alternativa al azar.
5. Ve sus resultados y pasa a la segunda prueba; al terminar, cierra sesión.

Si el token de acceso vence (5 minutos), renueva con `auth/refresh` y repite la petición, como `frontend/src/lib/api.ts`. Ese 401 no se cuenta como error.

Datos: 400 alumnos, 2 evaluaciones publicadas de 10 preguntas de 30 segundos cada una, en modalidad NotIA, con audios.

## 2. Entorno: local y lo más parecido a producción

La prueba grande no se ejecutó contra Azure, para no gastar crédito ni chocar con el límite de login por IP. `backend/tests/carga/compose.yml` (proyecto aparte `notia-carga`, que no toca la base de desarrollo) arma lo siguiente:

| Pieza | Local (prueba) | Azure (producción) |
| --- | --- | --- |
| App | Imagen `python:3.12.16-slim` fijada por digest; `requirements/base.txt` con `--require-hashes`; **el mismo `arranque.sh` y `gunicorn.conf.py`** (3 workers síncronos, migraciones con `notia_owner`, gunicorn con `notia_app`); configuración `tests.carga.ajustes` = `config.settings.prod` con los cambios de abajo | App Service Linux, Python 3.12, `arranque.sh` |
| Recursos de la app | **1 CPU y 1,75 GB** (`cpus`, `mem_limit`) | Plan B1: 1 núcleo y 1,75 GB |
| HTTPS | Caddy 2.11.9 termina TLS y reenvía con `X-Forwarded-For` y `X-Forwarded-Proto`: cookies `__Host-` y `Secure`, `SECURE_SSL_REDIRECT`, HSTS y `PROXIES_DE_CONFIANZA=1` funcionan igual | Front-end de App Service |
| Base | PostgreSQL **17.12** con TLS obligatorio para la app (`sslmode=require`, certificado autofirmado), `roles.sql` y permisos reales, `max_connections=50`, **1 CPU y 2 GB** | Flexible Server B1ms: 1 vCore, 2 GiB, PostgreSQL 17 |
| Generador | Locust en otro contenedor, sin límite de CPU (nunca pasó del 33 % de media: no fue el cuello de botella) | — |

Diferencias que quedan, y hacia dónde mueven los resultados:

- **Almacenamiento:** los audios se leen de un disco local, no de Blob Storage. En Azure cada audio suma una llamada de red a Blob (decenas de ms). Los resultados locales son **optimistas**.
- **Voz:** proveedor `prueba` (MP3 de silencio, sin llamar a Azure AI Speech). Los audios se generan antes de la prueba, igual que al publicar, así que no cambia lo que se mide.
- **CPU:** un núcleo de este computador puede ser más rápido que el de un B1. Otra razón para leer los resultados como un **mejor caso**.
- **Red:** entre contenedores no hay latencia de internet. La latencia real desde Chile se midió aparte (sección 4).

### Límite de login en la prueba (solo con una variable de prueba)

En producción, el login acepta **10 peticiones por minuto por IP** (RS-02). Los 400 alumnos simulados salen de un solo contenedor, es decir, de una sola IP: con ese límite, la prueba solo mediría el 429. Para la prueba se subió a 2000 por minuto con la variable `CARGA_LIMITE_LOGIN`, con estas garantías:

- Solo la lee `tests/carga/ajustes.py` (vía `tests/carga/limite.py`). `config/settings/` y `apps/` nunca la leen (`test_la_configuracion_de_produccion_nunca_lee_la_variable_de_carga`).
- `tests/` no entra al paquete que se despliega en Azure (`infra/empaquetar.py`, `test_el_paquete_de_azure_no_incluye_la_prueba_de_carga`).
- La configuración de carga se niega a arrancar si detecta App Service (`WEBSITE_SITE_NAME`, `WEBSITE_INSTANCE_ID` o `WEBSITE_HOSTNAME`).
- Un valor mal formado detiene el arranque; nunca deja el login sin límite.
- El bloqueo por cuenta (5 intentos), el límite del 2FA y el de 300 peticiones por minuto por usuario quedan como en producción.

**Producción no cambió:** sigue con 10 por minuto por IP. Pero esta prueba deja a la vista un problema real (sección 6, RA-04).

### Secretos

`tests/carga/ejecutar_carga.ps1` genera al azar, para cada ejecución y en la memoria de la terminal, las claves de PostgreSQL, las llaves de Django, JWT y Fernet, y la contraseña de los alumnos sintéticos. Llegan a los contenedores como variables de entorno, nunca se escriben ni se muestran, y se borran al terminar junto con el certificado. La base vive en memoria (`tmpfs`) y desaparece al bajar el entorno. Se revisó que ningún reporte contenga la contraseña ni las llaves.

## 3. Resultados locales

Tiempos en milisegundos. "Tarde" son las respuestas rechazadas con 409 porque llegaron después del tiempo de la pregunta y su tolerancia de 2 s.

| Escenario | Alumnos (llegada) | Peticiones | Pet/s (media) | p50 | p95 | p99 | Errores |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **B1** (1 CPU, 3 workers) | 40, un curso (1 por s) | 2.755 | 11,1 | 19 | 200 | 1.700 | 0 |
| **B1** | 100 (2 por s) | 6.915 | 22,3 | 25 | 4.600 | 7.800 | 0 |
| **B1** | **400 (4 por s)** | 22.059 | 39,1 (picos de 90) | 3.100 | 22.000 | 45.000 | **1.532 (6,9 %)**: 1.416 respuestas tarde (26 % de las respuestas) y 113 audios pedidos con la pregunta ya cerrada |
| 4 CPU, 6 GB, 9 workers (como un plan P2v3) | 400 (4 por s) | 27.430 | 60,3 | 690 | 12.000 | 15.000 | 119 (0,4 %): respuestas tarde (1,5 % de las respuestas) |

Detalle de los endpoints de la meta:

| Escenario | `actual` p95 | `responder` p95 | `audio` p95 | `auth/login` p95 | ¿Cumple la meta (p95 < 3 s)? |
| --- | --- | --- | --- | --- | --- |
| B1, 40 alumnos | 170 | 240 | 110 | 740 | **Sí** |
| B1, 100 alumnos | 6.300 | 5.900 | 3.500 | 5.000 | No |
| B1, 400 alumnos | 19.000 | 19.000 | 17.000 | 49.000 | No |
| 4 CPU, 400 alumnos | 13.000 | 14.000 | 7.100 | 6.400 | No |

Uso de CPU (muestras cada 5 s con `docker stats`, `docs/reportes/carga-local-*-recursos.csv`; 100 % = un núcleo):

| Escenario | App: media / p90 | Base: media / p90 |
| --- | --- | --- |
| B1, 40 alumnos | 16 % / 42 % | 6 % / 10 % |
| B1, 100 alumnos | 47 % / 101 % | 16 % / 44 % |
| B1, 400 alumnos | **99 % / 104 %** (saturada todo el tiempo) | 32 % / 51 % |
| 4 CPU, 400 alumnos | 196 % / 392 % de 400 % | 60 % / **104 %** (saturada en los picos) |

La memoria nunca fue problema: la app usó como máximo 486 MB de 1,75 GB.

Reportes completos (HTML de Locust con todos los gráficos, CSV por endpoint y el historial agregado): `docs/reportes/carga-local-b1-40.*`, `carga-local-b1-100.*`, `carga-local-b1-400.*` y `carga-local-4cpu-400.*`. Gráficos: `docs/reportes/carga-local-*-graficos.png`.

![400 alumnos con recursos de B1](reportes/carga-local-b1-400-graficos.png)

## 4. Prueba suave contra Azure

`tests/carga/locust_azure.py` con `tests/carga/ejecutar_azure.ps1`: **20 visitantes durante 2 minutos** contra `https://app-notia-515e00.azurewebsites.net`, en la portada, `/ingresar/` y `auth/csrf`, sin login (sin cuentas, sin escribir en la base y sin tocar el límite de login). App Service B1 cobra por hora, no por petición: no agregó costo.

| Petición | Cantidad | p50 | p95 | p99 | Máximo | Errores |
| --- | --- | --- | --- | --- | --- | --- |
| Portada `/` | 473 | 77 | 180 | 290 | 1.472 | 0 |
| `/ingresar/` | 462 | 82 | 150 | 370 | 608 | 0 |
| `auth/csrf` (pasa por Django) | 184 | 75 | 130 | 520 | 1.640 | 0 |
| **Total** | 1.119 (9,3 por s) | **79** | **160** | 290 | 1.640 | **0** |

Desde Chile hasta `brazilsouth`, con TLS, la latencia típica es de unos 80 ms. Es decir, la red agrega poco: lo que decide la experiencia con muchos alumnos es la capacidad del servidor. Reporte: `docs/reportes/carga-azure.*`.

## 5. Cuello de botella

1. **CPU de la app (B1, un núcleo).** Con 400 alumnos estuvo al 99 % de media. Dos causas, medidas:
   - **Login con Argon2id.** Cada verificación cuesta **308 ms de CPU** en un núcleo (Argon2id con 100 MiB de memoria, 2 pasadas y 8 hilos, el valor por omisión de Django, medido en la misma imagen). 400 alumnos entrando a 4 por segundo piden 1,2 s de CPU por segundo: la cola crece y el login llega a un p95 de 49 s. Es el costo buscado de una contraseña robusta (RS-01), y por eso no se baja: se planifica la capacidad para él.
   - **Picos sincronizados.** Todos escuchan la pregunta y responden casi a la vez, así que las respuestas llegan en olas: los gráficos muestran picos de 80 a 90 peticiones por segundo cada 30 a 40 s, con el p95 subiendo a 15 o 20 s en cada ola. Además, cada alumno pide `actual` cada 10 s: 400 alumnos son 40 peticiones por segundo solo de resincronización.
2. **CPU de la base (B1ms).** Al darle 4 CPU a la app, la base pasa a saturarse en los picos (p90 de 104 %): cada respuesta bloquea la fila del intento, escribe la respuesta y la bitácora, y relee el estado.
3. **Consecuencia de seguridad funcional.** El tiempo lo decide el servidor (RS-09) **cuando procesa la petición**, no cuando la recibe. Con cola, el tiempo de espera en el servidor se le descuenta al alumno: con B1 y 400 alumnos, el 26 % de las respuestas se rechazó por llegar tarde, aunque el alumno respondió a tiempo. Es el efecto más grave de la falta de capacidad.

## 6. Qué cambiaría para 400 alumnos reales en Azure

| # | Cambio | Por qué | Costo aproximado (brazilsouth) |
| --- | --- | --- | --- |
| 1 | **Escalar App Service a Premium v3** (P1v3, 2 vCPU y 8 GB) con **2 o 3 instancias**, o escalado automático por CPU, solo durante las evaluaciones. Subir `WEB_CONCURRENCY` a 2n+1 por instancia | Con 4 CPU locales la app dejó de ser el único cuello de botella. Con 2 o más instancias en zonas de disponibilidad distintas, el SLA de App Service sube de 99,95 % a 99,99 % | Cobro por hora: encender 3 horas por evaluación cuesta pocos dólares |
| 2 | **Escalar PostgreSQL a uso general** (D2ds_v5, 2 vCores) o más durante las evaluaciones | En la prueba con 4 CPU, la base B1ms llegó al 104 % en los picos. Burstable además gasta créditos de CPU que se agotan con carga sostenida | Se cambia en minutos (con un reinicio breve) |
| 3 | **Medir el tiempo al recibir la petición.** Un middleware marca la hora de llegada y el motor la usa para decidir si la respuesta llegó a tiempo, todavía en el servidor. O subir la tolerancia (`RENDICION_TOLERANCIA_SEGUNDOS`) mientras se usa B1 | Hoy la cola del servidor le quita tiempo al alumno (sección 5.3) | Código, sin costo |
| 4 | **RA-04: límite de login por IP pensado para un colegio.** 400 alumnos salen a internet por la misma IP pública (NAT); con 10 por minuto por IP, entrar todos toma 40 minutos. Propuesta: límite por IP + cuenta (o por IP alto, por ejemplo 600 por minuto), y mantener el bloqueo por cuenta de 5 intentos, que es lo que frena la adivinación de contraseñas | Sin esto, la prueba real fracasa antes de empezar, aunque sobre capacidad | Código, sin costo |
| 5 | **Abrir el ingreso antes** (por ejemplo, 15 minutos) y hacer que los alumnos inicien sesión de forma escalonada por curso | Reparte los 123 s de CPU de los 400 logins en vez de concentrarlos | Organizacional |
| 6 | **Bajar la resincronización** de 10 a 20 o 30 s cuando el reloj local no se ha desviado, o responder `actual` con `ETag`/304 si nada cambió | Quita hasta la mitad de las peticiones de fondo | Código |
| 7 | **gunicorn con hilos** (`worker_class = "gthread"`, 2 a 4 hilos) | Mientras un hilo espera a la base o a Blob, otro atiende. Los workers síncronos se quedan bloqueados durante cada E/S | Configuración |
| 8 | **Repetir esta prueba contra un entorno de staging en Azure** con el plan elegido, con Azure Load Testing o Locust desde varias IP, antes de la primera evaluación real | La prueba local es un mejor caso (sección 2) | Unos dólares por la ejecución |

Mientras no se hagan 1 a 4, el acuerdo de nivel de servicio (`docs/NIVEL_DE_SERVICIO.md`) limita el uso del despliegue actual a la capacidad medida.

## 7. Cómo repetirla

Desde `backend/`, con Docker Desktop encendido y `npm run build` hecho en `frontend/`:

```powershell
.\tests\carga\ejecutar_carga.ps1 -Ritmo 4 -Duracion 9m -Nombre carga-local-b1-400   # 400 alumnos, recursos de B1
.\tests\carga\ejecutar_carga.ps1 -Alumnos 40 -Ritmo 1 -Duracion 6m -Nombre carga-local-b1-40
.\tests\carga\ejecutar_carga.ps1 -Alumnos 100 -Ritmo 2 -Duracion 7m -Nombre carga-local-b1-100
.\tests\carga\ejecutar_carga.ps1 -Ritmo 4 -Duracion 9m -CpusApp 4 -MemoriaApp 6g -Workers 9 -Nombre carga-local-4cpu-400
.\tests\carga\ejecutar_azure.ps1                                   # 20 visitantes contra Azure, sin login
```

Cada ejecución construye la imagen, levanta el entorno, carga los datos sintéticos, corre Locust, copia los reportes a `docs/reportes/` y baja todo (sin `-v`: no hay volúmenes con nombre).
