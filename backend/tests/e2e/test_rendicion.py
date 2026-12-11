"""Rendir una prueba en un navegador real contra el backend real (PR 2.6).

Recorre CU-05 a CU-08 de principio a fin: un alumno rinde en NotIA (elige la
voz, escucha, pasa, vuelve con el tiempo que le quedaba, responde y termina)
y otro en modalidad normal. En cada pantalla de la prueba se comprueba:

- que el texto de ninguna pregunta NotIA está en el DOM, ni visible ni oculto,
  y tampoco en ninguna respuesta que la página recibió de la API;
- que está la marca de agua con el nombre del alumno, sin bloquear los clics;
- que no hay errores de CSP ni de JavaScript (lo revisa el fixture ``pagina``).

Los audios son los del proveedor de prueba (silencio), generados como al
publicar. Antes de ejecutarlas: ``cd frontend; npm run build``.
"""

import re
from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone
from playwright.sync_api import Page, expect

from apps.evaluaciones.models import Modalidad
from apps.evaluaciones.tests.fabricas import CLAVE, asignar, crear_alumno, crear_evaluacion
from apps.integridad.models import EventoIntegridad, SolicitudAlumno, TipoEvento, TipoSolicitud
from apps.rendicion.models import EstadoIntento, EstadoRespuesta, Intento, Respuesta
from apps.resultados.models import EstadoResultado, Resultado
from apps.voz.proveedores import voces_disponibles
from apps.voz.servicios import audio_de_pregunta

pytestmark = pytest.mark.e2e

CORREO_NOTIA = "alumna.notia.demo@aulaconecta.cl"
CORREO_NORMAL = "alumno.normal.demo@aulaconecta.cl"
PATRON_TIEMPO = re.compile(r"^(\d+):(\d{2})$")


# --- Preparación ---------------------------------------------------------------


def _prueba(*, preguntas: int = 3, tiempo: int = 60):
    """Evaluación publicada, sin barajar, con los audios de todas las voces."""
    evaluacion = crear_evaluacion(
        preguntas=preguntas,
        publicada=True,
        titulo="Prueba de ciencias",
        instrucciones="Lee con calma.",
        aleatorizar_preguntas=False,
        aleatorizar_alternativas=False,
    )
    evaluacion.preguntas.update(tiempo_segundos=tiempo)
    for pregunta in evaluacion.preguntas.all():
        for voz in voces_disponibles():
            audio_de_pregunta(pregunta, voz)
    return evaluacion


def _alumno(evaluacion, correo: str, modalidad: str, nombres: str):
    alumno = crear_alumno(correo=correo, nombres=nombres, apellidos="Demo")
    asignar(evaluacion, alumno, modalidad)
    return alumno


def _textos_de(evaluacion) -> list[str]:
    return list(evaluacion.preguntas.order_by("orden").values_list("texto", flat=True))


def _ingresar(pagina: Page, servidor: str, correo: str) -> None:
    pagina.goto(f"{servidor}/ingresar/")
    pagina.get_by_label("Correo institucional").fill(correo)
    pagina.get_by_label("Contraseña", exact=True).fill(CLAVE)
    pagina.get_by_role("button", name="Ingresar").click()
    pagina.wait_for_url(f"{servidor}/alumno/")


def _empezar(pagina: Page, voz: str | None = None, *, desde_la_lista: bool = True) -> str:
    """Desde la lista de pruebas (o desde Preparar) hasta la primera pregunta.

    Devuelve el id del intento.
    """
    if desde_la_lista:
        pagina.get_by_role("link", name="Preparar Prueba de ciencias").click()
    if voz:
        pagina.get_by_role("radio", name=voz).check()
    pagina.get_by_role("button", name="Empezar la prueba").click()
    pagina.wait_for_url(re.compile(r"/alumno/prueba/\?i="))
    intento = pagina.url.split("?i=")[1]
    pagina.get_by_role("button", name="Entrar a la prueba").click()
    expect(pagina.get_by_role("heading", name=re.compile(r"^Pregunta 1 de"))).to_be_visible()
    return intento


def _respuestas_de_la_api(pagina: Page) -> list[str]:
    """Guarda el cuerpo de cada respuesta JSON de la API que recibe la página."""
    cuerpos: list[str] = []

    def guardar(respuesta):
        if "/api/" in respuesta.url and "json" in respuesta.headers.get("content-type", ""):
            cuerpos.append(respuesta.text())

    pagina.on("response", guardar)
    return cuerpos


