from django.urls import path

from . import vistas_docente

urlpatterns = [
    path(
        "evaluaciones/<uuid:evaluacion_id>/resultados",
        vistas_docente.VistaResultadosDocente.as_view(),
        name="docente-resultados",
    ),
]
