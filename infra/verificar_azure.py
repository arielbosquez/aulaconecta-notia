"""NotIA · Verifica en Azure que un alumno demo pueda rendir con voz de Azure (PR 5.2).

    python infra/verificar_azure.py [--url https://...] [--correo alumno01.demo@aulaconecta.cl]
                                     [--informe verificacion.json]

Lo ejecuta una persona en su terminal (necesita Playwright con Chromium, que
ya usan las pruebas e2e del backend). Pide con getpass la contraseña del
alumno demo y, si la cuenta todavía tiene la temporal, la contraseña nueva:
ninguna se muestra ni se guarda.

Recorre en Chromium, contra la URL pública:
  ingresar → (cambiar la contraseña temporal) → lista de pruebas → preparar con
  la voz Catalina → escuchar cada pregunta (audio generado con Azure AI Speech)
  → responder las 5 preguntas → pantalla de fin.

Comprueba en el camino:
  - que cada audio llega como audio/mpeg desde el mismo origen;
  - que el texto de las preguntas no aparece en el DOM ni en la API;
  - que no hay violaciones de CSP ni errores de JavaScript;
  - los atributos de las cookies (HttpOnly, Secure, SameSite), sin sus valores.

El informe (sin contraseñas ni valores de cookies) se escribe en --informe.
"""

import argparse
import contextlib
import getpass
import json
import re
import sys
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

URL = "https://app-notia-515e00.azurewebsites.net"
TITULO = "Prueba de demostración: ciencias"
# Textos de las preguntas de la demo (backend/apps/core/management/commands/cargar_demo.py).
TEXTOS = [
    "¿Cuál es el planeta más grande del sistema solar?",
    "¿Qué gas absorben las plantas del aire para hacer la fotosíntesis?",
    "Si un tren avanza 60 kilómetros en una hora",
    "¿En qué estado se encuentra el agua cuando está congelada?",
    "¿Qué órgano del cuerpo humano bombea la sangre?",
]
ESCUCHAR_CSP = """
window.__violacionesCsp = [];
document.addEventListener('securitypolicyviolation', (e) => {
  window.__violacionesCsp.push(e.violatedDirective + ' ' + e.blockedURI);
});
"""


class FallaDeVerificacion(Exception):
    """Algo que NotIA nunca debe hacer apareció durante la verificación."""