# --- Comprobaciones ------------------------------------------------------------


def _sin_texto_de_preguntas(pagina: Page, textos: list[str]) -> None:
    """Ningún texto de pregunta en el DOM: ni visible, ni oculto, ni en un atributo."""
    html = pagina.content()
    visible = pagina.locator("body").inner_text()
    for texto in textos:
        assert texto not in html, "El texto de una pregunta NotIA llegó al DOM."
        assert texto not in visible
    assert "es_correcta" not in html


def _con_marca_de_agua(pagina: Page, nombre: str) -> None:
    marca = pagina.locator("[data-marca-de-agua]")
    expect(marca).to_have_count(1)
    expect(marca.locator("text").first).to_contain_text(nombre)
    # Sin el punto medio como separador (AB#75): "Nombre Apellido, 10:32".
    assert "·" not in (marca.locator("text").first.text_content() or "")
    assert marca.evaluate("e => getComputedStyle(e).pointerEvents") == "none"
    assert marca.evaluate("e => getComputedStyle(e).position") == "fixed"
    # Cubre toda la ventana.
    caja = marca.bounding_box()
    ventana = pagina.viewport_size
    assert caja and ventana
    assert caja["width"] >= ventana["width"] and caja["height"] >= ventana["height"]


def _segundos_en_pantalla(pagina: Page) -> int:
    texto = pagina.get_by_role("timer").inner_text().strip()
    coincidencia = PATRON_TIEMPO.match(texto)
    assert coincidencia, texto
    return int(coincidencia.group(1)) * 60 + int(coincidencia.group(2))


def _esperar(condicion, pagina: Page, *, intentos: int = 40) -> None:
    """Espera a que algo se cumpla en la base (el servidor responde en otro hilo)."""
    for _ in range(intentos):
        if condicion():
            return
        pagina.wait_for_timeout(250)
    assert condicion()


# --- Preparar -----------------------------------------------------------------------


def test_preparar_elegir_voz_escuchar_muestra_y_avisar(pagina, servidor):
    evaluacion = _prueba()
    alumna = _alumno(evaluacion, CORREO_NOTIA, Modalidad.NOTIA, "Alumna")
    _ingresar(pagina, servidor, CORREO_NOTIA)

    expect(pagina.get_by_role("heading", name="Prueba de ciencias")).to_be_visible()
    expect(pagina.get_by_text("Disponible")).to_be_visible()
    pagina.get_by_role("link", name="Preparar Prueba de ciencias").click()
    pagina.wait_for_url(f"{servidor}/alumno/preparar/?e={evaluacion.id}")
    expect(pagina.get_by_text("Lee con calma.")).to_be_visible()

    # Sin voz elegida no se puede empezar.
    pagina.get_by_role("button", name="Empezar la prueba").click()
    expect(pagina.get_by_role("alert").filter(has_text="Elige la voz")).to_be_visible()

    # La muestra suena (las ondas se mueven y el botón cambia a Detener).
    pagina.get_by_role("button", name="Escuchar muestra de Catalina").click()
    expect(pagina.get_by_role("button", name="Detener de Catalina")).to_be_visible()
    pagina.get_by_role("radio", name="Catalina").check()

    # Avisos al docente: un tipo fijo, sin texto.
    pagina.get_by_role("button", name="Ninguna voz me acomoda").click()
    expect(pagina.get_by_role("status").filter(has_text="Le avisamos a tu docente")).to_be_visible()
    expect(
        pagina.get_by_role("button", name="Ninguna voz me acomoda: aviso enviado")
    ).to_be_disabled()
    assert SolicitudAlumno.objects.filter(
        alumno=alumna, evaluacion=evaluacion, tipo=TipoSolicitud.NINGUNA_VOZ_SIRVE
    ).exists()

    pagina.get_by_role("button", name="Empezar la prueba").click()
    pagina.wait_for_url(re.compile(r"/alumno/prueba/\?i="))
    alumna.refresh_from_db()
    assert alumna.voz_preferida == "es-CL-CatalinaNeural"
    # Empezar crea el intento, pero el tiempo no corre hasta entrar.
    assert not Respuesta.objects.filter(estado=EstadoRespuesta.EN_CURSO).exists()

    # De vuelta en la lista, la prueba aparece en curso.
    pagina.goto(f"{servidor}/alumno/")
    expect(pagina.get_by_role("link", name="Continuar Prueba de ciencias")).to_be_visible()


