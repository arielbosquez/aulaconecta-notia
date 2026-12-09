"""Exportación de resultados a CSV protegida contra inyección de fórmulas (RS-20, sección 12.6).

Una planilla (Excel, LibreOffice, Google Sheets) interpreta como fórmula una
celda que empieza con ``=``, ``+``, ``-`` o ``@``, y algunas también con un
tabulador o un retorno de carro. Un nombre como ``=HYPERLINK(...)`` podría
entonces ejecutar algo al abrir el archivo. Toda celda que empieza con uno de
esos caracteres se prefija con un apóstrofo, que la planilla muestra como
texto.

Formato pensado para abrirse directo en la planilla del colegio: separador
``;`` y coma decimal (configuración regional de Chile) y UTF-8 con BOM para
que se vean bien las tildes y la ñ.
"""

import csv
import io

from django.utils.text import slugify

PELIGROSOS = ("=", "+", "-", "@", "\t", "\r")
SEPARADOR = ";"
BOM = "﻿"

ENCABEZADOS = [
    "Apellidos",
    "Nombres",
    "Correo",
    "Modalidad",
    "Intento",
    "Estado del resultado",
    "Puntaje",
    "Puntaje total",
    "Porcentaje",
    "Nota",
]


def celda_segura(valor) -> str:
    """El valor como texto, con un apóstrofo delante si una planilla lo leería como fórmula."""
    texto = "" if valor is None else str(valor)
    return f"'{texto}" if texto.startswith(PELIGROSOS) else texto


def decimal_chileno(valor) -> str:
    """``6.5`` → ``6,5``. Vacío si no hay valor."""
    return "" if valor is None else str(valor).replace(".", ",")


def armar_csv(filas: list[list]) -> str:
    """El CSV completo (con encabezados y BOM), con cada celda ya protegida."""
    salida = io.StringIO()
    escritor = csv.writer(salida, delimiter=SEPARADOR, lineterminator="\r\n")
    escritor.writerow([celda_segura(encabezado) for encabezado in ENCABEZADOS])
    for fila in filas:
        escritor.writerow([celda_segura(valor) for valor in fila])
    return BOM + salida.getvalue()


def nombre_de_archivo(evaluacion) -> str:
    """Un nombre solo con letras ASCII, números y guiones: nada que pueda romper la cabecera."""
    base = slugify(evaluacion.titulo)[:60].strip("-") or "evaluacion"
    return f"resultados-{base}.csv"
