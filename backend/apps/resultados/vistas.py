"""Notas del alumno: ``/api/alumno/…``.

- ``GET resultados``: las notas publicadas y, por cada una, si su revisión
  está disponible.
- ``GET evaluaciones/{id}/revision``: la revisión de su prueba (AB#76), solo
  si se cumplen todas las condiciones de ``revision.py``; si no, 404.
"""

from django.utils import timezone
from rest_framework.exceptions import NotFound
from rest_framework.response import Response

from apps.evaluaciones.models import AsignacionPrueba, Evaluacion
from apps.rendicion.vistas import VistaAlumno, no_encontrado

from .models import EstadoResultado, Resultado
from .revision import revision_disponible, revision_para_alumno

MAXIMO_RESULTADOS_LISTADOS = 100


def _texto(valor) -> str | None:
    return None if valor is None else str(valor)


class VistaResultadosDelAlumno(VistaAlumno):
    """Solo los resultados que el docente ya publicó (regla 14).

    Un resultado calculado pero no publicado no aparece: ni su nota ni que
    existe. Qué preguntas estuvieron buenas o malas solo se ve en la
    revisión, cuando el servidor la habilita (``revision_disponible``).
    """

    def get(self, request):
        ahora = timezone.now()
        resultados = (
            Resultado.objects.filter(
                asignacion__alumno=request.user, estado=EstadoResultado.PUBLICADO
            )
            .select_related("asignacion__evaluacion", "intento")
            .order_by("-publicado_en")[:MAXIMO_RESULTADOS_LISTADOS]
        )
        return Response(
            {
                "resultados": [
                    {
                        "evaluacion": {
                            "id": str(resultado.asignacion.evaluacion.id),
                            "titulo": resultado.asignacion.evaluacion.titulo,
                            "asignatura": resultado.asignacion.evaluacion.asignatura,
                        },
                        # Como texto ("6.5"): un decimal exacto, no un número de coma flotante.
                        "nota": _texto(resultado.nota),
                        "porcentaje": _texto(resultado.porcentaje),
                        "publicado_en": resultado.publicado_en,
                        "revision_disponible": revision_disponible(
                            resultado, request.user, ahora
                        ),
                    }
                    for resultado in resultados
                ]
            }
        )


class VistaRevisionDelAlumno(VistaAlumno):
    """``GET alumno/evaluaciones/{id}/revision``.

    Una evaluación que no está asignada al alumno responde 404 (y, si
    existe, queda en la bitácora como acceso denegado). Una suya que aún no
    cumple las condiciones también responde 404, el mismo, sin decir cuál
    falta: no revela si la nota existe ni si el docente la habilitó.
    """

    def get(self, request, evaluacion_id):
        asignada = AsignacionPrueba.objects.filter(
            evaluacion_id=evaluacion_id, alumno=request.user
        ).exists()
        if not asignada:
            raise no_encontrado(request, Evaluacion, evaluacion_id)
        resultado = (
            Resultado.objects.filter(
                asignacion__evaluacion_id=evaluacion_id,
                asignacion__alumno=request.user,
                estado=EstadoResultado.PUBLICADO,
            )
            .select_related("asignacion__evaluacion", "intento")
            .first()
        )
        if resultado is None or not revision_disponible(resultado, request.user, timezone.now()):
            raise NotFound()
        return Response(revision_para_alumno(resultado))
