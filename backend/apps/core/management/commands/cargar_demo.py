"""Carga los datos de demostración de NotIA (sección 17 de la arquitectura).

    python manage.py cargar_demo

Crea, con datos ficticios y evidentes:

- un administrador y dos docentes;
- un curso con diez alumnos, todos con el consentimiento del apoderado
  registrado;
- una evaluación publicada de 5 preguntas, asignada a los diez alumnos: nueve
  en modalidad NotIA y uno en modalidad normal;
- los audios de cada pregunta con cada voz, y las muestras de las voces,
  generados con el proveedor de voz configurado (``PROVEEDOR_VOZ``).

Las contraseñas son temporales y aleatorias: se muestran una sola vez en la
terminal, se guardan solo como hash y cada persona debe cambiarla al
ingresar. Docentes y administración activan el 2FA en su primer ingreso.

Por omisión solo funciona con la configuración de desarrollo
(``config.settings.dev``). Para cargar la demo en Azure existe una segunda
forma, que nunca muestra contraseñas:

    python manage.py cargar_demo --pedir-contrasenas

Con esa opción el comando pide en la terminal, sin mostrarla (``getpass``),
una contraseña para las cuentas de administración, otra para las de docentes
y otra para las de alumnos, las valida con la política de cada rol y no las
escribe en ninguna parte. Así funciona también con la configuración de
producción (``config.settings.prod``), donde la demo queda en la base y en el
Blob Storage reales. Necesita una terminal interactiva: no se puede ejecutar
desde un script ni con la entrada redirigida.

El comando no lee ni muestra ``backend/.env``: el proveedor de voz y su llave
los toma de la configuración ya cargada, y de ella solo muestra el nombre del
proveedor. Si los datos ya existen, no hace nada: no hay forma de volver a
mostrar una contraseña.
"""

import getpass
import secrets
import sys
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.academico.models import Curso, CursoDocente, Matricula
from apps.auditoria.models import Accion
from apps.auditoria.servicios import registrar
from apps.cuentas.models import Rol, Usuario
from apps.evaluaciones.models import (
    Alternativa,
    AsignacionPrueba,
    EstadoEvaluacion,
    Evaluacion,
    Modalidad,
    Pregunta,
)
from apps.evaluaciones.validaciones import validar_para_publicar
from apps.voz.proveedores import ErrorDeVoz, voces_disponibles
from apps.voz.servicios import audio_de_pregunta, muestra_de_voz

CONFIGURACION_DE_DESARROLLO = "config.settings.dev"
# Con --pedir-contrasenas también se acepta la de producción (la demo en Azure).
CONFIGURACIONES_CON_CONTRASENAS_ESCRITAS = (CONFIGURACION_DE_DESARROLLO, "config.settings.prod")

# Sin letras ni números que se confundan al copiarlos (l, 1, I, O, 0).
ALFABETO = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"
LARGO_GRUPO = 5
GRUPOS = 3
MAXIMO_GRUPOS = 8

ALUMNOS = 10
INTENTOS_POR_CONTRASENA = 3

# Las cuentas de la demo: correo (antes de la @), nombres y rol.
PERSONAL = [
    ("admin.demo", "Administración", Rol.ADMIN),
    ("docente1.demo", "Docente Uno", Rol.DOCENTE),
    ("docente2.demo", "Docente Dos", Rol.DOCENTE),
]
ALUMNADO = [
    (f"alumno{numero:02d}.demo", f"Estudiante {numero:02d}", Rol.ALUMNO)
    for numero in range(1, ALUMNOS + 1)
]
# Con --pedir-contrasenas se pide una contraseña por cada uno de estos grupos.
GRUPOS_DE_CONTRASENA = (
    (Rol.ADMIN, "administración"),
    (Rol.DOCENTE, "docentes"),
    (Rol.ALUMNO, "alumnos"),
)
DIAS_ABIERTA = 7
ORIGEN = {"origen": "cargar_demo"}

CURSO = "2° Medio Demo"
EVALUACION = {
    "titulo": "Prueba de demostración: ciencias",
    "asignatura": "Ciencias",
    "instrucciones": (
        "Prueba de demostración de NotIA. Escucha cada pregunta con atención y elige "
        "la alternativa correcta. Si no alcanzas a responder, puedes pasar la pregunta "
        "y volver a ella al final."
    ),
}

