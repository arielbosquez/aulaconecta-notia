"""Asignación de modalidad por alumno (CU-11): ``docente/evaluaciones/{id}/asignaciones``.

- ``GET``: los alumnos del curso, con su modalidad y si ya empezaron la prueba.
- ``PUT``: cambia la modalidad (NotIA o normal) de uno o más alumnos.

**Sin motivo** (sección 13, Ley 21.719): el serializador solo acepta el alumno
y la modalidad, y rechaza cualquier otro campo (``motivo``, ``observacion``…).
Por qué un alumno rinde en modalidad normal lo sabe el colegio fuera del
sistema. Cada cambio queda en la bitácora con quién, cuándo y qué modalidad.

Un alumno que ya empezó la prueba no cambia de modalidad: su intento copió la
modalidad al iniciar (sección 6) y cambiar la asignación no lo afectaría.
"""

from django.db import transaction
from django.db.models import Exists, OuterRef, Q
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.response import Response

from apps.academico.models import Matricula
from apps.academico.vistas_docente import (
    VistaDocente,
    evaluacion_del_docente,
    evaluacion_para_docente,
    nombre_de,
)
from apps.auditoria.models import Accion
from apps.auditoria.servicios import registrar
from apps.core.errores import ErrorApi
from apps.core.serializadores import SerializadorEstricto
from apps.cuentas.models import Rol, Usuario
from apps.integridad.models import EstadoSolicitud, SolicitudAlumno, TipoSolicitud
from apps.rendicion.models import Intento

from .models import AsignacionPrueba, EstadoEvaluacion, Evaluacion, Modalidad

# Un curso chileno tiene a lo más 45 alumnos; el tope deja margen.
MAXIMO_CAMBIOS_POR_ENVIO = 60


class SerializadorCambio(SerializadorEstricto):
    alumno = serializers.UUIDField()
    modalidad = serializers.ChoiceField(choices=Modalidad.choices)


class SerializadorAsignaciones(SerializadorEstricto):
    asignaciones = serializers.ListField(
        child=SerializadorCambio(), min_length=1, max_length=MAXIMO_CAMBIOS_POR_ENVIO
    )

    def validate_asignaciones(self, cambios):
        alumnos = [cambio["alumno"] for cambio in cambios]
        if len(set(alumnos)) != len(alumnos):
            raise serializers.ValidationError("Cada alumno puede aparecer una sola vez.")
        return cambios


def _alumnos_del_curso(evaluacion: Evaluacion):
    """Los alumnos con matrícula activa en el curso, más los ya asignados a la prueba."""
    matriculado = Matricula.objects.filter(
        curso_id=evaluacion.curso_id, alumno=OuterRef("pk"), activa=True
    )
    asignado = AsignacionPrueba.objects.filter(evaluacion=evaluacion, alumno=OuterRef("pk"))
    return Usuario.objects.filter(Q(Exists(matriculado)) | Q(Exists(asignado)), rol=Rol.ALUMNO)


def asignaciones_para_docente(evaluacion: Evaluacion, ahora) -> dict:
    asignaciones = {
        asignacion.alumno_id: asignacion for asignacion in evaluacion.asignaciones.all()
    }
    intentos = dict(
        Intento.objects.filter(evaluacion=evaluacion).values_list("alumno_id", "estado")
    )
    pidieron_otra = set(
        SolicitudAlumno.objects.filter(
            evaluacion=evaluacion,
            tipo=TipoSolicitud.NECESITO_OTRA_MODALIDAD,
            estado=EstadoSolicitud.PENDIENTE,
        ).values_list("alumno_id", flat=True)
    )
    alumnos = _alumnos_del_curso(evaluacion).order_by("apellidos", "nombres")
    return {
        "evaluacion": evaluacion_para_docente(evaluacion, ahora),
        "editable": evaluacion.estado != EstadoEvaluacion.CERRADA,
        "alumnos": [
            {
                **nombre_de(alumno),
                "modalidad": (
                    asignaciones[alumno.id].modalidad if alumno.id in asignaciones else None
                ),
                "intento": intentos.get(alumno.id),
                "pidio_otra_modalidad": alumno.id in pidieron_otra,
            }
            for alumno in alumnos
        ],
    }


