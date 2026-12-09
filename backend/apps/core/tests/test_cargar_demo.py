"""Comando cargar_demo: datos ficticios de demostración (sección 17)."""

import re
from io import StringIO

import pytest
from django.core.management import CommandError, call_command

from apps.academico.models import Curso, CursoDocente, Matricula
from apps.auditoria.models import Accion, RegistroAuditoria
from apps.cuentas.models import Rol, Usuario
from apps.evaluaciones.models import AsignacionPrueba, EstadoEvaluacion, Evaluacion, Modalidad
from apps.evaluaciones.tests.fabricas import sesion_de
from apps.evaluaciones.validaciones import validar_para_publicar
from apps.voz import servicios as servicios_de_voz
from apps.voz.models import AudioMuestra, AudioPregunta
from apps.voz.proveedores import ErrorDeVoz, ProveedorPrueba, voces_disponibles

pytestmark = pytest.mark.django_db

LLAVE_FICTICIA = "llave-ficticia-que-no-debe-aparecer"
# "  correo  rol  contraseña" en la tabla que muestra el comando.
FILA = re.compile(r"^\s+(\S+@\S+)\s+\S+\s+([A-Za-z0-9]{5}(?:-[A-Za-z0-9]{5})+)$")


class ProveedorEspia(ProveedorPrueba):
    """El proveedor de prueba, anotando qué se le pidió."""

    def __init__(self):
        self.pedidos: list[tuple[str, str]] = []

    def sintetizar(self, texto: str, voz: str) -> bytes:
        self.pedidos.append((texto, voz))
        return super().sintetizar(texto, voz)


class ProveedorQueFalla(ProveedorPrueba):
    def sintetizar(self, texto: str, voz: str) -> bytes:
        raise ErrorDeVoz("Azure no respondió.")


@pytest.fixture
def desarrollo(settings):
    """Como si el comando corriera con config.settings.dev."""
    settings.SETTINGS_MODULE = "config.settings.dev"
    return settings


@pytest.fixture
def espia(monkeypatch):
    proveedor = ProveedorEspia()
    monkeypatch.setattr(servicios_de_voz, "obtener_proveedor", lambda: proveedor)
    return proveedor


def cargar() -> str:
    salida = StringIO()
    call_command("cargar_demo", stdout=salida)
    return salida.getvalue()


def contrasenas(salida: str) -> dict[str, str]:
    return {
        fila.group(1): fila.group(2)
        for fila in (FILA.match(linea) for linea in salida.splitlines())
        if fila
    }


# --- Solo en desarrollo --------------------------------------------------------------


@pytest.mark.parametrize(
    "configuracion", ["config.settings.test", "config.settings.prod", "otra.configuracion"]
)
def test_solo_funciona_con_la_configuracion_de_desarrollo(settings, configuracion):
    settings.SETTINGS_MODULE = configuracion
    with pytest.raises(CommandError, match="solo funciona con la configuración de desarrollo"):
        cargar()
    assert not Usuario.objects.exists()
    assert not Evaluacion.objects.exists()


# --- Lo que crea ---------------------------------------------------------------------


def test_crea_la_demo_completa(desarrollo, espia):
    cargar()
    assert Usuario.objects.filter(rol=Rol.ADMIN).count() == 1
    assert Usuario.objects.filter(rol=Rol.DOCENTE).count() == 2
    alumnos = Usuario.objects.filter(rol=Rol.ALUMNO)
    assert alumnos.count() == 10
    # Todos con el consentimiento registrado, completo y por el administrador.
    admin = Usuario.objects.get(rol=Rol.ADMIN)
    assert all(a.consentimiento_verificado_por == admin for a in alumnos)
    assert all(a.consentimiento_verificado_en for a in alumnos)
    # Datos ficticios y evidentes.
    assert all(".demo@" in usuario.correo for usuario in Usuario.objects.all())

    curso = Curso.objects.get()
    assert Matricula.objects.filter(curso=curso, activa=True).count() == 10
    assert CursoDocente.objects.filter(curso=curso).count() == 2

    evaluacion = Evaluacion.objects.get()
    assert evaluacion.estado == EstadoEvaluacion.PUBLICADA
    assert evaluacion.publicada_en is not None
    assert evaluacion.inicio <= evaluacion.publicada_en < evaluacion.fin
    assert evaluacion.preguntas.count() == 5
    validar_para_publicar(evaluacion)

    asignaciones = AsignacionPrueba.objects.filter(evaluacion=evaluacion)
    assert asignaciones.count() == 10
    assert asignaciones.filter(modalidad=Modalidad.NORMAL).count() == 1
    assert asignaciones.filter(modalidad=Modalidad.NOTIA).count() == 9


def test_genera_los_audios_con_el_proveedor_configurado(desarrollo, espia):
    cargar()
    evaluacion = Evaluacion.objects.get()
    voces = voces_disponibles()
    for pregunta in evaluacion.preguntas.all():
        for voz in voces:
            assert AudioPregunta.objects.filter(pregunta=pregunta, voz=voz).exists()
            assert (pregunta.texto, voz) in espia.pedidos
    assert AudioMuestra.objects.filter(voz__in=voces).count() == len(voces)