# --- Rendir en NotIA (CU-05) ------------------------------------------------------


def test_un_alumno_rinde_en_notia_de_principio_a_fin(pagina, servidor):
    evaluacion = _prueba(preguntas=3, tiempo=60)
    textos = _textos_de(evaluacion)
    _alumno(evaluacion, CORREO_NOTIA, Modalidad.NOTIA, "Alumna")
    api = _respuestas_de_la_api(pagina)
    _ingresar(pagina, servidor, CORREO_NOTIA)
    intento_id = _empezar(pagina, voz="Lorenzo")
    primera, segunda, tercera = Respuesta.objects.filter(intento_id=intento_id).order_by(
        "orden_presentacion"
    )

    # Pregunta 1: suena sola al presentarse; se escucha de nuevo y se pasa.
    expect(pagina.get_by_role("timer")).to_be_visible()
    _con_marca_de_agua(pagina, "Alumna Demo")
    _sin_texto_de_preguntas(pagina, textos)
    escuchar = pagina.get_by_role("button", name="Escuchar de nuevo")
    expect(escuchar).to_be_enabled()
    escuchar.click()
    _esperar(lambda: Respuesta.objects.get(pk=primera.pk).repeticiones_audio == 1, pagina)
    pagina.wait_for_timeout(1_500)
    pagina.get_by_role("button", name="Pasar").click()

    # Pregunta 2: se elige con el teclado (C) y se confirma con Enter.
    expect(pagina.get_by_role("heading", name="Pregunta 2 de 3")).to_be_visible()
    _sin_texto_de_preguntas(pagina, textos)
    primera.refresh_from_db()
    assert primera.estado == EstadoRespuesta.PASADA
    assert primera.segundos_usados >= 1
    pagina.keyboard.press("c")
    expect(pagina.get_by_role("radio", name="C. Opción 3 de la pregunta 2")).to_be_checked()
    pagina.keyboard.press("Enter")

    # Pregunta 3: se elige con el mouse, a través de la marca de agua, y se responde.
    expect(pagina.get_by_role("heading", name="Pregunta 3 de 3")).to_be_visible()
    _sin_texto_de_preguntas(pagina, textos)
    segunda.refresh_from_db()
    assert segunda.estado == EstadoRespuesta.RESPONDIDA
    assert segunda.alternativa.texto == "Opción 3 de la pregunta 2"
    pagina.get_by_text("Opción 1 de la pregunta 3").click()
    pagina.get_by_role("button", name="Responder").click()

    # Vuelve la pregunta pasada, con el tiempo que le quedaba.
    expect(pagina.get_by_role("heading", name="Pregunta 1 de 3")).to_be_visible()
    expect(pagina.get_by_text("Pregunta que pasaste")).to_be_visible()
    primera.refresh_from_db()
    quedaban = 60 - float(primera.segundos_usados)
    en_pantalla = _segundos_en_pantalla(pagina)
    assert en_pantalla < 60
    assert abs(en_pantalla - quedaban) <= 2
    _sin_texto_de_preguntas(pagina, textos)

    # Cambiar la voz no reinicia el tiempo: el audio se vuelve a pedir con la otra.
    pagina.get_by_label("Voz").select_option(label="Catalina")
    _esperar(lambda: Intento.objects.get(pk=intento_id).voz == "es-CL-CatalinaNeural", pagina)
    assert _segundos_en_pantalla(pagina) <= en_pantalla

    pagina.keyboard.press("2")
    pagina.get_by_role("button", name="Responder").click()

    # Fin: el resumen, sin nota (se ve cuando el docente la publica).
    pagina.wait_for_url(f"{servidor}/alumno/fin/?i={intento_id}")
    expect(pagina.get_by_role("heading", name="Terminaste la prueba")).to_be_visible()
    expect(pagina.get_by_text(re.compile(r"Respondiste\s*3\s*de\s*3\s*preguntas"))).to_be_visible()
    _sin_texto_de_preguntas(pagina, textos)
    intento = Intento.objects.get(pk=intento_id)
    assert intento.estado == EstadoIntento.FINALIZADO
    assert Resultado.objects.get(intento=intento).estado == EstadoResultado.CALCULADO
    tercera.refresh_from_db()
    assert tercera.estado == EstadoRespuesta.RESPONDIDA

    # Ninguna respuesta de la API trajo el texto de una pregunta ni la correcta.
    assert api, "La página no recibió respuestas de la API."
    for cuerpo in api:
        assert "es_correcta" not in cuerpo
        for texto in textos:
            assert texto not in cuerpo

    # En la lista queda terminada, con su resumen.
    pagina.get_by_role("link", name="Volver a mis pruebas").click()
    expect(pagina.get_by_text("Terminada")).to_be_visible()
    expect(pagina.get_by_role("link", name="Ver resumen de Prueba de ciencias")).to_be_visible()


