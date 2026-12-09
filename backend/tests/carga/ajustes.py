"""Configuración de la prueba de carga local (PR 5.3). Nunca se usa en Azure.

Es la configuración de producción (``config.settings.prod``) completa, con
las mismas cookies con prefijo, HTTPS obligatorio, HSTS, TLS hacia la base,
conexiones persistentes, CSP y límites, salvo tres cambios que exige correr
en un computador y no en Azure:

1. **Almacenamiento local.** Los audios van a la carpeta privada de
   ``config.settings.base`` (``backend/privado``, ``/app/privado`` en el
   contenedor) en vez de Blob Storage, porque la identidad administrada solo
   existe en Azure.
2. **Límite de login configurable** con ``CARGA_LIMITE_LOGIN`` (ver
   ``tests/carga/limite.py``): los 400 alumnos simulados comparten una IP.
   Los demás límites (2FA y 300 peticiones por minuto por usuario) quedan
   como en producción.
3. **Se niega a cargar en App Service**, para que nadie la use allá.

La voz usa el proveedor ``prueba`` (``PROVEEDOR_VOZ=prueba``): audios MP3
generados sin red, para no gastar la cuota de Azure AI Speech.
"""

import os

from config.settings.prod import *  # noqa: F403
from config.settings.prod import CARPETA_PRIVADA, REST_FRAMEWORK

from .limite import limite_de_login, revisar_que_no_es_azure

revisar_que_no_es_azure(os.environ)

_ALMACENAMIENTO_DE_CARGA = {
    "BACKEND": "apps.core.almacenamiento.AlmacenamientoLocalPrivado",
    "OPTIONS": {"location": str(CARPETA_PRIVADA)},
}
STORAGES = {"default": _ALMACENAMIENTO_DE_CARGA, "privado": _ALMACENAMIENTO_DE_CARGA}

REST_FRAMEWORK = {
    **REST_FRAMEWORK,
    "DEFAULT_THROTTLE_RATES": {
        **REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"],
        "login": limite_de_login(os.environ),
    },
}
