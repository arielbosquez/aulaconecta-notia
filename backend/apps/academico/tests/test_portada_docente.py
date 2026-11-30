"""Portada del docente: ``GET /api/docente/cursos``."""

from datetime import timedelta

import pytest
from django.utils import timezone

from apps.academico.models import CursoDocente
from apps.evaluaciones.tests.fabricas import (
    crear_curso,
    crear_docente,
    crear_evaluacion,
    sesion_de,
)
from apps.integridad.models import (
    EventoIntegridad,
    SolicitudAlumno,
    TipoEvento,
    TipoSolicitud,
)
from apps.rendicion.models import Intento

from .ayudantes import preparar_panel, rendir

pytestmark = pytest.mark.django_db


def _evaluaciones(cuerpo) -> dict:
    return {e["id"]: e for curso in cuerpo["cursos"] for e in curso["evaluaciones"]}


def test_la_portada_muestra_los_cursos_y_las_evaluaciones_del_docente():
    panel = preparar_panel(alumnos=3)
    rendir(panel.evaluacion, panel.alumnos[0], correctas=3)
    intento = Intento.objects.get(alumno=panel.alumnos[0])
    EventoIntegridad.objects.create(intento=intento, tipo=TipoEvento.SALIO_DE_PESTANA)
    EventoIntegridad.objects.create(intento=intento, tipo=TipoEvento.VOLVIO_A_PESTANA)
    SolicitudAlumno.objects.create(
        alumno=panel.alumnos[1],
        evaluacion=panel.evaluacion,
        tipo=TipoSolicitud.NINGUNA_VOZ_SIRVE,
    )

    cuerpo = panel.navegador.get("/api/docente/cursos").json()

    [curso] = cuerpo["cursos"]
    assert curso["nombre"] == panel.evaluacion.curso.nombre
    assert curso["asignaturas"] == ["Ciencias"]
    evaluacion = _evaluaciones(cuerpo)[str(panel.evaluacion.id)]
    assert evaluacion["estado"] == "PUBLICADA"
    assert evaluacion["ventana"] == "ABIERTA"
    assert evaluacion["asignados"] == 3
    assert evaluacion["terminados"] == 1
    assert evaluacion["en_curso"] == 0
    # Volver a la pestaña no es una alerta: solo cuenta haber salido.
    assert evaluacion["alertas_sin_revisar"] == 1
    assert evaluacion["avisos_pendientes"] == 1


def test_no_aparecen_las_evaluaciones_de_otros_cursos_ni_de_otra_asignatura():
    panel = preparar_panel()
    ajena = crear_evaluacion(publicada=True)
    # Mismo curso, otra asignatura y otro docente: tampoco es suya.
    historia = crear_evaluacion(curso=panel.evaluacion.curso, publicada=True, asignatura="Historia")

    ids = _evaluaciones(panel.navegador.get("/api/docente/cursos").json())
    assert str(panel.evaluacion.id) in ids
    assert str(ajena.id) not in ids
    assert str(historia.id) not in ids


def test_un_docente_de_dos_asignaturas_ve_ambas():
    panel = preparar_panel()
    curso = panel.evaluacion.curso
    CursoDocente.objects.create(curso=curso, docente=panel.docente, asignatura="Historia")
    historia = crear_evaluacion(curso=curso, docente=crear_docente(), asignatura="Historia")

    cuerpo = panel.navegador.get("/api/docente/cursos").json()
    assert sorted(cuerpo["cursos"][0]["asignaturas"]) == ["Ciencias", "Historia"]
    assert str(historia.id) in _evaluaciones(cuerpo)


def test_la_ventana_la_decide_el_servidor():
    panel = preparar_panel()
    ahora = timezone.now()
    proxima = crear_evaluacion(
        curso=panel.evaluacion.curso,
        docente=panel.docente,
        publicada=True,
        inicio=ahora + timedelta(days=1),
        fin=ahora + timedelta(days=2),
    )
    borrador = crear_evaluacion(curso=panel.evaluacion.curso, docente=panel.docente)

    evaluaciones = _evaluaciones(panel.navegador.get("/api/docente/cursos").json())
    assert evaluaciones[str(proxima.id)]["ventana"] == "PROXIMA"
    assert evaluaciones[str(borrador.id)]["ventana"] == "BORRADOR"


def test_un_docente_sin_cursos_ve_la_portada_vacia():
    respuesta = sesion_de(crear_docente()).get("/api/docente/cursos")
    assert respuesta.status_code == 200
    assert respuesta.json() == {"cursos": []}


def test_un_curso_inactivo_no_aparece():
    panel = preparar_panel()
    curso = crear_curso(activo=False)
    CursoDocente.objects.create(curso=curso, docente=panel.docente, asignatura="Ciencias")
    nombres = [c["nombre"] for c in panel.navegador.get("/api/docente/cursos").json()["cursos"]]
    assert curso.nombre not in nombres
