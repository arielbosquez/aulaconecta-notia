# NotIA · Arquitectura

Especificación técnica del sistema NotIA para AulaConecta (Desarrollo Seguro CI3V64, INACAP). Es la fuente de verdad para el equipo y para Claude Code: modelo de datos, reglas de negocio, API, seguridad, privacidad, frontend, pruebas y CI/CD. El orden de trabajo (fases, PR y commits) está en `docs/PLAN_DESARROLLO.md`. Si algo de este documento cambia, se actualiza en el mismo PR que introduce el cambio.

---

## 2. Contexto y alcance

**Problema.** El colegio necesita que sus alumnos rindan pruebas sin ayuda de inteligencia artificial, que los datos de los estudiantes (menores de edad, de básica y media) estén protegidos según la Ley 21.719, y que cada docente pueda elegir la modalidad de prueba de cada alumno para que ninguno quede excluido.

**Solución.** NotIA es una prueba de alternativas en la que **la pregunta solo se escucha**. En pantalla aparecen únicamente las alternativas y un temporizador por pregunta. El alumno elige la voz que lee las preguntas, puede repetir el audio cuantas veces quiera mientras dure el tiempo, y puede pasar una pregunta; las preguntas pasadas vuelven al final con el tiempo que les quedaba. El docente crea las pruebas y asigna a cada alumno la modalidad NotIA o la modalidad normal (pregunta escrita). El texto de la pregunta y la respuesta correcta nunca viajan al navegador del alumno en modalidad NotIA, y el tiempo lo controla el servidor.

**Usuarios.** Alumno, Docente y Administrador (equipo directivo).

**Fuera de alcance.** Portal de notas, asistencia, justificativos e informes para apoderados. Aplicación móvil. Correo electrónico (no hay envío de correos; las contraseñas las restablece el administrador).

**Estado de la implementación (Sumativa 3, `v1.0.0`, 09-12-2026).** Están implementados CU-01 a CU-08 y, del panel docente, CU-11 a CU-14 (PR 3.4 a 3.6). **No se implementaron** CU-09 y CU-10 (API de evaluaciones, imágenes y editor, PR 3.1 a 3.3) ni CU-15 a CU-17 (Fase 4). Lo que esta especificación describe para ellos, incluidos los endpoints `admin/*` de la sección 9 y `docs/PRIVACIDAD.md`, es diseño, no código existente. En su lugar, `cargar_demo` crea los datos de demostración y `restablecer_demo` restablece las contraseñas de las cuentas demo (sección 17). El detalle por fase está en `docs/PLAN_DESARROLLO.md`.

**Supuestos.** Las pruebas se rinden en la sala, en los computadores del colegio, con audífonos y en Chrome, Edge o Firefox de escritorio. Se esperan hasta 400 alumnos rindiendo al mismo tiempo.

**Limitaciones aceptadas** (deben quedar escritas en la documentación, no se intenta resolverlas con trucos):
- Una página web no puede impedir capturas de pantalla ni que alguien grabe el audio con otro dispositivo. Se mitiga con marca de agua con el nombre del alumno, registro de eventos y supervisión en sala.
- La detección de capturas es parcial: se detecta la tecla Imprimir Pantalla en algunos navegadores y la pérdida de foco que provoca la herramienta Recortes, pero no un celular.
- No se usan detectores de texto generado por IA, cámaras ni biometría.

### 2.1 Casos de uso (con título)

| ID | Caso de uso | Actor | Fase |
|---|---|---|---|
| CU-01 | Iniciar sesión con límite de intentos | Todos | 1 |
| CU-02 | Verificar segundo factor (2FA) | Docente, Admin | 1 |
| CU-03 | Cerrar sesión | Todos | 1 |
| CU-04 | Cambiar contraseña | Todos | 1 |
| CU-05 | Rendir prueba NotIA | Alumno | 2 |
| CU-06 | Rendir prueba en modalidad normal | Alumno | 2 |
| CU-07 | Elegir y cambiar la voz | Alumno | 2 |
| CU-08 | Avisar al docente (ninguna voz sirve / necesito otra modalidad) | Alumno | 2 |
| CU-09 | Crear, editar y versionar una evaluación | Docente | 3 |
| CU-10 | Publicar una evaluación (genera audios) | Docente | 3 |
| CU-11 | Asignar modalidad por alumno | Docente | 3 |
| CU-12 | Revisar alertas e intentos | Docente | 3 |
| CU-13 | Revisar resultados, anular o corregir preguntas y publicar notas | Docente | 3 |
| CU-14 | Reabrir un intento interrumpido | Docente | 3 |
| CU-15 | Gestionar usuarios, cursos y consentimientos | Admin | 4 |
| CU-16 | Consultar la bitácora de auditoría | Admin | 4 |
| CU-17 | Exportar o anonimizar los datos de un alumno | Admin | 4 |

CU-01 y CU-05 son los casos que el ramo evalúa en código; deben quedar impecables y con más pruebas que el resto.

---

## 3. Stack y versiones

Usa la versión estable más reciente de cada componente que sea compatible con el resto, y fija versiones exactas.

**Backend** (`backend/`)
- Python 3.12, Django 5.2 LTS, Django REST Framework.
- `djangorestframework-simplejwt` con lista negra de tokens (`token_blacklist`).
- `psycopg` 3 (con el pool de conexiones nativo de Django), `argon2-cffi`, `pyotp`, `segno` (QR en SVG), `cryptography` (Fernet), `Pillow`, `django-storages[azure]`, `azure-identity`, `httpx` (para Azure Speech por REST), `whitenoise`, `gunicorn`.
- Desarrollo y pruebas: `pytest`, `pytest-django`, `pytest-cov`, `time-machine`, `factory-boy`, `ruff`, `bandit`, `pip-audit`, `pip-tools`, `pre-commit`, `locust`.
- Dependencias en `requirements/*.in` compiladas con `pip-compile --generate-hashes` a `requirements/*.txt`.

**Frontend** (`frontend/`)
- Astro con `output: 'static'` (sin SSR), TypeScript estricto e islas en **Svelte 5** (`@astrojs/svelte`).
- Fuentes autoalojadas con paquetes `@fontsource/*` (nada de CDN externos, por la CSP).
- ESLint con `eslint-plugin-svelte` y `eslint-plugin-security`, `svelte-check`/`astro check` y Vitest para la lógica de `src/lib`.
- Sin librerías de componentes de UI. Los estilos son propios (CSS con variables).

**Infraestructura**
- PostgreSQL 16 o superior. En local se levanta con `docker compose`; en Azure se usa Azure Database for PostgreSQL Flexible Server.
- Azure App Service (Linux, Python) sirve la API y los archivos estáticos de Astro desde el mismo dominio.
- Azure Blob Storage (contenedor privado), Azure Key Vault y Azure AI Speech.
- GitHub (repositorio), GitHub Actions (CI/CD) y Azure Boards (planificación, enlazado con `AB#`).

---

## 4. Estructura del repositorio

```
aulaconecta-notia/
├── backend/
│   ├── manage.py
│   ├── config/
│   │   ├── settings/ (base.py, dev.py, test.py, prod.py)
│   │   ├── urls.py, wsgi.py, asgi.py
│   ├── apps/
│   │   ├── core/          # permisos, errores, middleware de cabeceras, utilidades, validación de imágenes
│   │   ├── cuentas/       # Usuario, login, JWT en cookies, 2FA, bloqueo, contraseñas
│   │   ├── academico/     # Curso, CursoDocente, Matricula
│   │   ├── evaluaciones/  # Evaluacion, Pregunta, Alternativa, AsignacionPrueba, versiones, publicación
│   │   ├── voz/           # proveedores de voz, AudioPregunta, voces disponibles
│   │   ├── rendicion/     # Intento, Respuesta, motor de tiempo, endpoints del alumno
│   │   ├── resultados/    # Resultado, función SQL de corrección, notas, exportación CSV
│   │   ├── integridad/    # EventoIntegridad, SolicitudAlumno, alertas al docente
│   │   └── auditoria/     # RegistroAuditoria (bitácora)
│   ├── db/                # roles.sql (roles de PostgreSQL) y permisos/base_de_datos.sql (permisos dentro de la base)
│   ├── conftest.py        # prepara la base de pruebas con los tres roles (sección 15)
│   ├── requirements/ (base.in, dev.in, base.txt, dev.txt)
│   ├── tests/carga/       # locustfile.py
│   └── pyproject.toml     # ruff, pytest, bandit
├── frontend/
│   ├── astro.config.mjs
│   ├── src/
│   │   ├── pages/         # rutas (sección 14)
│   │   ├── components/    # islas .svelte y componentes .astro
│   │   ├── layouts/
│   │   ├── lib/           # api.ts, sesion.ts, integridad.ts, tipos.ts
│   │   └── styles/
│   └── scripts/           # hash-csp.mjs (sección 12.2)
├── docs/                  # ARQUITECTURA.md, PLAN_DESARROLLO.md, TRAZABILIDAD.md, PRIVACIDAD.md, diagramas/, informes PDF
├── .github/
│   ├── workflows/ (ci.yml, despliegue.yml)
│   ├── dependabot.yml
│   └── pull_request_template.md
├── docker-compose.yml     # solo PostgreSQL para desarrollo (lee sus contraseñas de backend/.env)
├── .gitignore, .editorconfig, .pre-commit-config.yaml, .gitleaks.toml
├── README.md, SECURITY.md, CLAUDE.md
```

---

## 5. Arquitectura y límites de confianza

```
[Navegador alumno/docente/admin]  ← zona NO confiable
        │ HTTPS (TLS 1.2+), cookies httpOnly + CSRF
        ▼
[Azure App Service] ← límite 1
  ├─ Middleware de seguridad (CSP, HSTS, cabeceras, límites de tasa)
  ├─ Archivos estáticos de Astro servidos por WhiteNoise (mismo origen que la API)
  └─ API Django /api/*  (única pieza que toma decisiones)
        │ TLS, rol notia_app            │ identidad administrada
        ▼                               ▼
[PostgreSQL Flexible]  [Blob Storage privado]  [Key Vault]   ← límite 2 (red privada)

[Azure AI Speech] ← servicio externo; solo recibe el texto de las preguntas al publicar
[GitHub → GitHub Actions → despliegue con OIDC]; [Azure Boards ↔ GitHub con AB#]
```

![Arquitectura de NotIA con límites de confianza](diagramas/arquitectura.png)

Decisiones:
- **Mismo origen.** Django sirve el build de Astro con WhiteNoise (`WHITENOISE_ROOT` apuntando al `dist` copiado en el despliegue) y la API bajo `/api/`. Así las cookies pueden ser `SameSite=Strict`, no hay CORS y no se necesita un segundo servicio. En desarrollo, el servidor de Astro (puerto 4321) redirige `/api` a Django (puerto 8000) con el proxy de Vite, para conservar el mismo origen.
- **El servidor es la única fuente de verdad** para permisos, tiempo, corrección y notas.
- **Archivos privados.** Audios e imágenes se guardan en almacenamiento privado (sistema de archivos fuera de `static` en local; Blob privado en Azure) y solo se entregan a través de endpoints autenticados de Django. Nunca hay URLs públicas ni adivinables.
- **Sin colas ni jobs.** Lo que en otro sistema haría un job (cerrar intentos vencidos, por ejemplo) se resuelve de forma perezosa: cada petición que toca un intento o una evaluación primero sincroniza su estado según la hora del servidor.

---

## 6. Modelo de datos

Todas las tablas expuestas por la API usan UUID como identificador público. Usa `TextChoices` para los estados. Agrega índices y restricciones (`UniqueConstraint`, `CheckConstraint`) donde se indica.

**cuentas**
- `Usuario` (modelo propio con `AbstractBaseUser` y `PermissionsMixin`; `AUTH_USER_MODEL`; se crea en la Fase 0, antes de la primera migración, y se completa en la Fase 1): `id` UUID; `correo` único (se guarda en minúsculas; dominio institucional configurable por variable de entorno); `nombres`; `apellidos`; `rol` (ALUMNO, DOCENTE, ADMIN); `is_active`; `debe_cambiar_password`; `intentos_fallidos`; `bloqueado_hasta`; `version_sesion` (entero, se incrementa para invalidar todas las sesiones); `mfa_habilitado`; `mfa_secreto_cifrado` (Fernet); `mfa_ultimo_paso` (contra repetición de códigos TOTP); `voz_preferida`; `consentimiento_verificado_en`; `consentimiento_verificado_por` (FK a admin); `creado_en`; `ultimo_acceso`.
- `CodigoRecuperacion`: `usuario`, `codigo_hash` (Argon2), `usado_en`.
- **No se guarda**: RUT, fecha de nacimiento, dirección, teléfono, datos de salud, discapacidad ni motivo alguno de la modalidad.

