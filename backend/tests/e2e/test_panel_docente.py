"""El ciclo del docente en un navegador real contra el backend real (PR 3.4 a 3.6).

Un docente entra con su segundo factor, asigna la modalidad normal a un
alumno, revisa la alerta de otro, le reabre una pregunta que no alcanzó a
responder, corrige la clave de esa pregunta, publica las notas y descarga la
planilla. Al final, el alumno entra y ve su nota.

Lo que hace el alumno entre medio (rendir y volver a la pregunta reabierta)
pasa por la misma API, sin navegador: lo que se prueba aquí son las
pantallas del docente. El fixture ``pagina`` revisa en cada paso que no haya
errores de CSP ni de JavaScript. Antes de ejecutarlas: ``cd frontend; npm run build``.
"""

import csv
import io
from datetime import timedelta
from decimal import Decimal

import pyotp
import pytest
from django.utils import timezone
from playwright.sync_api import Page, expect

from apps.academico.tests.ayudantes import rendir, terminar_sin_tiempo
from apps.cuentas.mfa import guardar_secreto
from apps.evaluaciones.models import AsignacionPrueba, Evaluacion, Modalidad
from apps.evaluaciones.tests.fabricas import (
    CLAVE,
    asignar,
    crear_alumno,
    crear_docente,
    crear_evaluacion,
    sesion_de,
)
from apps.integridad.models import EventoIntegridad, TipoEvento
from apps.rendicion.models import EstadoIntento, Intento
from apps.rendicion.tests.ayudantes import actual, responder
from apps.resultados.models import EstadoResultado, Resultado

pytestmark = pytest.mark.e2e

CORREO_DOCENTE = "docente.panel.demo@aulaconecta.cl"
CORREO_ALUMNA = "alumna.panel.demo@aulaconecta.cl"


def _preparar():
    """Docente con 2FA, una prueba de 3 preguntas y dos alumnos.

    La alumna Ana respondió bien la primera pregunta, salió de la pestaña y se
    quedó sin tiempo en las otras dos. Beto aún no empieza.
    """
    docente = crear_docente(correo=CORREO_DOCENTE, nombres="Daniela", apellidos="Docente")
    secreto = pyotp.random_base32()
    guardar_secreto(docente, secreto)
    docente.save(update_fields=["mfa_secreto_cifrado"])
    evaluacion = crear_evaluacion(
        docente=docente,
        preguntas=3,
        publicada=True,
        titulo="Prueba de ciencias",
        aleatorizar_preguntas=False,
        aleatorizar_alternativas=False,
    )
    ana = crear_alumno(correo=CORREO_ALUMNA, nombres="Ana", apellidos="Alumna")
    beto = crear_alumno(nombres="Beto", apellidos="Alumno")
    asignar(evaluacion, ana, Modalidad.NOTIA)
    asignar(evaluacion, beto, Modalidad.NOTIA)

    intento_id = rendir(evaluacion, ana, correctas=1, pasar_el_resto=True)
    EventoIntegridad.objects.create(
        intento_id=intento_id, tipo=TipoEvento.SALIO_DE_PESTANA, duracion_ms=8000
    )
    terminar_sin_tiempo(intento_id)
    return docente, pyotp.TOTP(secreto), evaluacion, ana, beto, intento_id


def _ingresar(pagina: Page, servidor: str, correo: str) -> None:
    pagina.goto(f"{servidor}/ingresar/")
    pagina.get_by_label("Correo institucional").fill(correo)
    pagina.get_by_label("Contraseña", exact=True).fill(CLAVE)
    pagina.get_by_role("button", name="Ingresar").click()


def _confirmar(pagina: Page, boton: str) -> None:
    dialogo = pagina.get_by_role("alertdialog")
    expect(dialogo).to_be_visible()
    dialogo.get_by_role("button", name=boton).click()


