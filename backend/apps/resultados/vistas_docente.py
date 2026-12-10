"""Resultados y notas de una evaluación para el docente (CU-13): ``/api/docente/…``.

- ``GET evaluaciones/{id}/resultados``: por alumno y por pregunta. El
  docente sí ve el texto de cada pregunta y cuál alternativa es la correcta.
- ``POST preguntas/{id}/anular`` y ``…/corregir``: anula (o rehabilita) una
  pregunta o cambia su alternativa correcta, y recalcula las notas de toda la
  evaluación con ``fn_calcular_resultado`` (sección 9). Queda en la bitácora.
- ``POST evaluaciones/{id}/alumnos/{alumno}/sin-nota``: marca (o desmarca) el
  resultado de un alumno como "sin nota".
- ``POST evaluaciones/{id}/publicar-notas``: publica las notas calculadas.
  Solo entonces el alumno ve la suya (regla 14).
- ``GET evaluaciones/{id}/resultados.csv``: la planilla de notas, protegida
  contra inyección de fórmulas (sección 12.6). Queda en la bitácora.
- ``POST evaluaciones/{id}/revision``: permite (o deja de permitir) que los
  alumnos revisen su prueba cuando la ventana cerró y su nota está publicada
  (AB#76). Queda en la bitácora.

Puntajes, porcentajes, notas y promedios los calcula el servidor (la nota,
con ``fn_calcular_resultado``): el navegador solo los muestra.
"""

from decimal import ROUND_HALF_UP, Decimal
from string import ascii_uppercase

from django.db import transaction
from django.db.models import Avg, Count, Q
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound
from rest_framework.response import Response

from apps.academico.vistas_docente import (
    VistaDocente,
    evaluacion_del_docente,
    evaluacion_para_docente,
    evaluaciones_del_docente,
    nombre_de,
)
from apps.auditoria.models import Accion
from apps.auditoria.servicios import registrar
from apps.core.errores import ErrorApi
from apps.core.serializadores import SerializadorEstricto
from apps.evaluaciones.models import EstadoEvaluacion, Evaluacion, Pregunta
from apps.rendicion.models import EstadoIntento, EstadoRespuesta, Intento, Respuesta
from apps.rendicion.vistas import no_encontrado

from .exportacion import armar_csv, decimal_chileno, nombre_de_archivo
from .models import EstadoResultado, Resultado
from .servicios import cerrar_vencidos, recalcular_evaluacion

UN_DECIMAL = Decimal("0.1")


def _texto(valor) -> str | None:
    """Un decimal exacto como texto ("6.5"), nunca un número de coma flotante."""
    return None if valor is None else str(valor)


def _porcentaje(parte: int, total: int) -> str | None:
    if not total:
        return None
    return str((Decimal(100 * parte) / Decimal(total)).quantize(UN_DECIMAL, ROUND_HALF_UP))


def _alumnos(evaluacion: Evaluacion, asignaciones, intentos) -> list[dict]:
    resultados = {
        resultado.asignacion_id: resultado
        for resultado in Resultado.objects.filter(asignacion__evaluacion=evaluacion)
    }
    alumnos = []
    for asignacion in asignaciones:
        resultado = resultados.get(asignacion.id)
        intento = intentos.get(asignacion.alumno_id)
        alumnos.append(
            {
                **nombre_de(asignacion.alumno),
                "modalidad": asignacion.modalidad,
                "intento": {"id": str(intento.id), "estado": intento.estado} if intento else None,
                "estado": resultado.estado if resultado else EstadoResultado.PENDIENTE,
                "puntaje_obtenido": _texto(resultado.puntaje_obtenido if resultado else None),
                "puntaje_total": _texto(resultado.puntaje_total if resultado else None),
                "porcentaje": _texto(resultado.porcentaje if resultado else None),
                "nota": _texto(resultado.nota if resultado else None),
                "publicado_en": resultado.publicado_en if resultado else None,
            }
        )
    return alumnos