def test_registra_en_la_bitacora_las_cuentas_el_consentimiento_y_la_publicacion(desarrollo, espia):
    cargar()
    acciones = RegistroAuditoria.objects.values_list("accion", flat=True)
    assert list(acciones).count(Accion.USUARIO_CREADO) == 13
    assert list(acciones).count(Accion.CONSENTIMIENTO_REGISTRADO) == 10
    assert list(acciones).count(Accion.EVALUACION_PUBLICADA) == 1


# --- Contraseñas temporales ------------------------------------------------------------


def test_muestra_una_contrasena_temporal_por_cuenta_y_solo_se_guarda_el_hash(desarrollo, espia):
    salida = cargar()
    claves = contrasenas(salida)
    assert len(claves) == Usuario.objects.count() == 13
    assert len(set(claves.values())) == 13
    for correo, clave in claves.items():
        usuario = Usuario.objects.get(correo=correo)
        assert usuario.check_password(clave)
        assert usuario.debe_cambiar_password
        assert usuario.password.startswith("argon2")
        assert clave not in usuario.password
        # Docentes y administración activan el 2FA al ingresar.
        assert not usuario.mfa_habilitado


def test_las_contrasenas_se_muestran_una_sola_vez(desarrollo, espia):
    primera = cargar()
    assert contrasenas(primera)
    salida = StringIO()
    with pytest.raises(CommandError, match="ya están cargados"):
        call_command("cargar_demo", stdout=salida)
    assert not contrasenas(salida.getvalue())
    assert Usuario.objects.count() == 13


def test_no_muestra_la_llave_ni_la_region_del_proveedor(settings, espia):
    settings.PROVEEDOR_VOZ = "azure"
    settings.AZURE_SPEECH_KEY = LLAVE_FICTICIA
    settings.AZURE_SPEECH_REGION = "region-ficticia"
    # Al final: cada cambio de settings en la prueba vuelve a dejar SETTINGS_MODULE vacío.
    settings.SETTINGS_MODULE = "config.settings.dev"
    salida = cargar()
    assert "Proveedor de voz: azure" in salida
    assert LLAVE_FICTICIA not in salida
    assert "region-ficticia" not in salida


def test_si_falla_el_proveedor_no_carga_nada_ni_muestra_contrasenas(desarrollo, monkeypatch):
    monkeypatch.setattr(servicios_de_voz, "obtener_proveedor", ProveedorQueFalla)
    salida = StringIO()
    with pytest.raises(CommandError, match="No se pudieron generar los audios"):
        call_command("cargar_demo", stdout=salida)
    assert not contrasenas(salida.getvalue())
    assert not Usuario.objects.exists()
    assert not Evaluacion.objects.exists()
    assert not RegistroAuditoria.objects.exists()


# --- La demo se puede rendir -------------------------------------------------------------


def test_un_alumno_de_la_demo_puede_empezar_la_prueba(desarrollo, espia):
    cargar()
    evaluacion = Evaluacion.objects.get()
    alumno = AsignacionPrueba.objects.filter(modalidad=Modalidad.NOTIA).first().alumno
    # Con la contraseña temporal solo podría cambiarla: aquí ya la cambió.
    alumno.debe_cambiar_password = False
    alumno.save(update_fields=["debe_cambiar_password"])
    navegador = sesion_de(alumno)
    respuesta = navegador.enviar(
        f"/api/alumno/evaluaciones/{evaluacion.id}/iniciar", {"voz": voces_disponibles()[0]}
    )
    assert respuesta.status_code == 201, respuesta.content
    actual = navegador.get(f"/api/alumno/intentos/{respuesta.json()['intento']}/actual")
    assert actual.status_code == 200
    assert actual.json()["pregunta"]["texto"] is None


# --- Contraseñas escritas por la persona (--pedir-contrasenas, la demo en Azure) --------

# Claves de prueba que cumplen la política: 12 caracteres para el personal y 10 para
# alumnos. Son de las pruebas, no de ninguna cuenta real.
CLAVES_ESCRITAS = {
    "administración": "prueba-Admin-Larga-7",
    "docentes": "prueba-Docente-Larga-8",
    "alumnos": "prueba-Alumno-9x",
}


class Terminal:
    """Simula a una persona escribiendo en la terminal, sin eco."""

    def __init__(self, respuestas: list[str]):
        self.respuestas = list(respuestas)
        self.mensajes: list[str] = []

    def __call__(self, mensaje: str) -> str:
        self.mensajes.append(mensaje)
        return self.respuestas.pop(0)


def escribiendo(*claves: str) -> list[str]:
    """Cada clave se escribe dos veces: la contraseña y su confirmación."""
    return [parte for clave in claves for parte in (clave, clave)]


