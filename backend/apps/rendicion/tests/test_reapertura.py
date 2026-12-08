"""Detalle de un intento y reapertura por el docente (CU-12 y CU-14, regla 9)."""

from datetime import timedelta
from decimal import Decimal

import pytest
import time_machine
from django.utils import timezone

from apps.academico.tests.ayudantes import (
    UUID_INEXISTENTE,
    preparar_panel,
    rendir,
    terminar_sin_tiempo,
)
from apps.auditoria.models import Accion, RegistroAuditoria
from apps.evaluaciones.models import EstadoEvaluacion
from apps.evaluaciones.tests.fabricas import sesion_de
from apps.integridad.models import EventoIntegridad, TipoEvento
from apps.rendicion.models import EstadoIntento, EstadoRespuesta, Intento, Respuesta
from apps.resultados.models import EstadoResultado, Resultado

from .ayudantes import actual, responder

pytestmark = pytest.mark.django_db


@pytest.fixture
def interrumpido():
    """Un alumno respondió bien la primera de 3 preguntas y se quedó sin tiempo en las demás."""
    panel = preparar_panel(preguntas=3, alumnos=1)
    intento_id = rendir(panel.evaluacion, panel.alumnos[0], correctas=1, pasar_el_resto=True)
    terminar_sin_tiempo(intento_id)
    return panel, Intento.objects.get(pk=intento_id)


def _respuestas(intento):
    return list(intento.respuestas.order_by("orden_presentacion"))


def _reabrir(panel, intento, refs):
    return panel.navegador.enviar(
        f"/api/docente/intentos/{intento.id}/reabrir", {"respuestas": [str(r) for r in refs]}
    )


# --- Detalle ---------------------------------------------------------------------------


def test_el_docente_ve_el_intento_con_las_preguntas_y_sus_eventos(interrumpido):
    panel, intento = interrumpido
    primera, segunda, _ = _respuestas(intento)
    EventoIntegridad.objects.create(intento=intento, respuesta=segunda, tipo=TipoEvento.PERDIO_FOCO)
    EventoIntegridad.objects.create(intento=intento, tipo=TipoEvento.RECUPERO_FOCO)

    cuerpo = panel.navegador.get(f"/api/docente/intentos/{intento.id}").json()

    assert cuerpo["estado"] == "FINALIZADO"
    assert cuerpo["alumno"]["nombres"] == "Alumno1"
    assert cuerpo["se_puede_reabrir"] is True
    preguntas = cuerpo["preguntas"]
    assert [p["estado"] for p in preguntas] == ["RESPONDIDA", "SIN_TIEMPO", "SIN_TIEMPO"]
    # El docente sí ve el texto y si la respuesta fue correcta.
    assert preguntas[0]["texto"] == primera.pregunta.texto
    assert preguntas[0]["correcta"] is True
    assert preguntas[1]["correcta"] is None
    assert [p["reabrible"] for p in preguntas] == [False, True, True]
    assert [(e["tipo"], e["pregunta"], e["alerta"]) for e in cuerpo["eventos"]] == [
        ("PERDIO_FOCO", 2, True),
        ("RECUPERO_FOCO", None, False),
    ]


def test_ver_el_intento_lo_cierra_si_la_ventana_ya_termino():
    panel = preparar_panel(preguntas=2, alumnos=1)
    intento_id = rendir(panel.evaluacion, panel.alumnos[0], correctas=1, pasar_el_resto=True)
    with time_machine.travel(panel.evaluacion.fin + timedelta(minutes=1), tick=False):
        # Sesión nueva: la del inicio de la prueba ya venció a esta hora.
        cuerpo = sesion_de(panel.docente).get(f"/api/docente/intentos/{intento_id}").json()
    assert cuerpo["estado"] == "EXPIRADO"
    assert cuerpo["se_puede_reabrir"] is False
    assert Intento.objects.get(pk=intento_id).estado == EstadoIntento.EXPIRADO