def _preguntas(evaluacion: Evaluacion, terminados: list) -> list[dict]:
    """Cada pregunta y cuántos alumnos con el intento terminado eligieron cada alternativa."""
    elegidas = dict(
        Respuesta.objects.filter(intento_id__in=terminados, estado=EstadoRespuesta.RESPONDIDA)
        .values("alternativa_id")
        .annotate(n=Count("id"))
        .values_list("alternativa_id", "n")
    )
    cuentas = {
        fila["pregunta_id"]: fila
        for fila in Respuesta.objects.filter(intento_id__in=terminados)
        .values("pregunta_id")
        .annotate(
            respondidas=Count("id", filter=Q(estado=EstadoRespuesta.RESPONDIDA)),
            correctas=Count(
                "id",
                filter=Q(estado=EstadoRespuesta.RESPONDIDA, alternativa__es_correcta=True),
            ),
        )
    }
    preguntas = []
    for pregunta in evaluacion.preguntas.order_by("orden").prefetch_related("alternativas"):
        cuenta = cuentas.get(pregunta.id, {"respondidas": 0, "correctas": 0})
        alternativas = sorted(pregunta.alternativas.all(), key=lambda a: a.orden)
        preguntas.append(
            {
                "id": str(pregunta.id),
                "orden": pregunta.orden,
                "texto": pregunta.texto,
                "puntaje": pregunta.puntaje,
                "tiempo_segundos": pregunta.tiempo_segundos,
                "anulada": pregunta.anulada,
                "respondidas": cuenta["respondidas"],
                "sin_responder": len(terminados) - cuenta["respondidas"],
                "correctas": cuenta["correctas"],
                "logro": _porcentaje(cuenta["correctas"], len(terminados)),
                "alternativas": [
                    {
                        "id": str(alternativa.id),
                        "letra": ascii_uppercase[posicion],
                        "texto": alternativa.texto,
                        "es_correcta": alternativa.es_correcta,
                        "elegida_por": elegidas.get(alternativa.id, 0),
                    }
                    for posicion, alternativa in enumerate(alternativas)
                ],
            }
        )
    return preguntas


def resultados_para_docente(evaluacion: Evaluacion, ahora) -> dict:
    asignaciones = list(
        evaluacion.asignaciones.select_related("alumno").order_by(
            "alumno__apellidos", "alumno__nombres"
        )
    )
    intentos = {
        intento.alumno_id: intento for intento in Intento.objects.filter(evaluacion=evaluacion)
    }
    terminados = [i.id for i in intentos.values() if i.estado != EstadoIntento.EN_CURSO]
    alumnos = _alumnos(evaluacion, asignaciones, intentos)
    promedio = Resultado.objects.filter(
        asignacion__evaluacion=evaluacion,
        estado__in=(EstadoResultado.CALCULADO, EstadoResultado.PUBLICADO),
        nota__isnull=False,
    ).aggregate(promedio=Avg("nota"))["promedio"]
    estados = [alumno["estado"] for alumno in alumnos]
    return {
        "evaluacion": {
            **evaluacion_para_docente(evaluacion, ahora),
            "exigencia": evaluacion.exigencia,
            "nota_minima": _texto(evaluacion.nota_minima),
            "nota_maxima": _texto(evaluacion.nota_maxima),
            "revision_permitida": evaluacion.revision_permitida,
        },
        "resumen": {
            "asignados": len(asignaciones),
            "terminados": len(terminados),
            "en_curso": len(intentos) - len(terminados),
            "por_publicar": estados.count(EstadoResultado.CALCULADO),
            "publicados": estados.count(EstadoResultado.PUBLICADO),
            "sin_nota": estados.count(EstadoResultado.SIN_NOTA),
            "pendientes": estados.count(EstadoResultado.PENDIENTE),
            # Promedio de las notas calculadas o publicadas; "sin nota" no cuenta.
            "promedio": (
                None
                if promedio is None
                else str(Decimal(promedio).quantize(UN_DECIMAL, ROUND_HALF_UP))
            ),
        },
        "alumnos": alumnos,
        "preguntas": _preguntas(evaluacion, terminados),
    }


class VistaResultadosDocente(VistaDocente):
    """``GET docente/evaluaciones/{id}/resultados``."""

    def get(self, request, evaluacion_id):
        evaluacion = evaluacion_del_docente(request, evaluacion_id)
        ahora = timezone.now()
        cerrar_vencidos(evaluacion, ahora)
        return Response(resultados_para_docente(evaluacion, ahora))


# --- Anular y corregir preguntas (CU-13) ---------------------------------------------


class SerializadorAnular(SerializadorEstricto):
    anulada = serializers.BooleanField()


class SerializadorCorregir(SerializadorEstricto):
    alternativa_correcta = serializers.UUIDField()


