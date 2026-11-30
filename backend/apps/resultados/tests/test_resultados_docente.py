"""Resultados de una evaluación para el docente (CU-13): por alumno y por pregunta."""

from datetime import timedelta

import pytest
import time_machine

from apps.academico.tests.ayudantes import preparar_panel, rendir
from apps.evaluaciones.tests.fabricas import sesion_de
from apps.rendicion.models import EstadoIntento, Intento

pytestmark = pytest.mark.django_db


def _ruta(panel) -> str:
    return f"/api/docente/evaluaciones/{panel.evaluacion.id}/resultados"


@pytest.fixture
def rendida():
    """3 preguntas, 3 alumnos: uno con todo bueno, uno con 1 de 3 y uno que no rindió."""
    panel = preparar_panel(preguntas=3, alumnos=3)
    rendir(panel.evaluacion, panel.alumnos[0], correctas=3)
    rendir(panel.evaluacion, panel.alumnos[1], correctas=1)
    return panel


def test_resultados_por_alumno_calculados_en_el_servidor(rendida):
    cuerpo = rendida.navegador.get(_ruta(rendida)).json()

    por_nombre = {alumno["nombres"]: alumno for alumno in cuerpo["alumnos"]}
    assert por_nombre["Alumno1"]["nota"] == "7.0"
    assert por_nombre["Alumno1"]["porcentaje"] == "100.00"
    assert por_nombre["Alumno1"]["estado"] == "CALCULADO"
    assert por_nombre["Alumno2"]["nota"] == "2.7"
    assert por_nombre["Alumno2"]["puntaje_obtenido"] == "1.00"
    # Quien no rindió no recibe una nota automática (sección 6).
    assert por_nombre["Alumno3"]["estado"] == "PENDIENTE"
    assert por_nombre["Alumno3"]["nota"] is None
    assert por_nombre["Alumno3"]["intento"] is None

    resumen = cuerpo["resumen"]
    assert resumen["asignados"] == 3
    assert resumen["terminados"] == 2
    assert resumen["por_publicar"] == 2
    assert resumen["pendientes"] == 1
    assert resumen["promedio"] == "4.9"  # (7,0 + 2,7) / 2 = 4,85


def test_resultados_por_pregunta_con_la_respuesta_correcta(rendida):
    preguntas = rendida.navegador.get(_ruta(rendida)).json()["preguntas"]

    primera = preguntas[0]
    assert primera["texto"] == rendida.evaluacion.preguntas.get(orden=1).texto
    assert primera["respondidas"] == 2
    assert primera["correctas"] == 2
    assert primera["logro"] == "100.0"
    a, b, *_ = primera["alternativas"]
    assert (a["letra"], a["es_correcta"], a["elegida_por"]) == ("A", True, 2)
    assert (b["letra"], b["es_correcta"], b["elegida_por"]) == ("B", False, 0)

    segunda = preguntas[1]
    assert segunda["correctas"] == 1
    assert segunda["logro"] == "50.0"
    assert segunda["alternativas"][1]["elegida_por"] == 1


def test_un_intento_en_curso_no_entra_a_las_estadisticas():
    panel = preparar_panel(preguntas=2, alumnos=1)
    rendir(panel.evaluacion, panel.alumnos[0], correctas=1, pasar_el_resto=True)
    cuerpo = panel.navegador.get(_ruta(panel)).json()
    assert cuerpo["resumen"]["en_curso"] == 1
    assert cuerpo["resumen"]["terminados"] == 0
    assert cuerpo["preguntas"][0]["respondidas"] == 0
    assert cuerpo["preguntas"][0]["logro"] is None
    assert cuerpo["alumnos"][0]["intento"]["estado"] == "EN_CURSO"


def test_abrir_los_resultados_cierra_los_intentos_vencidos():
    """Regla 10: sin jobs, el intento abandonado se cierra cuando el docente mira."""
    panel = preparar_panel(preguntas=2, alumnos=1)
    intento_id = rendir(panel.evaluacion, panel.alumnos[0], correctas=1, pasar_el_resto=True)
    with time_machine.travel(panel.evaluacion.fin + timedelta(minutes=5), tick=False):
        cuerpo = sesion_de(panel.docente).get(_ruta(panel)).json()
    assert Intento.objects.get(pk=intento_id).estado == EstadoIntento.EXPIRADO
    assert cuerpo["alumnos"][0]["estado"] == "CALCULADO"
    assert cuerpo["alumnos"][0]["nota"] == "3.5"  # 1 de 2: 50 % con exigencia 60 %


def test_la_api_del_alumno_sigue_sin_el_texto_ni_la_respuesta_correcta(rendida):
    """Los serializadores del docente no se filtran a los endpoints del alumno (RS-08)."""
    alumno = sesion_de(rendida.alumnos[2])
    cuerpo = alumno.get("/api/alumno/evaluaciones").content.decode()
    for pregunta in rendida.evaluacion.preguntas.all():
        assert pregunta.texto not in cuerpo
    assert "es_correcta" not in cuerpo
