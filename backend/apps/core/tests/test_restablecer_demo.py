"""Comando restablecer_demo: contraseñas nuevas para las cuentas demo, sin mostrarlas."""

from datetime import timedelta
from io import StringIO

import pytest
from django.core.management import CommandError, call_command
from django.utils import timezone

from apps.auditoria.models import Accion, RegistroAuditoria
from apps.cuentas.models import Rol, Usuario
from apps.evaluaciones.tests.fabricas import crear_alumno
from apps.voz import servicios as servicios_de_voz
from apps.voz.proveedores import ProveedorPrueba

pytestmark = pytest.mark.django_db

MODULO = "apps.core.management.commands.cargar_demo"
# Valores de prueba que cumplen la política; no son de ninguna cuenta real.
NUEVAS = {
    Rol.ADMIN: "nueva-Admin-Larga-31",
    Rol.DOCENTE: "nueva-Docente-Larga-32",
    Rol.ALUMNO: "nueva-Alum-33x",
}


class Terminal:
    def __init__(self, respuestas):
        self.respuestas = list(respuestas)
        self.mensajes: list[str] = []

    def __call__(self, mensaje: str) -> str:
        self.mensajes.append(mensaje)
        return self.respuestas.pop(0)


def escribiendo(*claves: str) -> list[str]:
    return [parte for clave in claves for parte in (clave, clave)]


@pytest.fixture
def demo(settings, monkeypatch):
    """La demo cargada (contraseñas generadas) y una cuenta que no es de la demo."""
    monkeypatch.setattr(servicios_de_voz, "obtener_proveedor", ProveedorPrueba)
    settings.SETTINGS_MODULE = "config.settings.dev"
    call_command("cargar_demo", stdout=StringIO())
    otra = crear_alumno(
        admin=Usuario.objects.get(rol=Rol.ADMIN),
        correo="alumna.real@aulaconecta.cl",
        nombres="Alumna",
        apellidos="Real",
    )
    settings.SETTINGS_MODULE = "config.settings.prod"
    monkeypatch.setattr(f"{MODULO}.es_terminal_interactiva", lambda: True)
    return otra


@pytest.fixture
def terminal(monkeypatch):
    def preparar(respuestas) -> Terminal:
        simulada = Terminal(respuestas)
        monkeypatch.setattr(f"{MODULO}.pedir_en_secreto", simulada)
        return simulada

    return preparar


def restablecer() -> tuple[str, str]:
    salida, errores = StringIO(), StringIO()
    call_command("restablecer_demo", stdout=salida, stderr=errores)
    return salida.getvalue(), errores.getvalue()


def test_restablece_solo_las_cuentas_demo_sin_mostrar_las_contrasenas(demo, terminal):
    hash_otra = demo.password
    simulada = terminal(escribiendo(*NUEVAS.values()))
    salida, errores = restablecer()

    demos = Usuario.objects.filter(correo__endswith=".demo@aulaconecta.cl")
    assert demos.count() == 13
    for cuenta in demos:
        assert cuenta.check_password(NUEVAS[cuenta.rol])
        assert not cuenta.debe_cambiar_password
    # La cuenta que no es de la demo queda igual.
    demo.refresh_from_db()
    assert demo.password == hash_otra
    # Ninguna contraseña aparece en la salida.
    for clave in NUEVAS.values():
        assert clave not in salida
        assert clave not in errores
    assert "admin.demo@" in salida
    assert len(simulada.mensajes) == 6


def test_desbloquea_reinicia_los_intentos_y_cierra_las_sesiones(demo, terminal):
    alumno = Usuario.objects.get(correo="alumno01.demo@aulaconecta.cl")
    alumno.intentos_fallidos = 5
    alumno.bloqueado_hasta = timezone.now() + timedelta(minutes=10)
    alumno.save(update_fields=["intentos_fallidos", "bloqueado_hasta"])
    version = alumno.version_sesion

    terminal(escribiendo(*NUEVAS.values()))
    restablecer()

    alumno.refresh_from_db()
    assert alumno.intentos_fallidos == 0
    assert alumno.bloqueado_hasta is None
    assert not alumno.esta_bloqueado()
    assert alumno.version_sesion == version + 1


