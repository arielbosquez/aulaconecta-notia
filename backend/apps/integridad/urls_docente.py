from django.urls import path

from . import vistas_docente

urlpatterns = [
    path(
        "evaluaciones/<uuid:evaluacion_id>/alertas",
        vistas_docente.VistaAlertas.as_view(),
        name="docente-alertas",
    ),
]
