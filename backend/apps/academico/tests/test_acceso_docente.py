"""Autorización del panel docente (RS-07, sección 10).

Cada endpoint del docente se prueba contra:

- otro docente (de otro curso, y del mismo curso pero de otra asignatura): 404;
- un identificador inexistente: 404 con el mismo cuerpo, sin confirmar nada;
- un alumno y un administrador: 403, registrado en la bitácora;
- un docente sin sesión completa (sin 2FA) y sin sesión: 403 y 401;
- y, en los que modifican, sin token CSRF: 403.

Ninguna de esas peticiones cambia nada.
"""

import pytest
from django.conf import settings
from rest_framework.test import APIClient

from apps.academico.models import CursoDocente
from apps.auditoria.models import Accion, RegistroAuditoria
from apps.cuentas.tests.conftest import Navegador
from apps.cuentas.tokens import Alcance, emitir_tokens
from apps.evaluaciones.models import AsignacionPrueba, Modalidad
from apps.evaluaciones.tests.fabricas import (
    crear_admin,
    crear_alumno,
    crear_docente,
    crear_evaluacion,
    sesion_de,
)
from apps.integridad.models import EventoIntegridad, TipoEvento
from apps.rendicion.models import EstadoIntento, EstadoRespuesta, Intento, Respuesta
from apps.resultados.models import EstadoResultado, Resultado

from .ayudantes import UUID_INEXISTENTE, preparar_panel, rendir, terminar_sin_tiempo

pytestmark = pytest.mark.django_db


def _endpoints(panel, *, intento_id, pregunta_id, alumno_id, ref, alternativa_id):
    """(método, ruta, cuerpo) de cada endpoint del docente que toca un objeto."""
    evaluacion = f"/api/docente/evaluaciones/{panel.evaluacion.id}"
    intento = f"/api/docente/intentos/{intento_id}"
    return [
        ("get", f"{evaluacion}/asignaciones", None),
        (
            "put",
            f"{evaluacion}/asignaciones",
            {"asignaciones": [{"alumno": alumno_id, "modalidad": Modalidad.NORMAL}]},
        ),
        ("get", f"{evaluacion}/alertas", None),
        ("get", intento, None),
        ("post", f"{intento}/revisar", {}),
        ("post", f"{intento}/reabrir", {"respuestas": [ref]}),
        ("get", f"{evaluacion}/resultados", None),
        ("post", f"/api/docente/preguntas/{pregunta_id}/anular", {"anulada": True}),
        (
            "post",
            f"/api/docente/preguntas/{pregunta_id}/corregir",
            {"alternativa_correcta": alternativa_id},
        ),
        ("post", f"{evaluacion}/alumnos/{alumno_id}/sin-nota", {"sin_nota": True}),
        ("post", f"{evaluacion}/publicar-notas", {}),
        ("get", f"{evaluacion}/resultados.csv", None),
    ]


@pytest.fixture
def escenario():
    panel = preparar_panel(alumnos=2)
    intento_id = rendir(panel.evaluacion, panel.alumnos[0], correctas=1, pasar_el_resto=True)
    terminar_sin_tiempo(intento_id)
    EventoIntegridad.objects.create(intento_id=intento_id, tipo=TipoEvento.INTENTO_COPIAR)
    ref = str(
        Respuesta.objects.filter(intento_id=intento_id, estado=EstadoRespuesta.SIN_TIEMPO)
        .first()
        .id
    )
    pregunta = panel.evaluacion.preguntas.order_by("orden").first()
    pregunta_id = str(pregunta.id)
    alternativa_id = str(pregunta.alternativas.get(orden=2).id)
    alumno_id = str(panel.alumnos[1].id)
    endpoints = _endpoints(
        panel,
        intento_id=intento_id,
        pregunta_id=pregunta_id,
        alumno_id=alumno_id,
        ref=ref,
        alternativa_id=alternativa_id,
    )
    return panel, endpoints


def _llamar(navegador, metodo, ruta, cuerpo, *, csrf=True):
    extra = {}
    if csrf and "csrftoken" in navegador.cookies:
        extra["HTTP_X_CSRFTOKEN"] = navegador.cookies["csrftoken"].value
    return getattr(navegador, metodo)(ruta, cuerpo, format="json", **extra)


def _sin_cambios(panel):
    """Nada de lo que las peticiones rechazadas podrían haber cambiado, cambió."""
    asignacion = AsignacionPrueba.objects.get(evaluacion=panel.evaluacion, alumno=panel.alumnos[1])
    assert asignacion.modalidad == Modalidad.NOTIA
    intento = Intento.objects.get(evaluacion=panel.evaluacion, alumno=panel.alumnos[0])
    assert intento.estado == EstadoIntento.FINALIZADO
    assert not EventoIntegridad.objects.filter(intento=intento, revisado=True).exists()
    assert not Resultado.objects.filter(
        asignacion__evaluacion=panel.evaluacion,
        estado__in=[EstadoResultado.SIN_NOTA, EstadoResultado.PUBLICADO],
    ).exists()
    pregunta = panel.evaluacion.preguntas.get(orden=1)
    assert not pregunta.anulada
    assert pregunta.alternativas.get(orden=1).es_correcta
    assert not RegistroAuditoria.objects.filter(
        accion__in=[
            Accion.MODALIDAD_ASIGNADA,
            Accion.INTENTO_REABIERTO,
            Accion.PREGUNTA_ANULADA,
            Accion.CORRECCION_MODIFICADA,
            Accion.RESULTADO_SIN_NOTA,
            Accion.NOTAS_PUBLICADAS,
            Accion.DATOS_EXPORTADOS,
        ]
    ).exists()


