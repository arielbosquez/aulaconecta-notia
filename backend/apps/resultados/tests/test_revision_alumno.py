"""Revisión de la prueba para el alumno (AB#76, RS-08 y RS-07).

El alumno ve el texto, las alternativas, la que marcó y la correcta solo si
se cumplen todas las condiciones, verificadas en el servidor: nota
publicada, ventana cerrada para todos, revisión permitida por el docente e
intento propio. Si falta una, la lista no ofrece la revisión y la API
responde 404.
"""

from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.academico.tests.ayudantes import (
    UUID_INEXISTENTE,
    preparar_panel,
    rendir,
    terminar_sin_tiempo,
)
from apps.auditoria.models import Accion, RegistroAuditoria
from apps.evaluaciones.models import Evaluacion
from apps.evaluaciones.tests.fabricas import (
    asignar,
    crear_admin,
    crear_alumno,
    crear_docente,
    crear_evaluacion,
    sesion_de,
)
from apps.rendicion.models import EstadoIntento, Intento
from apps.resultados.models import EstadoResultado, Resultado
from apps.resultados.revision import revision_disponible

pytestmark = pytest.mark.django_db


# --- Preparación -------------------------------------------------------------------------


def _permitir(panel, permitida=True, navegador=None):
    return (navegador or panel.navegador).enviar(
        f"/api/docente/evaluaciones/{panel.evaluacion.id}/revision", {"permitida": permitida}
    )


def _publicar(panel):
    respuesta = panel.navegador.enviar(
        f"/api/docente/evaluaciones/{panel.evaluacion.id}/publicar-notas", {}
    )
    assert respuesta.status_code == 200
    return respuesta


def _cerrar_ventana(panel):
    """La ventana terminó hace un minuto (la hora del servidor ya pasó ``fin``)."""
    Evaluacion.objects.filter(pk=panel.evaluacion.pk).update(
        fin=timezone.now() - timedelta(minutes=1)
    )
    panel.evaluacion.refresh_from_db()


def _revision(alumno, evaluacion):
    return sesion_de(alumno).get(f"/api/alumno/evaluaciones/{evaluacion.id}/revision")


def _disponible_en_la_lista(alumno) -> list[bool]:
    resultados = sesion_de(alumno).get("/api/alumno/resultados").json()["resultados"]
    return [resultado["revision_disponible"] for resultado in resultados]


@pytest.fixture
def lista():
    """Alumno1 acertó 2 de 3; Alumno2 rindió 1 de 3. Todo listo para revisar."""
    panel = preparar_panel(preguntas=3, alumnos=2)
    rendir(panel.evaluacion, panel.alumnos[0], correctas=2)
    rendir(panel.evaluacion, panel.alumnos[1], correctas=1)
    assert _permitir(panel).status_code == 200
    _publicar(panel)
    _cerrar_ventana(panel)
    return panel


# --- El docente permite la revisión ------------------------------------------------------


def test_la_revision_parte_desactivada():
    panel = preparar_panel(preguntas=1, alumnos=1)
    assert panel.evaluacion.revision_permitida is False
    cuerpo = panel.navegador.get(f"/api/docente/evaluaciones/{panel.evaluacion.id}/resultados")
    assert cuerpo.json()["evaluacion"]["revision_permitida"] is False


def test_el_docente_la_permite_y_queda_en_la_bitacora():
    panel = preparar_panel(preguntas=1, alumnos=1)

    respuesta = _permitir(panel)

    assert respuesta.status_code == 200
    assert respuesta.json()["evaluacion"]["revision_permitida"] is True
    panel.evaluacion.refresh_from_db()
    assert panel.evaluacion.revision_permitida is True
    registro = RegistroAuditoria.objects.get(accion=Accion.REVISION_PERMITIDA)
    assert registro.actor == panel.docente
    assert registro.objeto_id == str(panel.evaluacion.id)
    assert registro.detalle == {"permitida": True}


def test_retirarla_tambien_queda_y_repetir_el_mismo_valor_no():
    panel = preparar_panel(preguntas=1, alumnos=1)
    _permitir(panel)
    _permitir(panel)
    _permitir(panel, permitida=False)
    detalles = list(
        RegistroAuditoria.objects.filter(accion=Accion.REVISION_PERMITIDA)
        .order_by("id")
        .values_list("detalle", flat=True)
    )
    assert detalles == [{"permitida": True}, {"permitida": False}]


def test_otro_docente_no_puede_cambiarla():
    panel = preparar_panel(preguntas=1, alumnos=1)
    otro = sesion_de(crear_docente(nombres="Otra", apellidos="Docente"))

    assert _permitir(panel, navegador=otro).status_code == 404

    panel.evaluacion.refresh_from_db()
    assert panel.evaluacion.revision_permitida is False
    assert not RegistroAuditoria.objects.filter(accion=Accion.REVISION_PERMITIDA).exists()
    assert RegistroAuditoria.objects.filter(accion=Accion.ACCESO_DENEGADO).exists()


