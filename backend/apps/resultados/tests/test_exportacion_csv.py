"""Exportación de resultados a CSV protegida contra inyección de fórmulas (RS-20, sección 12.6)."""

import csv
import io

import pytest

from apps.academico.tests.ayudantes import preparar_panel, rendir
from apps.auditoria.models import Accion, RegistroAuditoria
from apps.resultados.exportacion import armar_csv, celda_segura, nombre_de_archivo

pytestmark = pytest.mark.django_db


# --- La función que protege cada celda ------------------------------------------------------


@pytest.mark.parametrize(
    ("valor", "esperado"),
    [
        ('=HYPERLINK("http://ejemplo.invalid")', "'=HYPERLINK(\"http://ejemplo.invalid\")"),
        ("+56912345678", "'+56912345678"),
        ("-2+3", "'-2+3"),
        ("@SUMA(A1)", "'@SUMA(A1)"),
        ("\t=1+1", "'\t=1+1"),
        ("\r=1+1", "'\r=1+1"),
        ("Pérez", "Pérez"),
        ("6,5", "6,5"),
        ("a=b", "a=b"),
        ("", ""),
        (None, ""),
    ],
)
def test_celda_segura(valor, esperado):
    assert celda_segura(valor) == esperado


def test_el_csv_protege_cada_celda_y_se_puede_leer_de_vuelta():
    contenido = armar_csv([["=1+1", "Ana", "ana.demo@aulaconecta.cl", "", "", "", "", "", "", ""]])
    assert contenido.startswith("﻿")
    filas = list(csv.reader(io.StringIO(contenido.lstrip("﻿")), delimiter=";"))
    assert filas[0][0] == "Apellidos"
    assert filas[1][0] == "'=1+1"


# --- El endpoint ----------------------------------------------------------------------------


def _descargar(panel):
    return panel.navegador.get(f"/api/docente/evaluaciones/{panel.evaluacion.id}/resultados.csv")


def _filas(respuesta) -> list[list[str]]:
    texto = respuesta.content.decode("utf-8")
    assert texto.startswith("﻿")
    return list(csv.reader(io.StringIO(texto.lstrip("﻿")), delimiter=";"))


def test_descarga_las_notas_con_coma_decimal():
    panel = preparar_panel(preguntas=3, alumnos=2)
    rendir(panel.evaluacion, panel.alumnos[0], correctas=3)

    respuesta = _descargar(panel)

    assert respuesta.status_code == 200
    assert respuesta["Content-Type"] == "text/csv; charset=utf-8"
    assert respuesta["Content-Disposition"] == (
        'attachment; filename="resultados-prueba-de-ciencias.csv"'
    )
    assert respuesta["Cache-Control"] == "no-store"
    encabezado, primero, segundo = _filas(respuesta)
    assert encabezado[-1] == "Nota"
    assert primero[:3] == ["Demo1", "Alumno1", panel.alumnos[0].correo]
    assert primero[-1] == "7,0"
    assert primero[-2] == "100,00"
    assert segundo[4] == "No rindió"
    assert segundo[-1] == ""


def test_un_nombre_con_formula_sale_neutralizado():
    panel = preparar_panel(preguntas=1, alumnos=1)
    alumno = panel.alumnos[0]
    alumno.nombres = "=CMD|' /C calc'!A0"
    alumno.apellidos = "@Malicioso"
    alumno.save(update_fields=["nombres", "apellidos"])

    _, fila = _filas(_descargar(panel))

    assert fila[0] == "'@Malicioso"
    assert fila[1] == "'=CMD|' /C calc'!A0"


def test_la_exportacion_queda_en_la_bitacora():
    panel = preparar_panel(preguntas=1, alumnos=2)
    _descargar(panel)
    registro = RegistroAuditoria.objects.get(accion=Accion.DATOS_EXPORTADOS)
    assert registro.actor == panel.docente
    assert registro.objeto_id == str(panel.evaluacion.id)
    assert registro.detalle == {"formato": "csv", "filas": 2}


def test_el_nombre_del_archivo_no_lleva_caracteres_peligrosos():
    panel = preparar_panel(preguntas=1, alumnos=1)
    panel.evaluacion.titulo = 'Prueba "final"; con ñandú\r\n=1+1'
    assert nombre_de_archivo(panel.evaluacion) == "resultados-prueba-final-con-nandu-11.csv"
    panel.evaluacion.titulo = "¿?"
    assert nombre_de_archivo(panel.evaluacion) == "resultados-evaluacion.csv"
