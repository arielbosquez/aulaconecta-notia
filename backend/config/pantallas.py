"""Cabeceras de caché de las pantallas (el build de Astro que sirve WhiteNoise).

WhiteNoise, fuera de DEBUG, entrega cada archivo con ``max-age=60, public``.
Para el HTML eso no conviene: cada pantalla trae scripts en línea cuyo hash
está en la CSP del servidor. Después de un despliegue, un navegador que
reutilizara durante 60 segundos el HTML anterior quedaría con scripts que la
CSP nueva bloquea. Con ``no-cache`` el navegador siempre revalida (con la
ETag, sin volver a descargar si no cambió) y recibe el HTML vigente.

Los archivos de ``/_astro/`` llevan un hash en el nombre: WhiteNoise los marca
como inmutables y esta función no los toca.

Sin imports de Django: la configuración la usa directamente.
"""

SIN_CACHE = "no-cache"


def cabeceras_de_pantallas(cabeceras, ruta: str, url: str) -> None:
    """``WHITENOISE_ADD_HEADERS_FUNCTION``: el HTML siempre se revalida."""
    if ruta.endswith(".html"):
        cabeceras["Cache-Control"] = SIN_CACHE
