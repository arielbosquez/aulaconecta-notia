"""Rutas del proyecto.

Toda la API vive bajo ``/api/``. Cada app agrega aquí sus rutas cuando se
implementa su fase; no hay admin de Django ni vistas con templates.
"""

from django.urls import URLPattern, URLResolver, include, path

urlpatterns: list[URLPattern | URLResolver] = [
    path("api/auth/", include("apps.cuentas.urls")),
    path("api/alumno/", include("apps.voz.urls")),
    path("api/alumno/", include("apps.rendicion.urls")),
    path("api/alumno/", include("apps.resultados.urls")),
    path("api/alumno/", include("apps.integridad.urls")),
    path("api/docente/", include("apps.academico.urls_docente")),
    path("api/docente/", include("apps.evaluaciones.urls_docente")),
    path("api/docente/", include("apps.integridad.urls_docente")),
    path("api/docente/", include("apps.rendicion.urls_docente")),
    path("api/docente/", include("apps.resultados.urls_docente")),
]

# Errores que Django resuelve fuera de una vista (ruta inexistente, fallo
# inesperado): JSON genérico en español, sin trazas ni páginas HTML.
handler400 = "apps.core.errores.error_400"
handler403 = "apps.core.errores.error_403"
handler404 = "apps.core.errores.error_404"
handler500 = "apps.core.errores.error_500"