def test_ciclo_del_docente_hasta_que_el_alumno_ve_su_nota(pagina, servidor):
    _, totp, evaluacion, ana, beto, intento_id = _preparar()

    # 1. Entra con el segundo factor y llega a sus cursos.
    _ingresar(pagina, servidor, CORREO_DOCENTE)
    pagina.get_by_role("textbox", name="Código", exact=True).fill(totp.now())
    pagina.get_by_role("button", name="Verificar").click()
    pagina.wait_for_url(f"{servidor}/docente/")
    expect(pagina.get_by_role("heading", name="Prueba de ciencias")).to_be_visible()
    expect(pagina.get_by_text("1 alerta sin revisar")).to_be_visible()

    # 2. Asigna la modalidad normal a Beto (sin ningún campo de motivo).
    pagina.get_by_role("navigation", name="Acciones de Prueba de ciencias").get_by_role(
        "link", name="Modalidades"
    ).click()
    pagina.wait_for_url(f"{servidor}/docente/asignar/?e={evaluacion.id}")
    expect(pagina.get_by_label("Motivo")).to_have_count(0)
    fila_beto = pagina.locator("tr", has_text="Alumno, Beto")
    fila_beto.get_by_label("Normal (lee)").check()
    # Ana ya empezó: su modalidad no se puede cambiar.
    fila_ana = pagina.locator("tr", has_text="Alumna, Ana")
    expect(fila_ana.get_by_label("Normal (lee)")).to_be_disabled()
    pagina.get_by_role("button", name="Guardar 1 cambio").click()
    expect(pagina.get_by_text("Se guardó 1 cambio de modalidad.")).to_be_visible()
    assert AsignacionPrueba.objects.get(alumno=beto).modalidad == Modalidad.NORMAL

    # 3. Revisa la alerta de Ana.
    pagina.get_by_role("link", name="Alertas e intentos").click()
    fila_ana = pagina.locator("tr", has_text="Alumna, Ana")
    expect(fila_ana).to_contain_text("1 sin revisar")
    expect(fila_ana).to_contain_text("Salió de la pestaña (1)")
    fila_ana.get_by_role("link", name="Ver detalle").click()
    pagina.wait_for_url(f"{servidor}/docente/intento/?i={intento_id}")
    expect(pagina.get_by_text("Salió de la pestaña (0:08)")).to_be_visible()
    pagina.get_by_role("button", name="Marcar 1 alerta como revisada").click()
    expect(pagina.get_by_text("1 alerta marcada como revisada.")).to_be_visible()
    assert EventoIntegridad.objects.get(intento_id=intento_id).revisado

    # 4. Le reabre la pregunta 2, que no alcanzó a responder.
    expect(pagina.get_by_label("Reabrir la pregunta 1")).to_have_count(0)  # ya respondida
    pagina.get_by_label("Reabrir la pregunta 2").check()
    pagina.get_by_role("button", name="Reabrir 1 pregunta").click()
    pagina.get_by_role("button", name="Sí, reabrir").click()
    expect(pagina.get_by_text("Se reabrió 1 pregunta.", exact=False)).to_be_visible()
    assert Intento.objects.get(pk=intento_id).estado == EstadoIntento.EN_CURSO

    # Ana vuelve y responde la pregunta reabierta con la B (con su tiempo completo).
    alumna = sesion_de(ana)
    pregunta = actual(alumna, intento_id).json()["pregunta"]
    assert pregunta["restante_ms"] == 60_000
    responder(alumna, intento_id, pregunta["ref"], pregunta["alternativas"][1]["id"])
    assert Intento.objects.get(pk=intento_id).estado == EstadoIntento.FINALIZADO
    assert Resultado.objects.get(intento_id=intento_id).nota == Decimal("2.7")

    # 5. En los resultados, corrige la clave de la pregunta 2: la correcta era la B.
    pagina.get_by_role("link", name="Resultados y notas").click()
    pagina.wait_for_url(f"{servidor}/docente/resultados/?e={evaluacion.id}")
    fila_ana = pagina.locator("tr", has_text="Alumna, Ana")
    expect(fila_ana).to_contain_text("2,7")
    pagina.get_by_role("button", name="Marcar como correcta la B de la pregunta 2").click()
    _confirmar(pagina, "Sí, corregir")
    expect(pagina.get_by_text("La B es ahora la correcta", exact=False)).to_be_visible()
    expect(fila_ana).to_contain_text("4,5")

    # La planilla sale con la nota corregida.
    with pagina.expect_download() as descarga:
        pagina.get_by_role("button", name="Descargar planilla (CSV)").click()
    contenido = descarga.value.path().read_text(encoding="utf-8-sig")
    filas = list(csv.reader(io.StringIO(contenido), delimiter=";"))
    assert ["Alumna", "Ana", CORREO_ALUMNA] == filas[1][:3]
    assert filas[1][-1] == "4,5"

    # 6. Publica las notas.
    pagina.get_by_role("button", name="Publicar 1 nota").click()
    _confirmar(pagina, "Sí, publicar")
    expect(pagina.get_by_text("Se publicó 1 nota.")).to_be_visible()
    assert Resultado.objects.get(intento_id=intento_id).estado == EstadoResultado.PUBLICADO

    # 7. El alumno entra y ve su nota.
    pagina.get_by_role("button", name="Cerrar sesión").click()
    pagina.wait_for_url(f"{servidor}/ingresar/")
    _ingresar(pagina, servidor, CORREO_ALUMNA)
    pagina.wait_for_url(f"{servidor}/alumno/")
    pagina.get_by_role("link", name="Mis notas").click()
    pagina.wait_for_url(f"{servidor}/alumno/resultados/")
    nota = pagina.get_by_role("list", name="Notas publicadas").get_by_role("listitem")
    expect(nota).to_contain_text("Prueba de ciencias")
    expect(nota).to_contain_text("4,5")


