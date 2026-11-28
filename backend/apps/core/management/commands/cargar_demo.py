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

Solo funciona con la configuración de desarrollo (``config.settings.dev``).
El comando no lee ni muestra ``backend/.env``: el proveedor de voz y su llave
los toma de la configuración ya cargada, y de ella solo muestra el nombre del
proveedor. Si los datos ya existen, no hace nada: no hay forma de volver a
mostrar una contraseña.
"""

import secrets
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

# Sin letras ni números que se confundan al copiarlos (l, 1, I, O, 0).
ALFABETO = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"
LARGO_GRUPO = 5
GRUPOS = 3
MAXIMO_GRUPOS = 8

ALUMNOS = 10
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
    help = "Carga datos ficticios de demostración (solo con la configuración de desarrollo)."

    def handle(self, *args, **opciones):
        if settings.SETTINGS_MODULE != CONFIGURACION_DE_DESARROLLO:
            raise CommandError(
                "cargar_demo solo funciona con la configuración de desarrollo "
                f"({CONFIGURACION_DE_DESARROLLO})."
            )
        dominio = settings.DOMINIO_INSTITUCIONAL
        if Usuario.objects.filter(correo=f"admin.demo@{dominio}").exists():
            raise CommandError(
                "Los datos de demostración ya están cargados. Las contraseñas temporales se "
                "mostraron cuando se cargaron y no se pueden volver a mostrar."
            )

        # Solo el nombre del proveedor: nunca la llave ni la región.
        self.stdout.write(f"Proveedor de voz: {settings.PROVEEDOR_VOZ}")
        try:
            with transaction.atomic():
                cuentas, evaluacion = self._cargar(dominio)
        except ErrorDeVoz:
            raise CommandError(
                "No se pudieron generar los audios con el proveedor de voz configurado. "
                "No se cargó nada; revisa la configuración de voz e inténtalo de nuevo."
            ) from None

        self._mostrar(cuentas, evaluacion)

    # --- Carga -----------------------------------------------------------------------

    def _cargar(self, dominio: str) -> tuple[list[tuple[Usuario, str]], Evaluacion]:
        ahora = timezone.now()
        cuentas: list[tuple[Usuario, str]] = []

        def crear(correo: str, nombres: str, rol: str, **campos) -> Usuario:
            usuario = Usuario(
                correo=f"{correo}@{dominio}",
                nombres=nombres,
                apellidos="Demo",
                rol=rol,
                debe_cambiar_password=True,
                **campos,
            )
            clave = nueva_contrasena(usuario)
            usuario.set_password(clave)
            usuario.save()
            registrar(Accion.USUARIO_CREADO, objeto=usuario, detalle={**ORIGEN, "rol": rol})
            cuentas.append((usuario, clave))
            return usuario

        admin = crear("admin.demo", "Administración", Rol.ADMIN)
        docente = crear("docente1.demo", "Docente Uno", Rol.DOCENTE)
        otro_docente = crear("docente2.demo", "Docente Dos", Rol.DOCENTE)

        curso = Curso.objects.create(nombre=CURSO, anio=timezone.localdate().year)
        CursoDocente.objects.create(curso=curso, docente=docente, asignatura="Ciencias")
        CursoDocente.objects.create(curso=curso, docente=otro_docente, asignatura="Historia")

        alumnos = []
        for numero in range(1, ALUMNOS + 1):
            alumno = crear(
                f"alumno{numero:02d}.demo",
                f"Estudiante {numero:02d}",
                Rol.ALUMNO,
                consentimiento_verificado_en=ahora,
                consentimiento_verificado_por=admin,
            )
            registrar(
                Accion.CONSENTIMIENTO_REGISTRADO, actor=admin, objeto=alumno, detalle=ORIGEN
            )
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

    def _mostrar(self, cuentas: list[tuple[Usuario, str]], evaluacion: Evaluacion) -> None:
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