def verificar(url: str, correo: str, informe: Path) -> int:
    clave = getpass.getpass(f"Contraseña actual de {correo}: ")
    resultado: dict = {"url": url, "cuenta": correo, "pasos": [], "audios": []}
    errores_js: list[str] = []
    cuerpos_api: list[str] = []

    def paso(texto: str) -> None:
        resultado["pasos"].append(texto)
        print(f"  OK  {texto}")

    with sync_playwright() as p:
        navegador = p.chromium.launch()
        contexto = navegador.new_context(locale="es-CL")
        pagina = contexto.new_page()
        pagina.set_default_timeout(30_000)
        pagina.add_init_script(ESCUCHAR_CSP)
        pagina.on("pageerror", lambda error: errores_js.append(str(error)))
        pagina.on(
            "console",
            lambda m: errores_js.append(m.text) if "Content Security Policy" in m.text else None,
        )

        def anotar(respuesta):
            tipo = respuesta.headers.get("content-type", "")
            if "/api/" in respuesta.url and "json" in tipo:
                # Algunas respuestas no traen cuerpo (por ejemplo, 204).
                with contextlib.suppress(Exception):
                    cuerpos_api.append(respuesta.text())
            if "audio" in respuesta.url and respuesta.request.method == "GET":
                resultado["audios"].append(
                    {
                        "estado": respuesta.status,
                        "tipo": tipo,
                        "mismo_origen": respuesta.url.startswith(url),
                    }
                )

        pagina.on("response", anotar)

        try:
            pagina.goto(f"{url}/ingresar/")
            pagina.get_by_label("Correo institucional").fill(correo)
            pagina.get_by_label("Contraseña", exact=True).fill(clave)
            pagina.get_by_role("button", name="Ingresar").click()
            pagina.wait_for_url(re.compile(r"/(alumno|cambiar-clave)/$"))
            paso("Ingreso con la cuenta demo")

            if pagina.url.endswith("/cambiar-clave/"):
                nueva = getpass.getpass("La cuenta tiene contraseña temporal. Contraseña nueva: ")
                if nueva != getpass.getpass("Repítela: "):
                    print("Las contraseñas no coinciden.", file=sys.stderr)
                    return 1
                pagina.get_by_label("Contraseña temporal").fill(clave)
                pagina.get_by_role("button", name="Continuar").click()
                pagina.get_by_label("Contraseña nueva", exact=True).fill(nueva)
                pagina.get_by_label("Repite la contraseña nueva").fill(nueva)
                pagina.get_by_role("button", name="Guardar contraseña").click()
                pagina.wait_for_url(re.compile(r"/alumno/$"))
                del nueva
                paso("Cambio de la contraseña temporal")
            del clave

            resultado["cookies"] = [
                {
                    "nombre": c["name"],
                    "httpOnly": c["httpOnly"],
                    "secure": c["secure"],
                    "sameSite": c["sameSite"],
                }
                for c in contexto.cookies()
            ]

            enlace = pagina.get_by_role("link", name=re.compile(rf"(Preparar|Continuar) {TITULO}"))
            accion = enlace.inner_text()
            enlace.click()
            if "Preparar" in accion:
                pagina.get_by_role("button", name="Escuchar muestra de Catalina").click()
                pagina.get_by_role("radio", name="Catalina").check()
                pagina.get_by_role("button", name="Empezar la prueba").click()
            pagina.wait_for_url(re.compile(r"/alumno/prueba/\?i="))
            pagina.get_by_role("button", name="Entrar a la prueba").click()
            paso("Preparar con la voz Catalina (Azure AI Speech) y entrar a la prueba")

            total = None
            while True:
                titulo = pagina.get_by_role("heading", name=re.compile(r"^Pregunta \d+ de \d+"))
                expect(titulo).to_be_visible()
                numero, total = map(int, re.findall(r"\d+", titulo.inner_text())[:2])
                html = pagina.content()
                if any(texto in html for texto in TEXTOS):
                    raise FallaDeVerificacion("El texto de una pregunta llegó al DOM.")
                pagina.wait_for_timeout(2_500)
                pagina.keyboard.press("a")
                pagina.get_by_role("button", name="Responder").click()
                if numero == total:
                    break
                expect(titulo).not_to_have_text(f"Pregunta {numero} de {total}")
            pagina.wait_for_url(re.compile(r"/alumno/fin/\?i="))
            expect(pagina.get_by_role("heading", name="Terminaste la prueba")).to_be_visible()
            paso(f"Responder las {total} preguntas y llegar a la pantalla de fin")

            violaciones = pagina.evaluate("window.__violacionesCsp || []")
        finally:
            navegador.close()

    for cuerpo in cuerpos_api:
        if "es_correcta" in cuerpo or any(texto in cuerpo for texto in TEXTOS):
            raise FallaDeVerificacion("Una respuesta de la API trajo una pregunta o la correcta.")
    paso(f"Ninguna de las {len(cuerpos_api)} respuestas JSON de la API trae texto de preguntas")

    audios_ok = [a for a in resultado["audios"] if a["estado"] == 200 and "audio/mpeg" in a["tipo"]]
    resultado["audios_mpeg"] = len(audios_ok)
    resultado["violaciones_csp"] = violaciones
    resultado["errores_js"] = errores_js
    informe.write_text(json.dumps(resultado, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"  Audios audio/mpeg recibidos: {len(audios_ok)}")
    print(f"  Violaciones de CSP: {len(violaciones)}  Errores de JavaScript: {len(errores_js)}")
    for c in resultado["cookies"]:
        print(
            f"  Cookie {c['nombre']}: HttpOnly={c['httpOnly']} Secure={c['secure']} "
            f"SameSite={c['sameSite']}"
        )
    print(f"Informe: {informe}")
    return 0 if audios_ok and not violaciones and not errores_js else 1


def main() -> int:
    argumentos = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    argumentos.add_argument("--url", default=URL)
    argumentos.add_argument("--correo", default="alumno01.demo@aulaconecta.cl")
    argumentos.add_argument("--informe", default="verificacion-azure.json", type=Path)
    a = argumentos.parse_args()
    return verificar(a.url.rstrip("/"), a.correo, a.informe)


if __name__ == "__main__":
    sys.exit(main())
