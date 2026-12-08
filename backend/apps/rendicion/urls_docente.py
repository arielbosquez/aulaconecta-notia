from django.urls import path

from . import vistas_docente

urlpatterns = [
    path(
        "intentos/<uuid:intento_id>",
        vistas_docente.VistaIntentoDocente.as_view(),
        name="docente-intento",
    ),
    path(
        "intentos/<uuid:intento_id>/revisar",
        vistas_docente.VistaRevisarAlertas.as_view(),
        name="docente-revisar",
    ),
    path(
        "intentos/<uuid:intento_id>/reabrir",
        vistas_docente.VistaReabrir.as_view(),
        name="docente-reabrir",
    ),
]