def test_un_alumno_no_entra_al_panel_docente(pagina, servidor):
    alumno = crear_alumno(correo="alumno.curioso.demo@aulaconecta.cl", nombres="Curioso")
    assert alumno.pk
    _ingresar(pagina, servidor, "alumno.curioso.demo@aulaconecta.cl")
    pagina.wait_for_url(f"{servidor}/alumno/")
    # Si escribe la dirección a mano, la página lo devuelve a lo suyo y la API responde 403.
    pagina.goto(f"{servidor}/docente/")
    pagina.wait_for_url(f"{servidor}/alumno/")
    estado = pagina.evaluate(
        "fetch('/api/docente/cursos', {credentials: 'same-origin'}).then((r) => r.status)"
    )
    assert estado == 403


# --- Revisión de la prueba (AB#76) -------------------------------------------------


def test_el_docente_permite_la_revision_publica_y_el_alumno_la_ve(pagina, servidor):
    docente = crear_docente(correo=CORREO_DOCENTE, nombres="Daniela", apellidos="Docente")
    secreto = pyotp.random_base32()
    guardar_secreto(docente, secreto)
    docente.save(update_fields=["mfa_secreto_cifrado"])
    evaluacion = crear_evaluacion(
        docente=docente,
        preguntas=3,
        publicada=True,
        titulo="Prueba de ciencias",
        aleatorizar_preguntas=False,
        aleatorizar_alternativas=False,
    )
    ana = crear_alumno(correo=CORREO_ALUMNA, nombres="Ana", apellidos="Alumna")
    asignar(evaluacion, ana, Modalidad.NOTIA)
    # Ana acierta las dos primeras y marca la B (incorrecta) en la tercera.
    rendir(evaluacion, ana, correctas=2)
    # La ventana ya cerró para todos.
    Evaluacion.objects.filter(pk=evaluacion.pk).update(fin=timezone.now() - timedelta(minutes=1))
    textos = list(evaluacion.preguntas.order_by("orden").values_list("texto", flat=True))

    # 1. El docente entra con su segundo factor y abre los resultados.
    _ingresar(pagina, servidor, CORREO_DOCENTE)
    pagina.get_by_role("textbox", name="Código", exact=True).fill(pyotp.TOTP(secreto).now())
    pagina.get_by_role("button", name="Verificar").click()
    pagina.wait_for_url(f"{servidor}/docente/")
    pagina.goto(f"{servidor}/docente/resultados/?e={evaluacion.id}")

    # 2. La opción parte desactivada; la activa.
    opcion = pagina.get_by_label("Permitir que los alumnos revisen su prueba")
    expect(opcion).not_to_be_checked()
    opcion.check()
    expect(pagina.get_by_text("Los alumnos podrán revisar su prueba", exact=False)).to_be_visible()
    expect(opcion).to_be_checked()
    evaluacion.refresh_from_db()
    assert evaluacion.revision_permitida is True

    # 3. Publica las notas.
    pagina.get_by_role("button", name="Publicar 1 nota").click()
    _confirmar(pagina, "Sí, publicar")
    expect(pagina.get_by_text("Se publicó 1 nota.")).to_be_visible()

    # 4. Ana entra, ve el botón en Mis notas y abre su revisión.
    pagina.get_by_role("button", name="Cerrar sesión").click()
    pagina.wait_for_url(f"{servidor}/ingresar/")
    _ingresar(pagina, servidor, CORREO_ALUMNA)
    pagina.wait_for_url(f"{servidor}/alumno/")
    pagina.get_by_role("link", name="Mis notas").click()
    pagina.wait_for_url(f"{servidor}/alumno/resultados/")
    pagina.get_by_role("link", name="Ver revisión de Prueba de ciencias").click()
    pagina.wait_for_url(f"{servidor}/alumno/revision/?e={evaluacion.id}")

    preguntas = pagina.get_by_role("list", name="Tus respuestas").locator(":scope > li")
    expect(preguntas).to_have_count(3)
    # El texto de cada pregunta, ahora que la prueba terminó.
    for numero, texto in enumerate(textos):
        expect(preguntas.nth(numero)).to_contain_text(texto)
    # Bien o mal, con palabras.
    expect(preguntas.nth(0)).to_contain_text("Correcta")
    expect(preguntas.nth(0)).to_contain_text("1 de 1 punto")
    tercera = preguntas.nth(2)
    expect(tercera.locator(".insignia")).to_have_text("Incorrecta")
    expect(tercera).to_contain_text("0 de 1 punto")
    marcada = tercera.get_by_role("listitem").filter(has_text="Tu respuesta")
    expect(marcada).to_contain_text("Opción 2 de la pregunta 3")
    correcta = tercera.get_by_role("listitem").filter(has_text="Opción 1 de la pregunta 3")
    expect(correcta).to_contain_text("Correcta")