def pregunta_del_docente(peticion, pregunta_id) -> Pregunta:
    """La pregunta, si es de una evaluación publicada del docente, con su evaluación bloqueada.

    Bloquear la evaluación ordena las correcciones, anulaciones y publicaciones
    de notas de una misma prueba: nunca se recalcula sobre un estado viejo.
    """
    evaluacion_id = (
        Pregunta.objects.filter(
            pk=pregunta_id, evaluacion__in=evaluaciones_del_docente(peticion.user)
        )
        .values_list("evaluacion_id", flat=True)
        .first()
    )
    if evaluacion_id is None:
        raise no_encontrado(peticion, Pregunta, pregunta_id)
    evaluacion = evaluacion_del_docente(peticion, evaluacion_id, bloquear=True)
    if evaluacion.estado == EstadoEvaluacion.BORRADOR:
        raise ErrorApi(
            "evaluacion_en_borrador",
            "La evaluación aún no se publica: sus preguntas se cambian en el editor.",
            estado=status.HTTP_409_CONFLICT,
        )
    pregunta = Pregunta.objects.select_for_update().get(pk=pregunta_id)
    pregunta.evaluacion = evaluacion
    return pregunta


def _letra(pregunta: Pregunta, alternativa_id) -> str:
    ordenadas = list(pregunta.alternativas.order_by("orden").values_list("pk", flat=True))
    return ascii_uppercase[ordenadas.index(alternativa_id)]


class VistaAnularPregunta(VistaDocente):
    """``POST docente/preguntas/{id}/anular`` con ``{anulada: true|false}``.

    Una pregunta anulada no suma al puntaje de nadie ni al total. Se puede
    deshacer. Debe quedar al menos una pregunta válida.
    """

    def post(self, request, pregunta_id):
        datos = SerializadorAnular(data=request.data)
        datos.is_valid(raise_exception=True)
        anulada = datos.validated_data["anulada"]
        ahora = timezone.now()
        with transaction.atomic():
            pregunta = pregunta_del_docente(request, pregunta_id)
            evaluacion = pregunta.evaluacion
            if pregunta.anulada != anulada:
                validas = evaluacion.preguntas.filter(anulada=False).exclude(pk=pregunta.pk)
                if anulada and not validas.exists():
                    raise ErrorApi(
                        "ultima_pregunta_valida",
                        "Debe quedar al menos una pregunta válida en la evaluación.",
                        estado=status.HTTP_409_CONFLICT,
                    )
                pregunta.anulada = anulada
                pregunta.save(update_fields=["anulada"])
                recalculados = recalcular_evaluacion(evaluacion, ahora)
                registrar(
                    Accion.PREGUNTA_ANULADA,
                    actor=request.user,
                    peticion=request,
                    objeto=pregunta,
                    detalle={
                        "evaluacion": str(evaluacion.id),
                        "pregunta": pregunta.orden,
                        "anulada": anulada,
                        "recalculados": recalculados,
                    },
                )
        return Response(resultados_para_docente(evaluacion, ahora))


class VistaCorregirPregunta(VistaDocente):
    """``POST docente/preguntas/{id}/corregir`` con ``{alternativa_correcta: id}``.

    Cambia cuál alternativa es la correcta (por ejemplo, si la clave estaba
    mal) y recalcula las notas de todos los que ya rindieron.
    """

    def post(self, request, pregunta_id):
        datos = SerializadorCorregir(data=request.data)
        datos.is_valid(raise_exception=True)
        nueva_id = datos.validated_data["alternativa_correcta"]
        ahora = timezone.now()
        with transaction.atomic():
            pregunta = pregunta_del_docente(request, pregunta_id)
            evaluacion = pregunta.evaluacion
            alternativas = pregunta.alternativas.select_for_update()
            if not alternativas.filter(pk=nueva_id).exists():
                raise serializers.ValidationError(
                    {"alternativa_correcta": ["Esa alternativa no es de esta pregunta."]}
                )
            anterior_id = (
                alternativas.filter(es_correcta=True).values_list("pk", flat=True).first()
            )
            if anterior_id != nueva_id:
                # Primero se desmarca la anterior: la base admite una sola correcta.
                pregunta.alternativas.filter(es_correcta=True).update(es_correcta=False)
                pregunta.alternativas.filter(pk=nueva_id).update(es_correcta=True)
                recalculados = recalcular_evaluacion(evaluacion, ahora)
                registrar(
                    Accion.CORRECCION_MODIFICADA,
                    actor=request.user,
                    peticion=request,
                    objeto=pregunta,
                    detalle={
                        "evaluacion": str(evaluacion.id),
                        "pregunta": pregunta.orden,
                        "nueva_correcta": _letra(pregunta, nueva_id),
                        "anterior": _letra(pregunta, anterior_id) if anterior_id else None,
                        "recalculados": recalculados,
                    },
                )
        return Response(resultados_para_docente(evaluacion, ahora))