class VistaAsignaciones(VistaDocente):
    def get(self, request, evaluacion_id):
        evaluacion = evaluacion_del_docente(request, evaluacion_id)
        return Response(asignaciones_para_docente(evaluacion, timezone.now()))

    def put(self, request, evaluacion_id):
        datos = SerializadorAsignaciones(data=request.data)
        datos.is_valid(raise_exception=True)
        cambios = {
            cambio["alumno"]: cambio["modalidad"] for cambio in datos.validated_data["asignaciones"]
        }
        ahora = timezone.now()

        evaluacion_del_docente(request, evaluacion_id)
        with transaction.atomic():
            # La evaluación queda bloqueada: dos docentes (o dos pestañas)
            # asignando a la vez se atienden uno después del otro.
            evaluacion = evaluacion_del_docente(request, evaluacion_id, bloquear=True)
            if evaluacion.estado == EstadoEvaluacion.CERRADA:
                raise ErrorApi(
                    "evaluacion_cerrada",
                    "La evaluación está cerrada: ya no se cambian modalidades.",
                    estado=status.HTTP_409_CONFLICT,
                )
            validos = set(_alumnos_del_curso(evaluacion).values_list("pk", flat=True))
            if not set(cambios) <= validos:
                raise serializers.ValidationError(
                    {"asignaciones": ["Uno de los alumnos no pertenece a este curso."]}
                )
            # Bloquear las asignaciones existentes ordena este cambio con el
            # "Empezar" del alumno, que también las bloquea (rendicion.vistas).
            existentes = {
                asignacion.alumno_id: asignacion
                for asignacion in AsignacionPrueba.objects.select_for_update().filter(
                    evaluacion=evaluacion, alumno_id__in=cambios.keys()
                )
            }
            iniciados = Intento.objects.filter(evaluacion=evaluacion, alumno_id__in=cambios.keys())
            for alumno_id in iniciados.values_list("alumno_id", flat=True):
                asignada = existentes.get(alumno_id)
                if asignada is None or asignada.modalidad != cambios[alumno_id]:
                    raise ErrorApi(
                        "intento_iniciado",
                        "Un alumno ya empezó la prueba: su modalidad no se puede cambiar.",
                        estado=status.HTTP_409_CONFLICT,
                    )

            for alumno_id, modalidad in cambios.items():
                asignacion = existentes.get(alumno_id)
                anterior = asignacion.modalidad if asignacion else None
                if anterior == modalidad:
                    continue
                if asignacion is None:
                    asignacion = AsignacionPrueba.objects.create(
                        evaluacion=evaluacion,
                        alumno_id=alumno_id,
                        modalidad=modalidad,
                        asignada_por=request.user,
                    )
                else:
                    asignacion.modalidad = modalidad
                    asignacion.asignada_por = request.user
                    asignacion.asignada_en = ahora
                    asignacion.save(update_fields=["modalidad", "asignada_por", "asignada_en"])
                # Si el alumno había pedido otra modalidad, el cambio lo atiende.
                SolicitudAlumno.objects.filter(
                    alumno_id=alumno_id,
                    evaluacion=evaluacion,
                    tipo=TipoSolicitud.NECESITO_OTRA_MODALIDAD,
                    estado=EstadoSolicitud.PENDIENTE,
                ).update(estado=EstadoSolicitud.ATENDIDA, atendida_por=request.user)
                registrar(
                    Accion.MODALIDAD_ASIGNADA,
                    actor=request.user,
                    peticion=request,
                    objeto=asignacion,
                    detalle={
                        "evaluacion": str(evaluacion.id),
                        "alumno": str(alumno_id),
                        "modalidad": modalidad,
                        "anterior": anterior,
                    },
                )
        return Response(asignaciones_para_docente(evaluacion, ahora))
