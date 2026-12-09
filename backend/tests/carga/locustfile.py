"""Escenario de Locust: 400 alumnos rindiendo a la vez (PR 5.3, sección 15).

Cada usuario simulado es un alumno distinto (``alumno.carga001`` en
adelante) y hace lo mismo que el navegador con las pantallas reales
(``frontend/src/lib/api.ts`` y ``components/alumno/Prueba.svelte``):

1. Abre ``/ingresar/``, pide el token CSRF e inicia sesión.
2. Abre su lista de pruebas y elige la primera disponible.
3. La inicia con una voz y abre la pantalla de la prueba.
4. Por cada pregunta: descarga el audio, "escucha y piensa" entre 3 y 15
   segundos (sin pasarse del tiempo que le da el servidor), pide ``actual``
   cada 10 segundos para resincronizar el reloj como el navegador, a veces
   envía eventos de integridad, y responde una alternativa al azar.
5. Al terminar, ve sus resultados y pasa a la siguiente prueba. Sin pruebas
   pendientes, cierra sesión y se detiene.

Si el token de acceso vence (5 minutos), renueva la sesión con
``auth/refresh`` y repite la petición, como ``api.ts``.

Se ejecuta con ``tests/carga/ejecutar_carga.ps1``, que levanta el entorno,
genera la contraseña de esta ejecución y la entrega en la variable
``CARGA_CONTRASENA_ALUMNOS`` (nunca se escribe ni se muestra).

Meta (sección 15): percentil 95 bajo 3 segundos en ``actual``, ``responder``
y ``audio``.
"""

import itertools
import os
import random

import gevent
from locust import HttpUser, constant, task
from locust.exception import StopUser

DOMINIO = os.environ.get("CARGA_DOMINIO", "aulaconecta.cl")
TOTAL_ALUMNOS = int(os.environ.get("CARGA_ALUMNOS", "400"))
VOCES = ("es-CL-CatalinaNeural", "es-CL-LorenzoNeural")
PENSAR_MIN_S = 3.0
PENSAR_MAX_S = 15.0
RESINCRONIZAR_CADA_S = 10.0
PROBABILIDAD_DE_EVENTOS = 0.2
REINTENTOS_DE_LOGIN = 5

# Un número de alumno distinto para cada usuario simulado (un solo proceso).
_numeros = itertools.count(1)