# --- Sin nota y publicación (CU-13) -----------------------------------------------------


class SerializadorSinNota(SerializadorEstricto):
    sin_nota = serializers.BooleanField()


class SerializadorVacio(SerializadorEstricto):
    """Publicar no recibe datos: cualquier campo se rechaza."""


class VistaSinNota(VistaDocente):
    """``POST docente/evaluaciones/{id}/alumnos/{alumno}/sin-nota`` con ``{sin_nota: bool}``.

    "Sin nota" es una decisión del docente (por ejemplo, un alumno que no
    rindió y no rendirá): el alumno no recibe una nota automática ni ve
    nada. Una nota ya publicada no se puede marcar así, y tampoco un intento
    que sigue en curso (al terminar se calcularía encima).
    """

    def post(self, request, evaluacion_id, alumno_id):
        datos = SerializadorSinNota(data=request.data)
        datos.is_valid(raise_exception=True)
        sin_nota = datos.validated_data["sin_nota"]
        ahora = timezone.now()
        evaluacion_del_docente(request, evaluacion_id)
        with transaction.atomic():
            evaluacion = evaluacion_del_docente(request, evaluacion_id, bloquear=True)
            asignacion = evaluacion.asignaciones.filter(alumno_id=alumno_id).first()
            if asignacion is None:
                # La evaluación es del docente; el alumno, simplemente, no está en ella.
                raise NotFound()
            intento = Intento.objects.filter(evaluacion=evaluacion, alumno_id=alumno_id).first()
            if intento is not None and intento.en_curso:
                raise ErrorApi(
                    "intento_en_curso",
                    "El alumno está rindiendo: espera a que termine.",
                    estado=status.HTTP_409_CONFLICT,
                )
            resultado, _ = Resultado.objects.select_for_update().get_or_create(
                asignacion=asignacion
            )
            if resultado.estado == EstadoResultado.PUBLICADO:
                raise ErrorApi(
                    "nota_publicada",
                    "Esta nota ya está publicada: el alumno ya la vio.",
                    estado=status.HTTP_409_CONFLICT,
                )
            anterior = resultado.estado
            if sin_nota:
                nuevo = EstadoResultado.SIN_NOTA
            elif anterior == EstadoResultado.SIN_NOTA:
                calculado = resultado.intento_id is not None and resultado.calculado_en
                nuevo = EstadoResultado.CALCULADO if calculado else EstadoResultado.PENDIENTE
            else:
                nuevo = anterior
            if nuevo != anterior:
                resultado.estado = nuevo
                resultado.save(update_fields=["estado"])
                registrar(
                    Accion.RESULTADO_SIN_NOTA,
                    actor=request.user,
                    peticion=request,
                    objeto=resultado,
                    detalle={
                        "evaluacion": str(evaluacion.id),
                        "alumno": str(alumno_id),
                        "sin_nota": sin_nota,
                        "anterior": anterior,
                    },
                )
        return Response(resultados_para_docente(evaluacion, ahora))


class VistaPublicarNotas(VistaDocente):
    """``POST docente/evaluaciones/{id}/publicar-notas``.

    Publica las notas calculadas de los intentos terminados. Quedan fuera los
    que no rindieron (PENDIENTE), los marcados "sin nota" y los intentos que
    siguen en curso, por ejemplo uno reabierto. Se puede volver a publicar
    cuando terminen. Una nota publicada que después se corrige se ve
    corregida.
    """

    def post(self, request, evaluacion_id):
        SerializadorVacio(data=request.data).is_valid(raise_exception=True)
        ahora = timezone.now()
        evaluacion = evaluacion_del_docente(request, evaluacion_id)
        if evaluacion.estado == EstadoEvaluacion.BORRADOR:
            raise ErrorApi(
                "evaluacion_en_borrador",
                "La evaluación aún no se publica: no tiene notas.",
                estado=status.HTTP_409_CONFLICT,
            )
        cerrar_vencidos(evaluacion, ahora)
        with transaction.atomic():
            evaluacion = evaluacion_del_docente(request, evaluacion_id, bloquear=True)
            por_publicar = Resultado.objects.filter(
                asignacion__evaluacion=evaluacion, estado=EstadoResultado.CALCULADO
            ).exclude(intento__estado=EstadoIntento.EN_CURSO)
            publicados = por_publicar.update(estado=EstadoResultado.PUBLICADO, publicado_en=ahora)
            if publicados:
                registrar(
                    Accion.NOTAS_PUBLICADAS,
                    actor=request.user,
                    peticion=request,
                    objeto=evaluacion,
                    detalle={"publicados": publicados},
                )
        cuerpo = resultados_para_docente(evaluacion, ahora)
        cuerpo["publicados_ahora"] = publicados
        return Response(cuerpo)


