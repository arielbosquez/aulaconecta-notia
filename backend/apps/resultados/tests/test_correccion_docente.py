"""Anulación y corrección de preguntas con recálculo de notas (CU-13, sección 9)."""

from decimal import Decimal

import pytest
from django.utils import timezone

from apps.academico.tests.ayudantes import preparar_panel, rendir
from apps.auditoria.models import Accion, RegistroAuditoria
from apps.evaluaciones.models import Alternativa, EstadoEvaluacion
from apps.evaluaciones.tests.fabricas import sesion_de
from apps.rendicion.models import Intento
from apps.rendicion.tests.ayudantes import actual, responder
from apps.resultados.models import EstadoResultado, Resultado
from apps.resultados.tests.test_fn_calcular_resultado import referencia

pytestmark = pytest.mark.django_db


@pytest.fixture
def rendida():
    """3 preguntas: Alumno1 acierta todas y Alumno2 solo la primera (falla con la B)."""
    panel = preparar_panel(preguntas=3, alumnos=3)
    rendir(panel.evaluacion, panel.alumnos[0], correctas=3)
    rendir(panel.evaluacion, panel.alumnos[1], correctas=1)
    return panel


def _pregunta(panel, orden):
    return panel.evaluacion.preguntas.get(orden=orden)


def _nota(panel, alumno) -> Decimal:
    return Resultado.objects.get(asignacion__alumno=alumno).nota


def _anular(panel, pregunta, anulada=True):
    return panel.navegador.enviar(
        f"/api/docente/preguntas/{pregunta.id}/anular", {"anulada": anulada}
    )


def _corregir(panel, pregunta, alternativa):
    return panel.navegador.enviar(
        f"/api/docente/preguntas/{pregunta.id}/corregir",
        {"alternativa_correcta": str(alternativa.id)},
    )


def _alternativa(pregunta, orden) -> Alternativa:
    return pregunta.alternativas.get(orden=orden)


# --- Anular ------------------------------------------------------------------------------


def test_anular_una_pregunta_recalcula_todas_las_notas(rendida):
    assert _nota(rendida, rendida.alumnos[1]) == Decimal("2.7")

    respuesta = _anular(rendida, _pregunta(rendida, 2))

    assert respuesta.status_code == 200
    # Alumno2: 1 de 2 preguntas válidas; Alumno1 sigue con todo bueno.
    assert _nota(rendida, rendida.alumnos[1]) == referencia(1, 2)[1]
    assert _nota(rendida, rendida.alumnos[0]) == Decimal("7.0")
    # La respuesta trae los resultados ya recalculados.
    por_nombre = {a["nombres"]: a for a in respuesta.json()["alumnos"]}
    assert por_nombre["Alumno2"]["nota"] == str(referencia(1, 2)[1])
    assert respuesta.json()["preguntas"][1]["anulada"] is True

    registro = RegistroAuditoria.objects.get(accion=Accion.PREGUNTA_ANULADA)
    assert registro.actor == rendida.docente
    assert registro.detalle == {
        "evaluacion": str(rendida.evaluacion.id),
        "pregunta": 2,
        "anulada": True,
        "recalculados": 2,
    }


def test_anular_se_puede_deshacer(rendida):
    pregunta = _pregunta(rendida, 2)
    _anular(rendida, pregunta)
    assert _anular(rendida, pregunta, anulada=False).status_code == 200
    assert _nota(rendida, rendida.alumnos[1]) == Decimal("2.7")
    assert RegistroAuditoria.objects.filter(accion=Accion.PREGUNTA_ANULADA).count() == 2


def test_repetir_lo_mismo_no_deja_otro_registro(rendida):
    pregunta = _pregunta(rendida, 2)
    _anular(rendida, pregunta)
    _anular(rendida, pregunta)
    assert RegistroAuditoria.objects.filter(accion=Accion.PREGUNTA_ANULADA).count() == 1


def test_no_se_anula_la_ultima_pregunta_valida(rendida):
    _anular(rendida, _pregunta(rendida, 1))
    _anular(rendida, _pregunta(rendida, 2))
    respuesta = _anular(rendida, _pregunta(rendida, 3))
    assert respuesta.status_code == 409
    assert respuesta.json()["codigo"] == "ultima_pregunta_valida"
    assert not _pregunta(rendida, 3).anulada


# --- Corregir ----------------------------------------------------------------------------


