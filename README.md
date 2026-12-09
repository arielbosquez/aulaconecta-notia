# NotIA · AulaConecta

Sistema web de evaluaciones para el colegio AulaConecta, desarrollado en el ramo Desarrollo Seguro.

NotIA es una prueba de alternativas en la que la pregunta solo se escucha. En pantalla aparecen únicamente las alternativas y un temporizador controlado por el servidor, de modo que la pregunta no se puede copiar y pegar en una herramienta de inteligencia artificial. Cada docente decide si un alumno rinde la prueba NotIA o la prueba normal, para que ningún estudiante quede excluido.

**Producción:** <https://app-notia-515e00.azurewebsites.net> (Azure App Service, región `brazilsouth`). Se ingresa con las cuentas de demostración ficticias (`*.demo@aulaconecta.cl`).

**Versión presentada:** [v1.0.0 · Entrega Sumativa 3](https://github.com/arielbosquez/aulaconecta-notia/releases/tag/v1.0.0).

## Estado (09-12-2026)

| Fase | Estado | Qué quedó |
| --- | --- | --- |
| 0 · Base del proyecto | Terminada | Estructura, base segura, CI con 4 compuertas obligatorias (PR 0.1 a 0.3) |
| 1 · Inicio de sesión seguro | Terminada | Login, bloqueo, sesiones, 2FA TOTP, bitácora y pantallas de acceso (PR 1.1 a 1.6) |
| 2 · Rendir prueba | Terminada | Modelos, voz, motor de rendición, API del alumno sin fugas, integridad y pantallas del alumno (PR 2.1 a 2.6) |
| 3 · Panel docente | Reducida | Asignación de modalidad, alertas, reapertura, resultados, notas y CSV (PR 3.4 a 3.6). **Fuera de alcance:** API de evaluaciones, imágenes y editor (PR 3.1 a 3.3) |
| 4 · Panel de gestión | Fuera de alcance | No se implementó (usuarios, cursos, consentimientos, consulta de la bitácora y privacidad, PR 4.1 a 4.3) |
| 5 · Seguridad y despliegue | Terminada | Análisis y corrección de hallazgos (PR 5.1), despliegue con OIDC y aprobación manual (PR 5.2), prueba de carga y SLA (PR 5.3) y demostración del pipeline (PR #25 bloqueado) |

**Cómo se reemplaza lo que quedó fuera.** La evaluación, el curso, los docentes, los alumnos y sus consentimientos los crea `python manage.py cargar_demo`, con datos ficticios (en Azure, `infra/cargar_demo_azure.ps1`). Si nadie recuerda las contraseñas de las cuentas demo, `python manage.py restablecer_demo` las cambia sin mostrarlas, desbloquea las cuentas y lo registra en la bitácora (en Azure, `infra/restablecer_demo_azure.ps1`). Por eso, en esta versión, el docente todavía no puede crear ni publicar una prueba sin estos comandos, y RS-11 (imágenes) sigue pendiente.

## Documentación y evidencias

| Documento | Contenido |
| --- | --- |
| [docs/ARQUITECTURA.md](docs/ARQUITECTURA.md) | Especificación completa: modelo de datos, reglas, API, seguridad, privacidad, frontend, pruebas, CI/CD y despliegue en Azure (sección 18) |
| [docs/PLAN_DESARROLLO.md](docs/PLAN_DESARROLLO.md) | Fases, PR, ramas, commits y tareas de Azure Boards, con el estado de cada fase |
| [docs/TRAZABILIDAD.md](docs/TRAZABILIDAD.md) | Requisito → caso de uso → prueba → evidencia, riesgos aceptados y registro de ejecuciones |
| [docs/HALLAZGOS.md](docs/HALLAZGOS.md) | Análisis de seguridad (Semgrep, Bandit, pip-audit, npm audit, gitleaks y ZAP), hallazgos verdaderos y falsos positivos, y alertas de la pestaña Security |
| [docs/NIVEL_DE_SERVICIO.md](docs/NIVEL_DE_SERVICIO.md) | SLA: disponibilidad, tiempos de respuesta, RPO y RTO, y plazos de corrección de vulnerabilidades, con cómo se mide cada uno |
| [docs/PRUEBA_DE_CARGA.md](docs/PRUEBA_DE_CARGA.md) | Prueba de carga con Locust (40, 100 y 400 alumnos) y capacidad del plan |
| [docs/RESPALDO.md](docs/RESPALDO.md) | Respaldo y restauración real de PostgreSQL, con el RPO y el RTO medidos |
| [docs/MASVS.md](docs/MASVS.md) | Evaluación del cliente web con OWASP MASVS v2.1.0 |
| [SECURITY.md](SECURITY.md) | Cómo reportar una vulnerabilidad, plazos y procedimiento ante una brecha |
| [docs/reportes/](docs/reportes/) | Salidas de las herramientas: Semgrep, Bandit, pip-audit, npm audit, gitleaks, ZAP (local y Azure) y Locust |
| [docs/diagramas/arquitectura.png](docs/diagramas/arquitectura.png) | Diagrama de arquitectura con los límites de confianza |
| `docs/S3_presentacion.pdf` | Presentación de la Sumativa 3 (se agrega con la versión final) |

Evidencias en GitHub: los [pull requests](https://github.com/arielbosquez/aulaconecta-notia/pulls?q=is%3Apr) (cada uno con su `AB#`), las [ejecuciones del CI y del despliegue](https://github.com/arielbosquez/aulaconecta-notia/actions), el PR #25 bloqueado por el CI (cambio inseguro) frente a los PR #26 y #27 aprobados, y el [release v1.0.0](https://github.com/arielbosquez/aulaconecta-notia/releases/tag/v1.0.0). Las tareas están en Azure Boards (proyecto `aulaconectanotia`).

## Equipo

| Integrante | Rol | Responsabilidades |
| --- | --- | --- |
| Ariel Bosquez | Scrum Master | Planificación en Azure Boards, repositorio y despliegue |
| Javiera Quintana | Security Champion | Requerimientos de seguridad, modelo de amenazas y revisión de PR |
| Jeremías Cancino | Desarrollador | Backend, base de datos y servicio de voz |

Docente: Mario Yáñez Urrutia.



## Tecnología

- Backend: Django y Django REST Framework (Python)
- Frontend: Astro con componentes Svelte
- Base de datos: PostgreSQL
- Nube: Azure App Service, Azure Database for PostgreSQL, Key Vault y Azure AI Speech (voces es-CL)
- CI/CD: GitHub Actions

## Instalación en Windows

Los comandos son de PowerShell. Sigue los pasos en orden la primera vez; después basta con levantar la base, el backend y el frontend.

### Requisitos previos

| Programa | Versión | Para qué |
| --- | --- | --- |
| [Git para Windows](https://git-scm.com/download/win) | Reciente | Clonar el repositorio y trabajar con ramas |
| [Python](https://www.python.org/downloads/windows/) | 3.12 | Backend (marca "Add python.exe to PATH" al instalar) |
| [Node.js](https://nodejs.org/) | 22 o superior | Frontend |
| [Docker Desktop](https://www.docker.com/products/docker-desktop/) | Reciente | PostgreSQL local |

Después de instalar Docker Desktop, ábrelo y espera a que diga que está corriendo. Si acabas de instalar algo, cierra la terminal y abre una nueva para que reconozca los comandos.

### 1. Clonar el repositorio

```powershell
git clone https://github.com/arielbosquez/aulaconecta-notia.git
cd aulaconecta-notia
```

### 2. Preparar el entorno de Python

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --require-hashes -r requirements/dev.txt
```

Si PowerShell no deja activar el entorno, ejecuta una sola vez `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` y repite la activación. Con `--require-hashes`, pip rechaza cualquier paquete cuyo contenido no coincida con el hash registrado en el repositorio.

### 3. Crear tu archivo de variables de entorno

```powershell
Copy-Item .env.example .env
```

`backend/.env` es solo tuyo: está en `.gitignore` y nunca se sube. Ábrelo y completa:

- `DJANGO_SECRET_KEY`, `JWT_SIGNING_KEY` y `MFA_ENCRYPTION_KEY`, con los tres valores que entrega `python manage.py generar_llaves`.
- `POSTGRES_PASSWORD`, `DB_OWNER_PASSWORD` y `DB_PASSWORD`, con tres contraseñas distintas entre sí, de letras, números y guiones (sin `$` ni comillas). Puedes generar cada una con `python -c "import secrets; print(secrets.token_urlsafe(32))"`.

No compartas estos valores por chat, correo ni capturas de pantalla, y no los escribas en ningún otro archivo.

### 4. Levantar la base de datos y migrar

Sigue la sección [Base de datos local](#base-de-datos-local): levanta PostgreSQL con `docker compose` desde la raíz del repositorio y luego ejecuta las migraciones desde `backend/`.

### 5. Levantar el backend

```powershell
# Desde backend/, con el entorno virtual activado
python manage.py runserver
```

La API queda en `http://127.0.0.1:8000`.

### 6. Levantar el frontend

En otra terminal:

```powershell
cd frontend
npm ci
npm run dev
```

Abre `http://localhost:4321`. En desarrollo, las llamadas a `/api` se reenvían al backend para que todo funcione desde el mismo origen, igual que en producción.

### 7. Activar las revisiones antes de cada commit

```powershell
# Desde la raíz, con el entorno virtual del backend activado
pre-commit install
```

Desde ese momento, cada `git commit` pasa por `ruff`, `gitleaks` (búsqueda de secretos) y la revisión de fin de línea. La primera vez tarda unos minutos porque descarga las herramientas.

### 8. Cargar los datos de demostración

Con la base migrada, desde `backend/` y con el entorno virtual activado:

```powershell
python manage.py cargar_demo
```

Crea, con datos ficticios, un administrador, dos docentes, el curso "2° Medio Demo" con diez alumnos (con el consentimiento del apoderado registrado) y la evaluación publicada "Prueba de demostración: ciencias", de 5 preguntas y abierta por 7 días. Nueve alumnos la rinden en NotIA y `alumno10.demo@…` en modalidad normal. Los audios se generan con el proveedor de `PROVEEDOR_VOZ`: con `prueba` son silencio; con `azure`, las voces reales.

Las contraseñas temporales aparecen **una sola vez** en la terminal y no quedan guardadas en ninguna parte: cópialas en ese momento. Al ingresar, cada persona crea su propia contraseña, y docentes y administración activan el 2FA. El comando solo funciona con la configuración de desarrollo y, si los datos ya existen, no hace nada.

## Base de datos local

PostgreSQL corre en Docker solo para desarrollo. Las contraseñas están en `backend/.env` (copia de `backend/.env.example`, nunca se sube al repositorio), por eso todos los comandos llevan `--env-file`. Desde la raíz del repositorio:

```powershell
# Levantar la base (la primera vez crea los roles notia_owner y notia_app)
docker compose --env-file backend/.env up -d

# Ver sus registros o detenerla
docker compose --env-file backend/.env logs db
docker compose --env-file backend/.env down
```

Antes de levantarla, completa en `backend/.env` las variables `POSTGRES_PASSWORD`, `DB_OWNER_PASSWORD` y `DB_PASSWORD` (las dos últimas distintas entre sí). El contenedor recibe solo esas contraseñas, el nombre de la base (`DB_NAME`) y el puerto (`DB_PORT`); las llaves de Django no entran al contenedor.

Las migraciones se ejecutan con el rol dueño del esquema y la aplicación con el rol de privilegios mínimos (desde `backend/`):

```powershell
$env:DB_ROL = 'owner'; python manage.py migrate; Remove-Item Env:DB_ROL
python manage.py runserver
```

## Pruebas y análisis

Son los mismos comandos que ejecuta el CI. Córrelos antes de abrir un pull request.

Las pruebas que usan la base necesitan PostgreSQL levantado (`docker compose --env-file backend/.env up -d`). Crean y borran su propia base, `test_notia`, sin tocar tus datos de desarrollo, y se conectan como `notia_app`, el mismo rol de privilegios mínimos que usa la aplicación. Si `pytest` tarda varios segundos por prueba, revisa que en tu `backend/.env` diga `DB_HOST=127.0.0.1` y no `localhost`.

```powershell
# Backend (desde backend/, con el entorno virtual activado)
pytest --cov
ruff check .
bandit -r apps -ll
pip-audit --require-hashes --disable-pip -r requirements/dev.txt
# Pantallas en un navegador real (Playwright), contra el backend real:
# antes, npm run build en frontend/ y una sola vez python -m playwright install chromium
pytest -m e2e

# Frontend (desde frontend/)
npm run lint
npm run check
npm test
npm run test:scripts
npm run build
npm audit --audit-level=high
```

Para cambiar una dependencia del backend, edita `requirements/base.in` o `requirements/dev.in` y vuelve a compilar con el comando que aparece al inicio de ese archivo; nunca edites los `.txt` a mano.

## Integración continua

Cada pull request y cada push a `main` ejecutan `.github/workflows/ci.yml`, con cuatro trabajos que funcionan como compuertas:

| Trabajo | Qué revisa |
| --- | --- |
| Backend | Instalación con hashes, `ruff`, `bandit`, `pip-audit`, `backend/db/roles.sql` y migraciones contra PostgreSQL, `pytest` con cobertura mínima y `manage.py check --deploy` con la configuración de producción |
| Frontend | `npm ci`, `npm audit`, ESLint, `astro check`, pruebas de `src/lib` con Vitest, pruebas del script de hashes de CSP y build |
| Semgrep | Análisis estático con las reglas de Django, Python, JavaScript, TypeScript, secretos y OWASP Top 10 |
| Secretos | `gitleaks` sobre todo el historial del repositorio |

Si un trabajo falla, el PR no se puede integrar. El CI no usa secretos: su base de datos es temporal y sus contraseñas son valores de prueba escritos en el propio workflow.

## Despliegue en Azure

NotIA corre en Azure App Service (Linux, Python 3.12), con Azure Database for PostgreSQL, Blob Storage privado, Key Vault, Azure AI Speech y Log Analytics, todo en el grupo `rg-notia` de la región `brazilsouth`. El detalle de qué protege Azure y qué protegemos nosotros está en la sección "Despliegue en Azure" de [docs/ARQUITECTURA.md](docs/ARQUITECTURA.md).

### Despliegue normal (GitHub Actions)

`.github/workflows/despliegue.yml` se ejecuta después de cada push a `main`, solo si el CI de ese commit pasó (también se puede lanzar a mano desde **Actions → Despliegue → Run workflow**):

1. Compila el frontend (`npm ci` y `npm run build`, que calcula los hashes de CSP).
2. Arma el paquete con `infra/empaquetar.py`: una lista cerrada de archivos, sin `backend/.env`, sin el entorno virtual y sin pruebas.
3. Espera la **aprobación manual** del entorno `produccion` de GitHub.
4. Entra a Azure con **OIDC** (sin contraseñas guardadas) y despliega en App Service. La identidad de GitHub solo tiene el rol Website Contributor sobre la Web App.
5. Comprueba que la aplicación responda.

En cada inicio, App Service ejecuta `backend/arranque.sh`: revisa la configuración (`check --deploy`), aplica las migraciones con `notia_owner`, borra esa contraseña del entorno y arranca gunicorn con `notia_app`.

Lo que el equipo configura una vez en GitHub (**Settings → Environments → produccion**): los revisores obligatorios y las variables `AZURE_CLIENT_ID`, `AZURE_TENANT_ID`, `AZURE_SUBSCRIPTION_ID` y `AZURE_WEBAPP_NAME`. No son secretos: identifican la identidad administrada `id-notia-github-despliegue` (el tenant de INACAP no permite crear app registrations), cuya credencial federada solo acepta tokens de este repositorio y de ese entorno. La crea `infra/configurar_github_oidc.ps1`.

### Crear la infraestructura desde cero

Desde la raíz, en PowerShell, con `az login` hecho y Docker Desktop abierto. Los scripts de `infra/` son idempotentes y no contienen secretos: los generan en memoria y los guardan directo en Key Vault, sin mostrarlos.

```powershell
# 1. Recursos (tu IP pública solo para la carga inicial de la base)
$ip = (Invoke-RestMethod https://api.ipify.org).Trim()
.\infra\crear_recursos.ps1 -IpTemporal $ip

# 2. Secretos en Key Vault y variables de la Web App (referencias de Key Vault)
.\infra\configurar_app.ps1

# 3. Roles, permisos y migraciones (psql en un contenedor temporal)
.\infra\preparar_bd.ps1

# 4. Datos de demostración: en tu propia ventana de PowerShell, porque pide
#    las contraseñas sin mostrarlas
powershell -ExecutionPolicy Bypass -File .\infra\cargar_demo_azure.ps1

# 5. Quitar la regla temporal de tu IP
az postgres flexible-server firewall-rule delete -g rg-notia -s psql-notia-515e00 -n ip-temporal-instalacion --yes
```

### Desplegar a mano (por ejemplo, el primer despliegue)

```powershell
cd frontend; npm ci; npm run build; cd ..
python infra/empaquetar.py --salida notia.zip
az webapp deploy -g rg-notia -n app-notia-515e00 --src-path notia.zip --type zip
```

### Registros

Los registros de la aplicación (JSON, sin contraseñas, tokens ni respuestas) y de HTTP van a Log Analytics (`log-notia`, 30 días). Para verlos en vivo: `az webapp log tail -g rg-notia -n app-notia-515e00`.

### Detener y volver a encender (para no gastar crédito)

```powershell
# Detener: la base deja de cobrar cómputo (Azure la vuelve a encender sola a los 7 días)
# y el plan baja a F1, que es gratis. Always On no existe en F1.
az postgres flexible-server stop -g rg-notia -n psql-notia-515e00
az webapp config set -g rg-notia -n app-notia-515e00 --always-on false
az appservice plan update -g rg-notia -n plan-notia --sku F1

# Encender
az appservice plan update -g rg-notia -n plan-notia --sku B1
az webapp config set -g rg-notia -n app-notia-515e00 --always-on true
az postgres flexible-server start -g rg-notia -n psql-notia-515e00
```

## Seguridad

Para reportar una vulnerabilidad, y para saber qué hacer ante una brecha, lee [SECURITY.md](SECURITY.md). El diseño de seguridad está en [docs/ARQUITECTURA.md](docs/ARQUITECTURA.md) y la relación entre requisitos y pruebas, en [docs/TRAZABILIDAD.md](docs/TRAZABILIDAD.md).

## Flujo de trabajo

1. Nadie trabaja directamente en `main`. La rama está protegida por el ruleset `proteger-main`: todo cambio entra por pull request, los 4 trabajos del CI (Backend, Frontend, Semgrep y Secretos) son checks obligatorios, y no se permite forzar el push ni borrar la rama.
2. Cada tarea se desarrolla en su propia rama, por ejemplo `fase1/login-api` o `docs/readme-equipo`.
3. Cada commit termina con el número de la tarea de Azure Boards, por ejemplo `Agrega bloqueo por intentos AB#12`.
4. Por acuerdo del equipo, otro integrante revisa cada PR antes de integrarlo; el ruleset no exige una aprobación mínima. La aprobación que sí es obligatoria es la del despliegue: el entorno `produccion` de GitHub no despliega hasta que lo aprueba uno de sus revisores (Javiera Quintana o Jeremías Cancino).