class SerializadorRevision(SerializadorEstricto):
    permitida = serializers.BooleanField()


class VistaPermitirRevision(VistaDocente):
    """``POST docente/evaluaciones/{id}/revision`` con ``{permitida: bool}``.

    Solo la cambia un docente de la evaluación (``evaluacion_del_docente``:
    otro docente recibe 404). Permitirla no muestra nada por sí sola: el
    alumno ve su revisión recién cuando, además, la ventana cerró para todos
    y su nota está publicada (``apps/resultados/revision.py``). Cada cambio
    queda en la bitácora; repetir el mismo valor no registra nada.
    """

    def post(self, request, evaluacion_id):
        datos = SerializadorRevision(data=request.data)
        datos.is_valid(raise_exception=True)
        permitida = datos.validated_data["permitida"]
        ahora = timezone.now()
        evaluacion_del_docente(request, evaluacion_id)
        with transaction.atomic():
            evaluacion = evaluacion_del_docente(request, evaluacion_id, bloquear=True)
            if evaluacion.revision_permitida != permitida:
                evaluacion.revision_permitida = permitida
                evaluacion.save(update_fields=["revision_permitida"])
                registrar(
                    Accion.REVISION_PERMITIDA,
                    actor=request.user,
                    peticion=request,
                    objeto=evaluacion,
                    detalle={"permitida": permitida},
                )
        return Response(resultados_para_docente(evaluacion, ahora))


# --- Exportación CSV (RS-20) ---------------------------------------------------------------

MODALIDADES_CSV = {"NOTIA": "NotIA", "NORMAL": "Normal"}
INTENTOS_CSV = {
    EstadoIntento.EN_CURSO: "En curso",
    EstadoIntento.FINALIZADO: "Terminado",
    EstadoIntento.EXPIRADO: "Terminó el plazo",
}


class VistaResultadosCsv(VistaDocente):
    """``GET docente/evaluaciones/{id}/resultados.csv``.

    Lleva el correo institucional, además del nombre, porque es con lo que
    el colegio identifica a cada alumno en sus propias planillas. No lleva
    respuestas ni eventos de integridad (sección 13, minimización).
    """

    def get(self, request, evaluacion_id):
        evaluacion = evaluacion_del_docente(request, evaluacion_id)
        ahora = timezone.now()
        cerrar_vencidos(evaluacion, ahora)
        estados = dict(EstadoResultado.choices)
        correos = {
            str(alumno_id): correo
            for alumno_id, correo in evaluacion.asignaciones.values_list(
                "alumno_id", "alumno__correo"
            )
        }
        filas = []
        for alumno in resultados_para_docente(evaluacion, ahora)["alumnos"]:
            intento = alumno["intento"]
            filas.append(
                [
                    alumno["apellidos"],
                    alumno["nombres"],
                    correos.get(alumno["id"], ""),
                    MODALIDADES_CSV.get(alumno["modalidad"], alumno["modalidad"]),
                    (
                        INTENTOS_CSV.get(intento["estado"], intento["estado"])
                        if intento
                        else "No rindió"
                    ),
                    estados.get(alumno["estado"], alumno["estado"]),
                    decimal_chileno(alumno["puntaje_obtenido"]),
                    decimal_chileno(alumno["puntaje_total"]),
                    decimal_chileno(alumno["porcentaje"]),
                    (
                        decimal_chileno(alumno["nota"])
                        if alumno["estado"] != EstadoResultado.SIN_NOTA
                        else ""
                    ),
                ]
            )
        registrar(
            Accion.DATOS_EXPORTADOS,
            actor=request.user,
            peticion=request,
            objeto=evaluacion,
            detalle={"formato": "csv", "filas": len(filas)},
        )
        respuesta = HttpResponse(armar_csv(filas), content_type="text/csv; charset=utf-8")
        respuesta["Content-Disposition"] = (
            f'attachment; filename="{nombre_de_archivo(evaluacion)}"'
        )
        respuesta["Cache-Control"] = "no-store"
        respuesta["X-Content-Type-Options"] = "nosniff"
        return respuesta

