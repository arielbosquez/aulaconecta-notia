"""Certificado TLS autofirmado para el PostgreSQL de la prueba de carga (PR 5.3).

    python tests/carga/certificado.py <carpeta>

Escribe ``servidor.crt`` y ``servidor.key`` en una carpeta temporal fuera del
repositorio (``ejecutar_carga.ps1`` la crea y la borra). Vale un día y solo
para el nombre ``carga-db`` de la red interna de Docker. Así la aplicación se
conecta a la base con ``sslmode=require``, como en Azure.
"""

import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID


def generar(carpeta: Path) -> None:
    llave = ec.generate_private_key(ec.SECP256R1())
    nombre = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "carga-db")])
    ahora = datetime.now(UTC)
    certificado = (
        x509.CertificateBuilder()
        .subject_name(nombre)
        .issuer_name(nombre)
        .public_key(llave.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(ahora - timedelta(minutes=5))
        .not_valid_after(ahora + timedelta(days=1))
        .add_extension(x509.SubjectAlternativeName([x509.DNSName("carga-db")]), critical=False)
        .sign(llave, hashes.SHA256())
    )
    carpeta.mkdir(parents=True, exist_ok=True)
    (carpeta / "servidor.crt").write_bytes(certificado.public_bytes(serialization.Encoding.PEM))
    (carpeta / "servidor.key").write_bytes(
        llave.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Uso: python tests/carga/certificado.py <carpeta>")
    generar(Path(sys.argv[1]))