def test_corregir_la_alternativa_correcta_recalcula_las_notas(rendida):
    segunda = _pregunta(rendida, 2)
    # Alumno2 eligió la B en la pregunta 2; ahora la B pasa a ser la correcta.
    respuesta = _corregir(rendida, segunda, _alternativa(segunda, 2))

    assert respuesta.status_code == 200
    assert _alternativa(segunda, 2).es_correcta
    assert not _alternativa(segunda, 1).es_correcta
    assert _nota(rendida, rendida.alumnos[1]) == referencia(2, 3)[1]
    assert _nota(rendida, rendida.alumnos[0]) == referencia(2, 3)[1]

    registro = RegistroAuditoria.objects.get(accion=Accion.CORRECCION_MODIFICADA)
    assert registro.detalle == {
        "evaluacion": str(rendida.evaluacion.id),
        "pregunta": 2,
        "nueva_correcta": "B",
        "anterior": "A",
        "recalculados": 2,
    }


def test_corregir_a_la_misma_alternativa_no_cambia_nada(rendida):
    primera = _pregunta(rendida, 1)
    assert _corregir(rendida, primera, _alternativa(primera, 1)).status_code == 200
    assert not RegistroAuditoria.objects.filter(accion=Accion.CORRECCION_MODIFICADA).exists()


def test_una_alternativa_de_otra_pregunta_se_rechaza(rendida):
    primera, segunda = _pregunta(rendida, 1), _pregunta(rendida, 2)
    respuesta = _corregir(rendida, primera, _alternativa(segunda, 2))
    assert respuesta.status_code == 400
    assert _alternativa(primera, 1).es_correcta
    assert not RegistroAuditoria.objects.filter(accion=Accion.CORRECCION_MODIFICADA).exists()


def test_una_nota_publicada_sigue_publicada_con_la_correccion(rendida):
    Resultado.objects.update(estado=EstadoResultado.PUBLICADO, publicado_en=timezone.now())
    segunda = _pregunta(rendida, 2)
    _corregir(rendida, segunda, _alternativa(segunda, 2))

    resultado = Resultado.objects.get(asignacion__alumno=rendida.alumnos[1])
    assert resultado.estado == EstadoResultado.PUBLICADO
    assert resultado.nota == referencia(2, 3)[1]
    # Y el alumno ve la nota corregida.
    notas = sesion_de(rendida.alumnos[1]).get("/api/alumno/resultados").json()["resultados"]
    assert notas[0]["nota"] == str(referencia(2, 3)[1])


def test_un_resultado_sin_nota_no_vuelve_a_calculado(rendida):
    Resultado.objects.filter(asignacion__alumno=rendida.alumnos[1]).update(
        estado=EstadoResultado.SIN_NOTA
    )
    _anular(rendida, _pregunta(rendida, 2))
    resultado = Resultado.objects.get(asignacion__alumno=rendida.alumnos[1])
    assert resultado.estado == EstadoResultado.SIN_NOTA


def test_un_intento_en_curso_se_califica_con_la_correccion_al_terminar():
    panel = preparar_panel(preguntas=2, alumnos=1)
    rendir(panel.evaluacion, panel.alumnos[0], correctas=1, pasar_el_resto=True)
    segunda = _pregunta(panel, 2)
    _corregir(panel, segunda, _alternativa(segunda, 2))
    # Termina respondiendo la B en la pregunta 2: con la corrección, está bien.
    alumno = sesion_de(panel.alumnos[0])
    intento = Intento.objects.get(alumno=panel.alumnos[0])
    pregunta = actual(alumno, intento.id).json()["pregunta"]
    responder(alumno, intento.id, pregunta["ref"], pregunta["alternativas"][1]["id"])
    assert _nota(panel, panel.alumnos[0]) == Decimal("7.0")


# --- Validación y estado -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("ruta", "cuerpo"),
    [
        ("anular", {}),
        ("anular", {"anulada": "tal vez"}),
        ("anular", {"anulada": True, "motivo": "x"}),
        ("corregir", {}),
        ("corregir", {"alternativa_correcta": "B"}),
        ("corregir", {"alternativa_correcta": None}),
    ],
)
def test_datos_mal_formados_se_rechazan(rendida, ruta, cuerpo):
    pregunta = _pregunta(rendida, 1)
    respuesta = rendida.navegador.enviar(f"/api/docente/preguntas/{pregunta.id}/{ruta}", cuerpo)
    assert respuesta.status_code == 400
    assert respuesta.json()["codigo"] == "datos_invalidos"


def test_en_una_evaluacion_en_borrador_no_se_anula_ni_corrige(rendida):
    rendida.evaluacion.estado = EstadoEvaluacion.BORRADOR
    rendida.evaluacion.publicada_en = None
    rendida.evaluacion.save(update_fields=["estado", "publicada_en"])
    pregunta = _pregunta(rendida, 1)
    assert _anular(rendida, pregunta).status_code == 409
    assert _corregir(rendida, pregunta, _alternativa(pregunta, 2)).status_code == 409


def test_en_una_evaluacion_cerrada_si_se_corrige(rendida):
    rendida.evaluacion.estado = EstadoEvaluacion.CERRADA
    rendida.evaluacion.save(update_fields=["estado"])
    assert _anular(rendida, _pregunta(rendida, 2)).status_code == 200