**academico**
- `Curso`: `id`, `nombre` (ej. "2° Medio A"), `anio`, `activo`. Único por (`nombre`, `anio`).
- `CursoDocente`: `curso`, `docente`, `asignatura`. Único por (`curso`, `docente`, `asignatura`).
- `Matricula`: `curso`, `alumno`, `activa`. Único por (`curso`, `alumno`).

**evaluaciones**
- `Evaluacion`: `id`; `curso`; `creada_por` (docente); `titulo`; `instrucciones`; `asignatura`; `estado` (BORRADOR, PUBLICADA, CERRADA); `version` (entero); `evaluacion_origen` (FK opcional a la versión anterior); `inicio` y `fin` (ventana en que se puede rendir); `exigencia` (porcentaje, por defecto 60); `nota_minima` (1.0), `nota_maxima` (7.0); `aleatorizar_preguntas` y `aleatorizar_alternativas` (por defecto verdaderos); `revision_permitida` (por defecto falso, AB#76, sección 10.2); `publicada_en`; `creada_en`. Una evaluación publicada no se edita: se crea una nueva versión (copia en BORRADOR con `version + 1`).
- `Pregunta`: `id`; `evaluacion`; `orden`; `texto` (máx. 1.000 caracteres); `tiempo_segundos` (entre 10 y 300); `puntaje` (por defecto 1); `imagen` (opcional, ruta privada); `anulada`.
- `Alternativa`: `id`; `pregunta`; `orden`; `texto` (máx. 300); `es_correcta`. Entre 2 y 6 por pregunta y exactamente una correcta (se valida al guardar y al publicar).
- `AsignacionPrueba`: `evaluacion`; `alumno`; `modalidad` (NOTIA, NORMAL; por defecto NOTIA); `asignada_por`; `asignada_en`. Único por (`evaluacion`, `alumno`). **No tiene campo de motivo** (ver sección 13).

**voz**
- `AudioPregunta`: `pregunta`; `voz`; `archivo` (ruta privada con nombre aleatorio); `hash_contenido` (SHA-256 de voz + texto, para no regenerar); `bytes`; `generado_en`. Único por (`pregunta`, `voz`).
- `AudioMuestra`: un audio corto de ejemplo por voz ("Hola, esta es la voz que leerá tus preguntas"), para que el alumno elija sin escuchar preguntas reales.
- Las voces disponibles se configuran por variable de entorno; por defecto `es-CL-CatalinaNeural` y `es-CL-LorenzoNeural`.

**rendicion**
- `Intento`: `id`; `evaluacion`; `alumno`; `modalidad` (copia de la asignación al iniciar); `voz`; `estado` (EN_CURSO, FINALIZADO, EXPIRADO); `ronda` (1 = preguntas en orden, 2 = preguntas pasadas); `iniciado_en`; `finalizado_en`; `reabierto_en`; `reabierto_por`. Único por (`evaluacion`, `alumno`).
- `Respuesta` (un registro por pregunta del intento, se crean todos al iniciar): `id`; `intento`; `pregunta`; `orden_presentacion`; `orden_alternativas` (lista de UUID ya barajada); `estado` (NO_VISTA, EN_CURSO, PASADA, RESPONDIDA, SIN_TIEMPO); `segundos_usados` (decimal acumulado); `presentada_en` (inicio del tramo actual, nulo si no está en curso); `alternativa` (FK opcional); `respondida_en`; `repeticiones_audio`. Único por (`intento`, `pregunta`).

**resultados**
- `Resultado`: `asignacion` (uno a uno con `AsignacionPrueba`); `intento` (opcional); `puntaje_obtenido`; `puntaje_total`; `porcentaje`; `nota` (decimal 2,1, opcional); `estado` (PENDIENTE, CALCULADO, SIN_NOTA, PUBLICADO); `calculado_en`; `publicado_en`. Un alumno que no rindió queda en PENDIENTE y **nunca** recibe una nota automática; el docente puede marcarlo SIN_NOTA.

**integridad**
- `EventoIntegridad`: `intento`; `respuesta` (opcional); `tipo` (SALIO_DE_PESTANA, VOLVIO_A_PESTANA, PERDIO_FOCO, RECUPERO_FOCO, SALIO_DE_PANTALLA_COMPLETA, INTENTO_COPIAR, INTENTO_CORTAR, INTENTO_PEGAR, CLIC_DERECHO, TECLA_IMPRIMIR_PANTALLA, RECONEXION); `duracion_ms` (opcional); `registrado_en` (hora del servidor); `revisado`.
- `SolicitudAlumno`: `alumno`; `evaluacion`; `tipo` (NINGUNA_VOZ_SIRVE, NECESITO_OTRA_MODALIDAD); `estado` (PENDIENTE, ATENDIDA); `creada_en`; `atendida_por`. **Sin texto libre**, para que el alumno no escriba datos de salud.

**auditoria**
- `RegistroAuditoria` (bitácora): `id` (bigint); `ocurrido_en`; `actor` (opcional); `rol_actor`; `accion` (ver lista); `objeto_tipo`; `objeto_id`; `ip`; `user_agent` (recortado a 200 caracteres); `detalle` (JSON). Solo se inserta y se lee: el rol de base de datos de la aplicación no tiene UPDATE ni DELETE sobre esta tabla.
- Acciones mínimas: LOGIN_OK, LOGIN_FALLIDO, CUENTA_BLOQUEADA, CUENTA_DESBLOQUEADA, MFA_OK, MFA_FALLIDO, MFA_ACTIVADO, MFA_REINICIADO, LOGOUT, PASSWORD_CAMBIADA, PASSWORD_RESTABLECIDA, ACCESO_DENEGADO, USUARIO_CREADO, USUARIO_MODIFICADO, USUARIO_DESACTIVADO, CONSENTIMIENTO_REGISTRADO, EVALUACION_CREADA, EVALUACION_PUBLICADA, EVALUACION_VERSIONADA, EVALUACION_CERRADA, MODALIDAD_ASIGNADA, INTENTO_INICIADO, INTENTO_FINALIZADO, INTENTO_REABIERTO, PREGUNTA_ANULADA, CORRECCION_MODIFICADA, NOTAS_PUBLICADAS, RESULTADO_SIN_NOTA (desde el PR 3.6), REVISION_PERMITIDA (AB#76), DATOS_EXPORTADOS, ALUMNO_ANONIMIZADO, DATOS_PURGADOS.
- **Nunca** se guarda en la bitácora: contraseñas (ni fallidas), tokens, códigos 2FA, alternativas elegidas ni texto de preguntas.

---

## 7. Motor de rendición (CU-05, CU-06 y CU-07)

### 7.1 Reglas

1. El alumno solo puede iniciar si tiene una asignación para la evaluación, la evaluación está PUBLICADA, la hora del servidor está dentro de [`inicio`, `fin`] y no tiene un intento previo.
2. Al iniciar se crean todas las `Respuesta` con orden de preguntas y de alternativas barajado (si la evaluación lo indica) usando `secrets.SystemRandom`.
3. Se presenta **una pregunta a la vez**. El tiempo de cada pregunta corre en el servidor desde `presentada_en`.
4. **Ronda 1:** preguntas NO_VISTA en orden. **Ronda 2:** preguntas PASADA a las que les queda tiempo, en orden. Cuando no queda ninguna, el intento se finaliza solo.
5. **Pasar:** suma el tramo a `segundos_usados`, deja la pregunta en PASADA y vuelve en la ronda 2 **con el tiempo que le quedaba**. En la ronda 2 se puede volver a pasar mientras quede tiempo.
6. **Responder:** solo la pregunta EN_CURSO, solo con una alternativa de esa pregunta y solo si el tiempo no se agotó (con 2 segundos de tolerancia por latencia, configurable). Una respuesta dada no se cambia.
7. **Tiempo agotado:** la pregunta pasa a SIN_TIEMPO y se presenta la siguiente.
8. **Desconexión:** el tiempo sigue corriendo en el servidor. Al volver, el alumno retoma donde corresponda según la hora del servidor. Las respuestas ya enviadas quedan guardadas desde el momento en que se envían.
9. **Reapertura (CU-14):** el docente puede reabrir un intento interrumpido. Elige qué preguntas no respondidas (SIN_TIEMPO, PASADA o NO_VISTA) se rehabilitan; estas vuelven con su tiempo completo. Se registra en la bitácora con el docente y las preguntas afectadas.
10. **Fin de la ventana:** si la hora del servidor supera `fin`, el intento se finaliza (EXPIRADO) en la siguiente petición que lo toque, y también cuando el docente abre los resultados.
11. **Voz:** el alumno elige la voz antes de empezar (con audios de muestra) y puede cambiarla en cualquier momento; el audio de la pregunta actual se vuelve a pedir con la nueva voz sin reiniciar el tiempo.
12. **Repetir audio:** el navegador reproduce de nuevo el audio ya descargado. Cada repetición se informa al servidor solo para contarla (`repeticiones_audio`).
13. **Modalidad NORMAL:** el mismo flujo, pero la respuesta de la API incluye el texto de la pregunta y no hay audio.
14. Al finalizar se llama a la función SQL de corrección (sección 9) y se crea o actualiza el `Resultado` en estado CALCULADO. El alumno ve su nota solo cuando el docente la publica.
15. Todas las operaciones que cambian el estado de un intento usan una transacción con `select_for_update()` sobre el intento, para evitar condiciones de carrera (por ejemplo, dos pestañas respondiendo a la vez).

### 7.2 Qué recibe el navegador del alumno

`GET /api/alumno/intentos/{id}/actual` devuelve, por ejemplo:

```json
{
  "estado": "EN_CURSO",
  "modalidad": "NOTIA",
  "ronda": 1,
  "pregunta": {
    "ref": "uuid-de-la-respuesta",
    "numero": 3,
    "total": 20,
    "tiempo_total_ms": 60000,
    "restante_ms": 41200,
    "alternativas": [{ "id": "uuid", "letra": "A", "texto": "Una manzana" }],
    "audio_url": "/api/alumno/respuestas/uuid/audio",
    "imagen_url": null,
    "texto": null
  }
}
```

- En NOTIA, `texto` siempre es `null` durante la prueba. Después, el texto y la correcta llegan solo en la revisión, con las condiciones de la sección 10.2. **Nunca** se envían `es_correcta`, el puntaje, el identificador interno de la pregunta ni preguntas que no sean la actual.
- Usa serializadores separados para alumno y docente. Una prueba automática debe recorrer una prueba completa en NOTIA y comprobar que ninguna respuesta de la API contiene el texto de alguna pregunta ni la cadena `es_correcta`.
- El endpoint de audio solo entrega el archivo si la `Respuesta` pertenece al alumno, está EN_CURSO y le queda tiempo. Cabeceras: `Cache-Control: no-store`, `Content-Type: audio/mpeg`, `X-Content-Type-Options: nosniff`. El de imagen funciona igual.

### 7.3 Pseudocódigo

```
FUNCION sincronizar(intento, ahora):
    SI intento.estado != EN_CURSO: RETORNAR
    SI ahora > intento.evaluacion.fin:
        cerrar_pregunta_en_curso(intento, ahora)
        finalizar(intento, EXPIRADO); RETORNAR
    r = respuesta EN_CURSO del intento
    SI r existe Y restante(r, ahora) <= 0:
        r.segundos_usados = r.pregunta.tiempo_segundos
        r.estado = SIN_TIEMPO; r.presentada_en = NULO

FUNCION restante(r, ahora):
    tramo = (ahora - r.presentada_en) si r.presentada_en sino 0
    RETORNAR r.pregunta.tiempo_segundos - r.segundos_usados - tramo

FUNCION pregunta_actual(intento, ahora):
    BLOQUEAR intento (select_for_update)
    sincronizar(intento, ahora)
    SI intento.estado != EN_CURSO: RETORNAR resumen_final
    r = respuesta EN_CURSO
    SI r no existe:
        r = primera NO_VISTA por orden_presentacion
        SI r no existe:
            intento.ronda = 2
            r = primera PASADA con restante(r, ahora) > 0
        SI r no existe:
            finalizar(intento, FINALIZADO); RETORNAR resumen_final
        r.estado = EN_CURSO; r.presentada_en = ahora
    RETORNAR serializar_para_alumno(r, intento.modalidad)

FUNCION responder(intento, ref, alternativa_id, ahora):
    BLOQUEAR intento; sincronizar(intento, ahora)
    r = respuesta con id = ref Y intento = intento
    SI r no existe O r.estado != EN_CURSO: ERROR 409 "La pregunta ya no está disponible"
    SI restante(r, ahora) < -TOLERANCIA: marcar SIN_TIEMPO; ERROR 409 "Se acabó el tiempo"
    SI alternativa_id no pertenece a r.pregunta: ERROR 400
    r.segundos_usados += ahora - r.presentada_en (máximo tiempo_segundos)
    r.alternativa = alternativa_id; r.estado = RESPONDIDA
    r.respondida_en = ahora; r.presentada_en = NULO
    RETORNAR pregunta_actual(intento, ahora)

FUNCION pasar(intento, ref, ahora):
    (mismas validaciones de propiedad, estado y tiempo)
    r.segundos_usados += ahora - r.presentada_en
    r.estado = PASADA; r.presentada_en = NULO
    RETORNAR pregunta_actual(intento, ahora)

FUNCION finalizar(intento, estado):
    intento.estado = estado; intento.finalizado_en = ahora
    cada respuesta NO_VISTA o PASADA queda SIN_TIEMPO
    resultado = SQL fn_calcular_resultado(intento.id)
    guardar Resultado(CALCULADO); auditar(INTENTO_FINALIZADO)
```

### 7.4 Precisiones de la implementación (PR 2.3)

Lo que el pseudocódigo deja abierto se resolvió así, en `apps/rendicion/motor.py`:

- **Tolerancia.** `sincronizar` recibe una gracia: `actual` sincroniza sin gracia, y `responder` y `pasar` con `RENDICION_TOLERANCIA_SEGUNDOS` (2, en `config/settings/base.py`). Si no, la tolerancia de la regla 6 nunca se aplicaría, porque `sincronizar` ya habría dejado la pregunta SIN_TIEMPO. Una respuesta que llega dentro de la gracia se acepta y registra como máximo `tiempo_segundos`.
- **Un rechazo no deshace el paso del tiempo.** Las operaciones corren con el intento bloqueado (`motor.operar`). Si responder llega fuera de la tolerancia, la pregunta queda SIN_TIEMPO, eso se confirma, y recién después se responde 409 `tiempo_agotado`.
- **Pasar sin tiempo.** Si al cerrar el tramo a la pregunta ya no le queda tiempo, queda SIN_TIEMPO en vez de PASADA: no volvería en la ronda 2.
- **Ronda 2 en ciclo.** Después de pasar o responder en la ronda 2 se presenta la siguiente PASADA con tiempo en el orden del alumno y, si no hay, la primera. Así pasar no repite de inmediato la misma pregunta mientras haya otras esperando; si es la única que queda, vuelve.
- **Desconexión larga.** Como en el pseudocódigo, `sincronizar` solo cierra la pregunta que estaba en curso; la siguiente se presenta con su tiempo completo cuando el alumno vuelve. Una desconexión cuesta la pregunta en curso, no todas las que habrían pasado mientras tanto.
- **Fin de la ventana.** La pregunta en curso registra el tiempo usado solo hasta `fin`, y `restante_ms` nunca muestra más de lo que queda de la ventana. La lista de pruebas del alumno también sincroniza los intentos abiertos con la ventana vencida.
- **Una sola pregunta en curso.** Además del bloqueo de fila, la restricción `respuesta_una_en_curso` de la base impide dos preguntas EN_CURSO en un mismo intento.

### 7.5 Eventos de integridad y avisos (PR 2.5)

- **Límite exacto.** Los 60 eventos por minuto se cuentan por intento en la propia tabla, con la fila del intento bloqueada: un lote que haría pasar el límite se rechaza completo con 429 (`demasiados_eventos`), aunque lleguen varios lotes a la vez. No depende de la caché.
- **Lo decide el servidor.** El navegador solo envía `tipo` (de la lista cerrada) y `duracion_ms` opcional. La hora (`registrado_en`) y la pregunta asociada (la que está en curso) las pone el servidor. Con el intento terminado se responde 409 `intento_terminado`.
- **Avisos sin texto.** `POST alumno/solicitudes` recibe solo `evaluacion` y `tipo`; cualquier otro campo se rechaza. Repetir un aviso que sigue pendiente devuelve el mismo (200), y la base impide dos pendientes iguales (`solicitud_pendiente_unica`).
- **Envío al ocultarse la página (resuelto en el PR 2.6).** La sección 14.3 proponía `navigator.sendBeacon`, pero `sendBeacon` no puede enviar la cabecera `X-CSRFToken` y la API exige CSRF en todo POST (RS-05). Las pantallas usan `fetch` con `keepalive: true`, que sí la envía y sobrevive al cierre de la página (sección 14.5).

---

## 8. Autenticación y sesiones (CU-01 a CU-04)

### 8.1 Reglas

- **Contraseñas:** Argon2id como primer hasher de Django. Largo mínimo de 12 para docentes y administradores y de 10 para alumnos (configurable), más los validadores de Django (similitud, contraseñas comunes y solo números). Las cuentas nuevas reciben una contraseña temporal que se muestra una sola vez al administrador y `debe_cambiar_password = True`; mientras sea así, la API solo permite cambiar la contraseña y cerrar sesión.
- **JWT en cookies:** token de acceso de 5 minutos y token de refresco de 8 horas (jornada escolar), con rotación y lista negra después de rotar. Ambos en cookies `HttpOnly`, `Secure` y `SameSite=Strict`. En producción, la cookie de acceso se llama `__Host-notia_acceso` (Path `/`) y la de refresco `__Secure-notia_refresco` (Path `/api/auth/`). En desarrollo los nombres no llevan prefijo. El JavaScript **nunca** ve los tokens ni los guarda en `localStorage` o `sessionStorage`.
- La firma de los JWT usa una llave propia (`JWT_SIGNING_KEY`), distinta de `SECRET_KEY`. Los tokens llevan el claim `ver` con `version_sesion`; si no coincide con la base de datos, se rechazan. Cambiar o restablecer la contraseña, desactivar la cuenta o reiniciar el 2FA incrementa `version_sesion`, lo que cierra todas las sesiones.
- **CSRF:** como los tokens viajan en cookies, la clase de autenticación propia que lee la cookie de acceso también exige el token CSRF de Django (cookie `csrftoken` legible y cabecera `X-CSRFToken`) en todos los métodos que modifican datos. `GET /api/auth/csrf` entrega la cookie.
- **Límite de intentos:** 5 intentos fallidos seguidos bloquean la cuenta por 15 minutos (`bloqueado_hasta`); el administrador puede desbloquearla antes. Además, el endpoint de login tiene un límite por IP de 10 peticiones por minuto (throttling de DRF con caché en base de datos, que funciona con varios workers).
- **Sin enumeración de usuarios ni oráculo del bloqueo:** el mismo código (401 `credenciales_invalidas`), el mismo mensaje ("Correo o contraseña incorrectos, o la cuenta está bloqueada temporalmente. Intenta de nuevo en unos minutos.") y un tiempo de respuesta similar cuando el usuario no existe, la cuenta está desactivada, la contraseña es incorrecta o la cuenta está bloqueada, **con cualquier contraseña, incluso la correcta**. En todos esos casos se ejecuta el hasher una sola vez; si no hay un hash con que comparar, o la cuenta está bloqueada, se usa un hash ficticio. Durante el bloqueo la contraseña nunca se compara con la real, así que ni la respuesta ni el tiempo pueden revelar un acierto. Por eso el mensaje nombra las dos posibilidades.
- **Por qué no hay un aviso de cuenta bloqueada (cambio del PR 1.3):** la versión anterior respondía 423 "Cuenta bloqueada temporalmente" si la contraseña era correcta durante el bloqueo. Eso convertía el bloqueo en un oráculo: un atacante podía seguir probando contraseñas durante los 15 minutos y reconocer la correcta porque recibía otra respuesta, con lo que el bloqueo no frenaba nada. Además confirmaba que el correo existe. El precio es de usabilidad: quien escribe su contraseña correcta durante el bloqueo no sabe que esa era la correcta, y el mensaje le indica esperar unos minutos. La bitácora sí registra cada intento durante el bloqueo (`LOGIN_FALLIDO` con motivo `cuenta_bloqueada`), y el colegio puede desbloquear la cuenta antes (CU-15).
- **2FA (TOTP) obligatorio para docentes y administradores:** el primer ingreso los lleva a activarlo. El secreto se genera en el servidor y se cifra con Fernet (`MFA_ENCRYPTION_KEY`). El QR se genera como SVG en el servidor. Se entregan 8 códigos de recuperación de un solo uso, guardados con hash. Se rechaza reutilizar un código del mismo intervalo (`mfa_ultimo_paso`). El paso intermedio usa un ticket firmado (`TimestampSigner`, 5 minutos) en una cookie httpOnly, y el endpoint de verificación tiene su propio límite (5 intentos cada 5 minutos).
- **Cuenta de alumno:** no puede iniciar sesión hasta que un administrador registre que el colegio tiene el consentimiento del apoderado (`consentimiento_verificado_en`).
- **Cerrar sesión:** agrega el refresco a la lista negra y borra las cookies.
- Todos los eventos de autenticación se registran en la bitácora.
- **Alcance de la sesión:** además de `ver`, los tokens llevan el claim `alc`: `completa` o `enrolar_mfa`. El permiso por omisión de toda la API es `SesionCompleta`; una sesión restringida solo puede usar los endpoints que lo declaran de forma explícita (`auth/yo` y, desde el PR 1.5, los de enrolamiento). Con la sola contraseña, un docente o administrador nunca recibe una sesión completa, y la autenticación rechaza un token `completa` de alguien del personal que no tenga el 2FA activado. Renovar conserva el alcance.
- **IP del cliente:** la decide una sola función, `apps.core.red.ip_del_cliente`, que usan la bitácora y el límite por IP. Con `PROXIES_DE_CONFIANZA = 0` es `REMOTE_ADDR` y `X-Forwarded-For` se ignora. En producción se toma de `X-Forwarded-For` solo la entrada que agregó el proxy de confianza (contando desde el final tantas entradas como proxies haya); lo que el navegador haya escrito antes no se lee.

### 8.2 Pseudocódigo del login

```
FUNCION login(correo, password, ip):
    aplicar límite por IP (10/min) → 429 si se supera
    GENERICO = 401 "Correo o contraseña incorrectos, o la cuenta está bloqueada temporalmente. Intenta de nuevo en unos minutos."
    u = buscar usuario por correo normalizado
    SI u no existe O no activo:
        verificar password contra HASH_FICTICIO   # iguala el tiempo
        auditar(LOGIN_FALLIDO, actor=NULO, detalle={motivo:"credenciales"})
        ERROR GENERICO
    SI u.bloqueado_hasta > ahora:
        verificar password contra HASH_FICTICIO   # nunca contra u.password: sin oráculo
        auditar(LOGIN_FALLIDO, objeto=u, detalle={motivo:"cuenta_bloqueada"})
        ERROR GENERICO                             # igual con la contraseña correcta o no
    SI NO check_password(password, u.password):
        EN UNA TRANSACCIÓN, con la fila de u bloqueada (SELECT … FOR UPDATE):
            releer intentos_fallidos y bloqueado_hasta desde la base
            SI otra petición ya la bloqueó: auditar(LOGIN_FALLIDO, motivo:"cuenta_bloqueada")
            SINO:
                intentos = intentos_fallidos + 1; auditar(LOGIN_FALLIDO, objeto=u)
                SI intentos >= 5:
                    bloqueado_hasta = ahora + 15 min; intentos_fallidos = 0
                    auditar(CUENTA_BLOQUEADA, objeto=u)
                SINO: intentos_fallidos = intentos
        ERROR GENERICO                             # después de confirmar la transacción
    SI u.rol == ALUMNO Y u.consentimiento_verificado_en es NULO:
        auditar(LOGIN_FALLIDO, actor=u, detalle={motivo:"sin_consentimiento"})
        ERROR 403 "Tu cuenta aún no está habilitada. Consulta en el colegio."
    u.intentos_fallidos = 0 (salvo que otra petición la acabe de bloquear)
    SI u.rol en (DOCENTE, ADMIN):
        SI u.mfa_habilitado: emitir cookie ticket_mfa; RETORNAR {paso:"mfa"}
        SINO: emitir sesión restringida a enrolar 2FA; RETORNAR {paso:"enrolar_mfa"}
    emitir_cookies_jwt(u); auditar(LOGIN_OK)
    RETORNAR {paso:"listo", debe_cambiar_password: u.debe_cambiar_password}
```

---

## 9. Corrección con función almacenada

Crea, en una migración con `RunSQL` (con su reversa), la función PostgreSQL `fn_calcular_resultado(p_intento uuid)` que devuelve `puntaje_obtenido`, `puntaje_total`, `porcentaje` y `nota`:

- Suma el puntaje de las preguntas no anuladas y el de las respondidas con la alternativa correcta.
- Usa `exigencia`, `nota_minima` y `nota_maxima` de la evaluación. Con exigencia `e` (por ejemplo 0,6) y logro `p`:
  - si `p < e`: `nota = nota_minima + (4 − nota_minima) × p / e`
  - si `p ≥ e`: `nota = 4 + (nota_maxima − 4) × (p − e) / (1 − e)`
  - redondeada a un decimal (con 60%, el 60% de logro es un 4,0).
- Es `STABLE`, usa `SET search_path` explícito y no tiene SQL dinámico.

Django la llama con un cursor parametrizado. Escribe una implementación de referencia en Python solo para las pruebas y compara ambas en varios casos (0%, 59%, 60%, 100% y preguntas anuladas). Cuando el docente anula una pregunta o corrige la alternativa correcta después de rendida (CU-13), se recalculan todos los resultados de esa evaluación y se registra en la bitácora.

---

## 10. Autorización

- Clases de permiso de DRF por rol: `EsAlumno`, `EsDocente`, `EsAdmin`, y `SesionCompleta` (sin cambio de contraseña ni enrolamiento de 2FA pendientes).
- **Permiso por objeto en todas las consultas:** el alumno solo ve sus asignaciones, intentos y resultados publicados; el docente solo ve los cursos en que tiene `CursoDocente` y sus evaluaciones; el administrador no rinde pruebas ni ve respuestas de alumnos. Filtra siempre el queryset por el usuario (nunca `Model.objects.get(pk=...)` sin filtrar). Un recurso ajeno responde 404, no 403, para no confirmar que existe.
- Los accesos denegados se registran en la bitácora (ACCESO_DENEGADO) con límite de frecuencia para no inundarla.
- Debe haber pruebas de acceso horizontal (alumno A contra recursos del alumno B, docente A contra el curso del docente B) y vertical (alumno contra endpoints de docente y admin).

### 10.1 Panel docente (PR 3.4 a 3.6)

Lo que las secciones 7, 10, 11 y 12.6 dejan abierto se resolvió así en el panel docente reducido (las evaluaciones siguen viniendo de `cargar_demo`; el editor, PR 3.1 a 3.3, queda fuera de este alcance):

- **Qué ve un docente.** Las evaluaciones de los cursos en que tiene un `CursoDocente` **con la misma asignatura** de la evaluación (`evaluaciones_del_docente` en `apps/academico/vistas_docente.py`). Un docente de Historia del mismo curso no ve ni cambia la prueba de Ciencias: las notas de una asignatura las decide quien la hace. Alumnos, intentos, preguntas y resultados se alcanzan siempre a través de una evaluación suya. Lo ajeno responde 404 igual que lo inexistente y, si existe, queda como `ACCESO_DENEGADO`; un alumno o un administrador recibe 403 en todo el panel.
- **2FA.** Todo el panel exige `SesionCompleta` y `EsDocente`. Un docente solo tiene una sesión completa después de verificar su segundo factor (sección 8.1).
- **Identificadores.** `Resultado` y `AsignacionPrueba` tienen un identificador entero, que la API no expone (sección 6). Por eso "sin nota" va en `docente/evaluaciones/{id}/alumnos/{alumno}/sin-nota` y no en `resultados/{id}/sin-nota`, y las asignaciones se identifican por el UUID del alumno.
- **Portada y alertas.** La portada (`GET docente/cursos`) trae, por evaluación, alumnos asignados, intentos terminados y en curso, alertas sin revisar y avisos pendientes. Las alertas se piden por evaluación (`GET docente/evaluaciones/{id}/alertas`) en vez de en una lista global. Son **alertas** los eventos que muestran que el alumno dejó la prueba o intentó copiar (`TIPOS_DE_ALERTA` en `apps/integridad/models.py`); volver a la pestaña, recuperar el foco o reconectarse completan el relato y se ven en el detalle del intento, pero no cuentan. El docente marca las alertas de un intento como revisadas (`POST docente/intentos/{id}/revisar`, campo `revisado`).
- **Modalidad.** El `PUT` recibe solo alumno y modalidad (hasta 60 por envío, todo o nada) y rechaza cualquier otro campo, como `motivo`. Se puede asignar a un alumno matriculado que aún no tenía la prueba. Un alumno que ya empezó no cambia de modalidad (409): su intento copió la modalidad al iniciar. El `PUT` bloquea la evaluación y las asignaciones afectadas, que el "Empezar" del alumno también bloquea. Cambiar la modalidad de un alumno deja atendido su aviso "Necesito otra modalidad". En una evaluación CERRADA no se cambia nada.
- **Reapertura (regla 9).** Solo un intento terminado (FINALIZADO o EXPIRADO), solo con la evaluación PUBLICADA y **dentro de su ventana**: fuera de ella, la regla 10 lo cerraría de nuevo en la siguiente petición. Extender la ventana corresponde al editor, fuera de este alcance. Las preguntas elegidas (solo no respondidas) vuelven como NO_VISTA con el tiempo completo; el intento vuelve a la ronda 1 y lo respondido no se toca. El resultado no se borra: se recalcula cuando el intento vuelve a terminar y, si estaba publicado, sigue publicado con la nota nueva. La bitácora guarda los números de pregunta reabiertos.
- **Anular y corregir (sección 9).** Solo en evaluaciones PUBLICADAS o CERRADAS; en BORRADOR se cambian en el editor (409). Anular se puede deshacer (`{anulada: false}`) y debe quedar al menos una pregunta válida. Corregir desmarca la correcta anterior y marca la nueva en la misma transacción (la base admite una sola correcta). Ambos recalculan con `fn_calcular_resultado` los resultados de todos los intentos terminados (`recalcular_evaluacion`) **sin cambiar su estado**: una nota publicada sigue publicada y el alumno ve la corregida; una marcada "sin nota" sigue así. Los intentos en curso se califican al terminar, ya con la corrección. Correcciones, anulaciones y publicaciones de una misma evaluación se ordenan bloqueando su fila.
- **Sin nota.** Acción nueva de la bitácora, `RESULTADO_SIN_NOTA`, que también registra cuando se quita. Se puede marcar a quien no rindió (el resultado se crea en ese momento) y a quien rindió, pero no una nota ya publicada ni un intento en curso (409). Al quitarla, el resultado vuelve a CALCULADO si tiene intento y cálculo, o a PENDIENTE si no.
- **Publicar notas.** Publica los resultados CALCULADO de intentos terminados. Quedan fuera los PENDIENTE (nunca hay nota automática), los SIN_NOTA y los de intentos en curso, por ejemplo uno reabierto; se puede volver a publicar cuando terminen. Antes de publicar, y al abrir los resultados o exportarlos, se cierran los intentos con la ventana vencida (`cerrar_vencidos`, regla 10).
- **Resultados.** El promedio, el logro por pregunta y cuántos alumnos eligieron cada alternativa los calcula el servidor; el navegador no calcula notas. El promedio considera solo notas CALCULADAS o PUBLICADAS, y las estadísticas por pregunta solo intentos terminados.
- **CSV (sección 12.6).** `apps/resultados/exportacion.py`: separador `;`, coma decimal y UTF-8 con BOM, para abrirlo directo en una planilla con configuración de Chile. Columnas: apellidos, nombres, correo institucional, modalidad, intento, estado del resultado, puntaje, total, porcentaje y nota. Lleva el correo porque es con lo que el colegio identifica a cada alumno en sus planillas, y no lleva respuestas ni eventos. Cada celda que empieza con `=`, `+`, `-`, `@`, tabulador o retorno de carro se prefija con `'`, y el nombre del archivo es solo ASCII. La descarga queda como `DATOS_EXPORTADOS`.
- **Carrera aceptada.** Si un alumno termina su intento justo mientras el docente corrige una pregunta, y el cálculo del alumno ocurre antes de que se confirme la corrección, ese resultado puede quedar con la clave anterior. Se corrige solo al volver a anular o corregir, o al reabrir. Bloquear todos los intentos de la evaluación en cada corrección haría esperar a todo el curso por un caso muy improbable.

### 10.2 Revisión de la prueba para el alumno (AB#76)

- **Opción del docente.** `Evaluacion.revision_permitida`, desactivada por defecto. Solo la cambia un docente de la evaluación con `POST docente/evaluaciones/{id}/revision` (`{permitida}`, cualquier otro campo se rechaza; otro docente recibe 404). Cada cambio queda en la bitácora como `REVISION_PERMITIDA` con `{permitida}`; repetir el mismo valor no registra nada. En la pantalla está en `/docente/resultados`, junto a "Publicar notas", como casilla "Permitir que los alumnos revisen su prueba".
- **Condiciones, todas en el servidor** (`apps/resultados/revision.py`, `revision_disponible`): la nota del alumno en esa evaluación está publicada; la ventana cerró para todos (la hora del servidor pasó `fin` y ningún intento sigue en curso: los abandonados se cierran antes con la regla 10, y una reapertura solo se puede hacer dentro de la ventana, así que no quedan reaperturas pendientes); el docente permitió la revisión; y el intento del resultado es del mismo alumno.
- **API del alumno.** `GET alumno/resultados` trae `revision_disponible` por nota, y la pantalla "Mis notas" muestra "Ver revisión" solo si es verdadero. `GET alumno/evaluaciones/{id}/revision` responde 404 genérico si falta cualquier condición, sin decir cuál; si la evaluación no es del alumno, además queda `ACCESO_DENEGADO`.
- **Qué muestra** (`/alumno/revision?e=<id>`), por pregunta y en el orden en que el alumno la rindió: el texto (también en NotIA, porque la prueba ya terminó), las alternativas con la letra que vio, la que marcó o "Sin respuesta", la correcta, el resultado con palabras ("Correcta", "Incorrecta", "Sin respuesta", "Anulada") y no solo con color, el puntaje obtenido y si la pregunta fue anulada o corregida. Que fue corregida se lee de la bitácora (`CORRECCION_MODIFICADA`). El puntaje lo decide el servidor con la misma regla que `fn_calcular_resultado`. Sin `{@html}`.

---

## 11. API

Prefijo `/api/`. JSON con nombres en `snake_case`. Errores con forma `{"codigo": "...", "mensaje": "..."}` en español, sin trazas. Paginación en los listados.

| Método y ruta | Rol | Uso |
|---|---|---|
| GET `auth/csrf` | público | entrega la cookie CSRF |
| POST `auth/login` | público | CU-01 |
| POST `auth/mfa/verificar` | ticket MFA | CU-02 (TOTP o código de recuperación) |
| POST `auth/mfa/enrolar` y `auth/mfa/confirmar` | docente, admin | activar 2FA (QR SVG y códigos de recuperación) |
| POST `auth/refresh` | cookie de refresco | rota los tokens |
| POST `auth/logout` | autenticado | CU-03 |
| POST `auth/cambiar-password` | autenticado | CU-04 |
| GET `auth/yo` | autenticado | nombre, rol y pendientes (sin datos sensibles) |
| GET `alumno/evaluaciones` | alumno | pruebas asignadas y su estado |
| GET `alumno/voces` y `alumno/voces/{voz}/muestra` | alumno | voces y audio de muestra |
| POST `alumno/evaluaciones/{id}/iniciar` | alumno | crea el intento (con la voz elegida) |
| GET `alumno/intentos/{id}/actual` | alumno | pregunta actual (sección 7.2) |
| POST `alumno/intentos/{id}/responder` | alumno | `{ref, alternativa_id}` |
| POST `alumno/intentos/{id}/pasar` | alumno | `{ref}` |
| PATCH `alumno/intentos/{id}/voz` | alumno | cambiar voz |
| POST `alumno/intentos/{id}/eventos` | alumno | lote de eventos de integridad (máx. 20 por envío, 60 por minuto) |
| POST `alumno/respuestas/{ref}/repeticion` | alumno | contar repetición de audio |
| GET `alumno/respuestas/{ref}/audio` y `/imagen` | alumno | archivo de la pregunta actual |
| POST `alumno/solicitudes` | alumno | CU-08 (tipo fijo, sin texto) |
| GET `alumno/resultados` | alumno | notas publicadas, cada una con `revision_disponible` (AB#76) |
| GET `alumno/evaluaciones/{id}/revision` | alumno | revisión de su prueba; 404 si no se cumplen las condiciones (sección 10.2) |
| CRUD `docente/evaluaciones`, `.../preguntas`, `.../alternativas` | docente | CU-09 (solo en BORRADOR) |
| POST `docente/preguntas/{id}/imagen` | docente | subir imagen (sección 12.4) |
| POST `docente/evaluaciones/{id}/publicar`, `/version`, `/cerrar` | docente | CU-10 y CU-09 |
| GET `docente/preguntas/{id}/audio?voz=` | docente | escuchar antes de publicar |
| GET `docente/cursos` | docente | portada: cursos, evaluaciones y lo que necesita atención (PR 3.4, sección 10.1) |
| GET y PUT `docente/evaluaciones/{id}/asignaciones` | docente | CU-11 (lista de alumnos del curso y modalidad) |
| GET `docente/evaluaciones/{id}/alertas` | docente | CU-12 (alertas por intento y avisos pendientes; reemplaza a `docente/alertas` y `docente/alertas/resumen`, sección 10.1) |
| GET `docente/intentos/{id}`, POST `.../revisar` y POST `.../reabrir` | docente | CU-12 y CU-14 |
| GET `docente/evaluaciones/{id}/resultados` | docente | CU-13 (por alumno y por pregunta) |
| POST `docente/preguntas/{id}/anular` y `/corregir` | docente | CU-13 |
| POST `docente/evaluaciones/{id}/publicar-notas` y `docente/evaluaciones/{id}/alumnos/{alumno}/sin-nota` | docente | CU-13 (sección 10.1) |
| GET `docente/evaluaciones/{id}/resultados.csv` | docente | exportación (sección 12.6) |
| POST `docente/evaluaciones/{id}/revision` | docente | `{permitida}`: permite o retira la revisión del alumno (sección 10.2) |
| CRUD `admin/usuarios`, `admin/cursos`, `admin/matriculas`, `admin/curso-docentes` | admin | CU-15 |
| POST `admin/usuarios/{id}/consentimiento`, `/desbloquear`, `/restablecer-password`, `/reiniciar-mfa`, `/desactivar` | admin | CU-15 |
| POST `admin/usuarios/importar` | admin | carga de alumnos por CSV validado |
| GET `admin/bitacora` | admin | CU-16 con filtros por fecha, acción y actor |
| GET `admin/alumnos/{id}/exportar` y POST `/anonimizar` | admin | CU-17 |
| POST `admin/privacidad/purgar-eventos` | admin | borra eventos de integridad vencidos |

---

## 12. Seguridad transversal

### 12.1 Configuración y secretos
- Configuración por variables de entorno leídas en `settings/base.py` con una función propia que falla si falta una variable obligatoria en producción. En `settings` solo quedan valores no sensibles. El archivo local es `backend/.env` y está en `.gitignore`; `backend/.env.example` lista los nombres sin valores reales. Deja un comando (`python manage.py generar_llaves`) que imprima en la terminal valores aleatorios seguros para `DJANGO_SECRET_KEY`, `JWT_SIGNING_KEY` y `MFA_ENCRYPTION_KEY`, sin escribirlos en ningún archivo.
- Variables de la aplicación: `DJANGO_SECRET_KEY`, `JWT_SIGNING_KEY`, `MFA_ENCRYPTION_KEY`, `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_SSLMODE`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, `DOMINIO_INSTITUCIONAL`, `AZURE_SPEECH_KEY`, `AZURE_SPEECH_REGION`, `VOCES_DISPONIBLES`, `AZURE_STORAGE_ACCOUNT_NAME`, `AZURE_STORAGE_CONTAINER`, `PROVEEDOR_VOZ` (`azure` o `prueba`), `PROXIES_DE_CONFIANZA`, `PASSWORD_LARGO_MINIMO_ALUMNO` y `PASSWORD_LARGO_MINIMO_PERSONAL`.
- Variables solo de Azure (PR 5.2): `DB_OWNER_USER` y `DB_OWNER_PASSWORD` (credenciales de `notia_owner`, que solo usa `backend/arranque.sh` para migrar y luego borra del entorno), `CSP_ARCHIVO_HASHES` y `FRONTEND_DIST` (las fija `arranque.sh` con las rutas del paquete desplegado).
- `PROXIES_DE_CONFIANZA` (entero de 0 a 5) indica cuántos proxies propios hay delante de Django; por omisión es 0 en desarrollo y 1 en producción (Azure App Service). `PASSWORD_LARGO_MINIMO_ALUMNO` (10) y `PASSWORD_LARGO_MINIMO_PERSONAL` (12) permiten exigir contraseñas más largas, nunca más cortas.
- **Obligatorias en producción** (si falta alguna o viene vacía, el arranque se detiene con un error que nombra la variable, nunca su valor): `DJANGO_SECRET_KEY`, `JWT_SIGNING_KEY`, `MFA_ENCRYPTION_KEY`, `ALLOWED_HOSTS`, `DB_HOST`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `AZURE_STORAGE_ACCOUNT_NAME` y `AZURE_STORAGE_CONTAINER`. `AZURE_SPEECH_KEY` y `AZURE_SPEECH_REGION` son obligatorias solo cuando `PROVEEDOR_VOZ` es `azure`. Las demás son opcionales y tienen un valor por omisión no sensible (`DB_PORT` 5432, `DOMINIO_INSTITUCIONAL` `aulaconecta.cl`, `PROVEEDOR_VOZ` `prueba`, `VOCES_DISPONIBLES` con las dos voces es-CL, `CSRF_TRUSTED_ORIGINS` vacía).
- Además, en producción las tres llaves deben ser distintas entre sí, `DJANGO_SECRET_KEY` y `JWT_SIGNING_KEY` deben tener al menos 50 caracteres, `MFA_ENCRYPTION_KEY` debe tener formato Fernet y `DB_SSLMODE` solo admite `require` (valor por omisión), `verify-ca` o `verify-full`.
- Se considera producción toda configuración que no sea `config.settings.dev` ni `config.settings.test`. Solo en esas dos se carga `backend/.env` y se aceptan valores por omisión; si falta una llave, se genera una temporal que dura lo que el proceso.
- Variables solo para el entorno local, que no existen en producción:
  - `DB_OWNER_PASSWORD`: contraseña del rol `notia_owner`. La usan `backend/db/roles.sql` al crear el rol y Django cuando se migra con `DB_ROL=owner`. Debe ser distinta de `DB_PASSWORD`.
  - `POSTGRES_PASSWORD`: contraseña del superusuario `postgres` del contenedor de desarrollo. Ninguna configuración de Django la lee. Solo la usa `backend/conftest.py` para crear y borrar la base de pruebas (sección 15).
  - `DB_ROL` (`app` u `owner`; por omisión `app`): solo la lee `config.settings.dev`. Con `owner`, la conexión usa `notia_owner` y `DB_OWNER_PASSWORD`, para ejecutar las migraciones (`$env:DB_ROL = 'owner'; python manage.py migrate`). No va en `backend/.env`: se define en la terminal para ese comando. En producción las migraciones reciben las credenciales de `notia_owner` directamente en `DB_USER` y `DB_PASSWORD`.
- El contenedor local de PostgreSQL se levanta con `docker compose --env-file backend/.env up -d` y recibe por interpolación solo `POSTGRES_PASSWORD`, `DB_OWNER_PASSWORD`, `DB_PASSWORD`, `DB_NAME` y `DB_PORT`; las llaves de Django no entran al contenedor.
- En Azure, los secretos viven en Key Vault y App Service los lee mediante referencias de Key Vault con identidad administrada. Blob Storage se accede con identidad administrada (`DefaultAzureCredential`), sin cadenas de conexión.
- `python manage.py check --deploy --settings=config.settings.prod` debe terminar sin advertencias.

### 12.2 Cabeceras y CSP
- Middleware propio que agrega a todas las respuestas: `Content-Security-Policy` estricta (`default-src 'self'; script-src 'self' <hashes>; style-src 'self' <hashes>; img-src 'self' blob: data:; media-src 'self' blob:; connect-src 'self'; font-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'`), `Strict-Transport-Security` (producción), `X-Content-Type-Options: nosniff`, `Referrer-Policy: same-origin`, `Permissions-Policy` (cámara, micrófono, geolocalización y pago desactivados), `Cross-Origin-Opener-Policy: same-origin`, `Cross-Origin-Resource-Policy: same-origin`. Las respuestas de `/api/` llevan `Cache-Control: no-store`.
- **Sin `'unsafe-inline'` ni `'unsafe-eval'`.** Astro inserta scripts en línea para hidratar las islas. Revisa si la versión instalada de Astro trae soporte de CSP con hashes y úsalo; si no, escribe `frontend/scripts/hash-csp.mjs`, que después del build recorra el HTML de `dist`, calcule el SHA-256 de cada script y estilo en línea y genere `csp-hashes.json`, que el middleware de Django lee al arrancar. Comprueba en el navegador que no haya errores de CSP.

### 12.3 Validación de entradas
- Todo se valida en el servidor con serializadores de DRF: tipos, largos máximos, rangos, listas permitidas (enum) y rechazo de campos desconocidos. La validación del frontend es solo para comodidad.
- Solo ORM de Django, sin SQL armado con cadenas. La única llamada SQL directa es a la función de corrección, con parámetros.
- Svelte escapa por defecto: **prohibido** usar `{@html}`. Ningún texto de usuario se inserta como HTML.

### 12.4 Imágenes de preguntas
- Solo JPEG, PNG y WebP, de hasta 2 MB y 4.096 × 4.096 px. Se detecta el tipo por el contenido (Pillow), no por la extensión ni por el `Content-Type`. Se fija `Image.MAX_IMAGE_PIXELS` contra bombas de descompresión.
- La imagen se abre, se verifica, se **reconvierte** a WebP con un ancho máximo de 1.280 px y se descartan todos los metadatos (EXIF, GPS). Se guarda con un nombre aleatorio (UUID) en el almacenamiento privado. El archivo original nunca se guarda.
- Pruebas: archivo con extensión falsa, archivo políglota, imagen enorme, imagen con EXIF (debe salir sin EXIF) y archivo vacío.

### 12.5 Voz (Azure AI Speech)
- Interfaz `ProveedorVoz` con dos implementaciones: `ProveedorAzure` (REST con `httpx`, formato `audio-24khz-48kbitrate-mono-mp3`) y `ProveedorPrueba` (genera un MP3 o WAV corto sintético, sin red, para pruebas y desarrollo sin llave).
- El texto se inserta en SSML **escapado como XML** (`xml.sax.saxutils.escape`), para evitar inyección de SSML. Prueba con un texto que contenga `<`, `&` y `"`.
- Llamada con tiempo de espera (10 s), hasta 2 reintentos con espera creciente, verificación de que la respuesta sea `audio/mpeg` y de un tamaño máximo. Nunca se registra la llave.
- Al publicar, se generan los audios de todas las preguntas para todas las voces en paralelo (`ThreadPoolExecutor` con un máximo de 6 hilos), reutilizando los que ya tienen el mismo `hash_contenido`. Si falla alguno, la publicación no se completa, se informa qué faltó y se puede reintentar.

### 12.6 Exportación CSV
- Las celdas que empiezan con `=`, `+`, `-`, `@`, tabulador o retorno de carro se prefijan con `'` (inyección de fórmulas). Prueba incluida.

### 12.7 Límites de tasa
- Login 10/min por IP; verificación de 2FA 5 cada 5 min por ticket; eventos de integridad 60/min por intento; resto de la API 300/min por usuario. Caché en base de datos (`DatabaseCache`), para que el límite sea común a todos los workers sin agregar Redis.

### 12.8 Errores y registros
- `DEBUG = False` fuera de desarrollo. Manejador de excepciones propio de DRF que responde mensajes genéricos y registra el detalle solo en el servidor.
- Logging estructurado (JSON) a la salida estándar, sin contraseñas, tokens, cookies ni respuestas de alumnos (filtro propio que enmascara esos campos).

### 12.9 Base de datos con privilegios mínimos
- `backend/db/roles.sql` crea dos roles: `notia_owner` (dueño del esquema; se usa solo para migraciones) y `notia_app` (el que usa la aplicación: SELECT, INSERT, UPDATE y DELETE en las tablas de la app; **solo** SELECT e INSERT en `auditoria_registroauditoria`; EXECUTE en `fn_calcular_resultado`; sin permisos para crear objetos).
- Los permisos dentro de la base (esquema, tablas, secuencias, funciones y bitácora) están en `backend/db/permisos/base_de_datos.sql`, en SQL puro. `roles.sql` lo incluye con `\ir`, y la base de pruebas recibe ese mismo archivo, de modo que las pruebas verifican los permisos reales y no una copia.
- `docker-compose.yml` ejecuta este script al crear la base local; las contraseñas de los roles llegan por variables de entorno (`DB_OWNER_PASSWORD` y `DB_PASSWORD`), nunca escritas en el script. En producción, la conexión exige TLS (`sslmode=require`).
- Un comando `python manage.py purgar_bitacora --antes-de AAAA-MM-DD` borra registros antiguos de la bitácora y solo funciona con las credenciales de `notia_owner` (lo ejecuta una persona, no un job).

---

## 13. Privacidad (Ley 21.719)

- **Minimización:** solo se guardan correo institucional, nombres, apellidos, rol, cursos y lo necesario para la prueba. No se guarda RUT, fecha de nacimiento, datos de salud ni el motivo de una modalidad, **aunque exista consentimiento**: el motivo lo conoce el colegio fuera del sistema. Las solicitudes del alumno no tienen texto libre.
- **Consentimiento:** como hay alumnos de básica y media, ninguna cuenta de alumno se activa sin que el administrador registre que el colegio tiene el consentimiento del apoderado (quién y cuándo, en la bitácora). El documento firmado lo custodia el colegio, no el sistema.
- **Finalidad y transparencia:** pantalla de aviso de privacidad (`/privacidad`) en lenguaje simple, para alumnos y apoderados, que explique qué se registra durante la prueba (eventos de salida de pantalla, por ejemplo) y para qué.
- **Derechos:** el administrador puede exportar en JSON todos los datos de un alumno y anonimizarlo (reemplaza nombres y correo por un identificador aleatorio y desactiva la cuenta, conservando los resultados sin identificar).
- **Retención:** los eventos de integridad se borran 12 meses después de cerrada la evaluación (botón del administrador) y la bitácora se conserva 24 meses (comando manual de la sección 12.9). Los plazos son configurables.
- **Incidentes:** `SECURITY.md` describe cómo reportar vulnerabilidades y el procedimiento ante una brecha de datos personales (contención, evaluación, aviso a la autoridad y a los afectados sin dilación indebida).
- Documenta todo esto en `docs/PRIVACIDAD.md`, con una tabla de tratamientos (dato, finalidad, base, retención, quién accede).

---

## 14. Frontend

### 14.1 Rutas (Astro estático; los datos se cargan desde las islas)
- `/ingresar` (login y segundo paso 2FA), `/cambiar-clave`, `/seguridad/2fa` (enrolamiento), `/privacidad`.
- Alumno: `/alumno/` (mis pruebas), `/alumno/preparar?e=<id>` (instrucciones, reglas, elegir voz con muestras, botón empezar), `/alumno/prueba?i=<id>` (pantalla de prueba), `/alumno/fin?i=<id>`, `/alumno/resultados`.
- Docente: `/docente/` (cursos y alertas), `/docente/evaluaciones?c=<id>`, `/docente/evaluacion?e=<id>` (editor), `/docente/asignar?e=<id>`, `/docente/alertas?e=<id>`, `/docente/resultados?e=<id>`, `/docente/intento?i=<id>`. Desde el PR 3.4 al 3.6 existen todas menos las del editor (`/docente/evaluaciones` y `/docente/evaluacion`). El docente llega a `/docente/` después de su segundo factor (`lib/sesion.ts`). Las acciones que cambian notas (corregir, anular, sin nota, publicar) y la reapertura piden una confirmación en la misma página. Las páginas nuevas no necesitaron cambios en `scripts/hash-csp.mjs`, que ya recorre todo `dist`.
- Administración (no usar `/admin`): `/gestion/usuarios`, `/gestion/cursos`, `/gestion/bitacora`, `/gestion/privacidad`.
- Como el sitio es estático, los parámetros van en la query string. Cada página consulta `GET /api/auth/yo` y redirige a `/ingresar` si no hay sesión. Esto es solo comodidad: la seguridad real está en la API.

### 14.2 `src/lib/api.ts`
- `fetch` con `credentials: 'same-origin'`, cabecera `X-CSRFToken` en métodos que modifican, reintento único tras `POST /api/auth/refresh` cuando la API responde que el token expiró, y manejo uniforme de errores en español.
- Nada se guarda en `localStorage` salvo preferencias visuales sin datos personales (por ejemplo, tamaño de letra).

### 14.3 Pantalla de prueba (la más importante)
- Una pregunta a la vez: reproductor de audio con botón grande de "Escuchar de nuevo", visualización animada mientras suena, alternativas grandes con letra (A, B, C…) y selección con teclado (teclas 1 a 6 o A a F, con confirmación), botón "Pasar" y botón "Responder".
- **Temporizador visible** con número y barra o anillo que se vacía; no depende solo del color. Cuenta hacia atrás localmente desde `restante_ms` y se resincroniza con el servidor en cada acción y cada 10 segundos. Si el servidor dice que se acabó, manda el servidor.
- Audio: se descarga como blob con `fetch` y se reproduce con un `objectURL` que se revoca al cambiar de pregunta.
- **Marca de agua** en mosaico diagonal con el nombre del alumno y la hora, con baja opacidad, sobre toda la pantalla, sin bloquear clics (`pointer-events: none`).
- Se pide pantalla completa al empezar (con el clic del alumno). `src/lib/integridad.ts` escucha `visibilitychange`, `blur`/`focus`, `fullscreenchange`, `copy`, `cut`, `paste`, `contextmenu` y la tecla `PrintScreen`; agrupa los eventos y los envía al servidor (al ocultarse o cerrarse la página, de inmediato con `fetch` y `keepalive: true`, que sí lleva la cabecera `X-CSRFToken`; ver 7.5). Se bloquean la selección de texto y el menú contextual dentro de la prueba, pero solo como disuasión.
- Si se pierde la conexión, se muestra un aviso y se reintenta; al volver, se pide `actual` y se continúa.
- Botones "Ninguna voz me acomoda" y "Necesito otra modalidad" (CU-08) en la pantalla de preparación.

### 14.4 Dirección de diseño
- Crea una identidad visual propia, memorable y coherente con la idea de **escuchar**: por ejemplo, una estética de radio o estudio de sonido escolar, con ondas de audio, un temporizador expresivo y una paleta con carácter. La propuesta concreta es tuya; preséntamela (paleta, tipografías y un boceto de la pantalla de prueba) antes de construir todas las pantallas.
- La pantalla de prueba debe ser tranquila y sin distracciones; los paneles de docente y gestión, claros y eficientes. Debe servir tanto para niños de básica como para alumnos de media.
- Accesibilidad WCAG 2.2 AA: contraste suficiente, foco visible, navegación completa con teclado, etiquetas ARIA, anuncios con `aria-live` moderados (no cada segundo) y respeto de `prefers-reduced-motion`.
- Pensado para escritorio (1.366 × 768 o más); no es obligatorio en celulares, pero no debe romperse.
- **Logo, panel y frase (AB#75, 10-12-2026).** El logo es la línea de pulso dentro del cuadrado redondeado (`components/base/Marca.svelte`, el mismo de antes del PR #29, recuperado del historial). Con la propiedad `animada`, la línea se dibuja de izquierda a derecha una sola vez al cargar (`stroke-dasharray` y `stroke-dashoffset` con `pathLength="1"`, 0,8 s). Las barras del panel de ingreso (`layouts/Acceso.astro`) se mueven como un ecualizador: una onda suave las recorre de izquierda a derecha en un ciclo de 3,6 s (`scaleY` desde abajo con retraso escalonado), y la naranja sigue el mismo ritmo en un rango más alto, así que siempre es la más alta. Todo es CSS, sin JavaScript ni atributos `style` (por la CSP), y se apaga con `prefers-reduced-motion`. En la pantalla de rendición (`/alumno/prueba`) no hay logo animado ni ecualizador (`test_el_logo_no_se_anima_en_la_pantalla_de_rendicion`). La frase del ingreso es "Tu nota, sin IA", y los textos visibles, incluida la marca de agua de la prueba ("Nombre, hora"), no usan el punto medio como separador.

---

### 14.5 Precisiones de la implementación (PR 2.6)

Lo que la sección 14.3 deja abierto se resolvió así, en `frontend/src/components/alumno/` y `frontend/src/lib/`:

- **Entrar a la prueba.** "Empezar la prueba" (en `/alumno/preparar`) solo crea el intento. La primera pregunta, y con ella su tiempo, se presenta al pulsar "Entrar a la prueba" en `/alumno/prueba`: ese clic pide la pantalla completa y permite reproducir el audio sin otro clic. Al recargar o volver, aparece la misma pantalla de entrada; el tiempo de la pregunta en curso siguió corriendo en el servidor.
- **Audio.** Se descarga como Blob y suena solo al presentarse la pregunta. "Escuchar de nuevo" lo repite desde el comienzo y solo esas repeticiones se informan a `repeticion` (la primera vez no cuenta). Al cambiar de pregunta o de voz se revoca el objectURL anterior.
- **Teclado.** Las alternativas son botones de opción nativos (flechas, Tab y Espacio funcionan como siempre). Las teclas 1 a 6 o A a F eligen una desde cualquier parte de la pantalla y le pasan el foco; Enter confirma la elegida. Sobre un botón, Enter pulsa ese botón y no responde.
- **Temporizador.** Reloj monótono (`performance.now`), no la hora del sistema. Se resincroniza con cada respuesta del servidor y cada 10 segundos (`actual`), y al llegar a cero en el navegador pide `actual` en vez de decidir. Se marca urgente, con el texto "Últimos segundos", en los últimos 10 segundos o en el último tercio si la pregunta es más corta (una de 10 segundos no es urgente entera). El lector de pantalla oye el tiempo al llegar la pregunta y al cruzar 1 minuto, 30 y 10 segundos.
- **Eventos de integridad** (`lib/integridad.ts`). Se envían en lotes cada 5 segundos, de a lo más 20, y el navegador se limita a 50 por minuto para quedar bajo los 60 del servidor. Al ocultarse la página o en `pagehide`, lo pendiente sale de inmediato con `keepalive`. Sin conexión, el lote vuelve a la cola; con un 429 se descarta; con la prueba terminada (409 o 404) se deja de escuchar. Al volver la conexión se registra `RECONEXION`. La duración de una ausencia se mide con el reloj monótono y viaja solo como `duracion_ms`.
- **Pantalla completa.** Si el alumno sale, queda registrado y aparece un botón para volver a ella (el navegador solo lo permite con un clic).
- **Marca de agua.** Un SVG con un patrón en diagonal, sin atributos `style` (la CSP no los permite), con el nombre que entrega `auth/yo` y la hora del navegador, que se actualiza cada 30 segundos. Es solo una marca visible: no decide nada.
- **Fin.** `/alumno/fin` muestra solo cuántas preguntas respondió el alumno, igual que `actual` con el intento terminado; la nota se ve en `/alumno/resultados` cuando el docente la publica.
- **Pruebas.** La lógica de `src/lib` (reloj, eventos y formatos) se prueba con Vitest, sin navegador. El flujo completo se prueba con Playwright contra el backend real (`backend/tests/e2e/test_rendicion.py`).

## 15. Pruebas y calidad

- `pytest` con base PostgreSQL real (servicio de Docker en local y en CI) y cobertura mínima del 85% en `cuentas`, `rendicion` y `resultados`, y del 70% en el resto.
- Las pruebas que usan la base se conectan como `notia_app`, igual que la aplicación, para que cualquier permiso de más o de menos se note en las pruebas. `backend/conftest.py` prepara la base `test_<DB_NAME>` repartiendo el trabajo: el superusuario del contenedor (`postgres`, con `POSTGRES_PASSWORD`) solo la crea, le aplica `db/permisos/base_de_datos.sql` y la borra al terminar; `notia_owner` ejecuta las migraciones; `notia_app` ejecuta las pruebas. Ninguna configuración de Django conoce al superusuario. Las pruebas que no usan la base corren aunque PostgreSQL esté apagado.
- En local, `DB_HOST` es `127.0.0.1` y no `localhost`: `docker compose` publica PostgreSQL solo en esa dirección, y en Windows `localhost` intenta primero IPv6 y agrega varios segundos a cada conexión.
- Pruebas obligatorias: todas las mencionadas en las secciones 7 a 12, más el flujo completo de CU-05 con `time-machine` (responder a tiempo, pasar y volver con el tiempo restante, tiempo agotado, desconexión, fin de ventana, reapertura, doble respuesta simultánea), cookies con sus atributos, CSRF exigido, bloqueo y desbloqueo, ausencia de enumeración, 2FA (código válido, repetido y vencido; códigos de recuperación de un solo uso), invalidación de sesiones por `version_sesion` y bitácora sin UPDATE ni DELETE con el rol `notia_app`.
- Frontend: Vitest para `src/lib` (por ejemplo, el reloj local y la agrupación de eventos). Si alcanza el tiempo, una prueba de extremo a extremo con Playwright del flujo de rendición.
- `backend/tests/carga/locustfile.py`: 400 alumnos simulados rindiendo a la vez. Meta: el percentil 95 bajo 3 segundos para `actual`, `responder` y `audio`.
- `docs/TRAZABILIDAD.md`: tabla requisito → caso de uso → prueba automatizada → evidencia, actualizada en cada fase.

### 15.1 Requisitos de seguridad (para la trazabilidad)

| ID | Requisito | Referencia | Verificación |
|---|---|---|---|
| RS-01 | Contraseñas con Argon2id y política de largo por rol | OWASP ASVS 5.0 (autenticación); Top 10 2025 A07 | prueba de hasher y validadores |
| RS-02 | Bloqueo tras 5 fallos y límite por IP | ASVS (autenticación); A07 | prueba de bloqueo y 429 |
| RS-03 | Mensajes de login sin enumeración de usuarios | ASVS (autenticación); A07 | prueba de mensajes y tiempos |
| RS-04 | JWT de corta duración en cookies httpOnly/Secure/SameSite, con rotación y lista negra | ASVS (sesiones); A07 | prueba de atributos y de refresco reutilizado |
| RS-05 | CSRF exigido en métodos que modifican | ASVS (sesiones) | prueba sin cabecera → 403 |
| RS-06 | 2FA TOTP obligatorio para docente y admin, secreto cifrado | ASVS (autenticación); NIST SP 800-63B | pruebas de 2FA |
| RS-07 | Autorización por rol y por objeto en cada endpoint | ASVS (autorización); A01 | pruebas horizontales y verticales |
| RS-08 | Durante la prueba el alumno nunca recibe el texto (en NotIA) ni la respuesta correcta; después, solo si las notas están publicadas, la ventana cerró y el docente permitió la revisión | requisito propio; A01 / A04 | prueba de contenido de la API y pruebas de acceso a la revisión |
| RS-09 | Tiempo controlado solo por el servidor | requisito propio; A06 | pruebas con `time-machine` |
| RS-10 | Validación de entradas en el servidor | ASVS (validación); A05 | pruebas de serializadores |
| RS-11 | Imágenes validadas, reconvertidas y sin metadatos | ASVS (archivos); A05 | pruebas de 12.4 |
| RS-12 | SSML escapado y llamada a terceros con tiempo de espera y validación | ASVS (servicios web); A05 / A08 | prueba de SSML |
| RS-13 | Cabeceras de seguridad y CSP sin `unsafe-inline` | ASVS (configuración); A02 | prueba de cabeceras |
| RS-14 | Secretos fuera del código (variables de entorno y Key Vault) y escaneo de secretos | NIST SSDF PS.1; A02 / A08 | gitleaks en CI |
| RS-15 | Dependencias fijadas con hash y auditadas | NIST SSDF PW.4; A03 | pip-audit y npm audit en CI |
| RS-16 | Bitácora de auditoría de solo inserción | ASVS (registro); A09 | prueba de permisos del rol |
| RS-17 | Minimización de datos y consentimiento de apoderados | Ley 21.719; ISO/IEC 27001 A.5.34 | revisión del modelo y prueba de login sin consentimiento |
| RS-18 | Errores genéricos sin trazas | ASVS (errores); A10 | prueba con error forzado |
| RS-19 | Base de datos con usuario de privilegios mínimos y TLS | ASVS (configuración); CIS PostgreSQL | `roles.sql` y prueba de permisos |
| RS-20 | Exportación CSV protegida contra inyección de fórmulas | ASVS (codificación de salida) | prueba de CSV |

### 15.2 Amenazas STRIDE (resumen)

| STRIDE | Amenaza propia del sistema | Control | RS |
|---|---|---|---|
| S | Un compañero adivina la contraseña de un alumno | Argon2id, bloqueo, límite por IP | 01, 02, 03 |
| S | Robo del token por XSS | cookies httpOnly, CSP estricta, sin `{@html}` | 04, 13 |
| T | El alumno altera el temporizador desde la consola | tiempo solo en el servidor | 09 |
| T | Responder una pregunta cerrada o de otro alumno | validación de propiedad y estado con bloqueo de fila | 07, 09 |
| R | Un docente niega haber cambiado una corrección | bitácora de solo inserción | 16 |
| I | El texto de la pregunta viaja a la API y se pega en una IA | serializador del alumno sin texto y prueba automática; la revisión solo con la ventana cerrada para todos | 08 |
| I | Un alumno ve los resultados de otro (IDOR) | filtro por usuario y 404 | 07 |
| I | Fuga de un dato de salud | no se guarda el motivo ni texto libre | 17 |
| I | Llaves de Azure subidas a GitHub | Key Vault, `.gitignore`, gitleaks | 14 |
| D | Inundación de eventos o intentos de login | límites de tasa | 02 |
| D | Imagen bomba de descompresión | límites de Pillow | 11 |
| E | Un alumno llama a endpoints de docente | permisos por rol | 07 |
| E | Inyección de SSML o fórmulas CSV | escape de SSML y CSV | 12, 20 |

---

## 16. CI/CD

**`.github/workflows/ci.yml`** (en cada PR y en cada push a `main`):
1. Backend: instalar con hashes, `ruff`, `bandit -r apps -ll`, `pip-audit`, migraciones contra un servicio PostgreSQL, `pytest` con cobertura y `manage.py check --deploy` con la configuración de producción.
2. Frontend: `npm ci`, `npm audit --audit-level=high`, ESLint, `astro check`, Vitest y `astro build`.
3. Semgrep (imagen oficial fijada por digest) con las reglas `p/django`, `p/python`, `p/javascript`, `p/typescript`, `p/secrets` y `p/owasp-top-ten`; cualquier hallazgo deja el trabajo en rojo y los falsos positivos se justifican en `docs/HALLAZGOS.md`.
4. Secretos: gitleaks sobre todo el historial.
5. Todos los pasos son compuertas: si uno falla, el PR no se puede integrar (la protección de `main` la configura el equipo).

**`.github/workflows/despliegue.yml`** (PR 5.2; en cada push a `main` y a mano con `workflow_dispatch`): primero ejecuta `ci.yml` completo como workflow reutilizable sobre el mismo commit; si pasa, compila Astro (con los hashes de CSP), arma el paquete con `infra/empaquetar.py` y, tras la aprobación manual del entorno de GitHub `produccion`, entra a Azure con OIDC (`azure/login`, sin secretos de larga duración) y despliega con `azure/webapps-deploy`. Las acciones van fijadas por SHA y los permisos son mínimos (`id-token: write` y `contents: read` solo en el trabajo que despliega). No hay `collectstatic`: Django no instala `django.contrib.staticfiles` y WhiteNoise sirve el build de Astro tal cual. Las migraciones se ejecutan en el comando de arranque (`backend/arranque.sh`) con `notia_owner`. Detalle en la sección 18.

Agrega también `dependabot.yml` (pip, npm y GitHub Actions, semanal), `pull_request_template.md` (qué cambia, AB#, cómo se probó y lista de verificación de seguridad) y `.pre-commit-config.yaml` (ruff, gitleaks y fin de línea).

---

## 17. Documentación que debes dejar

- `README.md`: ya existe en el repositorio; se amplía, no se reemplaza. Debe explicar qué es NotIA, arquitectura en una imagen o diagrama Mermaid, requisitos previos, cómo levantar todo en Windows con Docker Desktop paso a paso, variables de entorno, comandos de pruebas y análisis, cómo cargar los datos de demostración y flujo de ramas y PR con AB#.
- `SECURITY.md`: versiones soportadas, cómo reportar vulnerabilidades, tiempos de respuesta y procedimiento ante brechas.
- `docs/ARQUITECTURA.md` (este documento), `docs/TRAZABILIDAD.md`, `docs/PRIVACIDAD.md` y `docs/diagramas/` con el diagrama de clases y el de arquitectura en Mermaid, actualizados con el modelo real. Estado al 09-12-2026: `docs/PRIVACIDAD.md` no existe todavía (llega con el PR 4.3, Fase 4, que quedó fuera de alcance), y `docs/diagramas/` solo tiene el diagrama de arquitectura (`arquitectura.png`). Además existen `docs/HALLAZGOS.md`, `docs/NIVEL_DE_SERVICIO.md`, `docs/PRUEBA_DE_CARGA.md`, `docs/RESPALDO.md` y `docs/MASVS.md`.
- Comando `python manage.py cargar_demo` que crea, con datos ficticios, un administrador, dos docentes, un curso, diez alumnos con consentimiento registrado (uno con modalidad NORMAL), una evaluación publicada de 5 preguntas con audios (con el proveedor configurado) y muestra en la consola las contraseñas temporales una sola vez. Sin opciones, solo funciona con la configuración de desarrollo; con `--pedir-contrasenas` (PR 5.2) también con la de producción, pide en la terminal una contraseña por grupo (administración, docentes y alumnos) con `getpass`, la valida con la política de cada rol y nunca la muestra. Implementado en el PR 2.6 (`apps/core/management/commands/cargar_demo.py`): todo se carga en una transacción, así que si el proveedor de voz falla no queda nada a medias ni se muestran contraseñas; del proveedor muestra solo su nombre, y si los datos ya existen no hace nada.

---

## 18. Despliegue en Azure (PR 5.2)

NotIA corre en la suscripción "Azure for Students", grupo `rg-notia`, región `brazilsouth` (la región permitida por la política de la suscripción más cercana a Chile). Toda la infraestructura la crean scripts idempotentes y sin secretos de `infra/`: `crear_recursos.ps1`, `configurar_app.ps1`, `preparar_bd.ps1`, `configurar_github_oidc.ps1` y `cargar_demo_azure.ps1` (README, "Despliegue en Azure").

### 18.1 Recursos

| Recurso | Nombre | Configuración |
| --- | --- | --- |
| App Service (Linux, Python 3.12) | `app-notia-515e00` en el plan `plan-notia` (B1) | Identidad administrada del sistema, solo HTTPS, TLS 1.2 mínimo, FTP deshabilitado, autenticación básica de FTP y SCM deshabilitada, siempre activa, sin afinidad de sesión (sin cookies `ARRAffinity`), comando de inicio `bash arranque.sh` |
| Azure Database for PostgreSQL Flexible Server | `psql-notia-515e00` | PostgreSQL 17, Burstable B1ms, 32 GB, `require_secure_transport=on` y TLS 1.2 mínimo, respaldo automático de 7 días, sin alta disponibilidad. Firewall: solo la regla "servicios de Azure" |
| Key Vault | `kv-notia-515e00` | RBAC (sin access policies), soft delete de 90 días y purge protection |
| Storage | `stnotia515e00`, contenedor `privado` | Sin acceso anónimo, sin llaves compartidas (solo Entra ID), solo HTTPS, TLS 1.2 |
| Log Analytics | `log-notia` | Pago por uso, retención de 30 días. Recibe `AppServiceHTTPLogs`, `AppServiceConsoleLogs`, `AppServiceAppLogs`, `AppServicePlatformLogs` y `PostgreSQLLogs` |
| Azure AI Speech | `speech-notia` | Ya existía (F0, `brazilsouth`). Su llave se copió a Key Vault |
| Identidad administrada asignada por el usuario | `id-notia-github-despliegue` | Credencial federada solo para `repo:arielbosquez@234710085/aulaconecta-notia@1449873100:environment:produccion` (el formato de GitHub con los ID fijos del dueño y del repositorio; el formato antiguo sin ID es rechazado con `AADSTS700213`); rol Website Contributor solo sobre la Web App |

### 18.2 Responsabilidad compartida

Azure es PaaS: Microsoft protege la infraestructura física, la red de sus centros de datos, el hipervisor, el sistema operativo de App Service y el motor de PostgreSQL (parches incluidos). Lo que se configura sobre esos servicios, y la aplicación, es responsabilidad del equipo.

| Ámbito | Lo que protege Azure | Lo que protegemos nosotros (configurado así) |
| --- | --- | --- |
| Identidades | Entra ID: emisión y validación de tokens, identidades administradas (sin contraseñas que rotar), intercambio OIDC con GitHub | Privilegio mínimo en cada rol. La identidad de la Web App solo tiene **Key Vault Secrets User** sobre el Key Vault y **Storage Blob Data Contributor** sobre el contenedor `privado` (no sobre la cuenta). GitHub entra con una identidad federada que solo acepta tokens del entorno `produccion` de este repositorio y solo tiene **Website Contributor** sobre la Web App. El tenant de INACAP no permite crear app registrations, por eso es una identidad administrada asignada por el usuario. En la base, la app usa `notia_app` (solo filas, bitácora solo SELECT e INSERT) y las migraciones `notia_owner`. Dentro de NotIA: Argon2id, bloqueo, 2FA, JWT en cookies (secciones 8 y 10) |
| Secretos | Key Vault guarda los secretos cifrados, con soft delete y purge protection; App Service resuelve las referencias `@Microsoft.KeyVault(...)` con la identidad administrada | Ningún secreto en el repositorio, en los workflows ni en archivos: los scripts los generan en memoria y los envían directo a Key Vault (claves de `notiaadmin`, `notia_owner` y `notia_app`, `DJANGO_SECRET_KEY`, `JWT_SIGNING_KEY`, la llave Fernet y la llave de Speech). La Web App solo ve referencias. `arranque.sh` borra la clave de `notia_owner` del entorno antes de arrancar gunicorn. Blob Storage sin llaves de cuenta. El despliegue no tiene secretos de larga duración (OIDC). gitleaks en el CI |
| Red | Terminación TLS en el front-end de App Service, protección DDoS básica de la plataforma, firewall de PostgreSQL | Solo HTTPS (redirección y HSTS con preload), TLS 1.2 mínimo en App Service, PostgreSQL y Storage. PostgreSQL acepta solo conexiones de servicios de Azure y rechaza las que no usan TLS (comprobado: `no pg_hba.conf entry ... no encryption`). La IP del equipo que hizo la instalación se agregó solo durante la carga inicial y se borró. **Riesgo aceptado:** la regla "servicios de Azure" admite cualquier servicio de Azure, también de otros clientes; la base sigue exigiendo usuario, contraseña y TLS. Cerrarla del todo exige una red virtual con endpoint privado, que tiene costo adicional. Cabeceras CSP sin `unsafe-inline`, `nosniff`, COOP y CORP (sección 12.2) |
| Registros | Recolección de los registros de la plataforma y de HTTP, almacenamiento en Log Analytics con control de acceso | Registros de la app en JSON por stdout, con contraseñas, tokens, cookies y respuestas enmascarados (sección 12.8); las librerías de Azure solo registran advertencias (no las URL ni las cabeceras de cada petición); gunicorn no escribe un registro de accesos propio. Retención de 30 días en Log Analytics. Bitácora de auditoría de solo inserción en la base (RS-16) |
| Cifrado | Cifrado en reposo con llaves administradas por Microsoft en PostgreSQL, Storage, Key Vault y Log Analytics; TLS en los servicios | Exigir TLS en todas las conexiones (`sslmode=require` en Django, `require_secure_transport` en el servidor, `https-only` en App Service y Storage). Datos sensibles de la aplicación cifrados además por NotIA: el secreto TOTP con Fernet y las contraseñas con Argon2id |
| Respaldo | Respaldos automáticos de PostgreSQL (completos y de registro de transacciones), restauración a un punto en el tiempo, almacenamiento redundante local | Retención de 7 días (sin respaldo geo-redundante, por costo). Soft delete de 90 días y purge protection en Key Vault, para que un secreto borrado se pueda recuperar. Los audios se pueden regenerar desde la base con Azure Speech; no se respaldan aparte. Infraestructura reproducible con los scripts de `infra/` |

### 18.3 Arranque y despliegue

- **Paquete.** `infra/empaquetar.py` arma el .zip con una lista cerrada de archivos (backend sin pruebas, `requirements.txt` con hashes, `frontend_dist/` y `csp-hashes.json`). Nunca incluye `backend/.env`, el entorno virtual ni `privado/`. Oryx instala `requirements.txt` en el despliegue (`SCM_DO_BUILD_DURING_DEPLOYMENT=true`), verificando los hashes.
- **Arranque.** `backend/arranque.sh`: `check --deploy`, migraciones con `notia_owner`, `unset` de sus credenciales y `exec gunicorn` (3 workers síncronos, tiempo máximo de 120 s por la generación de audios) con `notia_app`.
- **Despliegue continuo.** `.github/workflows/despliegue.yml` (sección 16): CI completo, build, aprobación manual en el entorno `produccion` y despliegue con OIDC. Las variables del entorno (`AZURE_CLIENT_ID`, `AZURE_TENANT_ID`, `AZURE_SUBSCRIPTION_ID` y `AZURE_WEBAPP_NAME`) no son secretas.
- **Datos de demostración.** `infra/cargar_demo_azure.ps1` ejecuta `cargar_demo --pedir-contrasenas` con la configuración de producción: las contraseñas se escriben en la terminal y no se muestran; quien lo ejecuta recibe un rol temporal sobre el contenedor (para guardar los audios) que se quita al terminar.

### 18.4 Costo y apagado

Costo estimado (precios de lista de `brazilsouth`, USD/mes): PostgreSQL B1ms ≈ 25,6 + 32 GB de disco ≈ 7,0; App Service B1 ≈ 14,6; Log Analytics ≈ 0 (los primeros 5 GB al mes son gratis); Storage y Key Vault < 0,5; Speech F0 gratis. Total ≈ 47 USD/mes. Para no consumir crédito fuera de las presentaciones, el README trae los comandos para detener PostgreSQL y bajar el plan a F1 (gratis), y para volver a encenderlos.

### 18.5 Cifrado en reposo y en tránsito: evidencia (PR 5.3)

Comprobado el 09-12-2026 con `az` y con conexiones reales a la URL pública. Captura: "Azure - Cifrado en reposo y en tránsito de PostgreSQL, Storage, Key Vault y App Service" (Informe 3).

| Capa | En reposo | En tránsito | Cómo se comprobó |
| --- | --- | --- | --- |
| PostgreSQL `psql-notia-515e00` | Cifrado del servidor con llaves administradas por Microsoft (`dataEncryption.type = SystemManaged`, AES-256), también los respaldos | `require_secure_transport = on`, `ssl_min_protocol_version = TLSv1.2`; Django con `sslmode=require`; `notia_app` entra con TLSv1.3 y una conexión sin TLS se rechaza (PR 5.2) | `az postgres flexible-server show` y `parameter show` |
| Blob Storage `stnotia515e00` | Cifrado del servicio con llaves de Microsoft (`keySource = Microsoft.Storage`, blob y archivos habilitados) | Solo HTTPS (`enableHttpsTrafficOnly = true`), TLS 1.2 mínimo; sin acceso anónimo ni llaves compartidas: la app entra con su identidad administrada | `az storage account show` |
| Key Vault `kv-notia-515e00` | Secretos cifrados por el servicio; RBAC, soft delete de 90 días y purge protection | Solo HTTPS con TLS 1.2 o superior (propio del servicio) | `az keyvault show` |
| App Service `app-notia-515e00` | Sin datos propios: el paquete no lleva secretos (sección 18.3) | `httpsOnly = true` (HTTP responde 301 a HTTPS), `minTlsVersion = 1.2` también en SCM, FTP deshabilitado, HSTS de un año con `preload` | `az webapp show` / `config show`, `curl -I` y handshakes con Python `ssl`: TLS 1.3 (`TLS_AES_256_GCM_SHA384`) y TLS 1.2 (`ECDHE-RSA-AES256-GCM-SHA384`) aceptados; TLS 1.1 y 1.0 rechazados |
| Datos sensibles de la aplicación | Secreto TOTP del 2FA cifrado con **Fernet** (AES-128-CBC + HMAC-SHA256) con `MFA_ENCRYPTION_KEY`, que vive en Key Vault (`apps/cuentas/mfa.py`, `test_el_secreto_se_guarda_cifrado_con_fernet`); contraseñas y códigos de recuperación con Argon2id (RS-01, RS-06) | Tokens solo en cookies `Secure` | Pruebas automatizadas |

Las llaves de cifrado en reposo son las administradas por Microsoft. Usar llaves propias (CMK en Key Vault) exige una identidad administrada en PostgreSQL y en Storage, y rotarlas; no se justifica para la demo, y queda como mejora si NotIA pasara a producción real con datos de alumnos.

### 18.6 Registros en Log Analytics (PR 5.3)

La aplicación escribe JSON por stdout (sección 12.8) y App Service lo envía a `log-notia` como `AppServiceConsoleLogs`; las peticiones HTTP llegan como `AppServiceHTTPLogs`. Consulta que muestra los registros de la app sin datos personales (ni IP ni correo), con su nivel y su origen:

```kusto
AppServiceConsoleLogs
| where TimeGenerated > ago(2d)
| extend app = parse_json(ResultDescription)
| where isnotempty(app.nivel)
| project TimeGenerated, nivel = tostring(app.nivel), origen = tostring(app.origen),
          mensaje = substring(tostring(app.mensaje), 0, 90)
| order by TimeGenerated desc
| take 12
```

Y el resumen de disponibilidad y latencia que usa `docs/NIVEL_DE_SERVICIO.md`:

```kusto
AppServiceHTTPLogs
| where TimeGenerated > ago(2d)
| summarize peticiones = count(), p95_ms = percentile(TimeTaken, 95) by ScStatus
| order by peticiones desc
```

Se ejecutan en el portal (Log Analytics → Registros) o con `az monitor log-analytics query -w <id del área de trabajo> --analytics-query "<consulta>"`. Captura: "Azure - Consulta de Log Analytics con los registros JSON de la app y el resumen HTTP" (Informe 3). El 09-12-2026 la primera devolvió advertencias de `django.request` (401 de sesiones vencidas y 404 de `/favicon.ico`), sin trazas, contraseñas ni tokens; la segunda, 344 respuestas 200 con p95 de 383 ms en dos días.
