"""Motor de rendición: el servidor decide qué pregunta ve el alumno (sección 7).

Cada operación que cambia un intento corre en una transacción con el intento
bloqueado (``SELECT … FOR UPDATE``, regla 15): dos pestañas, o dos clics
seguidos, se atienden una después de la otra y nunca sobre un estado viejo.
La segunda ve lo que dejó la primera.

La hora es siempre la del servidor (``ahora``), que llega desde la vista.
Lo que diga el navegador sobre el tiempo no se lee.
"""

from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.db import transaction
from rest_framework import status

from apps.auditoria.models import Accion
from apps.auditoria.servicios import registrar
from apps.core.errores import ErrorApi

from .models import EstadoIntento, EstadoRespuesta, Intento, Respuesta

MILISEGUNDO = Decimal("0.001")


class PreguntaNoDisponible(ErrorApi):
    def __init__(self):
        super().__init__(
            "pregunta_no_disponible",
            "La pregunta ya no está disponible.",
            estado=status.HTTP_409_CONFLICT,
        )


class TiempoAgotado(ErrorApi):
    def __init__(self):
        super().__init__(
            "tiempo_agotado", "Se acabó el tiempo.", estado=status.HTTP_409_CONFLICT
        )


class AlternativaInvalida(ErrorApi):
    def __init__(self):
        super().__init__(
            "alternativa_invalida",
            "La alternativa elegida no corresponde a esta pregunta.",
            estado=status.HTTP_400_BAD_REQUEST,
        )


@dataclass
class Estado:
    """Lo que el alumno debe ver después de una operación."""

    intento: Intento
    # La pregunta en curso, o ``None`` si el intento terminó.
    respuesta: Respuesta | None


def segundos(delta: timedelta) -> Decimal:
    """Un intervalo en segundos, con precisión de milisegundos."""
    microsegundos = delta // timedelta(microseconds=1)
    return (Decimal(microsegundos) / Decimal(1_000_000)).quantize(MILISEGUNDO)


def restante(respuesta: Respuesta, ahora) -> Decimal:
    """Segundos que le quedan a la pregunta según la hora del servidor.

    Es el tiempo de la pregunta menos lo gastado en tramos anteriores y menos
    el tramo actual, si está en curso. Puede ser negativo.
    """
    tramo = segundos(ahora - respuesta.presentada_en) if respuesta.presentada_en else 0
    return Decimal(respuesta.pregunta.tiempo_segundos) - respuesta.segundos_usados - tramo


def tolerancia() -> Decimal:
    """Segundos de gracia por la latencia de la red (regla 6, ``RENDICION_TOLERANCIA_SEGUNDOS``)."""
    return Decimal(settings.RENDICION_TOLERANCIA_SEGUNDOS)


def restante_para_mostrar(intento: Intento, respuesta: Respuesta, ahora) -> Decimal:
    """Lo que el temporizador del alumno debe mostrar.

    Es el tiempo de la pregunta, salvo que la ventana de la prueba termine
    antes: entonces manda el fin de la ventana.
    """
    hasta_el_fin = segundos(intento.evaluacion.fin - ahora)
    return max(Decimal(0), min(restante(respuesta, ahora), hasta_el_fin))


def _cerrar_tramo(respuesta: Respuesta, ahora) -> None:
    """Suma el tramo en curso a ``segundos_usados``, sin pasarse del tiempo total."""
    if respuesta.presentada_en is not None:
        total = Decimal(respuesta.pregunta.tiempo_segundos)
        usados = respuesta.segundos_usados + segundos(ahora - respuesta.presentada_en)
        respuesta.segundos_usados = min(total, max(Decimal(0), usados))
        respuesta.presentada_en = None


def _respuestas(intento: Intento):
    return intento.respuestas.select_related("pregunta").order_by("orden_presentacion")


def en_curso(intento: Intento) -> Respuesta | None:
    return _respuestas(intento).filter(estado=EstadoRespuesta.EN_CURSO).first()


def finalizar(intento: Intento, estado: str, ahora) -> None:
    """Cierra el intento y calcula su resultado (regla 14).

    Lo que no se respondió queda sin tiempo. La nota la calcula la función
    de PostgreSQL y queda CALCULADA: el alumno la ve cuando el docente la
    publica.
    """
    from apps.resultados.servicios import guardar_resultado

    intento.estado = estado
    intento.finalizado_en = ahora
    intento.save(update_fields=["estado", "finalizado_en"])
    intento.respuestas.filter(
        estado__in=(EstadoRespuesta.NO_VISTA, EstadoRespuesta.PASADA, EstadoRespuesta.EN_CURSO)
    ).update(estado=EstadoRespuesta.SIN_TIEMPO, presentada_en=None)
    guardar_resultado(intento, ahora)
    registrar(
        Accion.INTENTO_FINALIZADO,
        actor=intento.alumno,
        objeto=intento,
        detalle={"estado": estado},
    )


