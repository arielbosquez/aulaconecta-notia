"""NotIA · Arma el paquete .zip que se despliega en Azure App Service (PR 5.2).

    python infra/empaquetar.py [--salida notia.zip]

Se ejecuta desde la raíz del repositorio, después de ``npm run build`` en
frontend/ (que deja frontend/dist y frontend/csp-hashes.json). Lo usan el
workflow de despliegue y el primer despliegue manual, en Windows o en Linux.

El paquete se arma con una lista de lo que SÍ va, nunca copiando carpetas
enteras: así no pueden colarse backend/.env, el entorno virtual, la carpeta
privado/ ni las pruebas. Contenido:

    manage.py, config/, apps/ (sin tests/), db/   el backend
    arranque.sh, gunicorn.conf.py                 el arranque en App Service
    requirements.txt                              copia de requirements/base.txt (con hashes)
    frontend_dist/                                el build de Astro
    csp-hashes.json                               los hashes de CSP de ese build

Oryx (el sistema de build de App Service) instala requirements.txt al
desplegar; como el archivo trae hashes, pip verifica cada paquete.
"""

import argparse
import sys
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
BACKEND = RAIZ / "backend"
FRONTEND = RAIZ / "frontend"

# Archivos y carpetas del backend que van en el paquete.
ARCHIVOS_BACKEND = ("manage.py", "arranque.sh", "gunicorn.conf.py")
CARPETAS_BACKEND = ("config", "apps", "db")
# Dentro de esas carpetas, lo que nunca se despliega.
CARPETAS_EXCLUIDAS = {"tests", "__pycache__"}
EXTENSIONES_EXCLUIDAS = {".pyc", ".pyo"}
# Nombres que jamás deben terminar en el paquete, por si alguien los deja
# dentro de una carpeta incluida.
NOMBRES_PROHIBIDOS = (".env",)


def es_prohibido(ruta: Path) -> bool:
    return any(
        ruta.name == nombre or ruta.name.startswith(f"{nombre}.") for nombre in NOMBRES_PROHIBIDOS
    )


def archivos_de(carpeta: Path):
    for ruta in sorted(carpeta.rglob("*")):
        relativa = ruta.relative_to(carpeta)
        if not ruta.is_file() or ruta.suffix in EXTENSIONES_EXCLUIDAS:
            continue
        if CARPETAS_EXCLUIDAS.intersection(relativa.parts[:-1]):
            continue
        if es_prohibido(ruta):
            continue
        yield ruta


def armar(salida: Path) -> int:
    dist = FRONTEND / "dist"
    hashes = FRONTEND / "csp-hashes.json"
    if not (dist / "index.html").is_file() or not hashes.is_file():
        print(
            "empaquetar.py: falta el build del frontend. Ejecuta antes "
            "'npm run build' en frontend/.",
            file=sys.stderr,
        )
        return 1

    contenido: list[tuple[Path, str]] = []
    for nombre in ARCHIVOS_BACKEND:
        contenido.append((BACKEND / nombre, nombre))
    for nombre in CARPETAS_BACKEND:
        for ruta in archivos_de(BACKEND / nombre):
            contenido.append((ruta, ruta.relative_to(BACKEND).as_posix()))
    contenido.append((BACKEND / "requirements" / "base.txt", "requirements.txt"))
    for ruta in archivos_de(dist):
        contenido.append((ruta, f"frontend_dist/{ruta.relative_to(dist).as_posix()}"))
    contenido.append((hashes, "csp-hashes.json"))

    salida.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(salida, "w", compression=zipfile.ZIP_DEFLATED) as paquete:
        for origen, destino in contenido:
            if destino.endswith(".sh"):
                # Un script con CRLF no corre en Linux: se asegura el fin de línea LF.
                texto = origen.read_bytes().replace(b"\r\n", b"\n")
                info = zipfile.ZipInfo(destino)
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = 0o755 << 16
                paquete.writestr(info, texto)
            else:
                paquete.write(origen, destino)
    print(f"Paquete listo: {salida} ({len(contenido)} archivos).")
    return 0


def main() -> int:
    argumentos = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    argumentos.add_argument("--salida", default="notia.zip", type=Path)
    return armar(argumentos.parse_args().salida.resolve())


if __name__ == "__main__":
    sys.exit(main())
