"""Datos sintéticos para la prueba de carga local (PR 5.3).

    DJANGO_SETTINGS_MODULE=tests.carga.ajustes python -m tests.carga.preparar_datos

Lo ejecuta ``tests/carga/compose.yml`` dentro del contenedor de la
aplicación, con el rol ``notia_app`` y después de las migraciones. Crea, con
datos ficticios y evidentes:

- un administrador y un docente (sin contraseña utilizable: no inician sesión);
- un curso con ``CARGA_ALUMNOS`` alumnos (400 por omisión),
  ``alumno.carga001@aulaconecta.cl`` en adelante, con el consentimiento
  registrado y sin contraseña temporal pendiente;
- ``CARGA_EVALUACIONES`` evaluaciones publicadas de ``CARGA_PREGUNTAS``
  preguntas, asignadas a todos en modalidad NotIA, con sus audios generados
  por el proveedor ``prueba``.

La contraseña de los alumnos llega en ``CARGA_CONTRASENA_ALUMNOS``: la genera
al azar ``ejecutar_carga.ps1`` para cada ejecución, vive solo en la memoria de
esa terminal y de los contenedores, y nunca se escribe ni se muestra. Todos
los alumnos comparten el mismo hash Argon2id (se calcula una vez, no 400).

Solo funciona con ``tests.carga.ajustes``. Si los datos ya existen, no hace nada.
"""

import os
import sys
from datetime import timedelta

import django

CONFIGURACION_DE_CARGA = "tests.carga.ajustes"
PREFIJO = "alumno.carga"
CURSO = "Curso de carga"


def _entero(nombre: str, defecto: int, minimo: int, maximo: int) -> int:
    valor = int(os.environ.get(nombre, defecto))
    if not minimo <= valor <= maximo:
        raise SystemExit(f"{nombre} debe estar entre {minimo} y {maximo}.")
    return valor


def preparar() -> str:
    from django.conf import settings
    from django.contrib.auth.hashers import make_password
    from django.contrib.auth.password_validation import validate_password
    from django.db import transaction
    from django.utils import timezone

    from apps.academico.models import Curso, CursoDocente, Matricula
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
    from apps.voz.proveedores import voces_disponibles
    from apps.voz.servicios import audio_de_pregunta

    if settings.SETTINGS_MODULE != CONFIGURACION_DE_CARGA:
        raise SystemExit(f"preparar_datos solo funciona con {CONFIGURACION_DE_CARGA}.")
    if settings.PROVEEDOR_VOZ != "prueba":
        raise SystemExit("La prueba de carga usa PROVEEDOR_VOZ=prueba (sin Azure AI Speech).")

    alumnos = _entero("CARGA_ALUMNOS", 400, 1, 2000)
    evaluaciones = _entero("CARGA_EVALUACIONES", 2, 1, 10)
    preguntas = _entero("CARGA_PREGUNTAS", 10, 1, 40)
    segundos = _entero("CARGA_SEGUNDOS_POR_PREGUNTA", 30, 10, 300)
    clave = os.environ.get("CARGA_CONTRASENA_ALUMNOS", "")
    if not clave:
        raise SystemExit("Falta CARGA_CONTRASENA_ALUMNOS.")

    dominio = settings.DOMINIO_INSTITUCIONAL
    if Usuario.objects.filter(correo=f"{PREFIJO}001@{dominio}").exists():
        return "Los datos de carga ya existen; no se cambió nada."

    ahora = timezone.now()
    with transaction.atomic():
        admin = Usuario(
            correo=f"admin.carga@{dominio}", nombres="Admin", apellidos="Carga", rol=Rol.ADMIN
        )
        admin.set_unusable_password()
        admin.save()
        docente = Usuario(
            correo=f"docente.carga@{dominio}",
            nombres="Docente",
            apellidos="Carga",
            rol=Rol.DOCENTE,
        )
        docente.set_unusable_password()
        docente.save()

        modelo = Usuario(correo=f"{PREFIJO}001@{dominio}", nombres="Estudiante", rol=Rol.ALUMNO)
        # La misma política que cualquier alumno (largo, comunes, parecida al correo).
        validate_password(clave, modelo)
        hash_comun = make_password(clave)
        cuentas = Usuario.objects.bulk_create(
            Usuario(
                correo=f"{PREFIJO}{numero:03d}@{dominio}",
                nombres=f"Estudiante {numero:03d}",
                apellidos="Carga",
                rol=Rol.ALUMNO,
                password=hash_comun,
                debe_cambiar_password=False,
                consentimiento_verificado_en=ahora,
                consentimiento_verificado_por=admin,
            )
            for numero in range(1, alumnos + 1)
        )

        curso = Curso.objects.create(nombre=CURSO, anio=timezone.localdate().year)
        CursoDocente.objects.create(curso=curso, docente=docente, asignatura="Ciencias")
        Matricula.objects.bulk_create(Matricula(curso=curso, alumno=a) for a in cuentas)

        for numero_evaluacion in range(1, evaluaciones + 1):
            evaluacion = Evaluacion.objects.create(
                curso=curso,
                creada_por=docente,
                titulo=f"Prueba de carga {numero_evaluacion}",
                asignatura="Ciencias",
                instrucciones="Evaluación sintética para la prueba de carga.",
                inicio=ahora - timedelta(minutes=5),
                fin=ahora + timedelta(days=1),
            )
            for orden in range(1, preguntas + 1):
                pregunta = Pregunta.objects.create(
                    evaluacion=evaluacion,
                    orden=orden,
                    texto=f"Pregunta sintética {orden} de la prueba de carga {numero_evaluacion}.",
                    tiempo_segundos=segundos,
                )
                Alternativa.objects.bulk_create(
                    Alternativa(
                        pregunta=pregunta,
                        orden=letra,
                        texto=f"Alternativa {letra}",
                        es_correcta=letra == 1,
                    )
                    for letra in range(1, 5)
                )
            validar_para_publicar(evaluacion)
            for pregunta in evaluacion.preguntas.all():
                for voz in voces_disponibles():
                    audio_de_pregunta(pregunta, voz)
            evaluacion.estado = EstadoEvaluacion.PUBLICADA
            evaluacion.publicada_en = ahora
            evaluacion.save(update_fields=["estado", "publicada_en"])
            AsignacionPrueba.objects.bulk_create(
                AsignacionPrueba(
                    evaluacion=evaluacion,
                    alumno=alumno,
                    modalidad=Modalidad.NOTIA,
                    asignada_por=docente,
                )
                for alumno in cuentas
            )
    return (
        f"Datos de carga listos: {alumnos} alumnos, {evaluaciones} evaluaciones de "
        f"{preguntas} preguntas de {segundos} s (la contraseña no se muestra)."
    )


if __name__ == "__main__":
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", CONFIGURACION_DE_CARGA)
    django.setup()
    sys.stdout.write(preparar() + "\n")