def test_revisar_marca_solo_las_alertas(interrumpido):
    panel, intento = interrumpido
    alerta = EventoIntegridad.objects.create(intento=intento, tipo=TipoEvento.INTENTO_PEGAR)
    regreso = EventoIntegridad.objects.create(intento=intento, tipo=TipoEvento.VOLVIO_A_PESTANA)

    respuesta = panel.navegador.enviar(f"/api/docente/intentos/{intento.id}/revisar")

    assert respuesta.json() == {"revisados": 1}
    alerta.refresh_from_db()
    regreso.refresh_from_db()
    assert alerta.revisado is True
    assert regreso.revisado is False
    resumen = panel.navegador.get(
        f"/api/docente/evaluaciones/{panel.evaluacion.id}/alertas"
    ).json()
    assert resumen["intentos"][0]["alertas_sin_revisar"] == 0


# --- Reapertura ------------------------------------------------------------------------


def test_reabrir_devuelve_las_preguntas_elegidas_con_su_tiempo_completo(interrumpido):
    panel, intento = interrumpido
    _, segunda, tercera = _respuestas(intento)

    respuesta = _reabrir(panel, intento, [segunda.id])

    assert respuesta.status_code == 200
    assert respuesta.json()["estado"] == "EN_CURSO"
    intento.refresh_from_db()
    assert intento.estado == EstadoIntento.EN_CURSO
    assert intento.finalizado_en is None
    assert intento.reabierto_por == panel.docente
    assert intento.reabierto_en is not None
    segunda.refresh_from_db()
    tercera.refresh_from_db()
    assert segunda.estado == EstadoRespuesta.NO_VISTA
    assert segunda.segundos_usados == Decimal(0)
    # La que no se eligió sigue cerrada.
    assert tercera.estado == EstadoRespuesta.SIN_TIEMPO

    registro = RegistroAuditoria.objects.get(accion=Accion.INTENTO_REABIERTO)
    assert registro.actor == panel.docente
    assert registro.objeto_id == str(intento.id)
    assert registro.detalle["preguntas"] == [2]


def test_el_alumno_retoma_solo_lo_reabierto_y_su_nota_se_recalcula(interrumpido):
    panel, intento = interrumpido
    _, segunda, tercera = _respuestas(intento)
    resultado = Resultado.objects.get(intento=intento)
    assert resultado.nota == Decimal("2.7")  # 1 de 3 correctas con exigencia 60 %

    _reabrir(panel, intento, [segunda.id, tercera.id])
    alumno = sesion_de(panel.alumnos[0])
    cuerpo = actual(alumno, intento.id).json()
    assert cuerpo["pregunta"]["ref"] == str(segunda.id)
    assert cuerpo["pregunta"]["restante_ms"] == 60_000
    for _ in range(2):
        pregunta = actual(alumno, intento.id).json()["pregunta"]
        correcta = pregunta["alternativas"][0]["id"]  # sin barajar, la primera es la correcta
        assert responder(alumno, intento.id, pregunta["ref"], correcta).status_code == 200

    intento.refresh_from_db()
    resultado.refresh_from_db()
    assert intento.estado == EstadoIntento.FINALIZADO
    assert resultado.nota == Decimal("7.0")
    assert resultado.estado == EstadoResultado.CALCULADO


def test_una_nota_publicada_sigue_publicada_con_el_valor_nuevo(interrumpido):
    panel, intento = interrumpido
    _, segunda, _ = _respuestas(intento)
    Resultado.objects.filter(intento=intento).update(
        estado=EstadoResultado.PUBLICADO, publicado_en=timezone.now()
    )
    _reabrir(panel, intento, [segunda.id])
    alumno = sesion_de(panel.alumnos[0])
    pregunta = actual(alumno, intento.id).json()["pregunta"]
    responder(alumno, intento.id, pregunta["ref"], pregunta["alternativas"][0]["id"])

    resultado = Resultado.objects.get(intento=intento)
    assert resultado.estado == EstadoResultado.PUBLICADO
    assert resultado.nota == Decimal("4.5")  # 2 de 3


