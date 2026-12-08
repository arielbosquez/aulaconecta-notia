"""Marcar "sin nota" y publicar notas (CU-13, regla 14)."""

import pytest

from apps.academico.tests.ayudantes import preparar_panel, rendir, terminar_sin_tiempo
from apps.auditoria.models import Accion, RegistroAuditoria
from apps.evaluaciones.models import EstadoEvaluacion
from apps.evaluaciones.tests.fabricas import sesion_de
from apps.rendicion.models import EstadoRespuesta, Intento
from apps.resultados.models import EstadoResultado, Resultado

pytestmark = pytest.mark.django_db


@pytest.fixture
def rendida():
    """Alumno1 rindió todo bien, Alumno2 1 de 3 y Alumno3 no rindió."""
    panel = preparar_panel(preguntas=3, alumnos=3)
    rendir(panel.evaluacion, panel.alumnos[0], correctas=3)
    rendir(panel.evaluacion, panel.alumnos[1], correctas=1)
    return panel


def _publicar(panel, cuerpo=None):
    return panel.navegador.enviar(
        f"/api/docente/evaluaciones/{panel.evaluacion.id}/publicar-notas", cuerpo or {}
    )


def _sin_nota(panel, alumno, valor=True):
    return panel.navegador.enviar(
        f"/api/docente/evaluaciones/{panel.evaluacion.id}/alumnos/{alumno.id}/sin-nota",
        {"sin_nota": valor},
    )


def _estado(alumno) -> str:
    resultado = Resultado.objects.filter(asignacion__alumno=alumno).first()
    return resultado.estado if resultado else EstadoResultado.PENDIENTE


def _notas_del_alumno(alumno) -> list:
    return sesion_de(alumno).get("/api/alumno/resultados").json()["resultados"]


# --- Publicar ----------------------------------------------------------------------------


def test_el_alumno_ve_su_nota_solo_despues_de_publicarla(rendida):
    alumno = rendida.alumnos[0]
    assert _notas_del_alumno(alumno) == []

    respuesta = _publicar(rendida)

    assert respuesta.status_code == 200
    assert respuesta.json()["publicados_ahora"] == 2
    assert _estado(alumno) == EstadoResultado.PUBLICADO
    [nota] = _notas_del_alumno(alumno)
    assert nota["nota"] == "7.0"
    assert nota["evaluacion"]["id"] == str(rendida.evaluacion.id)
    # Quien no rindió no recibe nota.
    assert _estado(rendida.alumnos[2]) == EstadoResultado.PENDIENTE
    assert _notas_del_alumno(rendida.alumnos[2]) == []

    registro = RegistroAuditoria.objects.get(accion=Accion.NOTAS_PUBLICADAS)
    assert registro.actor == rendida.docente
    assert registro.objeto_id == str(rendida.evaluacion.id)
    assert registro.detalle == {"publicados": 2}


def test_publicar_de_nuevo_sin_notas_nuevas_no_deja_otro_registro(rendida):
    _publicar(rendida)
    respuesta = _publicar(rendida)
    assert respuesta.json()["publicados_ahora"] == 0
    assert RegistroAuditoria.objects.filter(accion=Accion.NOTAS_PUBLICADAS).count() == 1


def test_un_intento_reabierto_en_curso_no_se_publica():
    panel = preparar_panel(preguntas=3, alumnos=1)
    intento_id = rendir(panel.evaluacion, panel.alumnos[0], correctas=1, pasar_el_resto=True)
    terminar_sin_tiempo(intento_id)
    pendiente = (
        Intento.objects.get(pk=intento_id)
        .respuestas.filter(estado=EstadoRespuesta.SIN_TIEMPO)
        .first()
    )
    panel.navegador.enviar(
        f"/api/docente/intentos/{intento_id}/reabrir", {"respuestas": [str(pendiente.id)]}
    )
    assert _publicar(panel).json()["publicados_ahora"] == 0
    assert _estado(panel.alumnos[0]) == EstadoResultado.CALCULADO