def sincronizar(intento: Intento, ahora, *, gracia: Decimal = Decimal(0)) -> None:
    """Pone el intento al día con la hora del servidor (sección 7.3).

    No hay jobs que cierren intentos vencidos: cada petición que toca un
    intento lo sincroniza primero.

    - Si la ventana de la prueba terminó, la pregunta en curso se cierra con
      el tiempo usado hasta el fin de la ventana y el intento queda EXPIRADO.
    - Si a la pregunta en curso se le acabó el tiempo (más la ``gracia``, que
      solo usan responder y pasar), queda SIN_TIEMPO.

    Si el alumno se desconectó, el tiempo siguió corriendo: al volver, esto
    deja todo como si nunca se hubiera ido.
    """
    if not intento.en_curso:
        return
    fin = intento.evaluacion.fin
    actual = en_curso(intento)
    if ahora > fin:
        if actual is not None:
            _cerrar_tramo(actual, min(ahora, fin))
            actual.estado = EstadoRespuesta.SIN_TIEMPO
            actual.save(update_fields=["estado", "segundos_usados", "presentada_en"])
        finalizar(intento, EstadoIntento.EXPIRADO, ahora)
        return
    if actual is not None and restante(actual, ahora) <= -gracia:
        actual.segundos_usados = Decimal(actual.pregunta.tiempo_segundos)
        actual.presentada_en = None
        actual.estado = EstadoRespuesta.SIN_TIEMPO
        actual.save(update_fields=["estado", "segundos_usados", "presentada_en"])


def presentar(intento: Intento, ahora, *, despues_de: int | None = None) -> Respuesta | None:
    """La pregunta en curso; si no hay, presenta la siguiente que corresponda.

    - Ronda 1: la primera NO_VISTA en el orden del alumno.
    - Ronda 2: una PASADA a la que le quede tiempo. Se toma la siguiente a
      ``despues_de`` (la que se acaba de pasar o responder) y, si no hay,
      se vuelve a la primera: así pasar una pregunta en la ronda 2 no la
      repite de inmediato mientras haya otras esperando.
    - Si no queda ninguna, el intento termina solo.
    """
    sincronizar(intento, ahora)
    if not intento.en_curso:
        return None
    actual = en_curso(intento)
    if actual is not None:
        return actual

    siguiente = _respuestas(intento).filter(estado=EstadoRespuesta.NO_VISTA).first()
    if siguiente is None:
        pasadas = [
            respuesta
            for respuesta in _respuestas(intento).filter(estado=EstadoRespuesta.PASADA)
            if restante(respuesta, ahora) > 0
        ]
        if pasadas:
            if intento.ronda != 2:
                intento.ronda = 2
                intento.save(update_fields=["ronda"])
            despues = [r for r in pasadas if r.orden_presentacion > (despues_de or 0)]
            siguiente = despues[0] if despues_de is not None and despues else pasadas[0]

    if siguiente is None:
        finalizar(intento, EstadoIntento.FINALIZADO, ahora)
        return None

    siguiente.estado = EstadoRespuesta.EN_CURSO
    siguiente.presentada_en = ahora
    siguiente.save(update_fields=["estado", "presentada_en"])
    return siguiente


def respuesta_en_curso(intento: Intento, ref, ahora, *, gracia: Decimal) -> Respuesta:
    """La respuesta ``ref`` del intento, si sigue en curso a esta hora.

    Primero sincroniza con la ``gracia`` indicada: si a la pregunta se le
    acabó el tiempo, queda SIN_TIEMPO (y eso se guarda) y se rechaza con
    "Se acabó el tiempo".
    """
    sincronizar(intento, ahora, gracia=gracia)
    respuesta = _respuestas(intento).filter(pk=ref).first()
    if respuesta is not None and respuesta.estado == EstadoRespuesta.SIN_TIEMPO:
        raise TiempoAgotado()
    if not intento.en_curso or respuesta is None or respuesta.estado != EstadoRespuesta.EN_CURSO:
        raise PreguntaNoDisponible()
    return respuesta


def responder(intento: Intento, ref, alternativa_id, ahora) -> Respuesta | None:
    """Guarda la alternativa elegida y presenta la siguiente pregunta.

    Solo la pregunta en curso, solo con una alternativa de esa pregunta y
    solo si no se acabó su tiempo, con ``tolerancia()`` segundos de gracia
    por la latencia. Una respuesta dada no se cambia: la pregunta deja de
    estar en curso.
    """
    respuesta = respuesta_en_curso(intento, ref, ahora, gracia=tolerancia())
    if str(alternativa_id) not in respuesta.orden_alternativas:
        raise AlternativaInvalida()
    _cerrar_tramo(respuesta, ahora)
    respuesta.alternativa_id = alternativa_id
    respuesta.estado = EstadoRespuesta.RESPONDIDA
    respuesta.respondida_en = ahora
    respuesta.save(
        update_fields=["alternativa", "estado", "respondida_en", "segundos_usados", "presentada_en"]
    )
    return presentar(intento, ahora, despues_de=respuesta.orden_presentacion)


