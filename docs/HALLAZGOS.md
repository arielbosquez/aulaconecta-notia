# NotIA · Hallazgos del análisis de seguridad

Resultado del análisis del PR 5.1 (rama `seguridad/analisis`, AB#64) sobre el código de las fases 0 a 2, a partir de `main` en `f3247c7`. Cada hallazgo se clasifica como **verdadero** o **falso positivo**, con su justificación. Cada hallazgo verdadero se registra a mano en Azure Boards como **Bug**, con su severidad, bajo la tarea de análisis. El plan preveía un PR `fix/<nombre-corto>` por Bug. El equipo decidió corregirlos en esta misma rama, `seguridad/analisis`, con un commit por hallazgo y el AB# de su Bug, y volver a ejecutar todas las herramientas antes del merge. El resultado está en [Verificación de las correcciones](#verificación-de-las-correcciones).

Los reportes originales están en `docs/reportes/`. No tienen secretos, contraseñas ni rutas locales. Las únicas credenciales que aparecen son los valores que inventa ZAP (`foo-bar@example.com` y `ZAP`) y el nombre de la cookie `csrftoken`, sin su valor.

## Herramientas y alcance

| Herramienta | Versión | Alcance | Reporte |
| --- | --- | --- | --- |
| Semgrep | 1.185.0 (imagen `semgrep/semgrep` fijada por digest) | Archivos versionados del repositorio, con `p/django`, `p/python`, `p/javascript`, `p/typescript`, `p/secrets` y `p/owasp-top-ten` (294 reglas, 187 archivos). Por omisión, Semgrep no revisa las carpetas `tests/` ni los archivos de más de 1 MB (`package-lock.json`). Tampoco analiza `.svelte` ni `.astro`: esos archivos los revisan ESLint y `astro check`. El CI excluye `docs/reportes/` porque son salidas de las herramientas: si no, el HTML de ZAP aparece como `html.security.plaintext-http-link` por sus enlaces a `http://127.0.0.1`. | `semgrep.json` |
| Bandit | 1.9.4 | Todo `backend/` sin `.venv` (11.871 líneas), incluidas las pruebas, con todas las severidades (sin `-ll`) | `bandit.json` |
| pip-audit | 2.10.1 | `backend/requirements/dev.txt` con hashes (86 paquetes; incluye todo `base.txt`) | `pip-audit.json` |
| audit-ci / npm audit | Las de `frontend/package-lock.json` | `frontend/` (542 dependencias) con `audit-ci.jsonc`, sin excepciones | `npm-audit.json` |
| gitleaks | 8.30.1 (imagen fijada por digest) | Todo el historial (104 commits) con `.gitleaks.toml` | `gitleaks.json` |
| OWASP ZAP | 2.17.0 (`zaproxy/zap-stable` fijada por digest), `zap-baseline.py` | Escaneo pasivo contra `http://127.0.0.1:8000`: el build de Astro servido por WhiteNoise y la API con la configuración de desarrollo, sin sesión. El spider recorre las pantallas, y `zap_rutas_hook.py` pide además las 10 pantallas y las 23 rutas de `/api/` (con UUID ficticios y una ruta inexistente). | `zap-baseline.html`, `.json` y `.md` |

### Cómo se ejecutó ZAP

`zap-baseline.py` solo revisa pasivamente las respuestas: no envía ataques. Con Docker Desktop en Windows, un contenedor no ve el `127.0.0.1` del equipo. Por eso ZAP compartió la red con un contenedor `alpine/socat` 1.8.1.1 (fijado por digest), que reenvía su puerto 8000 al servidor local. Así, el objetivo y la cabecera `Host` siguen siendo `127.0.0.1:8000`, que está en `ALLOWED_HOSTS`. Las "fallas de red" que reporta ZAP (8%) son sus propias consultas a internet desde el contenedor, no respuestas de NotIA.

```bash
docker run -d --rm --name notia-zap-relay alpine/socat:1.8.1.1@sha256:7f9a06753033f2b7de18edc2353f2c15153413d95a039163c6db270fc7a6c3b0 \
  TCP-LISTEN:8000,fork,reuseaddr TCP:host.docker.internal:8000
docker run --rm --network container:notia-zap-relay -v "$PWD/docs/reportes:/zap/wrk:rw" \
  zaproxy/zap-stable:2.17.0@sha256:9624669db72f54d86c4b46a7064518bd9bf79d8c61a4c31befa9923489f328af \
  zap-baseline.py -t http://127.0.0.1:8000 --hook=/zap/wrk/zap_rutas_hook.py \
  -r zap-baseline.html -J zap-baseline.json -w zap-baseline.md -I
```

## Resumen

| Herramienta | Hallazgos | Verdaderos | Falsos positivos |
| --- | --- | --- | --- |
| Semgrep | 3 | 3 (H-01) | 0 |
| Bandit | 1.345 (todos de severidad baja) | 0 | 1.345 |
| pip-audit | 0 | 0 | 0 |
| audit-ci / npm audit | 0 | 0 | 0 |
| gitleaks | 0 | 0 | 0 |
| OWASP ZAP | 9 alertas (1 media, 3 bajas, 5 informativas) | 2 (H-02, H-03) | 7 |

**Severidad.** Para los verdaderos, la severidad es la del equipo y considera el impacto en NotIA. Puede ser distinta de la que asigna la herramienta, que aparece entre paréntesis.

## Hallazgos verdaderos

| ID | Herramienta | Regla | Archivo y línea | Severidad | Clasificación | Justificación | Acción | Estado |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| H-01 | Semgrep | `package_managers.dependabot.dependabot-missing-cooldown` (CWE-829, A08:2021) | `.github/dependabot.yml:9`, `:30` y `:44` | Media (Semgrep: MEDIUM) | Verdadero | Ninguno de los tres ecosistemas (pip, npm y GitHub Actions) define `cooldown`. Dependabot propone una versión el mismo día que se publica, que es cuando un paquete comprometido todavía no se detecta. Los PR de Dependabot pasan por el CI y la revisión, pero un paquete malicioso recién publicado puede pasar pip-audit y npm audit porque aún no tiene aviso. | Bug. Agregar `cooldown` con `default-days: 7` a cada ecosistema. | **Corregido y verificado** (AB#72, commit `6a08a34`). Los tres ecosistemas tienen `cooldown: default-days: 7`. Las actualizaciones de seguridad no esperan, porque Dependabot no les aplica el cooldown. Semgrep, con las mismas reglas del CI: 0 hallazgos. |
| H-02 | OWASP ZAP | 10024 Información sensible en la URL (CWE-598) | `frontend/src/components/acceso/Ingresar.svelte:105` (en el build: `/ingresar/`) | Media (ZAP: informativa) | Verdadero | El formulario de ingreso viene prerenderizado en el HTML estático sin `method`, y solo `onsubmit` en Svelte evita el envío. Si se envía antes de que cargue la isla, o si el JavaScript no corre, el navegador hace `GET /ingresar/?correo=…&clave=…`. La contraseña queda en la barra de direcciones, el historial y los registros de acceso del servidor. ZAP lo provocó enviando el formulario sin JavaScript. | Bug. Declarar `method="post"` en los formularios con credenciales (ingreso, 2FA y cambio de clave), y agregar una prueba de que el HTML prerenderizado no puede enviar la clave por GET. | **Corregido y verificado** (AB#73, commit `b135d3b`). Los 5 formularios de `Ingresar.svelte`, `CambiarClave.svelte` y `Activar2fa.svelte` declaran `method="post"`. `tests/e2e/test_pantallas.py::test_sin_javascript_el_ingreso_no_envia_la_clave_por_get` abre `/ingresar/` en Chromium con el JavaScript desactivado, envía el formulario y comprueba que la petición es POST y que la URL no tiene la clave. Contra el build anterior, la prueba falla. Sin JavaScript, el POST a `/ingresar/` recibe 405 de WhiteNoise. ZAP ya no reporta 10024. |
| H-03 | OWASP ZAP | 10098 Configuración entre dominios (CWE-264) | `backend/config/settings/base.py:170` (WhiteNoise); en el sitio: `/`, `/ingresar/`, `/cambiar-clave/`, `/privacidad/` y `/seguridad/2fa/` | Baja (ZAP: media) | Verdadero | WhiteNoise envía `Access-Control-Allow-Origin: *` en todos los archivos que sirve (`WHITENOISE_ALLOW_ALL_ORIGINS` está activo por omisión). Esos archivos son públicos y `*` no permite enviar cookies, así que no expone datos. Aun así, contradice el diseño de mismo origen y sin CORS (sección 3 de la arquitectura) y permite que cualquier sitio lea las pantallas y el JavaScript de NotIA. | Bug. Fijar `WHITENOISE_ALLOW_ALL_ORIGINS = False` y probar que las pantallas no envían la cabecera. | **Corregido y verificado** (AB#74, commit `fbf490e`). `config/settings/base.py` fija `WHITENOISE_ALLOW_ALL_ORIGINS = False`. `apps/core/tests/test_cabeceras.py::test_las_pantallas_no_permiten_lectura_desde_otros_origenes` pide una pantalla a WhiteNoise con un `Origin` ajeno y comprueba que no llega `Access-Control-Allow-Origin`. Con el valor anterior, la prueba falla. ZAP ya no reporta 10098. |

## Falsos positivos

| ID | Herramienta | Regla | Archivo y línea | Severidad (herramienta) | Clasificación | Justificación | Acción |
| --- | --- | --- | --- | --- | --- | --- | --- |
| F-01 | Bandit | B101 `assert_used` | 1.329 casos en 38 archivos de `backend/apps/*/tests/`, `backend/tests/e2e/` y `backend/conftest.py` (ver `bandit.json`) | Baja | Falso positivo | Todos están en pruebas de pytest, donde `assert` es la forma normal de comprobar. No hay ningún `assert` en el código de la aplicación. | Corregido en la configuración (AB#64, commit `c0b6697`). El `[tool.bandit]` de `pyproject.toml` no tenía efecto, porque Bandit no lee ese archivo sin `-c`. Ahora Bandit se ejecuta dos veces: sobre el código de la aplicación (`apps`, `config` y `manage.py`, sin las pruebas) con todas las reglas, y sobre las pruebas con todas salvo B101. Así B101 se omite solo en las pruebas. |
| F-02 | Bandit | B105 `hardcoded_password_string` | `backend/apps/cuentas/vistas.py:392` | Baja | Falso positivo | El texto marcado es `"debe_cambiar_password": False`, la clave de un JSON de respuesta con un booleano, no una contraseña. | Ninguna. |
| F-03 | Bandit | B105 `hardcoded_password_string` | `backend/apps/cuentas/tests/test_login.py:39` y `:271`, `test_sesiones.py:171`, `:188`, `:203` y `:298`, `test_sesion_restringida.py:82` y `:167`, `test_mfa.py:305` | Baja | Falso positivo | Son comparaciones con la misma clave booleana `debe_cambiar_password` en las respuestas esperadas. | Ninguna. |
| F-04 | Bandit | B105 `hardcoded_password_string` | `backend/apps/cuentas/tests/test_mfa.py:82` | Baja | Falso positivo | `Archipielago-Morado-73` es una contraseña ficticia de prueba para una cuenta que solo existe en la base `test_notia`. No se usa en ningún otro lugar. | Ninguna. |
| F-05 | Bandit | B404 `import_subprocess` y B603 `subprocess_without_shell_equals_true` | `backend/apps/core/tests/test_entorno.py:4`, `:169` y `:211` | Baja | Falso positivo | La prueba arranca `manage.py check --deploy` con `sys.executable`, una lista de argumentos fijos, sin `shell=True` y sin datos externos. | Ninguna. |
| F-06 | Bandit | B405 `import_xml_etree` | `backend/apps/voz/tests/test_azure.py:8` | Baja | Falso positivo | La prueba solo lee el SSML que arma el propio código, para comprobar que viene escapado. No procesa XML de terceros. | Ninguna. |
| F-07 | Bandit | B406 `import_xml_sax` | `backend/apps/voz/azure.py:22` | Baja | Falso positivo | Solo importa `escape` y `quoteattr` de `xml.sax.saxutils` para escapar el texto del SSML (RS-12). No analiza XML: la respuesta de Azure es audio MP3, no XML. | Ninguna. |
| F-08 | OWASP ZAP | 10010 Cookie sin HttpOnly (CWE-1004) | `GET /api/auth/csrf` → `csrftoken`; `backend/config/settings/base.py:207` | Baja | Falso positivo | Es intencional: el JavaScript lee `csrftoken` para enviarlo en `X-CSRFToken` (`frontend/src/lib/api.ts:15`, sección 8.1). La cookie no es una credencial: es `SameSite=Strict`, en producción es `Secure`, y los JWT van en cookies HttpOnly. | Ninguna. |
| F-09 | OWASP ZAP | 90004 Falta Cross-Origin-Embedder-Policy (CWE-693) | Las 5 pantallas públicas (`/`, `/ingresar/`, `/cambiar-clave/`, `/privacidad/` y `/seguridad/2fa/`) | Baja | Falso positivo | COEP solo hace falta para el aislamiento entre orígenes, que es lo que habilita `SharedArrayBuffer` y los temporizadores de alta precisión. NotIA no usa esas funciones y no carga recursos de otros orígenes, porque la CSP lo impide. El sitio ya envía `Cross-Origin-Opener-Policy: same-origin`. Sin COEP no queda nada expuesto. | Ninguna. |
| F-10 | OWASP ZAP | 10036 El servidor muestra su versión en `Server` (CWE-497) | Todas las respuestas (`WSGIServer/0.2 CPython/3.12.10`) | Baja | Falso positivo | Esa cabecera la pone `runserver`, el servidor de desarrollo con el que se hizo el escaneo, no NotIA. En producción responde gunicorn en App Service (PR 5.2). Hay que confirmarlo cuando la app esté desplegada. | **Confirmado en Azure (PR 5.2, AB#69):** en producción responde gunicorn con `Server: gunicorn`, sin versión, y ZAP ya no reporta 10036 (`zap-azure.*`). |
| F-11 | OWASP ZAP | 10109 Aplicación web moderna | `/alumno/`, `/alumno/fin/`, `/alumno/preparar/`, `/alumno/prueba/` y `/alumno/resultados/` | Informativa | Falso positivo | Solo avisa que las pantallas usan JavaScript (islas de Astro), para elegir el spider. No es una vulnerabilidad. | Ninguna. |
| F-12 | OWASP ZAP | 10049 Contenido no almacenable | `/api/auth/csrf`, `/api/auth/logout`, `/api/auth/mfa/verificar`, `/api/alumno/voces` y `/api/alumno/intentos/{id}/responder` | Informativa | Falso positivo | La API responde `Cache-Control: no-store` a propósito, para que ninguna caché guarde datos personales ni de la prueba. | Ninguna. |
| F-13 | OWASP ZAP | 10049 Contenido almacenable pero no en caché | `/`, `/ingresar/`, `/cambiar-clave/`, `/privacidad/` y `/seguridad/2fa/` | Informativa | Falso positivo | En desarrollo WhiteNoise sirve el HTML con `max-age=0`. En producción usaba `max-age=60` (ver F-16, corregido): desde el PR 5.2 el HTML va con `no-cache`, para que siempre se revalide y llegue la versión con los hashes de CSP vigentes. Los archivos de `/_astro/` llevan hash en el nombre y se guardan por más tiempo. | Ninguna. |
| F-14 | OWASP ZAP | 10112 Respuesta de manejo de sesión | `GET /api/auth/csrf` → `csrftoken` | Informativa | Falso positivo | ZAP solo identifica la cookie para usarla en otros escaneos. Es la cookie de CSRF de F-08, no un identificador de sesión. | Ninguna. |
| F-15 | OWASP ZAP (verificación) | 10202 Ausencia de tokens anti-CSRF (CWE-352) | `/ingresar/`, formulario de ingreso | Media | Falso positivo | Aparece desde la corrección de H-02: ZAP revisa los formularios POST y no encuentra un campo oculto con el token. Ese formulario no llega a ningún proceso del servidor: sin JavaScript, el POST a `/ingresar/` recibe 405 de WhiteNoise y no cambia nada. Con JavaScript, la isla envía las credenciales en JSON a `/api/auth/login`, que exige `X-CSRFToken` y responde 403 sin ella (RS-05, `test_el_login_sin_token_csrf_responde_403`). Un HTML estático no puede llevar un token por sesión. | Ninguna. |
| F-16 | OWASP ZAP (Azure, PR 5.2) | 10015 Revisar las directivas Cache-Control | `/`, `/alumno/`, `/alumno/fin/`, `/alumno/resultados/` y `/cambiar-clave/` (el HTML del build de Astro) | Baja (ZAP: informativa) | Verdadero | Fuera de DEBUG, WhiteNoise entrega el HTML con `max-age=60, public`. Las pantallas no llevan datos personales (los datos llegan por la API con `no-store`), pero después de un despliegue un navegador podía reutilizar durante 60 segundos un HTML cuyos scripts en línea ya no coinciden con los hashes de la CSP nueva, y la pantalla quedaba bloqueada. | Servir el HTML con `Cache-Control: no-cache` (revalida con ETag). | **Corregido** (AB#69, commit `595f834`): `config/pantallas.py` con `WHITENOISE_ADD_HEADERS_FUNCTION`; `apps/core/tests/test_cabeceras.py::test_las_pantallas_siempre_se_revalidan_y_los_archivos_con_hash_son_inmutables`. Los archivos de `/_astro/` siguen inmutables. |

## Sin hallazgos

- **pip-audit:** ninguna vulnerabilidad conocida en los 86 paquetes fijados.
- **audit-ci y npm audit:** 0 vulnerabilidades de cualquier severidad en las 542 dependencias. `audit-ci.jsonc` ya no tiene excepciones.
- **gitleaks:** ningún secreto en los 104 commits del historial.
- **ZAP:** ninguna alerta alta, y aprobó las otras 63 reglas pasivas, entre ellas CSP, cookies sin `SameSite`, `Permissions-Policy`, divulgación de errores de la aplicación, IP privadas, PII y JavaScript peligroso. Las rutas protegidas de `/api/` respondieron sin sesión con el JSON genérico en español (`no_autenticado`). La ruta inexistente mostró la página de depuración de Django, porque el escaneo usó `DEBUG = True`. Con `DEBUG = False` responde `apps.core.errores.error_404`, en JSON y sin la lista de rutas. Por eso no se registra como hallazgo, y se revisará otra vez en el escaneo contra Azure del PR 5.2.

## Verificación de las correcciones

Se hizo el 29-11-2026, después de los commits de H-01 a H-03 y del cambio de Bandit, en la rama `seguridad/analisis`. Las herramientas son las mismas, con las mismas versiones e imágenes fijadas por digest.

| Herramienta | Resultado | Reporte |
| --- | --- | --- |
| Semgrep | 0 hallazgos con las 294 reglas en los 187 archivos (H-01 cerrado). El trabajo de Semgrep del CI queda en verde. | `semgrep-verificacion.json` |
| Bandit | Código de la aplicación (`apps`, `config` y `manage.py`, 5.518 líneas), todas las reglas: 2 de severidad baja, F-02 y F-07. Pruebas (6.390 líneas), sin B101: 14 de severidad baja, F-03 a F-06. Con `-ll`, que es como corre el CI, ninguno. | `bandit.json` y `bandit-pruebas.json` |
| pip-audit | Ninguna vulnerabilidad conocida. | (sin cambios) |
| audit-ci / npm audit | 0 vulnerabilidades en las 542 dependencias. | (sin cambios) |
| gitleaks | Ningún secreto en los 110 commits del historial al momento del escaneo. | (sin cambios) |
| OWASP ZAP | 8 alertas: 1 media (F-15), 3 bajas (F-08, F-09 y F-10) y 4 informativas (F-11 a F-14). Ya no aparecen 10024 (H-02) ni 10098 (H-03). Ninguna alerta alta y 63 reglas aprobadas. | `zap-verificacion.html`, `.json` y `.md` |

El escaneo de ZAP se repitió con los mismos comandos de [Cómo se ejecutó ZAP](#cómo-se-ejecutó-zap), contra un `runserver` nuevo en el puerto 8001 (`socat` reenvía ese puerto y el objetivo es `http://127.0.0.1:8001`), porque el servidor que estaba en el 8000 se había levantado antes del cambio de configuración. Los reportes del análisis original se conservan sin cambios, salvo `bandit.json`, que se regeneró con la configuración nueva.

Además pasaron `pytest` (722 pruebas), `pytest -m e2e` (20 pruebas en Chromium, sin errores de CSP ni de JavaScript), `ruff`, `makemigrations --check` y el trabajo Frontend completo (`audit-ci`, ESLint, `astro check`, las pruebas de scripts y de Vitest y el build). El detalle está en el registro de ejecuciones de `docs/TRAZABILIDAD.md`.

## Escaneo en Azure (PR 5.2)

El 08-12-2026, ZAP 2.17.0 (`zap-baseline.py`, la misma imagen fijada por digest y el mismo `zap_rutas_hook.py`) se ejecutó directo contra la URL pública `https://app-notia-515e00.azurewebsites.net`, sin relay, con la configuración de producción en App Service:

```bash
docker run --rm -v "$PWD/docs/reportes:/zap/wrk:rw"   zaproxy/zap-stable:2.17.0@sha256:9624669db72f54d86c4b46a7064518bd9bf79d8c61a4c31befa9923489f328af   zap-baseline.py -t https://app-notia-515e00.azurewebsites.net --hook=/zap/wrk/zap_rutas_hook.py   -r zap-azure.html -J zap-azure.json -w zap-azure.md -I
```

Resultado: 0 fallas, 3 advertencias y 64 reglas aprobadas. Ninguna alerta alta. La única media es 10202 (F-15, falso positivo ya clasificado). Las bajas son 10010 (F-08) y 90004 (F-09). Las informativas son 10109, 10049 y 10112 (F-11 a F-14) y una nueva, 10015 (F-16, corregida en el PR 5.2). Ya no aparece 10036 (F-10): en Azure responde gunicorn sin versión. Tampoco hay cookies `ARRAffinity` de App Service (afinidad de sesión deshabilitada). Reportes: `zap-azure.html`, `.json` y `.md`. El escaneo se hizo antes de desplegar la corrección de F-16.

Además, Semgrep detectó en el PR 5.2 un hallazgo bloqueante en la primera versión de `.github/workflows/despliegue.yml`: `yaml.github-actions.security.workflow-run-target-code-checkout` (el workflow usaba `workflow_run` y hacía checkout de `github.event.workflow_run.head_sha`, el patrón de las "pwn requests"). Verdadero: aunque el disparo estaba limitado a pushes a `main`, el diseño dependía de un filtro fácil de romper. Se corrigió antes del primer commit del workflow: ahora se dispara con push a `main` y llama a `ci.yml` como workflow reutilizable, así que despliega exactamente el commit que pasó el CI, sin `workflow_run`. Semgrep queda en 0 hallazgos.

## Revisión de la pestaña Security (09-12-2026)

Revisión hecha con `gh api` antes de presentar la Sumativa 3, sobre `main` en `24adb62`.

| Fuente | Abiertas | Qué se hizo |
| --- | --- | --- |
| Dependabot | 30, todas de `filelock` (`pip`, `backend/requirements/dev.txt`; 25 bajas y 5 medias; rangos `< 4.3.0`, `>= 3.13.2, <= 4.2.11` y `>= 4.2.1, <= 4.2.12`) | **Descartadas como `inaccurate`** (alertas 2 a 4 y 6 a 32). `main` fija `filelock==4.3.0` desde `c6985fc` (08-12-2026, AB#53), que queda fuera de los tres rangos. El CI de `main` pasa `pip-audit --require-hashes` sobre ese archivo, pero Dependabot no las cerró, ni siquiera después de que el grafo de dependencias se actualizó con el merge del PR #24. Además, `filelock` solo llega por dependencias de desarrollo y no está en `base.txt` ni en el paquete que se despliega. Cada alerta guarda el motivo en su comentario. Si `filelock` vuelve a una versión vulnerable, `pip-audit` bloquea el CI |
| Code scanning | Sin análisis | No aplica: Semgrep se ejecuta en el CI como compuerta (trabajo Semgrep) y no sube SARIF a GitHub. Sus hallazgos se revisan en el PR y en este documento |
| Secret scanning | 0 | Activo, con push protection. gitleaks revisa además todo el historial en cada PR (trabajo Secretos) |

**PR de Dependabot.** El PR #24 (Django 5.2.19 → 5.2.20, que sigue en la LTS 5.2; azure-identity 1.27.1, httpx 0.29.0 y pyotp 2.12.3) y el PR #20 (svelte 5.59.2, eslint 10.16.0, typescript-eslint 8.74.0 y vitest 5.1.2) se pusieron al día con `main` y se integraron con los 4 checks en verde. El CI anterior del PR #20 (07-12-2026) había fallado en `npm audit` por vulnerabilidades que `main` corrigió después (minimatch, alerta 5, cerrada como corregida el 08-12-2026). El PR #21 ya estaba cerrado.