class AlumnoRindiendo(HttpUser):
    wait_time = constant(0)

    def on_start(self):
        numero = next(_numeros)
        if numero > TOTAL_ALUMNOS:
            raise StopUser()
        self.correo = f"alumno.carga{numero:03d}@{DOMINIO}"
        # El certificado del proxy local es autofirmado (tests/carga/compose.yml).
        self.client.verify = os.environ.get("CARGA_VERIFICAR_TLS", "0") == "1"
        self.client.headers["Origin"] = self.host
        self.client.headers["Referer"] = f"{self.host}/ingresar/"
        # La contraseña llega solo por la variable de entorno, nunca como argumento.
        self.client.get("/ingresar/", name="pantalla /ingresar/")
        self.client.get("/api/auth/csrf", name="auth/csrf")
        self._iniciar_sesion()

    # --- Sesión ----------------------------------------------------------------------

    def _csrf(self) -> dict[str, str]:
        return {"X-CSRFToken": self.client.cookies.get("csrftoken", "")}

    def _iniciar_sesion(self) -> None:
        clave = os.environ["CARGA_CONTRASENA_ALUMNOS"]
        for intento in range(REINTENTOS_DE_LOGIN):
            with self.client.post(
                "/api/auth/login",
                json={"correo": self.correo, "password": clave},
                headers=self._csrf(),
                name="auth/login",
                catch_response=True,
            ) as respuesta:
                if respuesta.status_code == 200:
                    respuesta.success()
                    return
                if respuesta.status_code == 429:
                    # Límite por IP: se cuenta como error y se espera, como haría una persona.
                    respuesta.failure("429 límite de login por IP")
                    gevent.sleep(15 + 5 * intento)
                    continue
                respuesta.failure(f"login {respuesta.status_code}")
                raise StopUser()
        raise StopUser()

    def _renovar(self) -> bool:
        respuesta = self.client.post("/api/auth/refresh", headers=self._csrf(), name="auth/refresh")
        return respuesta.status_code == 200

    def _pedir(self, metodo: str, ruta: str, nombre: str, **opciones):
        """Una petición a la API; si la sesión venció, renueva y la repite una vez."""
        if metodo != "GET":
            opciones["headers"] = {**opciones.get("headers", {}), **self._csrf()}
        with self.client.request(
            metodo, ruta, name=nombre, catch_response=True, **opciones
        ) as respuesta:
            if respuesta.status_code != 401:
                return respuesta
            # El token de acceso dura 5 minutos: un 401 es el aviso normal para
            # renovarlo, no un error (el navegador hace lo mismo en api.ts).
            respuesta.success()
        if not self._renovar():
            return respuesta
        if metodo != "GET":
            opciones["headers"] = {**opciones.get("headers", {}), **self._csrf()}
        return self.client.request(metodo, ruta, name=nombre, **opciones)

    # --- Rendición -------------------------------------------------------------------

    @task
    def rendir_una_prueba(self):
        lista = self._pedir("GET", "/api/alumno/evaluaciones", "alumno/evaluaciones")
        if lista.status_code != 200:
            gevent.sleep(5)
            return
        disponibles = [e for e in lista.json()["resultados"] if e["estado"] == "DISPONIBLE"]
        if not disponibles:
            self._pedir("POST", "/api/auth/logout", "auth/logout")
            raise StopUser()

        evaluacion = disponibles[0]
        self.client.get("/alumno/preparar/", name="pantalla /alumno/preparar/")
        inicio = self._pedir(
            "POST",
            f"/api/alumno/evaluaciones/{evaluacion['id']}/iniciar",
            "alumno/evaluaciones/[id]/iniciar",
            json={"voz": random.choice(VOCES)},  # noqa: S311 (simulación, no seguridad)
        )
        if inicio.status_code != 201:
            gevent.sleep(5)
            return
        intento = inicio.json()["intento"]
        self.client.get("/alumno/prueba/", name="pantalla /alumno/prueba/")

        estado = self._pedir(
            "GET", f"/api/alumno/intentos/{intento}/actual", "alumno/intentos/[id]/actual"
        )
        while estado.status_code == 200 and estado.json().get("pregunta"):
            estado = self._contestar(intento, estado.json()["pregunta"])
            if estado.status_code == 409:
                # La pregunta cambió en el servidor (por ejemplo, se acabó su
                # tiempo): como el navegador, se pide el estado actual.
                estado = self._pedir(
                    "GET", f"/api/alumno/intentos/{intento}/actual", "alumno/intentos/[id]/actual"
                )

        self._pedir("GET", "/api/alumno/resultados", "alumno/resultados")

    def _contestar(self, intento: str, pregunta: dict):
        if pregunta.get("audio_url"):
            self._pedir("GET", pregunta["audio_url"], "alumno/respuestas/[ref]/audio")

        # Piensa sin pasarse del tiempo que queda según el servidor.
        restante_s = pregunta["restante_ms"] / 1000
        pensar = min(random.uniform(PENSAR_MIN_S, PENSAR_MAX_S), max(1.0, restante_s - 3))  # noqa: S311
        while pensar > RESINCRONIZAR_CADA_S:
            gevent.sleep(RESINCRONIZAR_CADA_S)
            pensar -= RESINCRONIZAR_CADA_S
            self._pedir(
                "GET", f"/api/alumno/intentos/{intento}/actual", "alumno/intentos/[id]/actual"
            )
        gevent.sleep(pensar)

        if random.random() < PROBABILIDAD_DE_EVENTOS:  # noqa: S311
            self._pedir(
                "POST",
                f"/api/alumno/intentos/{intento}/eventos",
                "alumno/intentos/[id]/eventos",
                json={"eventos": [{"tipo": "PERDIO_FOCO"}, {"tipo": "RECUPERO_FOCO"}]},
            )

        alternativa = random.choice(pregunta["alternativas"])  # noqa: S311
        return self._pedir(
            "POST",
            f"/api/alumno/intentos/{intento}/responder",
            "alumno/intentos/[id]/responder",
            json={"ref": pregunta["ref"], "alternativa_id": alternativa["id"]},
        )
