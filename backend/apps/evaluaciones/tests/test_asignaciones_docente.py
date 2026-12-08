"""Asignación de modalidad por alumno (CU-11): ``docente/evaluaciones/{id}/asignaciones``."""

import pytest

from apps.academico.models import Matricula
from apps.academico.tests.ayudantes import UUID_INEXISTENTE, preparar_panel, rendir
from apps.auditoria.models import Accion, RegistroAuditoria
from apps.evaluaciones.models import AsignacionPrueba, EstadoEvaluacion, Modalidad
from apps.evaluaciones.tests.fabricas import crear_alumno, crear_evaluacion, sesion_de
from apps.integridad.models import EstadoSolicitud, SolicitudAlumno, TipoSolicitud
from apps.rendicion.tests.ayudantes import iniciado

pytestmark = pytest.mark.django_db


def _ruta(panel) -> str:
    return f"/api/docente/evaluaciones/{panel.evaluacion.id}/asignaciones"


def _put(panel, cuerpo):
    return panel.navegador.put(
        _ruta(panel),
        cuerpo,
        format="json",
        HTTP_X_CSRFTOKEN=panel.navegador.cookies["csrftoken"].value,
    )


def _cambio(alumno, modalidad=Modalidad.NORMAL) -> dict:
    return {"alumno": str(alumno.id), "modalidad": modalidad}


def _modalidad(panel, alumno) -> str:
    return AsignacionPrueba.objects.get(evaluacion=panel.evaluacion, alumno=alumno).modalidad


def test_lista_los_alumnos_del_curso_con_su_modalidad():
    panel = preparar_panel(alumnos=2)
    sin_asignar = crear_alumno(nombres="Zoe", apellidos="Zeta")
    Matricula.objects.create(curso=panel.evaluacion.curso, alumno=sin_asignar)
    iniciado(sesion_de(panel.alumnos[0]), panel.evaluacion)

    cuerpo = panel.navegador.get(_ruta(panel)).json()

    assert cuerpo["evaluacion"]["id"] == str(panel.evaluacion.id)
    assert cuerpo["editable"] is True
    por_id = {alumno["id"]: alumno for alumno in cuerpo["alumnos"]}
    assert por_id[str(panel.alumnos[0].id)]["intento"] == "EN_CURSO"
    assert por_id[str(panel.alumnos[1].id)]["modalidad"] == "NOTIA"
    assert por_id[str(sin_asignar.id)]["modalidad"] is None
    # Solo lo necesario para reconocer al alumno: ni correo ni datos de la cuenta.
    assert set(por_id[str(sin_asignar.id)]) == {
        "id",
        "nombres",
        "apellidos",
        "modalidad",
        "intento",
        "pidio_otra_modalidad",
    }


def test_cambiar_la_modalidad_queda_en_la_bitacora():
    panel = preparar_panel(alumnos=2)
    alumno = panel.alumnos[1]

    respuesta = _put(panel, {"asignaciones": [_cambio(alumno)]})

    assert respuesta.status_code == 200
    assert _modalidad(panel, alumno) == Modalidad.NORMAL
    registro = RegistroAuditoria.objects.get(accion=Accion.MODALIDAD_ASIGNADA)
    assert registro.actor == panel.docente
    assert registro.detalle == {
        "evaluacion": str(panel.evaluacion.id),
        "alumno": str(alumno.id),
        "modalidad": "NORMAL",
        "anterior": "NOTIA",
    }
    # La respuesta trae la lista ya actualizada.
    por_id = {a["id"]: a for a in respuesta.json()["alumnos"]}
    assert por_id[str(alumno.id)]["modalidad"] == "NORMAL"


def test_asignar_la_misma_modalidad_no_deja_registro():
    panel = preparar_panel(alumnos=1)
    respuesta = _put(panel, {"asignaciones": [_cambio(panel.alumnos[0], Modalidad.NOTIA)]})
    assert respuesta.status_code == 200
    assert not RegistroAuditoria.objects.filter(accion=Accion.MODALIDAD_ASIGNADA).exists()


def test_se_puede_asignar_a_un_alumno_matriculado_que_no_tenia_la_prueba():
    panel = preparar_panel(alumnos=1)
    nuevo = crear_alumno()
    Matricula.objects.create(curso=panel.evaluacion.curso, alumno=nuevo)

    assert _put(panel, {"asignaciones": [_cambio(nuevo, Modalidad.NOTIA)]}).status_code == 200

    asignacion = AsignacionPrueba.objects.get(evaluacion=panel.evaluacion, alumno=nuevo)
    assert asignacion.asignada_por == panel.docente
    registro = RegistroAuditoria.objects.get(accion=Accion.MODALIDAD_ASIGNADA)
    assert registro.detalle["anterior"] is None


@pytest.mark.parametrize(
    "campo",
    [{"motivo": "diagnóstico"}, {"observacion": "x"}, {"razon": "y"}],
    ids=["motivo", "observacion", "razon"],
)
def test_no_se_acepta_ningun_motivo(campo):
    """Ley 21.719: el motivo de la modalidad no entra al sistema (sección 13)."""
    panel = preparar_panel(alumnos=1)
    cambio = {**_cambio(panel.alumnos[0]), **campo}
    respuesta = _put(panel, {"asignaciones": [cambio]})
    assert respuesta.status_code == 400
    assert _modalidad(panel, panel.alumnos[0]) == Modalidad.NOTIA
    assert not RegistroAuditoria.objects.filter(accion=Accion.MODALIDAD_ASIGNADA).exists()


