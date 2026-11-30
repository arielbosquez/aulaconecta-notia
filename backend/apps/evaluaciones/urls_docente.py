from django.urls import path

from . import vistas_docente

urlpatterns = [
    path(
        "evaluaciones/<uuid:evaluacion_id>/asignaciones",
        vistas_docente.VistaAsignaciones.as_view(),
        name="docente-asignaciones",
    ),
]
