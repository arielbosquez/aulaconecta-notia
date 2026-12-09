"""Límite de login de la prueba de carga local (PR 5.3).

En producción, ``POST /api/auth/login`` acepta 10 peticiones por minuto por
IP (sección 12.7, RS-02). En la prueba de carga los 400 alumnos simulados
salen de un solo contenedor, es decir, de una sola IP, y el límite los
frenaría a todos en el primer minuto.

La prueba puede subirlo con la variable ``CARGA_LIMITE_LOGIN``, que solo lee
``tests/carga/ajustes.py``. La configuración de producción
(``config.settings.prod`` y ``base``) nunca la lee, y ``tests/`` no entra al
paquete que se despliega en Azure (``infra/empaquetar.py``). Además, la
configuración de carga se niega a cargar si detecta que corre en App Service.

Este módulo no importa Django, para poder probarlo sin configuración.
"""

import re
from collections.abc import Mapping

VARIABLE_LIMITE = "CARGA_LIMITE_LOGIN"
LIMITE_DE_PRODUCCION = "10/min"

# App Service define estas variables en todo sitio web que ejecuta.
VARIABLES_DE_APP_SERVICE = ("WEBSITE_SITE_NAME", "WEBSITE_INSTANCE_ID", "WEBSITE_HOSTNAME")

# El formato que entiende Django REST Framework: cantidad/periodo.
_FORMATO = re.compile(r"^[1-9][0-9]{0,5}/(s|sec|m|min|h|hour)$")


class ConfiguracionDeCargaInvalida(RuntimeError):
    """La configuración de carga no se puede usar en este entorno o con este valor."""


def revisar_que_no_es_azure(entorno: Mapping[str, str]) -> None:
    """Detiene el arranque si la configuración de carga llega a App Service."""
    encontradas = [nombre for nombre in VARIABLES_DE_APP_SERVICE if entorno.get(nombre)]
    if encontradas:
        raise ConfiguracionDeCargaInvalida(
            "La configuración de la prueba de carga no se usa en Azure App Service."
        )


def limite_de_login(entorno: Mapping[str, str]) -> str:
    """El límite de login por IP para la prueba de carga.

    Sin la variable, el mismo de producción. Con ella, el valor indicado si
    tiene el formato ``cantidad/periodo``; si no, se detiene el arranque en
    vez de dejar el login sin límite.
    """
    valor = entorno.get(VARIABLE_LIMITE, "").strip()
    if not valor:
        return LIMITE_DE_PRODUCCION
    if not _FORMATO.fullmatch(valor):
        raise ConfiguracionDeCargaInvalida(
            f"{VARIABLE_LIMITE} debe tener la forma cantidad/periodo, por ejemplo 2000/min."
        )
    return valor
