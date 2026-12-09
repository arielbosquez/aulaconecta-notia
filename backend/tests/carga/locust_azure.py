"""Prueba corta y suave contra NotIA en Azure (PR 5.3).

Mide la latencia real desde Chile hasta App Service en ``brazilsouth`` sin
iniciar sesión: solo la portada, ``/ingresar/`` y el token CSRF, como un
visitante que abre la página de ingreso. No toca la base de datos con
escrituras, no usa cuentas y no choca con el límite de login por IP.

    ejecutar_azure.ps1   (20 usuarios durante 2 minutos)

App Service B1 tiene precio fijo por hora: esta prueba no agrega costo de
cómputo, y la transferencia de unos pocos MB está dentro de lo gratuito.
"""

from locust import HttpUser, between, task


class Visitante(HttpUser):
    # Entre 1 y 3 segundos entre páginas, como una persona.
    wait_time = between(1, 3)

    @task(3)
    def portada(self):
        self.client.get("/", name="pantalla /")

    @task(3)
    def ingresar(self):
        self.client.get("/ingresar/", name="pantalla /ingresar/")

    @task(1)
    def csrf(self):
        self.client.get("/api/auth/csrf", name="auth/csrf")