@pytest.mark.parametrize("rol", ["alumno", "admin"])
def test_un_alumno_o_un_administrador_no_pueden_cambiarla(rol):
    panel = preparar_panel(preguntas=1, alumnos=1)
    usuario = panel.alumnos[0] if rol == "alumno" else crear_admin()
    assert _permitir(panel, navegador=sesion_de(usuario)).status_code == 403
    panel.evaluacion.refresh_from_db()
    assert panel.evaluacion.revision_permitida is False


@pytest.mark.parametrize(
    "cuerpo", [{}, {"permitida": "talvez"}, {"permitida": True, "alumno": UUID_INEXISTENTE}]
)
def test_solo_acepta_el_campo_permitida(cuerpo):
    panel = preparar_panel(preguntas=1, alumnos=1)
    respuesta = panel.navegador.enviar(
        f"/api/docente/evaluaciones/{panel.evaluacion.id}/revision", cuerpo
    )
    assert respuesta.status_code == 400
    panel.evaluacion.refresh_from_db()
    assert panel.evaluacion.revision_permitida is False


def test_cambiarla_exige_csrf():
    panel = preparar_panel(preguntas=1, alumnos=1)
    respuesta = panel.navegador.post(
        f"/api/docente/evaluaciones/{panel.evaluacion.id}/revision",
        {"permitida": True},
        format="json",
    )
    assert respuesta.status_code == 403
    panel.evaluacion.refresh_from_db()
    assert panel.evaluacion.revision_permitida is False


# --- El alumno ve su revisión -------------------------------------------------------------


def test_con_todo_cumplido_el_alumno_ve_su_revision(lista):
    alumno = lista.alumnos[0]
    assert _disponible_en_la_lista(alumno) == [True]

    respuesta = _revision(alumno, lista.evaluacion)

    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert cuerpo["evaluacion"]["id"] == str(lista.evaluacion.id)
    assert cuerpo["nota"] is not None
    preguntas = cuerpo["preguntas"]
    assert [p["numero"] for p in preguntas] == [1, 2, 3]
    assert [p["resultado"] for p in preguntas] == ["CORRECTA", "CORRECTA", "INCORRECTA"]
    assert [p["puntaje_obtenido"] for p in preguntas] == [1, 1, 0]
    textos = list(lista.evaluacion.preguntas.order_by("orden").values_list("texto", flat=True))
    # El texto también llega en NotIA: la prueba ya terminó.
    assert [p["texto"] for p in preguntas] == textos
    tercera = preguntas[2]
    assert [a["letra"] for a in tercera["alternativas"]] == ["A", "B", "C", "D"]
    assert [a["marcada"] for a in tercera["alternativas"]] == [False, True, False, False]
    assert [a["correcta"] for a in tercera["alternativas"]] == [True, False, False, False]
    assert tercera["anulada"] is False and tercera["corregida"] is False


def test_una_pregunta_sin_responder_anulada_o_corregida_se_indica(lista):
    alumno = crear_alumno(nombres="Alumno3", apellidos="Demo3")
    # Rinde con la ventana abierta y deja dos sin responder.
    Evaluacion.objects.filter(pk=lista.evaluacion.pk).update(
        fin=timezone.now() + timedelta(hours=1)
    )
    asignar(lista.evaluacion, alumno)
    intento_id = rendir(lista.evaluacion, alumno, correctas=1, pasar_el_resto=True)
    terminar_sin_tiempo(intento_id)
    preguntas = list(lista.evaluacion.preguntas.order_by("orden"))
    lista.navegador.enviar(f"/api/docente/preguntas/{preguntas[1].id}/anular", {"anulada": True})
    segunda_alternativa = preguntas[2].alternativas.order_by("orden")[1]
    lista.navegador.enviar(
        f"/api/docente/preguntas/{preguntas[2].id}/corregir",
        {"alternativa_correcta": str(segunda_alternativa.id)},
    )
    _publicar(lista)
    _cerrar_ventana(lista)

    cuerpo = _revision(alumno, lista.evaluacion).json()

    primera, segunda, tercera = cuerpo["preguntas"]
    assert primera["resultado"] == "CORRECTA"
    assert segunda["resultado"] == "ANULADA" and segunda["anulada"] is True
    assert segunda["puntaje_maximo"] == 0
    assert tercera["resultado"] == "SIN_RESPUESTA"
    assert tercera["corregida"] is True
    assert not any(a["marcada"] for a in tercera["alternativas"])
    assert [a["correcta"] for a in tercera["alternativas"]] == [False, True, False, False]


# --- Acceso denegado: 404 genérico y sin botón ------------------------------------------


def _sin_revision(alumno, evaluacion, *, en_la_lista: list[bool]):
    respuesta = _revision(alumno, evaluacion)
    assert respuesta.status_code == 404
    textos = evaluacion.preguntas.values_list("texto", flat=True)
    assert not any(texto.encode() in respuesta.content for texto in textos)
    assert b"correcta" not in respuesta.content
    assert _disponible_en_la_lista(alumno) == en_la_lista