def test_el_tiempo_agotado_lo_decide_el_servidor(pagina, servidor):
    evaluacion = _prueba(preguntas=2, tiempo=10)
    _alumno(evaluacion, CORREO_NOTIA, Modalidad.NOTIA, "Alumna")
    _ingresar(pagina, servidor, CORREO_NOTIA)
    intento_id = _empezar(pagina, voz="Catalina")

    assert _segundos_en_pantalla(pagina) in (9, 10)
    # En los últimos segundos aparece el texto, no solo el color.
    expect(pagina.get_by_text("Últimos segundos")).to_be_visible(timeout=12_000)
    # Al llegar a cero, el servidor la cierra y presenta la siguiente, sin clics.
    expect(pagina.get_by_role("heading", name="Pregunta 2 de 2")).to_be_visible(timeout=8_000)
    primera = Respuesta.objects.get(intento_id=intento_id, orden_presentacion=1)
    assert primera.estado == EstadoRespuesta.SIN_TIEMPO
    assert primera.alternativa_id is None


# --- Rendir en modalidad normal (CU-06) ------------------------------------------


def test_un_alumno_rinde_en_modalidad_normal_y_vuelve_tras_recargar(pagina, servidor):
    evaluacion = _prueba(preguntas=2, tiempo=60)
    primera_pregunta, segunda_pregunta = _textos_de(evaluacion)
    _alumno(evaluacion, CORREO_NORMAL, Modalidad.NORMAL, "Alumno")
    _ingresar(pagina, servidor, CORREO_NORMAL)

    expect(pagina.get_by_text("Lees las preguntas en pantalla")).to_be_visible()
    pagina.get_by_role("link", name="Preparar Prueba de ciencias").click()
    # Sin voces ni aviso de voz: solo el de modalidad.
    expect(pagina.get_by_role("button", name="Necesito otra modalidad")).to_be_visible()
    expect(pagina.get_by_role("radio")).to_have_count(0)
    expect(pagina.get_by_role("button", name="Ninguna voz me acomoda")).to_have_count(0)
    intento_id = _empezar(pagina, desde_la_lista=False)

    # La pregunta está escrita y no hay audio.
    expect(pagina.get_by_text(primera_pregunta)).to_be_visible()
    expect(pagina.get_by_role("button", name=re.compile("Escuchar"))).to_have_count(0)
    _con_marca_de_agua(pagina, "Alumno Demo")
    pagina.keyboard.press("1")
    pagina.keyboard.press("Enter")
    expect(pagina.get_by_text(segunda_pregunta)).to_be_visible()

    # Se cierra la página y se vuelve: sigue en la pregunta que corresponde.
    pagina.reload()
    pagina.get_by_role("button", name="Entrar a la prueba").click()
    expect(pagina.get_by_role("heading", name="Pregunta 2 de 2")).to_be_visible()
    expect(pagina.get_by_text(segunda_pregunta)).to_be_visible()
    _con_marca_de_agua(pagina, "Alumno Demo")

    pagina.get_by_text("Opción 4 de la pregunta 2").click()
    pagina.get_by_role("button", name="Responder").click()
    pagina.wait_for_url(f"{servidor}/alumno/fin/?i={intento_id}")
    expect(pagina.get_by_text(re.compile(r"Respondiste\s*2\s*de\s*2\s*preguntas"))).to_be_visible()
    assert Intento.objects.get(pk=intento_id).estado == EstadoIntento.FINALIZADO


# --- Integridad --------------------------------------------------------------------