@pytest.fixture
def produccion(settings, monkeypatch):
    settings.SETTINGS_MODULE = "config.settings.prod"
    monkeypatch.setattr(
        "apps.core.management.commands.cargar_demo.es_terminal_interactiva", lambda: True
    )
    return settings


@pytest.fixture
def terminal(monkeypatch):
    def preparar(respuestas: list[str]) -> Terminal:
        simulada = Terminal(respuestas)
        monkeypatch.setattr("apps.core.management.commands.cargar_demo.pedir_en_secreto", simulada)
        return simulada

    return preparar


def cargar_pidiendo() -> tuple[str, str]:
    salida, errores = StringIO(), StringIO()
    call_command("cargar_demo", "--pedir-contrasenas", stdout=salida, stderr=errores)
    return salida.getvalue(), errores.getvalue()


def test_en_produccion_sin_pedir_contrasenas_no_carga_nada(produccion):
    with pytest.raises(CommandError, match="usa --pedir-contrasenas"):
        cargar()
    assert not Usuario.objects.exists()


def test_pidiendo_contrasenas_carga_la_demo_en_produccion_sin_mostrarlas(
    produccion, espia, terminal
):
    simulada = terminal(escribiendo(*CLAVES_ESCRITAS.values()))
    salida, errores = cargar_pidiendo()

    assert Usuario.objects.count() == 13
    assert Evaluacion.objects.get().estado == EstadoEvaluacion.PUBLICADA
    por_rol = {
        Rol.ADMIN: CLAVES_ESCRITAS["administración"],
        Rol.DOCENTE: CLAVES_ESCRITAS["docentes"],
        Rol.ALUMNO: CLAVES_ESCRITAS["alumnos"],
    }
    for usuario in Usuario.objects.all():
        assert usuario.check_password(por_rol[usuario.rol])
        assert usuario.debe_cambiar_password
    # Ninguna contraseña aparece en la salida ni en los errores.
    for clave in CLAVES_ESCRITAS.values():
        assert clave not in salida
        assert clave not in errores
    assert not contrasenas(salida)
    assert "admin.demo@" in salida
    # Se pidió cada grupo una vez, con su confirmación.
    assert len(simulada.mensajes) == 6


def test_pidiendo_contrasenas_rechaza_una_corta_y_vuelve_a_preguntar(produccion, espia, terminal):
    corta = "corta"
    terminal(escribiendo(corta, *CLAVES_ESCRITAS.values()))
    salida, errores = cargar_pidiendo()
    assert Usuario.objects.count() == 13
    assert corta not in salida
    assert corta not in errores
    assert errores.strip()


def test_pidiendo_contrasenas_rechaza_la_misma_en_dos_grupos(produccion, espia, terminal):
    admin = CLAVES_ESCRITAS["administración"]
    terminal(escribiendo(admin, admin, *list(CLAVES_ESCRITAS.values())[1:]))
    _, errores = cargar_pidiendo()
    assert "distinta para cada grupo" in errores
    docente = Usuario.objects.filter(rol=Rol.DOCENTE).first()
    assert not docente.check_password(admin)


def test_pidiendo_contrasenas_si_no_coinciden_tres_veces_no_carga_nada(produccion, espia, terminal):
    terminal(["una-Clave-Larga-1", "otra-Clave-Larga-2"] * 3)
    with pytest.raises(CommandError, match="No se cargó nada"):
        cargar_pidiendo()
    assert not Usuario.objects.exists()
    assert not RegistroAuditoria.objects.exists()


def test_pidiendo_contrasenas_exige_una_terminal_interactiva(settings, monkeypatch, terminal):
    settings.SETTINGS_MODULE = "config.settings.prod"
    monkeypatch.setattr(
        "apps.core.management.commands.cargar_demo.es_terminal_interactiva", lambda: False
    )
    simulada = terminal(escribiendo(*CLAVES_ESCRITAS.values()))
    with pytest.raises(CommandError, match="terminal interactiva"):
        cargar_pidiendo()
    assert not simulada.mensajes
    assert not Usuario.objects.exists()


@pytest.mark.parametrize("configuracion", ["config.settings.test", "otra.configuracion"])
def test_pidiendo_contrasenas_solo_en_desarrollo_o_produccion(settings, terminal, configuracion):
    settings.SETTINGS_MODULE = configuracion
    terminal(escribiendo(*CLAVES_ESCRITAS.values()))
    with pytest.raises(CommandError, match="desarrollo o de producción"):
        cargar_pidiendo()
    assert not Usuario.objects.exists()


def test_pidiendo_contrasenas_no_pregunta_si_la_demo_ya_existe(produccion, espia, terminal):
    terminal(escribiendo(*CLAVES_ESCRITAS.values()))
    cargar_pidiendo()
    simulada = terminal(escribiendo(*CLAVES_ESCRITAS.values()))
    with pytest.raises(CommandError, match="ya están cargados"):
        cargar_pidiendo()
    assert not simulada.mensajes