# Preguntas ficticias de cultura escolar: ninguna viene de una prueba real.
PREGUNTAS = [
    (
        "¿Cuál es el planeta más grande del sistema solar?",
        45,
        ["Júpiter", "Saturno", "La Tierra", "Marte"],
    ),
    (
        "¿Qué gas absorben las plantas del aire para hacer la fotosíntesis?",
        45,
        ["Dióxido de carbono", "Oxígeno", "Nitrógeno", "Helio"],
    ),
    (
        "Si un tren avanza 60 kilómetros en una hora, ¿cuántos kilómetros avanza en "
        "dos horas y media?",
        60,
        ["150 kilómetros", "120 kilómetros", "90 kilómetros", "180 kilómetros"],
    ),
    (
        "¿En qué estado se encuentra el agua cuando está congelada?",
        30,
        ["Sólido", "Líquido", "Gaseoso", "Plasma"],
    ),
    (
        "¿Qué órgano del cuerpo humano bombea la sangre?",
        30,
        ["El corazón", "Los pulmones", "El hígado", "El estómago"],
    ),
]


def pedir_en_secreto(mensaje: str) -> str:
    """Pide un texto en la terminal sin mostrarlo (se reemplaza en las pruebas)."""
    return getpass.getpass(mensaje)


def es_terminal_interactiva() -> bool:
    """Solo se piden contraseñas a una persona frente a la terminal."""
    return sys.stdin.isatty()


def usuario_sin_guardar(dominio: str, correo: str, nombres: str, rol: str) -> Usuario:
    return Usuario(correo=f"{correo}@{dominio}", nombres=nombres, apellidos="Demo", rol=rol)


def pedir_contrasenas_por_grupo(
    usuarios_por_rol: dict[str, list[Usuario]], errores, si_falla: str
) -> dict[str, str]:
    """Pide una contraseña por grupo (rol), sin mostrarla, y la valida para cada cuenta.

    La comparten ``cargar_demo --pedir-contrasenas`` y ``restablecer_demo``.
    Exige una terminal interactiva, la confirmación de cada contraseña, que
    cada grupo tenga una distinta y que cumpla la política de cada cuenta del
    grupo (largo mínimo por rol incluido). Los grupos sin cuentas se omiten.
    Devuelve ``{rol: contraseña}``; nunca la escribe en ninguna parte.
    """
    if not es_terminal_interactiva():
        raise CommandError(
            "Las contraseñas necesitan una terminal interactiva: las escribe una persona y "
            "nunca llegan por un archivo ni por una tubería."
        )
    claves: dict[str, str] = {}
    for rol, grupo in GRUPOS_DE_CONTRASENA:
        usuarios = usuarios_por_rol.get(rol) or []
        if not usuarios:
            continue
        for _ in range(INTENTOS_POR_CONTRASENA):
            clave = pedir_en_secreto(f"Contraseña para las cuentas de {grupo}: ")
            if clave != pedir_en_secreto("Repítela: "):
                errores.write("Las contraseñas no coinciden. Inténtalo de nuevo.")
                continue
            if clave in claves.values():
                errores.write("Usa una contraseña distinta para cada grupo.")
                continue
            try:
                for usuario in usuarios:
                    validate_password(clave, usuario)
            except ValidationError as error:
                # Los mensajes de la política nunca incluyen la contraseña.
                errores.write(" ".join(error.messages))
                continue
            claves[rol] = clave
            break
        else:
            raise CommandError(
                f"No se ingresó una contraseña válida para las cuentas de {grupo}. {si_falla}"
            )
    return claves


def nueva_contrasena(usuario: Usuario) -> str:
    """Una contraseña temporal aleatoria que cumple la política del rol del usuario."""
    for grupos in range(GRUPOS, MAXIMO_GRUPOS + 1):
        clave = "-".join(
            "".join(secrets.choice(ALFABETO) for _ in range(LARGO_GRUPO)) for _ in range(grupos)
        )
        try:
            validate_password(clave, usuario)
        except ValidationError:
            continue
        return clave
    raise CommandError("No se pudo generar una contraseña temporal que cumpla la política.")