def test_los_eventos_de_integridad_llegan_al_servidor_con_csrf(pagina, servidor):
    evaluacion = _prueba()
    _alumno(evaluacion, CORREO_NOTIA, Modalidad.NOTIA, "Alumna")
    envios = []
    pagina.on(
        "request",
        lambda peticion: envios.append(peticion) if peticion.url.endswith("/eventos") else None,
    )
    _ingresar(pagina, servidor, CORREO_NOTIA)
    intento_id = _empezar(pagina, voz="Catalina")

    # Copiar y el menú contextual se bloquean y quedan registrados.
    bloqueados = pagina.evaluate(
        """() => ['copy', 'contextmenu'].map((tipo) => {
            const evento = new Event(tipo, { cancelable: true, bubbles: true });
            document.body.dispatchEvent(evento);
            return evento.defaultPrevented;
        })"""
    )
    assert bloqueados == [True, True]
    # Al ocultarse la pestaña, lo pendiente sale de inmediato (fetch con keepalive).
    pagina.evaluate(
        """() => {
            Object.defineProperty(document, 'visibilityState', {
                value: 'hidden', configurable: true,
            });
            document.dispatchEvent(new Event('visibilitychange'));
        }"""
    )
    _esperar(lambda: EventoIntegridad.objects.filter(intento_id=intento_id).count() >= 3, pagina)
    tipos = set(
        EventoIntegridad.objects.filter(intento_id=intento_id).values_list("tipo", flat=True)
    )
    assert {
        TipoEvento.INTENTO_COPIAR,
        TipoEvento.CLIC_DERECHO,
        TipoEvento.SALIO_DE_PESTANA,
    } <= tipos
    # La pregunta asociada la pone el servidor: la que estaba en curso.
    evento = EventoIntegridad.objects.filter(intento_id=intento_id).first()
    assert evento.respuesta.orden_presentacion == 1
    # Cada envío lleva la cabecera CSRF (sendBeacon no podría).
    assert envios
    for peticion in envios:
        assert peticion.method == "POST"
        assert peticion.headers.get("x-csrftoken")


def test_sin_conexion_avisa_y_al_volver_sigue_y_lo_registra(pagina, servidor):
    evaluacion = _prueba()
    _alumno(evaluacion, CORREO_NOTIA, Modalidad.NOTIA, "Alumna")
    _ingresar(pagina, servidor, CORREO_NOTIA)
    intento_id = _empezar(pagina, voz="Catalina")

    pagina.context.set_offline(True)
    pagina.get_by_role("button", name="Pasar").click()
    aviso = pagina.get_by_text("Se perdió la conexión con el servidor")
    expect(aviso).to_be_visible()

    pagina.context.set_offline(False)
    expect(aviso).to_be_hidden(timeout=8_000)
    # El "Pasar" no llegó al servidor: sigue la misma pregunta, con su tiempo corriendo.
    expect(pagina.get_by_role("heading", name="Pregunta 1 de 3")).to_be_visible()
    _esperar(
        lambda: EventoIntegridad.objects.filter(
            intento_id=intento_id, tipo=TipoEvento.RECONEXION
        ).exists(),
        pagina,
    )


# --- Mis notas -----------------------------------------------------------------------


def test_mis_notas_muestra_solo_las_publicadas(pagina, servidor):
    publicada = _prueba()
    alumna = _alumno(publicada, CORREO_NOTIA, Modalidad.NOTIA, "Alumna")
    sin_publicar = crear_evaluacion(publicada=True, titulo="Prueba de historia")
    asignar(sin_publicar, alumna)
    Resultado.objects.create(
        asignacion=publicada.asignaciones.get(alumno=alumna),
        puntaje_obtenido=Decimal("2"),
        puntaje_total=Decimal("3"),
        porcentaje=Decimal("66.67"),
        nota=Decimal("4.5"),
        estado=EstadoResultado.PUBLICADO,
        publicado_en=timezone.now() - timedelta(minutes=5),
    )
    Resultado.objects.create(
        asignacion=sin_publicar.asignaciones.get(alumno=alumna),
        estado=EstadoResultado.PENDIENTE,
    )
    _ingresar(pagina, servidor, CORREO_NOTIA)
    pagina.get_by_role("link", name="Mis notas").click()
    pagina.wait_for_url(f"{servidor}/alumno/resultados/")

    notas = pagina.get_by_role("list", name="Notas publicadas").get_by_role("listitem")
    expect(notas).to_have_count(1)
    expect(notas.first).to_contain_text("Prueba de ciencias")
    expect(notas.first).to_contain_text("4,5")
    expect(notas.first).to_contain_text("66,7 % de logro")
    expect(pagina.get_by_text("Prueba de historia")).to_have_count(0)


# --- Logo animado (AB#75) ----------------------------------------------------------


