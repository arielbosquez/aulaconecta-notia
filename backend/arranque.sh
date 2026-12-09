#!/usr/bin/env bash
# NotIA · Comando de arranque en Azure App Service (PR 5.2).
#
# App Service lo ejecuta en cada inicio del contenedor, con el comando de
# inicio "bash arranque.sh", desde la carpeta del paquete desplegado y con el
# entorno virtual que Oryx creó a partir de requirements.txt ya activado.
#
# 1. Aplica las migraciones con notia_owner, el único rol que puede crear y
#    alterar tablas. Sus credenciales llegan como referencias de Key Vault en
#    DB_OWNER_USER y DB_OWNER_PASSWORD.
# 2. Borra esas dos variables del entorno: los procesos de la aplicación nunca
#    ven la contraseña del dueño del esquema.
# 3. Arranca gunicorn con notia_app (DB_USER y DB_PASSWORD), el rol de
#    privilegios mínimos.
#
# No hay collectstatic: Django no tiene django.contrib.staticfiles. Las
# pantallas son el build de Astro (frontend_dist/), que WhiteNoise sirve tal
# cual, y sus hashes de CSP (csp-hashes.json) vienen calculados en el paquete.
#
# Nunca imprime variables de entorno ni contraseñas.

set -euo pipefail

cd "$(dirname "$0")"
PAQUETE="$(pwd)"

# Las pantallas y los hashes de CSP van dentro del paquete, junto al backend.
export FRONTEND_DIST="$PAQUETE/frontend_dist"
export CSP_ARCHIVO_HASHES="$PAQUETE/csp-hashes.json"
if [[ ! -f "$FRONTEND_DIST/index.html" || ! -f "$CSP_ARCHIVO_HASHES" ]]; then
    echo "arranque.sh: faltan frontend_dist/ o csp-hashes.json en el paquete; no se inicia." >&2
    exit 1
fi

: "${DB_OWNER_USER:?arranque.sh: falta DB_OWNER_USER}"
: "${DB_OWNER_PASSWORD:?arranque.sh: falta DB_OWNER_PASSWORD}"

echo "arranque.sh: revisando la configuración de producción."
python manage.py check --deploy

echo "arranque.sh: aplicando migraciones con el rol dueño del esquema."
DB_USER="$DB_OWNER_USER" DB_PASSWORD="$DB_OWNER_PASSWORD" python manage.py migrate --no-input

# Desde aquí, la contraseña del dueño ya no existe en el entorno.
unset DB_OWNER_USER DB_OWNER_PASSWORD

echo "arranque.sh: iniciando gunicorn con el rol de la aplicación."
exec gunicorn config.wsgi:application --config gunicorn.conf.py
