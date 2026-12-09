"""Intentos vistos por el docente (CU-12 y CU-14): ``/api/docente/intentos/{id}…``.

- ``GET``: el intento con cada pregunta (texto incluido: el docente sí lo
  ve) y sus eventos de integridad, con la hora del servidor.
- ``POST …/revisar``: marca como revisadas sus alertas.
- ``POST …/reabrir``: reabre preguntas no respondidas (regla 9).

El docente solo llega a intentos de sus evaluaciones; lo demás es 404. Antes
de mostrar o reabrir, el intento se pone al día con la hora del servidor
(regla 10): un intento abierto con la ventana vencida se cierra aquí.
"""

from django.utils import timezone
from rest_framework import serializers
from rest_framework.response import Response

from apps.academico.vistas_docente import (
    VistaDocente,
    evaluacion_para_docente,
    evaluaciones_del_docente,
    nombre_de,
)
from apps.auditoria.models import Accion
from apps.auditoria.servicios import registrar
from apps.core.serializadores import SerializadorEstricto
from apps.evaluaciones.models import EstadoEvaluacion
from apps.integridad.models import TIPOS_DE_ALERTA, EventoIntegridad

from . import motor
from .models import EstadoRespuesta, Intento
from .vistas import no_encontrado

# Un intento tiene a lo más 60 eventos por minuto; el tope deja ver varias horas.
MAXIMO_EVENTOS = 500
MAXIMO_PREGUNTAS_POR_REAPERTURA = 200


class SerializadorReapertura(SerializadorEstricto):
    respuestas = serializers.ListField(
        child=serializers.UUIDField(), min_length=1, max_length=MAXIMO_PREGUNTAS_POR_REAPERTURA
    )


def _consulta(peticion, intento_id):
    return Intento.objects.filter(
        pk=intento_id, evaluacion__in=evaluaciones_del_docente(peticion.user)
    )


def _operar(peticion, intento_id, operacion) -> Intento:
    estado = motor.operar(_consulta(peticion, intento_id), operacion)
    if estado is None:
        raise no_encontrado(peticion, Intento, intento_id)
    return estado.intento


def intento_para_docente(intento: Intento, ahora) -> dict:
    respuestas = list(
        intento.respuestas.select_related("pregunta", "alternativa").order_by("orden_presentacion")
    )
    numero_de = {respuesta.id: respuesta.orden_presentacion for respuesta in respuestas}
    eventos = list(
        EventoIntegridad.objects.filter(intento=intento).order_by("registrado_en", "id")[
            :MAXIMO_EVENTOS
        ]
    )
    evaluacion = intento.evaluacion
    reabrible = (
        not intento.en_curso
        and evaluacion.estado == EstadoEvaluacion.PUBLICADA
        and ahora < evaluacion.fin
    )
    return {
        "id": str(intento.id),
        "evaluacion": evaluacion_para_docente(evaluacion, ahora),
        "alumno": nombre_de(intento.alumno),
        "estado": intento.estado,
        "modalidad": intento.modalidad,
        "voz": intento.voz or None,
        "iniciado_en": intento.iniciado_en,
        "finalizado_en": intento.finalizado_en,
        "reabierto_en": intento.reabierto_en,
        "reabierto_por": (
            f"{intento.reabierto_por.nombres} {intento.reabierto_por.apellidos}"
            if intento.reabierto_por
            else None
        ),
        "se_puede_reabrir": reabrible,
        "preguntas": [
            {
                "ref": str(respuesta.id),
                "numero": respuesta.orden_presentacion,
                "orden": respuesta.pregunta.orden,
                "texto": respuesta.pregunta.texto,
                "anulada": respuesta.pregunta.anulada,
                "estado": respuesta.estado,
                "tiempo_segundos": respuesta.pregunta.tiempo_segundos,
                "segundos_usados": str(respuesta.segundos_usados),
                "repeticiones_audio": respuesta.repeticiones_audio,
                "correcta": (
                    respuesta.alternativa.es_correcta
                    if respuesta.estado == EstadoRespuesta.RESPONDIDA
                    else None
                ),
                "reabrible": reabrible and respuesta.estado in motor.ESTADOS_REABRIBLES,
            }
            for respuesta in respuestas
        ],
        "eventos": [
            {
                "tipo": evento.tipo,
                "registrado_en": evento.registrado_en,
                "duracion_ms": evento.duracion_ms,
                "pregunta": numero_de.get(evento.respuesta_id),
                "alerta": evento.tipo in TIPOS_DE_ALERTA,
                "revisado": evento.revisado,
            }
            for evento in eventos
        ],
    }


class VistaIntentoDocente(VistaDocente):
    """``GET docente/intentos/{id}``."""

    def get(self, request, intento_id):
        ahora = timezone.now()
        intento = _operar(
            request, intento_id, lambda bloqueado: motor.sincronizar(bloqueado, ahora)
        )
        return Response(intento_para_docente(intento, ahora))


class VistaRevisarAlertas(VistaDocente):
    """``POST docente/intentos/{id}/revisar``: el docente ya vio sus alertas."""

    def post(self, request, intento_id):
        intento = _consulta(request, intento_id).first()
        if intento is None:
            raise no_encontrado(request, Intento, intento_id)
        revisados = EventoIntegridad.objects.filter(
            intento=intento, tipo__in=TIPOS_DE_ALERTA, revisado=False
        ).update(revisado=True)
        return Response({"revisados": revisados})


class VistaReabrir(VistaDocente):
    """``POST docente/intentos/{id}/reabrir`` con ``{respuestas: [ref, …]}``."""

    def post(self, request, intento_id):
        datos = SerializadorReapertura(data=request.data)
        datos.is_valid(raise_exception=True)
        ahora = timezone.now()
        reabiertas: list[int] = []

        def reabrir(intento):
            reabiertas.extend(
                motor.reabrir(intento, datos.validated_data["respuestas"], request.user, ahora)
            )
            registrar(
                Accion.INTENTO_REABIERTO,
                actor=request.user,
                peticion=request,
                objeto=intento,
                detalle={
                    "evaluacion": str(intento.evaluacion_id),
                    "alumno": str(intento.alumno_id),
                    "preguntas": reabiertas,
                },
            )

        intento = _operar(request, intento_id, reabrir)
        return Response(intento_para_docente(intento, ahora))