def _animacion(marca) -> str:
    """Nombre de la animación de la línea de pulso del logo ("none" si está quieta)."""
    onda = marca.locator("path.onda")
    expect(onda).to_have_count(1)
    return onda.evaluate("e => getComputedStyle(e).animationName")


def _animaciones_del_panel(pagina) -> list[str]:
    return pagina.locator("aside.panel .ondas > .onda").evaluate_all(
        "barras => barras.map(b => getComputedStyle(b).animationName)"
    )


def test_el_logo_no_se_anima_en_la_pantalla_de_rendicion(pagina, servidor):
    evaluacion = _prueba(preguntas=2)
    _alumno(evaluacion, CORREO_NOTIA, Modalidad.NOTIA, "Alumna")
    _ingresar(pagina, servidor, CORREO_NOTIA)

    # Fuera de la prueba (mis pruebas) la línea de pulso sí se dibuja: así
    # la prueba de abajo no pasa solo porque la animación no exista.
    encabezado = pagina.locator("header .marca").first
    expect(encabezado).to_have_class(re.compile(r"\banimada\b"))
    assert _animacion(encabezado) != "none"

    pagina.get_by_role("link", name="Preparar Prueba de ciencias").click()
    pagina.get_by_role("radio", name="Lorenzo").check()
    pagina.get_by_role("button", name="Empezar la prueba").click()
    pagina.wait_for_url(re.compile(r"/alumno/prueba/\?i="))

    # Pantalla de entrada a la prueba ("Todo listo"): quieto.
    entrada = pagina.locator("main.entrada .marca")
    expect(entrada).to_have_count(1)
    expect(entrada).not_to_have_class(re.compile(r"\banimada\b"))
    assert _animacion(entrada) == "none"

    # Rindiendo: el logo de la barra superior también está quieto, y no hay
    # ningún logo animado ni barras del ecualizador en la pantalla.
    pagina.get_by_role("button", name="Entrar a la prueba").click()
    expect(pagina.get_by_role("heading", name="Pregunta 1 de 2")).to_be_visible()
    marcas = pagina.locator(".marca")
    expect(marcas).to_have_count(1)
    expect(marcas.first).not_to_have_class(re.compile(r"\banimada\b"))
    assert _animacion(marcas.first) == "none"
    expect(pagina.locator(".animada")).to_have_count(0)
    expect(pagina.locator("aside.panel")).to_have_count(0)

    # La prueba sigue sincronizando con el servidor (reloj y eventos): se sale
    # de la página para que ninguna petición quede en vuelo al vaciar la base.
    pagina.goto("about:blank")
    pagina.wait_for_timeout(1_000)


def test_el_logo_no_se_mueve_si_el_sistema_pide_reducir_el_movimiento(pagina, servidor):
    pagina.goto(f"{servidor}/ingresar/")
    # El formulario ya cargó (y con él, sus peticiones a la API).
    expect(pagina.get_by_role("button", name="Ingresar")).to_be_visible()
    panel = pagina.locator("aside.panel .marca")
    assert _animacion(panel) != "none"
    animaciones = _animaciones_del_panel(pagina)
    assert len(animaciones) == 22 and "none" not in animaciones

    pagina.emulate_media(reduced_motion="reduce")
    assert _animacion(panel) == "none"
    assert set(_animaciones_del_panel(pagina)) == {"none"}


def test_las_barras_del_panel_se_mueven_y_la_naranja_sigue_siendo_la_mas_alta(pagina, servidor):
    pagina.goto(f"{servidor}/ingresar/")
    # El formulario ya cargó (y con él, sus peticiones a la API).
    expect(pagina.get_by_role("button", name="Ingresar")).to_be_visible()
    alturas = """
    () => Array.from(document.querySelectorAll('aside.panel .ondas > .onda')).map(b => ({
      acento: b.classList.contains('acento'),
      alto: b.getBoundingClientRect().height,
    }))
    """
    muestras = []
    for _ in range(6):
        muestras.append(pagina.evaluate(alturas))
        pagina.wait_for_timeout(350)
    for barras in muestras:
        naranja = [b["alto"] for b in barras if b["acento"]]
        resto = [b["alto"] for b in barras if not b["acento"]]
        assert len(naranja) == 1 and len(resto) == 21
        assert naranja[0] > max(resto)
    # Se mueven: la altura de cada barra cambia entre una muestra y otra.
    for indice in range(22):
        assert len({round(barras[indice]["alto"], 1) for barras in muestras}) > 1
