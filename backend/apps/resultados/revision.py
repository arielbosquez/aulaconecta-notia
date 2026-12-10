"""Revisión de la prueba para el alumno (AB#76, RS-08).

Durante la prueba el alumno nunca recibe el texto (en NotIA) ni la
respuesta correcta. Después, puede revisar su prueba **solo** si se cumplen
todas estas condiciones, que se verifican aquí, en el servidor, en cada
petición:

1. su nota de esa evaluación está publicada;
2. la ventana de la evaluación cerró para todos: la hora del servidor pasó
   ``fin`` y no queda ningún intento en curso (una reapertura solo se puede
   hacer dentro de la ventana, así que después de ``fin`` no hay reaperturas
   pendientes; los intentos abandonados se cierran antes con la regla 10);
3. el docente permitió la revisión (``Evaluacion.revision_permitida``);
4. el intento del resultado es del mismo alumno.

Si falta cualquiera, la API responde 404 genérico y la lista de notas no
ofrece el botón. El navegador no decide nada: solo muestra lo que llega.
"""

from string import ascii_uppercase

from apps.auditoria.models import Accion, RegistroAuditoria
from apps.evaluaciones.models import EstadoEvaluacion, Pregunta
from apps.rendicion.models import EstadoIntento, EstadoRespuesta, Intento

from .models import EstadoResultado, Resultado
from .servicios import cerrar_vencidos

ESTADOS_CON_REVISION = (EstadoEvaluacion.PUBLICADA, EstadoEvaluacion.CERRADA)


def ventana_cerrada_para_todos(evaluacion, ahora) -> bool:
    """La ventana terminó y ningún intento de la evaluación sigue en curso."""
    if ahora <= evaluacion.fin:
        return False
    abiertos = Intento.objects.filter(evaluacion=evaluacion, estado=EstadoIntento.EN_CURSO)
    if abiertos.exists():
        # Intentos abandonados con la ventana vencida: se cierran como haría
        # la siguiente petición que los toque (regla 10) y se vuelve a mirar.
        cerrar_vencidos(evaluacion, ahora)
    return not abiertos.exists()


def revision_disponible(resultado: Resultado, alumno, ahora) -> bool:
    """Las cuatro condiciones del módulo, todas comprobadas en el servidor."""
    evaluacion = resultado.asignacion.evaluacion
    intento = resultado.intento
    return (
        resultado.estado == EstadoResultado.PUBLICADO
        and resultado.asignacion.alumno_id == alumno.pk
        and intento is not None
        and intento.alumno_id == alumno.pk
        and intento.evaluacion_id == evaluacion.pk
        and intento.estado != EstadoIntento.EN_CURSO
        and evaluacion.revision_permitida
        and evaluacion.estado in ESTADOS_CON_REVISION
        and ventana_cerrada_para_todos(evaluacion, ahora)
    )


def _corregidas(evaluacion) -> set[str]:
    """Preguntas cuya alternativa correcta el docente cambió después de publicar.

    La bitácora ya guarda cada corrección (``CORRECCION_MODIFICADA``, con la
    pregunta como objeto). Aquí solo se lee: el alumno no recibe el detalle,
    solo que la pregunta fue corregida.
    """
    ids = [str(pk) for pk in evaluacion.preguntas.values_list("pk", flat=True)]
    return set(
        RegistroAuditoria.objects.filter(
            accion=Accion.CORRECCION_MODIFICADA,
            objeto_tipo=Pregunta._meta.label,
            objeto_id__in=ids,
        ).values_list("objeto_id", flat=True)
    )


def _texto(valor) -> str | None:
    return None if valor is None else str(valor)


def revision_para_alumno(resultado: Resultado) -> dict:
    """La prueba del alumno, pregunta por pregunta, en el orden en que la rindió.

    Por pregunta: el texto (también en NotIA: la prueba ya terminó), las
    alternativas con la letra que vio, cuál marcó, cuál es la correcta, el
    resultado ("CORRECTA", "INCORRECTA", "SIN_RESPUESTA" o "ANULADA"), el
    puntaje obtenido y si la pregunta fue anulada o corregida. El puntaje lo
    decide el servidor con la misma regla que ``fn_calcular_resultado``.
    """
    intento = resultado.intento
    evaluacion = resultado.asignacion.evaluacion
    corregidas = _corregidas(evaluacion)
    respuestas = (
        intento.respuestas.select_related("pregunta")
        .prefetch_related("pregunta__alternativas")
        .order_by("orden_presentacion")
    )
    preguntas = []
    for respuesta in respuestas:
        pregunta = respuesta.pregunta
        por_id = {str(a.id): a for a in pregunta.alternativas.all()}
        orden = [i for i in respuesta.orden_alternativas if i in por_id]
        # Por si alguna alternativa no estuviera en el orden guardado.
        orden += sorted(
            (i for i in por_id if i not in orden), key=lambda i: por_id[i].orden
        )
        elegida = str(respuesta.alternativa_id) if respuesta.alternativa_id else None
        respondida = respuesta.estado == EstadoRespuesta.RESPONDIDA and elegida is not None
        acerto = respondida and por_id[elegida].es_correcta
        if pregunta.anulada:
            resultado_pregunta = "ANULADA"
        elif not respondida:
            resultado_pregunta = "SIN_RESPUESTA"
        else:
            resultado_pregunta = "CORRECTA" if acerto else "INCORRECTA"
        preguntas.append(
            {
                "numero": respuesta.orden_presentacion,
                "texto": pregunta.texto,
                "anulada": pregunta.anulada,
                "corregida": str(pregunta.id) in corregidas,
                "resultado": resultado_pregunta,
                "puntaje_obtenido": (
                    pregunta.puntaje if acerto and not pregunta.anulada else 0
                ),
                "puntaje_maximo": 0 if pregunta.anulada else pregunta.puntaje,
                "alternativas": [
                    {
                        "letra": ascii_uppercase[posicion],
                        "texto": por_id[identificador].texto,
                        "marcada": identificador == elegida,
                        "correcta": por_id[identificador].es_correcta,
                    }
                    for posicion, identificador in enumerate(orden)
                ],
            }
        )
    return {
        "evaluacion": {
            "id": str(evaluacion.id),
            "titulo": evaluacion.titulo,
            "asignatura": evaluacion.asignatura,
        },
        "nota": _texto(resultado.nota),
        "porcentaje": _texto(resultado.porcentaje),
        "puntaje_obtenido": _texto(resultado.puntaje_obtenido),
        "puntaje_total": _texto(resultado.puntaje_total),
        "preguntas": preguntas,
    }
