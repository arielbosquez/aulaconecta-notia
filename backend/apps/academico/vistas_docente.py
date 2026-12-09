"""Base del panel docente y su portada: ``/api/docente/…`` (sección 10 y 11).

Qué ve un docente (decisión del PR 3.4, sección 10 de la arquitectura): las
evaluaciones de los cursos en que hace clases **en la misma asignatura**. Un
docente de Historia del mismo curso no ve ni modifica la prueba de Ciencias.
De ahí salen los alumnos, intentos y resultados que puede tocar: siempre a
través de una evaluación suya.

Todas las consultas se filtran por el docente de la sesión. Lo que no es suyo
responde 404 igual que lo que no existe (no se confirma que existe), y si
existe queda en la bitácora como acceso denegado.
"""

from django.db.models import Count, Exists, OuterRef, Q
from django.utils import timezone
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.cuentas.limites import LimitePorUsuario
from apps.cuentas.permisos import PERMISOS_DEL_DOCENTE
from apps.evaluaciones.models import AsignacionPrueba, EstadoEvaluacion, Evaluacion
from apps.integridad.models import (
    TIPOS_DE_ALERTA,
    EstadoSolicitud,
    EventoIntegridad,
    SolicitudAlumno,
)
from apps.rendicion.models import EstadoIntento, Intento
from apps.rendicion.vistas import no_encontrado

from .models import CursoDocente

# Un docente nunca tiene tantos cursos ni evaluaciones; los topes evitan
# respuestas desmedidas si los datos crecen.
MAXIMO_CURSOS = 50
MAXIMO_EVALUACIONES_POR_CURSO = 100


class VistaDocente(APIView):
    """Base de los endpoints del docente: sesión completa (con 2FA), rol docente y límite."""

    permission_classes = PERMISOS_DEL_DOCENTE
    throttle_classes = [LimitePorUsuario]


def evaluaciones_del_docente(docente):
    """Las evaluaciones de los cursos y asignaturas en que el docente hace clases."""
    dicta = CursoDocente.objects.filter(
        curso=OuterRef("curso"), docente=docente, asignatura=OuterRef("asignatura")
    )
    return Evaluacion.objects.filter(Exists(dicta))


def evaluacion_del_docente(peticion, evaluacion_id, *, bloquear: bool = False) -> Evaluacion:
    """La evaluación, si es del docente de la sesión; si no, 404 (y bitácora si existe)."""
    consulta = evaluaciones_del_docente(peticion.user).filter(pk=evaluacion_id)
    if bloquear:
        consulta = consulta.select_for_update(of=("self",))
    evaluacion = consulta.select_related("curso").first()
    if evaluacion is None:
        raise no_encontrado(peticion, Evaluacion, evaluacion_id)
    return evaluacion


def ventana(evaluacion: Evaluacion, ahora) -> str:
    """En qué momento está la evaluación según la hora del servidor."""
    if evaluacion.estado == EstadoEvaluacion.BORRADOR:
        return "BORRADOR"
    if evaluacion.estado == EstadoEvaluacion.CERRADA or ahora > evaluacion.fin:
        return "TERMINADA"
    if ahora < evaluacion.inicio:
        return "PROXIMA"
    return "ABIERTA"


def evaluacion_para_docente(evaluacion: Evaluacion, ahora) -> dict:
    """Datos de cabecera de una evaluación, comunes a todas las pantallas del docente."""
    return {
        "id": str(evaluacion.id),
        "titulo": evaluacion.titulo,
        "asignatura": evaluacion.asignatura,
        "curso": {"id": str(evaluacion.curso_id), "nombre": evaluacion.curso.nombre},
        "estado": evaluacion.estado,
        "ventana": ventana(evaluacion, ahora),
        "inicio": evaluacion.inicio,
        "fin": evaluacion.fin,
    }


def nombre_de(usuario) -> dict:
    """Solo lo que el docente necesita para reconocer a un alumno (sección 13)."""
    return {"id": str(usuario.id), "nombres": usuario.nombres, "apellidos": usuario.apellidos}


def _contar(consulta, campo: str) -> dict:
    return {fila[campo]: fila["n"] for fila in consulta.values(campo).annotate(n=Count("pk"))}


class VistaCursos(VistaDocente):
    """``GET docente/cursos``: la portada del docente.

    Sus cursos, las asignaturas que dicta en cada uno y, por curso, sus
    evaluaciones con su estado y lo que necesita atención: alumnos asignados,
    intentos terminados o en curso, alertas sin revisar y avisos pendientes.
    """

    def get(self, request):
        ahora = timezone.now()
        dictados = list(
            CursoDocente.objects.filter(docente=request.user, curso__activo=True)
            .select_related("curso")
            .order_by("-curso__anio", "curso__nombre", "asignatura")
        )
        cursos: dict = {}
        for dictado in dictados:
            curso = cursos.setdefault(
                dictado.curso_id,
                {"curso": dictado.curso, "asignaturas": [], "evaluaciones": []},
            )
            curso["asignaturas"].append(dictado.asignatura)
        cursos = dict(list(cursos.items())[:MAXIMO_CURSOS])

        evaluaciones = list(
            evaluaciones_del_docente(request.user)
            .filter(curso_id__in=cursos.keys())
            .order_by("-inicio")
        )
        ids = [evaluacion.id for evaluacion in evaluaciones]
        asignados = _contar(AsignacionPrueba.objects.filter(evaluacion_id__in=ids), "evaluacion_id")
        intentos = Intento.objects.filter(evaluacion_id__in=ids)
        en_curso = _contar(intentos.filter(estado=EstadoIntento.EN_CURSO), "evaluacion_id")
        terminados = _contar(intentos.filter(~Q(estado=EstadoIntento.EN_CURSO)), "evaluacion_id")
        alertas = _contar(
            EventoIntegridad.objects.filter(
                intento__evaluacion_id__in=ids, tipo__in=TIPOS_DE_ALERTA, revisado=False
            ),
            "intento__evaluacion_id",
        )
        avisos = _contar(
            SolicitudAlumno.objects.filter(
                evaluacion_id__in=ids, estado=EstadoSolicitud.PENDIENTE
            ),
            "evaluacion_id",
        )
        for evaluacion in evaluaciones:
            lista = cursos[evaluacion.curso_id]["evaluaciones"]
            if len(lista) >= MAXIMO_EVALUACIONES_POR_CURSO:
                continue
            lista.append(
                {
                    "id": str(evaluacion.id),
                    "titulo": evaluacion.titulo,
                    "asignatura": evaluacion.asignatura,
                    "estado": evaluacion.estado,
                    "ventana": ventana(evaluacion, ahora),
                    "inicio": evaluacion.inicio,
                    "fin": evaluacion.fin,
                    "asignados": asignados.get(evaluacion.id, 0),
                    "en_curso": en_curso.get(evaluacion.id, 0),
                    "terminados": terminados.get(evaluacion.id, 0),
                    "alertas_sin_revisar": alertas.get(evaluacion.id, 0),
                    "avisos_pendientes": avisos.get(evaluacion.id, 0),
                }
            )
        return Response(
            {
                "cursos": [
                    {
                        "id": str(datos["curso"].id),
                        "nombre": datos["curso"].nombre,
                        "anio": datos["curso"].anio,
                        "asignaturas": datos["asignaturas"],
                        "evaluaciones": datos["evaluaciones"],
                    }
                    for datos in cursos.values()
                ]
            }
        )