def test_una_pregunta_respondida_no_se_reabre(interrumpido):
    panel, intento = interrumpido
    primera, segunda, _ = _respuestas(intento)
    respuesta = _reabrir(panel, intento, [segunda.id, primera.id])
    assert respuesta.status_code == 400
    assert respuesta.json()["codigo"] == "pregunta_no_reabrible"
    intento.refresh_from_db()
    assert intento.estado == EstadoIntento.FINALIZADO
    assert Respuesta.objects.get(pk=segunda.id).estado == EstadoRespuesta.SIN_TIEMPO
    assert not RegistroAuditoria.objects.filter(accion=Accion.INTENTO_REABIERTO).exists()


def test_una_pregunta_de_otro_intento_no_se_reabre(interrumpido):
    panel, intento = interrumpido
    otro_alumno = preparar_panel(alumnos=1)
    otro = rendir(otro_alumno.evaluacion, otro_alumno.alumnos[0], correctas=0, pasar_el_resto=True)
    terminar_sin_tiempo(otro)
    ajena = Respuesta.objects.filter(intento_id=otro).first()
    for refs in ([ajena.id], [UUID_INEXISTENTE]):
        assert _reabrir(panel, intento, refs).status_code == 400
    assert Respuesta.objects.get(pk=ajena.id).estado == EstadoRespuesta.SIN_TIEMPO


def test_un_intento_en_curso_no_se_reabre():
    panel = preparar_panel(preguntas=3, alumnos=1)
    intento = Intento.objects.get(
        pk=rendir(panel.evaluacion, panel.alumnos[0], correctas=1, pasar_el_resto=True)
    )
    pendiente = intento.respuestas.exclude(estado=EstadoRespuesta.RESPONDIDA).first()
    respuesta = _reabrir(panel, intento, [pendiente.id])
    assert respuesta.status_code == 409
    assert respuesta.json()["codigo"] == "intento_en_curso"


def test_fuera_de_la_ventana_no_se_reabre(interrumpido):
    panel, intento = interrumpido
    _, segunda, _ = _respuestas(intento)
    with time_machine.travel(panel.evaluacion.fin + timedelta(seconds=1), tick=False):
        panel.navegador = sesion_de(panel.docente)  # la sesión anterior ya venció
        respuesta = _reabrir(panel, intento, [segunda.id])
    assert respuesta.status_code == 409
    assert respuesta.json()["codigo"] == "ventana_terminada"
    intento.refresh_from_db()
    assert intento.estado == EstadoIntento.FINALIZADO


def test_en_una_evaluacion_cerrada_no_se_reabre(interrumpido):
    panel, intento = interrumpido
    _, segunda, _ = _respuestas(intento)
    panel.evaluacion.estado = EstadoEvaluacion.CERRADA
    panel.evaluacion.save(update_fields=["estado"])
    assert _reabrir(panel, intento, [segunda.id]).status_code == 409


@pytest.mark.parametrize(
    "cuerpo",
    [{}, {"respuestas": []}, {"respuestas": ["no-es-uuid"]}, {"respuestas": "x"}, {"x": 1}],
)
def test_datos_mal_formados_se_rechazan(interrumpido, cuerpo):
    panel, intento = interrumpido
    respuesta = panel.navegador.enviar(f"/api/docente/intentos/{intento.id}/reabrir", cuerpo)
    assert respuesta.status_code == 400
    assert respuesta.json()["codigo"] == "datos_invalidos"


def test_un_campo_de_tiempo_enviado_por_el_navegador_se_rechaza(interrumpido):
    """El tiempo lo decide el servidor: no se acepta un tiempo extra desde el navegador."""
    panel, intento = interrumpido
    _, segunda, _ = _respuestas(intento)
    respuesta = panel.navegador.enviar(
        f"/api/docente/intentos/{intento.id}/reabrir",
        {"respuestas": [str(segunda.id)], "segundos": 600},
    )
    assert respuesta.status_code == 400
    assert Respuesta.objects.get(pk=segunda.id).estado == EstadoRespuesta.SIN_TIEMPO