class Command(BaseCommand):
    help = (
        "Carga datos ficticios de demostración. Sin opciones, solo con la configuración de "
        "desarrollo; con --pedir-contrasenas, también en producción."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--pedir-contrasenas",
            action="store_true",
            help=(
                "Pide en la terminal, sin mostrarlas, una contraseña por grupo (administración, "
                "docentes y alumnos) en vez de generarlas y mostrarlas. Obligatoria en producción."
            ),
        )

    def handle(self, *args, pedir_contrasenas: bool = False, **opciones):
        modulo = settings.SETTINGS_MODULE
        if pedir_contrasenas:
            if modulo not in CONFIGURACIONES_CON_CONTRASENAS_ESCRITAS:
                raise CommandError(
                    "cargar_demo --pedir-contrasenas solo funciona con la configuración de "
                    "desarrollo o de producción "
                    f"({', '.join(CONFIGURACIONES_CON_CONTRASENAS_ESCRITAS)})."
                )
        elif modulo != CONFIGURACION_DE_DESARROLLO:
            raise CommandError(
                "cargar_demo solo funciona con la configuración de desarrollo "
                f"({CONFIGURACION_DE_DESARROLLO}). En producción usa --pedir-contrasenas: "
                "las contraseñas se escriben en la terminal y nunca se muestran."
            )
        dominio = settings.DOMINIO_INSTITUCIONAL
        if Usuario.objects.filter(correo=f"admin.demo@{dominio}").exists():
            raise CommandError(
                "Los datos de demostración ya están cargados. Las contraseñas no se pueden "
                "volver a mostrar ni a pedir."
            )
        # Las contraseñas se piden antes de abrir la transacción: la base no
        # queda esperando a que alguien escriba.
        claves = self._pedir_contrasenas(dominio) if pedir_contrasenas else None

        # Solo el nombre del proveedor: nunca la llave ni la región.
        self.stdout.write(f"Proveedor de voz: {settings.PROVEEDOR_VOZ}")
        try:
            with transaction.atomic():
                cuentas, evaluacion = self._cargar(dominio, claves)
        except ErrorDeVoz:
            raise CommandError(
                "No se pudieron generar los audios con el proveedor de voz configurado. "
                "No se cargó nada; revisa la configuración de voz e inténtalo de nuevo."
            ) from None

        self._mostrar(cuentas, evaluacion, mostrar_claves=claves is None)

    # --- Contraseñas escritas por la persona ------------------------------------------

    def _pedir_contrasenas(self, dominio: str) -> dict[str, str]:
        """Pide una contraseña por grupo para las cuentas que se van a crear."""
        usuarios_por_rol = {
            rol: [
                usuario_sin_guardar(dominio, correo, nombres, rol_cuenta)
                for correo, nombres, rol_cuenta in PERSONAL + ALUMNADO
                if rol_cuenta == rol
            ]
            for rol, _ in GRUPOS_DE_CONTRASENA
        }
        return pedir_contrasenas_por_grupo(usuarios_por_rol, self.stderr, "No se cargó nada.")

    # --- Carga -----------------------------------------------------------------------

    def _cargar(
        self, dominio: str, claves: dict[str, str] | None = None
    ) -> tuple[list[tuple[Usuario, str]], Evaluacion]:
        ahora = timezone.now()
        cuentas: list[tuple[Usuario, str]] = []

        def crear(correo: str, nombres: str, rol: str, **campos) -> Usuario:
            usuario = usuario_sin_guardar(dominio, correo, nombres, rol)
            usuario.debe_cambiar_password = True
            for campo, valor in campos.items():
                setattr(usuario, campo, valor)
            clave = claves[rol] if claves else nueva_contrasena(usuario)
            usuario.set_password(clave)
            usuario.save()
            registrar(Accion.USUARIO_CREADO, objeto=usuario, detalle={**ORIGEN, "rol": rol})
            cuentas.append((usuario, clave))
            return usuario

        admin, docente, otro_docente = (crear(*cuenta) for cuenta in PERSONAL)

        curso = Curso.objects.create(nombre=CURSO, anio=timezone.localdate().year)
        CursoDocente.objects.create(curso=curso, docente=docente, asignatura="Ciencias")
        CursoDocente.objects.create(curso=curso, docente=otro_docente, asignatura="Historia")

        alumnos = []
        for cuenta in ALUMNADO:
            alumno = crear(
                *cuenta,
                consentimiento_verificado_en=ahora,
                consentimiento_verificado_por=admin,
            )
            registrar(Accion.CONSENTIMIENTO_REGISTRADO, actor=admin, objeto=alumno, detalle=ORIGEN)
            Matricula.objects.create(curso=curso, alumno=alumno)
            alumnos.append(alumno)

        evaluacion = Evaluacion.objects.create(
            curso=curso,
            creada_por=docente,
            inicio=ahora - timedelta(minutes=5),
            fin=ahora + timedelta(days=DIAS_ABIERTA),
            **EVALUACION,
        )
        for orden, (texto, segundos, alternativas) in enumerate(PREGUNTAS, start=1):
            pregunta = Pregunta.objects.create(
                evaluacion=evaluacion, orden=orden, texto=texto, tiempo_segundos=segundos
            )
            # La primera de la lista es la correcta; al alumno le llegan barajadas.
            for letra, alternativa in enumerate(alternativas, start=1):
                Alternativa.objects.create(
                    pregunta=pregunta, orden=letra, texto=alternativa, es_correcta=letra == 1
                )
        validar_para_publicar(evaluacion)

        # Los audios, como al publicar: cada pregunta con cada voz.
        for pregunta in evaluacion.preguntas.order_by("orden"):
            for voz in voces_disponibles():
                audio_de_pregunta(pregunta, voz)
        for voz in voces_disponibles():
            muestra_de_voz(voz)

        evaluacion.estado = EstadoEvaluacion.PUBLICADA
        evaluacion.publicada_en = ahora
        evaluacion.save(update_fields=["estado", "publicada_en"])
        registrar(Accion.EVALUACION_PUBLICADA, actor=docente, objeto=evaluacion, detalle=ORIGEN)

        # El último alumno rinde en modalidad normal; los demás, en NotIA. Sin motivo.
        for posicion, alumno in enumerate(alumnos, start=1):
            AsignacionPrueba.objects.create(
                evaluacion=evaluacion,
                alumno=alumno,
                modalidad=Modalidad.NORMAL if posicion == ALUMNOS else Modalidad.NOTIA,
                asignada_por=docente,
            )
        return cuentas, evaluacion

    # --- Salida ------------------------------------------------------------------------

    def _mostrar(
        self, cuentas: list[tuple[Usuario, str]], evaluacion: Evaluacion, *, mostrar_claves: bool
    ) -> None:
        roles = dict(Rol.choices)
        normal = AsignacionPrueba.objects.get(evaluacion=evaluacion, modalidad=Modalidad.NORMAL)
        ancho = max(len(usuario.correo) for usuario, _ in cuentas)

        self.stdout.write("")
        self.stdout.write(self.style.SUCCESS("Datos de demostración cargados."))
        self.stdout.write(
            f'Evaluación publicada: "{evaluacion.titulo}", {evaluacion.preguntas.count()} '
            f"preguntas, abierta hasta el "
            f"{timezone.localtime(evaluacion.fin):%d-%m-%Y %H:%M}."
        )
        self.stdout.write(f"Rinde en modalidad normal: {normal.alumno.correo}. El resto, en NotIA.")
        self.stdout.write("")
        if not mostrar_claves:
            # Las escribió la persona: aquí solo se listan las cuentas.
            self.stdout.write(
                "Cuentas creadas con las contraseñas que escribiste (no se muestran). "
                "Cada persona debe cambiarla al ingresar."
            )
            for usuario, _ in cuentas:
                rol = roles.get(usuario.rol, usuario.rol)
                self.stdout.write(f"  {usuario.correo.ljust(ancho)}  {rol}")
            self.stdout.write("")
            self.stdout.write("Docentes y administración activarán el 2FA en su primer ingreso.")
            return
        self.stdout.write(
            self.style.WARNING(
                "Contraseñas temporales. Se muestran solo esta vez y no quedan guardadas en "
                "ninguna parte: cópialas ahora. Cada persona debe cambiarla al ingresar."
            )
        )
        for usuario, clave in cuentas:
            rol = roles.get(usuario.rol, usuario.rol)
            self.stdout.write(f"  {usuario.correo.ljust(ancho)}  {rol:<14}  {clave}")
        self.stdout.write("")
        self.stdout.write("Docentes y administración activarán el 2FA en su primer ingreso.")
