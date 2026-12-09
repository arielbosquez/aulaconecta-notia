"""El límite de login de la prueba de carga nunca llega a producción (PR 5.3)."""

from pathlib import Path

import pytest

from tests.carga.limite import (
    LIMITE_DE_PRODUCCION,
    VARIABLE_LIMITE,
    ConfiguracionDeCargaInvalida,
    limite_de_login,
    revisar_que_no_es_azure,
)

BACKEND = Path(__file__).resolve().parents[2]
RAIZ = BACKEND.parent


def test_sin_la_variable_se_usa_el_limite_de_produccion():
    assert limite_de_login({}) == LIMITE_DE_PRODUCCION == "10/min"
    assert limite_de_login({VARIABLE_LIMITE: "  "}) == "10/min"


@pytest.mark.parametrize("valor", ["2000/min", "50/s", "100/hour", "1/m"])
def test_acepta_un_limite_con_formato_de_drf(valor):
    assert limite_de_login({VARIABLE_LIMITE: valor}) == valor


@pytest.mark.parametrize(
    "valor", ["0/min", "ilimitado", "2000", "2000/dia", "-5/min", "1e9/min", "2000/min; x"]
)
def test_un_valor_invalido_detiene_el_arranque_en_vez_de_quitar_el_limite(valor):
    with pytest.raises(ConfiguracionDeCargaInvalida):
        limite_de_login({VARIABLE_LIMITE: valor})


@pytest.mark.parametrize(
    "variable", ["WEBSITE_SITE_NAME", "WEBSITE_INSTANCE_ID", "WEBSITE_HOSTNAME"]
)
def test_la_configuracion_de_carga_se_niega_a_correr_en_app_service(variable):
    with pytest.raises(ConfiguracionDeCargaInvalida):
        revisar_que_no_es_azure({variable: "app-notia"})


def test_fuera_de_app_service_se_puede_usar():
    revisar_que_no_es_azure({"PATH": "/usr/bin"})


def test_la_configuracion_de_produccion_nunca_lee_la_variable_de_carga():
    for archivo in (BACKEND / "config").rglob("*.py"):
        assert VARIABLE_LIMITE not in archivo.read_text(encoding="utf-8"), archivo
    for archivo in (BACKEND / "apps").rglob("*.py"):
        assert VARIABLE_LIMITE not in archivo.read_text(encoding="utf-8"), archivo


def test_el_paquete_de_azure_no_incluye_la_prueba_de_carga():
    empaquetar = (RAIZ / "infra" / "empaquetar.py").read_text(encoding="utf-8")
    assert 'CARPETAS_BACKEND = ("config", "apps", "db")' in empaquetar
    assert '"tests"' in empaquetar