def test_publicar_no_recibe_datos(rendida):
    assert _publicar(rendida, {"todas": True}).status_code == 400
    assert _estado(rendida.alumnos[0]) == EstadoResultado.CALCULADO


def test_una_evaluacion_en_borrador_no_publica_notas(rendida):
    rendida.evaluacion.estado = EstadoEvaluacion.BORRADOR
    rendida.evaluacion.publicada_en = None
    rendida.evaluacion.save(update_fields=["estado", "publicada_en"])
    assert _publicar(rendida).status_code == 409


# --- Sin nota ------------------------------------------------------------------------------


def test_marcar_sin_nota_y_publicar_no_le_muestra_nada_al_alumno(rendida):
    alumno = rendida.alumnos[1]
    respuesta = _sin_nota(rendida, alumno)

    assert respuesta.status_code == 200
    assert _estado(alumno) == EstadoResultado.SIN_NOTA
    _publicar(rendida)
    assert _estado(alumno) == EstadoResultado.SIN_NOTA
    assert _notas_del_alumno(alumno) == []

    registro = RegistroAuditoria.objects.get(accion=Accion.RESULTADO_SIN_NOTA)
    assert registro.detalle == {
        "evaluacion": str(rendida.evaluacion.id),
        "alumno": str(alumno.id),
        "sin_nota": True,
        "anterior": "CALCULADO",
    }


def test_un_alumno_que_no_rindio_se_puede_marcar_sin_nota_y_desmarcar(rendida):
    alumno = rendida.alumnos[2]
    assert _sin_nota(rendida, alumno).status_code == 200
    assert _estado(alumno) == EstadoResultado.SIN_NOTA
    assert _sin_nota(rendida, alumno, valor=False).status_code == 200
    # Sin intento no vuelve a "calculado": vuelve a pendiente.
    assert _estado(alumno) == EstadoResultado.PENDIENTE
    assert RegistroAuditoria.objects.filter(accion=Accion.RESULTADO_SIN_NOTA).count() == 2


def test_desmarcar_devuelve_la_nota_calculada(rendida):
    alumno = rendida.alumnos[1]
    _sin_nota(rendida, alumno)
    _sin_nota(rendida, alumno, valor=False)
    assert _estado(alumno) == EstadoResultado.CALCULADO


def test_una_nota_publicada_no_se_marca_sin_nota(rendida):
    _publicar(rendida)
    respuesta = _sin_nota(rendida, rendida.alumnos[0])
    assert respuesta.status_code == 409
    assert respuesta.json()["codigo"] == "nota_publicada"
    assert _estado(rendida.alumnos[0]) == EstadoResultado.PUBLICADO


def test_un_intento_en_curso_no_se_marca_sin_nota():
    panel = preparar_panel(preguntas=2, alumnos=1)
    rendir(panel.evaluacion, panel.alumnos[0], correctas=1, pasar_el_resto=True)
    assert _sin_nota(panel, panel.alumnos[0]).status_code == 409


def test_un_alumno_que_no_esta_en_la_evaluacion_responde_404(rendida):
    otro = preparar_panel(alumnos=1).alumnos[0]
    respuesta = _sin_nota(rendida, otro)
    assert respuesta.status_code == 404
    assert not Resultado.objects.filter(asignacion__alumno=otro, estado="SIN_NOTA").exists()


@pytest.mark.parametrize("cuerpo", [{}, {"sin_nota": "quizas"}, {"sin_nota": True, "motivo": "x"}])
def test_datos_mal_formados_se_rechazan(rendida, cuerpo):
    respuesta = rendida.navegador.enviar(
        f"/api/docente/evaluaciones/{rendida.evaluacion.id}/alumnos/"
        f"{rendida.alumnos[1].id}/sin-nota",
        cuerpo,
    )
    assert respuesta.status_code == 400
    assert _estado(rendida.alumnos[1]) == EstadoResultado.CALCULADO
