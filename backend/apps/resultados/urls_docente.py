from django.urls import path

from . import vistas_docente

urlpatterns = [
    path(
        "evaluaciones/<uuid:evaluacion_id>/resultados",
        vistas_docente.VistaResultadosDocente.as_view(),
        name="docente-resultados",
    ),
    path(
        "preguntas/<uuid:pregunta_id>/anular",
        vistas_docente.VistaAnularPregunta.as_view(),
        name="docente-anular",
    ),
    path(
        "preguntas/<uuid:pregunta_id>/corregir",
        vistas_docente.VistaCorregirPregunta.as_view(),
        name="docente-corregir",
    ),
    path(
        "evaluaciones/<uuid:evaluacion_id>/alumnos/<uuid:alumno_id>/sin-nota",
        vistas_docente.VistaSinNota.as_view(),
        name="docente-sin-nota",
    ),
    path(
        "evaluaciones/<uuid:evaluacion_id>/publicar-notas",
        vistas_docente.VistaPublicarNotas.as_view(),
        name="docente-publicar-notas",
    ),
    path(
        "evaluaciones/<uuid:evaluacion_id>/revision",
        vistas_docente.VistaPermitirRevision.as_view(),
        name="docente-permitir-revision",
    ),
    path(
        "evaluaciones/<uuid:evaluacion_id>/resultados.csv",
        vistas_docente.VistaResultadosCsv.as_view(),
        name="docente-resultados-csv",
    ),
]
