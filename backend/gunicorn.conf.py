"""Configuración de gunicorn en Azure App Service (PR 5.2).

La usa backend/arranque.sh. El plan B1 tiene un núcleo: tres workers
síncronos atienden mientras uno espera a la base o a Azure AI Speech.
"""

import os

# App Service envía el tráfico al puerto que indica PORT (8000 por omisión).
bind = f"0.0.0.0:{os.environ.get('PORT', '8000')}"
workers = int(os.environ.get("WEB_CONCURRENCY", "3"))

# Publicar una evaluación genera los audios de todas sus preguntas con Azure
# AI Speech (10 s por llamada y hasta 2 reintentos, sección 12.5).
timeout = 120
graceful_timeout = 30
keepalive = 5

# Cada worker se renueva cada cierta cantidad de peticiones, con un margen
# al azar para que no se reinicien todos a la vez.
max_requests = 1000
max_requests_jitter = 100

# Sin registro de accesos propio: App Service ya registra cada petición HTTP
# (AppServiceHTTPLogs, en Log Analytics) y así las URL no se anotan dos veces.
# Los errores de gunicorn salen por stderr, que App Service también recoge.
accesslog = None
errorlog = "-"
loglevel = "info"

# La IP real del cliente la decide Django (apps/core/red.py, con
# PROXIES_DE_CONFIANZA); gunicorn no confía en cabeceras de reenvío.
forwarded_allow_ips = "127.0.0.1"
