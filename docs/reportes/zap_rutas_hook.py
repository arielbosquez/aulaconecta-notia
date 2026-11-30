"""Hook de zap-baseline: agrega al árbol de ZAP las rutas que el spider no encuentra.

Las rutas de /api/ no aparecen como enlaces en el HTML: se piden una vez,
sin sesión, para que el escaneo pasivo revise sus respuestas. Los UUID son
ficticios. Solo GET: el escaneo es pasivo y no envía formularios.
"""

UUID = "00000000-0000-4000-8000-000000000000"

PANTALLAS = [
    "/", "/ingresar/", "/cambiar-clave/", "/privacidad/", "/seguridad/2fa/",
    "/alumno/", "/alumno/preparar/", "/alumno/prueba/", "/alumno/fin/",
    "/alumno/resultados/",
]

API = [
    "/api/auth/csrf", "/api/auth/login", "/api/auth/refresh", "/api/auth/logout",
    "/api/auth/cambiar-password", "/api/auth/mfa/verificar", "/api/auth/mfa/enrolar",
    "/api/auth/mfa/confirmar", "/api/auth/yo",
    "/api/alumno/voces", "/api/alumno/voces/ficticia/muestra",
    "/api/alumno/evaluaciones", f"/api/alumno/evaluaciones/{UUID}/iniciar",
    f"/api/alumno/intentos/{UUID}/actual", f"/api/alumno/intentos/{UUID}/responder",
    f"/api/alumno/intentos/{UUID}/pasar", f"/api/alumno/intentos/{UUID}/voz",
    f"/api/alumno/intentos/{UUID}/eventos",
    f"/api/alumno/respuestas/{UUID}/repeticion", f"/api/alumno/respuestas/{UUID}/audio",
    f"/api/alumno/respuestas/{UUID}/imagen",
    "/api/alumno/resultados", "/api/alumno/solicitudes",
    "/api/ruta-que-no-existe",
]


def zap_started(zap, target):
    base = target.rstrip("/")
    for ruta in PANTALLAS + API:
        zap.core.access_url(url=base + ruta, followredirects="false")
