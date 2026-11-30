"""Cálculo del resultado al terminar un intento (sección 7.1, regla 14, y sección 9)."""

from dataclasses import dataclass
from decimal import Decimal

from django.db import connection
from django.utils import timezone

from apps.evaluaciones.models import AsignacionPrueba
from apps.rendicion.models import Intento

from .models import EstadoResultado, Resultado


@dataclass(frozen=True)
class Calculo:
    puntaje_obtenido: Decimal | None
    puntaje_total: Decimal | None
    porcentaje: Decimal | None
    nota: Decimal | None


def calcular(intento_id) -> Calculo:
    """Llama a ``fn_calcular_resultado`` con un parámetro, nunca armando el SQL.

    Es la única consulta SQL directa de la aplicación (sección 12.3).
    """
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT puntaje_obtenido, puntaje_total, porcentaje, nota "
            "FROM public.fn_calcular_resultado(%s)",
            [intento_id],
        )
        fila = cursor.fetchone()
    if fila is None:
        return Calculo(None, None, None, None)
    return Calculo(*fila)


def guardar_resultado(intento: Intento, ahora=None) -> Resultado:
    """Crea o actualiza el resultado del intento en estado CALCULADO.

    Si las notas ya estaban publicadas (por ejemplo, tras reabrir un intento
    en la Fase 3), el resultado sigue publicado con la nota nueva.
    """
    calculo = calcular(intento.id)
    asignacion = AsignacionPrueba.objects.get(
        evaluacion_id=intento.evaluacion_id, alumno_id=intento.alumno_id
    )
    resultado, _ = Resultado.objects.select_for_update().get_or_create(asignacion=asignacion)
    resultado.intento = intento
    resultado.puntaje_obtenido = calculo.puntaje_obtenido
    resultado.puntaje_total = calculo.puntaje_total
    resultado.porcentaje = calculo.porcentaje
    resultado.nota = calculo.nota
    resultado.calculado_en = ahora or timezone.now()
    if resultado.estado != EstadoResultado.PUBLICADO:
        resultado.estado = EstadoResultado.CALCULADO
    resultado.save()
    return resultado


def recalcular_evaluacion(evaluacion, ahora=None) -> int:
    """Recalcula con ``fn_calcular_resultado`` los resultados de los intentos terminados.

    Se usa al anular o corregir una pregunta (CU-13, sección 9). Cambian los
    puntajes y la nota; el estado no: un resultado publicado sigue publicado
    (el alumno ve la nota corregida) y uno marcado "sin nota" sigue así. Los
    intentos en curso se calculan al terminar, ya con la corrección.
    Devuelve cuántos resultados se recalcularon.
    """
    from apps.rendicion.models import EstadoIntento

    ahora = ahora or timezone.now()
    resultados = (
        Resultado.objects.select_for_update()
        .filter(asignacion__evaluacion=evaluacion, intento__isnull=False)
        .exclude(intento__estado=EstadoIntento.EN_CURSO)
    )
    cantidad = 0
    for resultado in resultados:
        calculo = calcular(resultado.intento_id)
        resultado.puntaje_obtenido = calculo.puntaje_obtenido
        resultado.puntaje_total = calculo.puntaje_total
        resultado.porcentaje = calculo.porcentaje
        resultado.nota = calculo.nota
        resultado.calculado_en = ahora
        resultado.save(
            update_fields=[
                "puntaje_obtenido",
                "puntaje_total",
                "porcentaje",
                "nota",
                "calculado_en",
            ]
        )
        cantidad += 1
    return cantidad


def cerrar_vencidos(evaluacion, ahora) -> None:
    """Cierra los intentos que quedaron en curso con la ventana ya vencida (regla 10).

    No hay jobs: cuando el docente abre los resultados (o publica notas), los
    intentos abandonados se finalizan aquí, como haría la siguiente petición
    del alumno.
    """
    from apps.rendicion import motor
    from apps.rendicion.models import EstadoIntento

    if ahora <= evaluacion.fin:
        return
    abiertos = Intento.objects.filter(evaluacion=evaluacion, estado=EstadoIntento.EN_CURSO)
    for intento_id in abiertos.values_list("pk", flat=True):
        motor.operar(
            Intento.objects.filter(pk=intento_id),
            lambda intento: motor.sincronizar(intento, ahora),
        )
