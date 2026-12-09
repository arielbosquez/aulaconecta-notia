"""Restablece las contraseñas de las cuentas de demostración.

    python manage.py restablecer_demo

Sirve cuando nadie recuerda las contraseñas que se escribieron al cargar la
demo (por ejemplo, en Azure). Solo toca las cuentas cuyo correo termina en
``.demo@<DOMINIO_INSTITUCIONAL>``; ninguna otra.

Pide en la terminal, sin mostrarla (``getpass``), una contraseña para las
cuentas de administración, otra para las de docentes y otra para las de
alumnos, igual que ``cargar_demo --pedir-contrasenas``: con confirmación,
distinta para cada grupo y validada con la política de cada rol (12
caracteres para el personal y 10 para alumnos, como mínimo). Nunca las
escribe en ninguna parte.

En cada cuenta demo:
- guarda la contraseña nueva (solo su hash Argon2id);
- quita la obligación de cambiarla al entrar (``debe_cambiar_password``);
- desbloquea la cuenta y deja en cero sus intentos fallidos;
- cierra sus sesiones abiertas, como cualquier cambio de contraseña;
- deja en la bitácora ``PASSWORD_RESTABLECIDA`` y, si estaba bloqueada o
  con intentos fallidos, ``CUENTA_DESBLOQUEADA``.

No toca el 2FA: quien ya lo activó lo sigue usando, y docentes y
administración que no lo activaron lo harán al ingresar.

Funciona con la configuración de desarrollo o de producción y necesita una
terminal interactiva. Todo se guarda en una transacción: si algo falla, no
cambia ninguna cuenta.
"""

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.auditoria.models import Accion
from apps.auditoria.servicios import registrar
from apps.cuentas.models import Rol, Usuario

from .cargar_demo import CONFIGURACIONES_CON_CONTRASENAS_ESCRITAS, pedir_contrasenas_por_grupo

ORIGEN = {"origen": "restablecer_demo"}


def sufijo_demo() -> str:
    """Las cuentas demo terminan en ``.demo@<dominio>`` (ver ``cargar_demo``)."""
    return f".demo@{settings.DOMINIO_INSTITUCIONAL}"


class Command(BaseCommand):
    help = (
        "Restablece las contraseñas de las cuentas .demo@ (las pide con getpass), las "
        "desbloquea y quita la obligación de cambiarlas. No toca el 2FA."
    )

    def handle(self, *args, **opciones):
        if settings.SETTINGS_MODULE not in CONFIGURACIONES_CON_CONTRASENAS_ESCRITAS:
            raise CommandError(
                "restablecer_demo solo funciona con la configuración de desarrollo o de "
                f"producción ({', '.join(CONFIGURACIONES_CON_CONTRASENAS_ESCRITAS)})."
            )

        cuentas = list(
            Usuario.objects.filter(correo__endswith=sufijo_demo()).order_by("rol", "correo")
        )
        if not cuentas:
            raise CommandError("No hay cuentas de demostración. Cárgalas con cargar_demo.")

        roles = dict(Rol.choices)
        self.stdout.write(f"Cuentas de demostración encontradas: {len(cuentas)}.")
        por_rol: dict[str, list[Usuario]] = {}
        for cuenta in cuentas:
            por_rol.setdefault(cuenta.rol, []).append(cuenta)

        # Se piden antes de abrir la transacción: la base no queda esperando.
        claves = pedir_contrasenas_por_grupo(por_rol, self.stderr, "No se cambió nada.")

        with transaction.atomic():
            for cuenta in Usuario.objects.select_for_update().filter(
                pk__in=[c.pk for c in cuentas]
            ):
                estaba_bloqueada = cuenta.bloqueado_hasta is not None or cuenta.intentos_fallidos
                cuenta.set_password(claves[cuenta.rol])
                cuenta.debe_cambiar_password = False
                cuenta.intentos_fallidos = 0
                cuenta.bloqueado_hasta = None
                # Las sesiones abiertas con la contraseña anterior dejan de valer.
                cuenta.cerrar_todas_las_sesiones()
                cuenta.save(
                    update_fields=[
                        "password",
                        "debe_cambiar_password",
                        "intentos_fallidos",
                        "bloqueado_hasta",
                        "version_sesion",
                    ]
                )
                registrar(
                    Accion.PASSWORD_RESTABLECIDA,
                    objeto=cuenta,
                    detalle={**ORIGEN, "rol": cuenta.rol},
                )
                if estaba_bloqueada:
                    registrar(Accion.CUENTA_DESBLOQUEADA, objeto=cuenta, detalle=ORIGEN)

        self.stdout.write("")
        self.stdout.write(
            self.style.SUCCESS("Contraseñas restablecidas (no se muestran). Cuentas listas:")
        )
        ancho = max(len(c.correo) for c in cuentas)
        for cuenta in cuentas:
            self.stdout.write(
                f"  {cuenta.correo.ljust(ancho)}  {roles.get(cuenta.rol, cuenta.rol)}"
            )
        self.stdout.write("")
        self.stdout.write(
            "Ya no piden cambiar la contraseña. El 2FA no cambió: docentes y administración "
            "lo activan al ingresar si aún no lo tienen."
        )