def test_el_modelo_no_tiene_campo_de_motivo():
    nombres = {campo.name for campo in AsignacionPrueba._meta.get_fields()}
    assert not {"motivo", "razon", "observacion", "diagnostico"} & nombres


@pytest.mark.parametrize(
    "cuerpo",
    [
        {},
        {"asignaciones": []},
        {"asignaciones": "NORMAL"},
        {"asignaciones": [{"alumno": "no-es-uuid", "modalidad": "NORMAL"}]},
        {"asignaciones": [{"alumno": UUID_INEXISTENTE, "modalidad": "OTRA"}]},
        {"asignaciones": [{"modalidad": "NORMAL"}]},
        {"asignaciones": [{"alumno": UUID_INEXISTENTE}], "x": 1},
    ],
)
def test_datos_mal_formados_se_rechazan(cuerpo):
    panel = preparar_panel(alumnos=1)
    respuesta = _put(panel, cuerpo)
    assert respuesta.status_code == 400
    assert respuesta.json()["codigo"] == "datos_invalidos"


def test_un_alumno_repetido_en_el_mismo_envio_se_rechaza():
    panel = preparar_panel(alumnos=1)
    cambio = _cambio(panel.alumnos[0])
    assert _put(panel, {"asignaciones": [cambio, cambio]}).status_code == 400


def test_mas_de_60_cambios_se_rechazan():
    panel = preparar_panel(alumnos=1)
    cambios = [_cambio(panel.alumnos[0])] * 61
    assert _put(panel, {"asignaciones": cambios}).status_code == 400


def test_un_alumno_de_otro_curso_se_rechaza_sin_cambiar_nada():
    panel = preparar_panel(alumnos=1)
    otra = crear_evaluacion(publicada=True)
    ajeno = crear_alumno()
    Matricula.objects.create(curso=otra.curso, alumno=ajeno)

    respuesta = _put(panel, {"asignaciones": [_cambio(panel.alumnos[0]), _cambio(ajeno)]})

    assert respuesta.status_code == 400
    # Todo o nada: el cambio válido tampoco se aplicó.
    assert _modalidad(panel, panel.alumnos[0]) == Modalidad.NOTIA
    assert not AsignacionPrueba.objects.filter(alumno=ajeno).exists()


def test_un_alumno_que_ya_empezo_no_cambia_de_modalidad():
    panel = preparar_panel(alumnos=2)
    rendir(panel.evaluacion, panel.alumnos[0], correctas=3)

    respuesta = _put(
        panel, {"asignaciones": [_cambio(panel.alumnos[1]), _cambio(panel.alumnos[0])]}
    )

    assert respuesta.status_code == 409
    assert respuesta.json()["codigo"] == "intento_iniciado"
    assert _modalidad(panel, panel.alumnos[1]) == Modalidad.NOTIA


def test_en_una_evaluacion_cerrada_no_se_cambia_nada():
    panel = preparar_panel(alumnos=1)
    panel.evaluacion.estado = EstadoEvaluacion.CERRADA
    panel.evaluacion.save(update_fields=["estado"])
    assert panel.navegador.get(_ruta(panel)).json()["editable"] is False
    respuesta = _put(panel, {"asignaciones": [_cambio(panel.alumnos[0])]})
    assert respuesta.status_code == 409
    assert _modalidad(panel, panel.alumnos[0]) == Modalidad.NOTIA


def test_cambiar_la_modalidad_atiende_el_aviso_de_otra_modalidad():
    panel = preparar_panel(alumnos=1)
    alumno = panel.alumnos[0]
    aviso = SolicitudAlumno.objects.create(
        alumno=alumno, evaluacion=panel.evaluacion, tipo=TipoSolicitud.NECESITO_OTRA_MODALIDAD
    )
    otro_aviso = SolicitudAlumno.objects.create(
        alumno=alumno, evaluacion=panel.evaluacion, tipo=TipoSolicitud.NINGUNA_VOZ_SIRVE
    )
    assert panel.navegador.get(_ruta(panel)).json()["alumnos"][0]["pidio_otra_modalidad"]

    assert _put(panel, {"asignaciones": [_cambio(alumno)]}).status_code == 200

    aviso.refresh_from_db()
    otro_aviso.refresh_from_db()
    assert aviso.estado == EstadoSolicitud.ATENDIDA
    assert aviso.atendida_por == panel.docente
    assert otro_aviso.estado == EstadoSolicitud.PENDIENTE


def test_el_alumno_rinde_en_la_modalidad_asignada():
    panel = preparar_panel(alumnos=1)
    alumno = panel.alumnos[0]
    _put(panel, {"asignaciones": [_cambio(alumno)]})
    navegador = sesion_de(alumno)
    respuesta = navegador.enviar(f"/api/alumno/evaluaciones/{panel.evaluacion.id}/iniciar", {})
    assert respuesta.status_code == 201
    assert respuesta.json()["modalidad"] == "NORMAL"


def test_cambiar_la_modalidad_exige_csrf():
    panel = preparar_panel(alumnos=1)
    respuesta = panel.navegador.put(
        _ruta(panel), {"asignaciones": [_cambio(panel.alumnos[0])]}, format="json"
    )
    assert respuesta.status_code == 403
    assert respuesta.json()["codigo"] == "csrf_invalido"
    assert _modalidad(panel, panel.alumnos[0]) == Modalidad.NOTIA