def test_antes_de_publicar_las_notas_no_hay_revision():
    panel = preparar_panel(preguntas=2, alumnos=1)
    rendir(panel.evaluacion, panel.alumnos[0], correctas=1)
    _permitir(panel)
    _cerrar_ventana(panel)
    # Sin notas publicadas, la nota ni siquiera aparece en la lista.
    _sin_revision(panel.alumnos[0], panel.evaluacion, en_la_lista=[])


def test_antes_de_que_cierre_la_ventana_no_hay_revision():
    panel = preparar_panel(preguntas=2, alumnos=1)
    rendir(panel.evaluacion, panel.alumnos[0], correctas=1)
    _permitir(panel)
    _publicar(panel)
    _sin_revision(panel.alumnos[0], panel.evaluacion, en_la_lista=[False])


def test_si_otro_alumno_sigue_rindiendo_no_hay_revision_hasta_que_se_cierre():
    panel = preparar_panel(preguntas=2, alumnos=2)
    rendir(panel.evaluacion, panel.alumnos[0], correctas=2)
    # El segundo deja la prueba a medias: su intento sigue en curso.
    otro = rendir(panel.evaluacion, panel.alumnos[1], correctas=1, pasar_el_resto=True)
    _permitir(panel)
    _publicar(panel)
    assert Intento.objects.get(pk=otro).estado == EstadoIntento.EN_CURSO
    _sin_revision(panel.alumnos[0], panel.evaluacion, en_la_lista=[False])

    # Vencida la ventana, el intento abandonado se cierra (regla 10) y ya se puede.
    _cerrar_ventana(panel)
    assert _revision(panel.alumnos[0], panel.evaluacion).status_code == 200
    assert Intento.objects.get(pk=otro).estado == EstadoIntento.EXPIRADO


def test_con_la_opcion_desactivada_no_hay_revision(lista):
    assert _permitir(lista, permitida=False).status_code == 200
    _sin_revision(lista.alumnos[0], lista.evaluacion, en_la_lista=[False])


def test_un_alumno_no_puede_ver_la_revision_de_otra_evaluacion_ajena(lista):
    intruso = crear_alumno(nombres="Intruso", apellidos="Demo")
    otra = crear_evaluacion(publicada=True, preguntas=1)
    asignar(otra, intruso)

    respuesta = _revision(intruso, lista.evaluacion)

    assert respuesta.status_code == 404
    assert b"correcta" not in respuesta.content
    denegado = RegistroAuditoria.objects.filter(accion=Accion.ACCESO_DENEGADO).last()
    assert denegado is not None and denegado.actor == intruso


def test_cada_alumno_ve_solo_su_propio_intento(lista):
    primero, segundo = lista.alumnos
    del_primero = _revision(primero, lista.evaluacion).json()["preguntas"]
    del_segundo = _revision(segundo, lista.evaluacion).json()["preguntas"]
    # El segundo acertó solo la primera: ve sus marcas, no las del primero.
    assert [p["resultado"] for p in del_primero] == ["CORRECTA", "CORRECTA", "INCORRECTA"]
    assert [p["resultado"] for p in del_segundo] == ["CORRECTA", "INCORRECTA", "INCORRECTA"]


def test_una_evaluacion_inexistente_responde_404(lista):
    respuesta = sesion_de(lista.alumnos[0]).get(
        f"/api/alumno/evaluaciones/{UUID_INEXISTENTE}/revision"
    )
    assert respuesta.status_code == 404


def test_sin_sesion_responde_401(lista):
    respuesta = APIClient().get(f"/api/alumno/evaluaciones/{lista.evaluacion.id}/revision")
    assert respuesta.status_code == 401
    assert b"correcta" not in respuesta.content


@pytest.mark.parametrize("rol", ["docente", "admin"])
def test_el_docente_y_el_administrador_no_usan_la_revision_del_alumno(lista, rol):
    usuario = lista.docente if rol == "docente" else crear_admin()
    respuesta = sesion_de(usuario).get(f"/api/alumno/evaluaciones/{lista.evaluacion.id}/revision")
    assert respuesta.status_code == 403


# --- Cada condición, también por sí sola ----------------------------------------------------
# La vista ya filtra por alumno y por nota publicada; ``revision_disponible``
# lo vuelve a comprobar, para que ninguna otra llamada pueda saltárselo.


def test_la_funcion_rechaza_un_resultado_no_publicado(lista):
    alumno = lista.alumnos[0]
    resultado = Resultado.objects.get(asignacion__alumno=alumno)
    assert revision_disponible(resultado, alumno, timezone.now()) is True
    resultado.estado = EstadoResultado.CALCULADO
    assert revision_disponible(resultado, alumno, timezone.now()) is False


def test_la_funcion_rechaza_un_intento_de_otro_alumno(lista):
    primero, segundo = lista.alumnos
    resultado = Resultado.objects.get(asignacion__alumno=primero)
    # Un resultado que apuntara al intento de otro alumno no se revisa.
    resultado.intento = Intento.objects.get(alumno=segundo)
    assert revision_disponible(resultado, primero, timezone.now()) is False
    # Ni lo revisa otro alumno a través del resultado ajeno.
    ajeno = Resultado.objects.get(asignacion__alumno=primero)
    assert revision_disponible(ajeno, segundo, timezone.now()) is False