def test_deja_registro_en_la_bitacora(demo, terminal):
    bloqueado = Usuario.objects.get(correo="docente1.demo@aulaconecta.cl")
    bloqueado.intentos_fallidos = 2
    bloqueado.save(update_fields=["intentos_fallidos"])
    terminal(escribiendo(*NUEVAS.values()))
    restablecer()

    restablecidas = RegistroAuditoria.objects.filter(accion=Accion.PASSWORD_RESTABLECIDA)
    assert restablecidas.count() == 13
    assert all(r.detalle.get("origen") == "restablecer_demo" for r in restablecidas)
    desbloqueos = RegistroAuditoria.objects.filter(accion=Accion.CUENTA_DESBLOQUEADA)
    assert list(desbloqueos.values_list("objeto_id", flat=True)) == [str(bloqueado.pk)]
    # La bitácora no guarda contraseñas.
    for registro in restablecidas:
        for clave in NUEVAS.values():
            assert clave not in str(registro.detalle)


def test_no_toca_el_2fa(demo, terminal):
    docente = Usuario.objects.get(correo="docente2.demo@aulaconecta.cl")
    docente.mfa_habilitado = True
    docente.mfa_secreto_cifrado = "secreto-cifrado-ficticio"
    docente.save(update_fields=["mfa_habilitado", "mfa_secreto_cifrado"])
    terminal(escribiendo(*NUEVAS.values()))
    restablecer()

    docente.refresh_from_db()
    assert docente.mfa_habilitado
    assert docente.mfa_secreto_cifrado == "secreto-cifrado-ficticio"


def test_exige_el_largo_minimo_de_cada_rol(demo, terminal):
    # 10 caracteres alcanzan para alumnos, no para administración.
    corta = "corta-Ad1x"
    terminal(escribiendo(corta, *NUEVAS.values()))
    _, errores = restablecer()
    assert errores.strip()
    admin = Usuario.objects.get(rol=Rol.ADMIN)
    assert admin.check_password(NUEVAS[Rol.ADMIN])
    assert not admin.check_password(corta)


def test_si_no_hay_contrasena_valida_no_cambia_ninguna_cuenta(demo, terminal):
    antes = dict(Usuario.objects.values_list("correo", "password"))
    terminal(["una-Clave-Larga-11", "otra-Clave-Larga-22"] * 3)
    with pytest.raises(CommandError, match="No se cambió nada"):
        restablecer()
    assert dict(Usuario.objects.values_list("correo", "password")) == antes
    assert not RegistroAuditoria.objects.filter(accion=Accion.PASSWORD_RESTABLECIDA).exists()


def test_exige_una_terminal_interactiva(demo, terminal, monkeypatch):
    monkeypatch.setattr(f"{MODULO}.es_terminal_interactiva", lambda: False)
    simulada = terminal(escribiendo(*NUEVAS.values()))
    with pytest.raises(CommandError, match="terminal interactiva"):
        restablecer()
    assert not simulada.mensajes


@pytest.mark.parametrize("configuracion", ["config.settings.test", "otra.configuracion"])
def test_solo_en_desarrollo_o_produccion(settings, configuracion):
    settings.SETTINGS_MODULE = configuracion
    with pytest.raises(CommandError, match="desarrollo o de producción"):
        restablecer()


def test_sin_cuentas_demo_no_pide_nada(settings, terminal, monkeypatch):
    settings.SETTINGS_MODULE = "config.settings.prod"
    monkeypatch.setattr(f"{MODULO}.es_terminal_interactiva", lambda: True)
    simulada = terminal(escribiendo(*NUEVAS.values()))
    with pytest.raises(CommandError, match="No hay cuentas de demostración"):
        restablecer()
    assert not simulada.mensajes