def test_el_docente_dueno_puede_usar_todos_los_endpoints(escenario):
    panel, endpoints = escenario
    for metodo, ruta, cuerpo in endpoints:
        respuesta = _llamar(panel.navegador, metodo, ruta, cuerpo)
        assert respuesta.status_code < 400, (ruta, respuesta.content)


def test_otro_docente_recibe_404_y_queda_en_la_bitacora(escenario):
    panel, endpoints = escenario
    otro = crear_docente()
    crear_evaluacion(docente=otro, publicada=True)  # tiene su propio curso
    navegador = sesion_de(otro)
    for metodo, ruta, cuerpo in endpoints:
        respuesta = _llamar(navegador, metodo, ruta, cuerpo)
        assert respuesta.status_code == 404, ruta
        assert respuesta.json() == {
            "codigo": "no_encontrado",
            "mensaje": "No encontramos lo que buscas.",
        }
    _sin_cambios(panel)
    denegados = RegistroAuditoria.objects.filter(accion=Accion.ACCESO_DENEGADO, actor=otro)
    assert denegados.exists()
    assert denegados.first().detalle["motivo"] == "objeto_ajeno"


def test_un_docente_del_mismo_curso_pero_de_otra_asignatura_recibe_404(escenario):
    panel, endpoints = escenario
    historia = crear_docente()
    CursoDocente.objects.create(
        curso=panel.evaluacion.curso, docente=historia, asignatura="Historia"
    )
    navegador = sesion_de(historia)
    for metodo, ruta, cuerpo in endpoints:
        assert _llamar(navegador, metodo, ruta, cuerpo).status_code == 404, ruta
    _sin_cambios(panel)


def test_un_identificador_inexistente_responde_igual_y_no_se_registra(escenario):
    panel, endpoints = escenario
    rutas_falsas = set()
    for metodo, ruta, cuerpo in endpoints:
        falsa = ruta
        for real in (
            str(panel.evaluacion.id),
            *[str(i) for i in panel.evaluacion.intentos.values_list("id", flat=True)],
            *[str(p) for p in panel.evaluacion.preguntas.values_list("id", flat=True)],
            *[str(a.id) for a in panel.alumnos],
            *[str(r) for r in Respuesta.objects.values_list("id", flat=True)],
            *[str(p) for p in panel.evaluacion.preguntas.values_list("id", flat=True)],
        ):
            falsa = falsa.replace(real, UUID_INEXISTENTE)
        rutas_falsas.add(falsa)
        respuesta = _llamar(panel.navegador, metodo, falsa, cuerpo)
        assert respuesta.status_code == 404, falsa
        assert respuesta.json()["codigo"] == "no_encontrado"
    assert rutas_falsas
    assert not RegistroAuditoria.objects.filter(accion=Accion.ACCESO_DENEGADO).exists()


@pytest.mark.parametrize("crear", [crear_alumno, crear_admin], ids=["alumno", "admin"])
def test_alumnos_y_administradores_reciben_403(escenario, crear):
    panel, endpoints = escenario
    usuario = crear()
    navegador = sesion_de(usuario)
    for metodo, ruta, cuerpo in [("get", "/api/docente/cursos", None), *endpoints]:
        assert _llamar(navegador, metodo, ruta, cuerpo).status_code == 403, ruta
    _sin_cambios(panel)
    # Muchos intentos, un solo registro por minuto.
    denegados = RegistroAuditoria.objects.filter(accion=Accion.ACCESO_DENEGADO, actor=usuario)
    assert denegados.count() == 1
    assert denegados.get().detalle["motivo"] == "rol_no_permitido"


def test_un_alumno_del_curso_tampoco_entra_a_su_propia_evaluacion(escenario):
    panel, endpoints = escenario
    navegador = sesion_de(panel.alumnos[0])
    for metodo, ruta, cuerpo in endpoints:
        assert _llamar(navegador, metodo, ruta, cuerpo).status_code == 403, ruta


def test_sin_sesion_todo_responde_401(escenario):
    panel, endpoints = escenario
    cliente = APIClient()
    for metodo, ruta, cuerpo in [("get", "/api/docente/cursos", None), *endpoints]:
        assert getattr(cliente, metodo)(ruta, cuerpo, format="json").status_code == 401, ruta
    _sin_cambios(panel)


def test_un_docente_sin_el_2fa_verificado_no_entra(escenario):
    """Con la sola contraseña el docente tiene una sesión restringida: no le sirve aquí."""
    panel, endpoints = escenario
    navegador = Navegador()
    tokens = emitir_tokens(panel.docente, Alcance.ENROLAR_MFA)
    navegador.cookies[settings.COOKIE_ACCESO] = tokens.acceso
    navegador.pedir_csrf()
    for metodo, ruta, cuerpo in [("get", "/api/docente/cursos", None), *endpoints]:
        assert _llamar(navegador, metodo, ruta, cuerpo).status_code in (401, 403), ruta
    _sin_cambios(panel)


def test_lo_que_modifica_exige_csrf(escenario):
    panel, endpoints = escenario
    for metodo, ruta, cuerpo in endpoints:
        if metodo == "get":
            continue
        respuesta = _llamar(panel.navegador, metodo, ruta, cuerpo, csrf=False)
        assert respuesta.status_code == 403, ruta
        assert respuesta.json()["codigo"] == "csrf_invalido"
    _sin_cambios(panel)