def pasar(intento: Intento, ref, ahora) -> Respuesta | None:
    """Deja la pregunta para después, con el tiempo que le quedaba.

    Con la misma gracia que responder. Si al cerrar el tramo ya no le queda
    tiempo, no vuelve en la ronda 2: queda SIN_TIEMPO.
    """
    respuesta = respuesta_en_curso(intento, ref, ahora, gracia=tolerancia())
    _cerrar_tramo(respuesta, ahora)
    agotada = respuesta.segundos_usados >= respuesta.pregunta.tiempo_segundos
    respuesta.estado = EstadoRespuesta.SIN_TIEMPO if agotada else EstadoRespuesta.PASADA
    respuesta.save(update_fields=["estado", "segundos_usados", "presentada_en"])
    return presentar(intento, ahora, despues_de=respuesta.orden_presentacion)


def contar_repeticion(intento: Intento, ref, ahora) -> None:
    """Suma una repetición del audio de la pregunta en curso (regla 12)."""
    respuesta = respuesta_en_curso(intento, ref, ahora, gracia=Decimal(0))
    respuesta.repeticiones_audio += 1
    respuesta.save(update_fields=["repeticiones_audio"])


# Lo que el alumno no alcanzó a responder (regla 9). Tras finalizar, todas
# quedan SIN_TIEMPO; PASADA y NO_VISTA se aceptan por si el intento se leyó
# antes de que el motor las cerrara.
ESTADOS_REABRIBLES = (EstadoRespuesta.SIN_TIEMPO, EstadoRespuesta.PASADA, EstadoRespuesta.NO_VISTA)


def reabrir(intento: Intento, refs, docente, ahora) -> list[int]:
    """Reabre un intento terminado con las preguntas elegidas (regla 9, CU-14).

    - Solo un intento que ya terminó (FINALIZADO o EXPIRADO).
    - Solo dentro de la ventana de la prueba: fuera de ella, el intento se
      cerraría de nuevo en la siguiente petición (regla 10), así que se
      rechaza en vez de reabrir algo que no se puede rendir.
    - Solo preguntas sin responder de este intento. Vuelven como no vistas y
      con su tiempo completo; las respondidas no se tocan.

    El resultado no se borra: se recalcula cuando el intento vuelva a
    terminar. Devuelve los números (en el orden del alumno) de las preguntas
    reabiertas, para la bitácora.
    """
    from apps.evaluaciones.models import EstadoEvaluacion

    sincronizar(intento, ahora)
    if intento.en_curso:
        raise ErrorApi(
            "intento_en_curso",
            "El intento sigue en curso: solo se reabre uno que ya terminó.",
            estado=status.HTTP_409_CONFLICT,
        )
    evaluacion = intento.evaluacion
    if evaluacion.estado != EstadoEvaluacion.PUBLICADA or ahora >= evaluacion.fin:
        raise ErrorApi(
            "ventana_terminada",
            "El plazo de la prueba ya terminó: el alumno no podría volver a rendir.",
            estado=status.HTTP_409_CONFLICT,
        )
    pedidas = {str(ref) for ref in refs}
    respuestas = list(intento.respuestas.filter(pk__in=pedidas))
    if len(respuestas) != len(pedidas) or any(
        respuesta.estado not in ESTADOS_REABRIBLES for respuesta in respuestas
    ):
        raise ErrorApi(
            "pregunta_no_reabrible",
            "Solo se pueden reabrir preguntas de este intento que el alumno no respondió.",
        )
    intento.respuestas.filter(pk__in=pedidas).update(
        estado=EstadoRespuesta.NO_VISTA, segundos_usados=Decimal(0), presentada_en=None
    )
    intento.estado = EstadoIntento.EN_CURSO
    intento.finalizado_en = None
    intento.ronda = 1
    intento.reabierto_en = ahora
    intento.reabierto_por = docente
    intento.save(
        update_fields=["estado", "finalizado_en", "ronda", "reabierto_en", "reabierto_por"]
    )
    return sorted(respuesta.orden_presentacion for respuesta in respuestas)


def bloquear(consulta) -> Intento | None:
    """El intento de la consulta, bloqueado hasta el fin de la transacción.

    ``of=("self",)``: se bloquea solo la fila del intento, no la evaluación
    que se trae con él, para que los intentos de una misma prueba no se
    esperen entre sí.
    """
    return consulta.select_for_update(of=("self",)).select_related("evaluacion").first()


def operar(consulta, operacion) -> Estado | None:
    """Ejecuta ``operacion(intento)`` con el intento bloqueado.

    Si la operación lanza un ``ErrorApi``, lo que ya cambió (por ejemplo, una
    pregunta que se quedó sin tiempo) se confirma igual y el error se lanza
    después de la transacción: un rechazo no deshace el paso del tiempo.
    Devuelve ``None`` si el intento no existe para ese alumno.
    """
    error = None
    with transaction.atomic():
        intento = bloquear(consulta)
        if intento is None:
            return None
        try:
            respuesta = operacion(intento)
        except ErrorApi as rechazo:
            error = rechazo
        else:
            estado = Estado(intento, respuesta if isinstance(respuesta, Respuesta) else None)
    if error is not None:
        raise error
    return estado
