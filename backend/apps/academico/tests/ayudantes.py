"""Ayudantes de las pruebas del panel docente: un docente, su evaluación y sus alumnos.

Los datos son ficticios. Las preguntas y alternativas no se barajan, y la
alternativa correcta de cada pregunta es la primera (``fabricas``), para
saber qué nota corresponde a cada recorrido.
"""

from dataclasses import dataclass, field

from apps.cuentas.models import Usuario
from apps.cuentas.tests.conftest import Navegador
from apps.evaluaciones.models import Evaluacion, Modalidad
from apps.evaluaciones.tests.fabricas import (
    asignar,
    crear_alumno,
    crear_docente,
    crear_evaluacion,
    sesion_de,
)
from apps.rendicion.tests.ayudantes import actual, iniciado, responder

UUID_INEXISTENTE = "6b0f3f8e-0000-4000-8000-000000000000"


@dataclass
class Panel:
    docente: Usuario
    evaluacion: Evaluacion
    alumnos: list[Usuario]
    navegador: Navegador
    intentos: dict = field(default_factory=dict)


def preparar_panel(*, preguntas: int = 3, alumnos: int = 2, **campos) -> Panel:
    """Evaluación publicada y abierta del docente, con ``alumnos`` alumnos asignados en NotIA."""
    docente = crear_docente(nombres="Docente", apellidos="Uno")
    campos.setdefault("aleatorizar_preguntas", False)
    campos.setdefault("aleatorizar_alternativas", False)
    evaluacion = crear_evaluacion(docente=docente, preguntas=preguntas, publicada=True, **campos)
    lista = []
    for numero in range(1, alumnos + 1):
        alumno = crear_alumno(nombres=f"Alumno{numero}", apellidos=f"Demo{numero}")
        asignar(evaluacion, alumno, Modalidad.NOTIA)
        lista.append(alumno)
    return Panel(docente, evaluacion, lista, sesion_de(docente))


def rendir(evaluacion: Evaluacion, alumno: Usuario, *, correctas: int, pasar_el_resto=False):
    """El alumno rinde por la API: acierta las primeras ``correctas`` y falla las demás.

    Con ``pasar_el_resto`` deja de responder después de las correctas: las
    demás quedan sin responder cuando el intento termina por la ventana. Si
    no, responde todas y el intento termina solo. Devuelve el id del intento.
    """
    navegador = sesion_de(alumno)
    intento_id = iniciado(navegador, evaluacion)
    for numero in range(evaluacion.preguntas.count()):
        cuerpo = actual(navegador, intento_id).json()
        if cuerpo["pregunta"] is None:
            break
        if pasar_el_resto and numero >= correctas:
            break
        alternativas = cuerpo["pregunta"]["alternativas"]
        elegida = alternativas[0] if numero < correctas else alternativas[1]
        respuesta = responder(navegador, intento_id, cuerpo["pregunta"]["ref"], elegida["id"])
        assert respuesta.status_code == 200, respuesta.content
    return intento_id


def terminar_sin_tiempo(intento_id) -> None:
    """Termina el intento como si al alumno se le hubiera acabado el tiempo en lo que faltaba.

    Es lo que dejaría el motor tras una desconexión larga: lo no respondido
    queda SIN_TIEMPO y el resultado se calcula al finalizar.
    """
    from django.db import transaction
    from django.utils import timezone

    from apps.rendicion import motor
    from apps.rendicion.models import EstadoIntento, EstadoRespuesta, Intento

    with transaction.atomic():
        intento = Intento.objects.select_for_update().get(pk=intento_id)
        intento.respuestas.exclude(estado=EstadoRespuesta.RESPONDIDA).update(
            estado=EstadoRespuesta.SIN_TIEMPO, presentada_en=None
        )
        motor.finalizar(intento, EstadoIntento.FINALIZADO, timezone.now())
