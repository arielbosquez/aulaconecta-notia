"""Alertas de una evaluación para el docente (CU-12)."""

import pytest

from apps.academico.tests.ayudantes import preparar_panel, rendir
from apps.integridad.models import (
    EstadoSolicitud,
    EventoIntegridad,
    SolicitudAlumno,
    TipoEvento,
    TipoSolicitud,
)
from apps.rendicion.models import Intento

pytestmark = pytest.mark.django_db


def _ruta(panel) -> str:
    return f"/api/docente/evaluaciones/{panel.evaluacion.id}/alertas"


def _evento(intento, tipo, **campos):
    return EventoIntegridad.objects.create(intento=intento, tipo=tipo, **campos)


def test_resume_las_alertas_por_intento_con_las_sin_revisar_primero():
    panel = preparar_panel(alumnos=3)
    tranquilo = Intento.objects.get(pk=rendir(panel.evaluacion, panel.alumnos[0], correctas=3))
    inquieto = Intento.objects.get(pk=rendir(panel.evaluacion, panel.alumnos[1], correctas=1))
    _evento(inquieto, TipoEvento.SALIO_DE_PESTANA, duracion_ms=4000)
    _evento(inquieto, TipoEvento.VOLVIO_A_PESTANA)
    _evento(inquieto, TipoEvento.INTENTO_COPIAR)
    _evento(inquieto, TipoEvento.INTENTO_COPIAR, revisado=True)
    _evento(tranquilo, TipoEvento.RECONEXION)

    cuerpo = panel.navegador.get(_ruta(panel)).json()

    assert cuerpo["evaluacion"]["id"] == str(panel.evaluacion.id)
    primero, segundo = cuerpo["intentos"]
    assert primero["id"] == str(inquieto.id)
    assert primero["alertas"] == 3
    assert primero["alertas_sin_revisar"] == 2
    assert primero["por_tipo"] == {"SALIO_DE_PESTANA": 1, "INTENTO_COPIAR": 2}
    assert primero["alumno"]["nombres"] == "Alumno2"
    # Reconectarse o volver a la pestaña no son alertas.
    assert segundo["id"] == str(tranquilo.id)
    assert segundo["alertas"] == 0
    assert segundo["por_tipo"] == {}


def test_lista_solo_los_avisos_pendientes():
    panel = preparar_panel(alumnos=2)
    pendiente = SolicitudAlumno.objects.create(
        alumno=panel.alumnos[0],
        evaluacion=panel.evaluacion,
        tipo=TipoSolicitud.NINGUNA_VOZ_SIRVE,
    )
    SolicitudAlumno.objects.create(
        alumno=panel.alumnos[1],
        evaluacion=panel.evaluacion,
        tipo=TipoSolicitud.NECESITO_OTRA_MODALIDAD,
        estado=EstadoSolicitud.ATENDIDA,
        atendida_por=panel.docente,
    )

    avisos = panel.navegador.get(_ruta(panel)).json()["avisos"]

    assert [aviso["id"] for aviso in avisos] == [str(pendiente.id)]
    assert avisos[0]["tipo"] == "NINGUNA_VOZ_SIRVE"
    # Sin texto libre: no hay nada más que el tipo.
    assert set(avisos[0]) == {"id", "alumno", "tipo", "creado_en"}


def test_no_mezcla_alertas_de_otra_evaluacion():
    panel = preparar_panel(alumnos=1)
    otro = preparar_panel(alumnos=1)
    ajeno = Intento.objects.get(pk=rendir(otro.evaluacion, otro.alumnos[0], correctas=1))
    _evento(ajeno, TipoEvento.CLIC_DERECHO)
    assert panel.navegador.get(_ruta(panel)).json()["intentos"] == []
