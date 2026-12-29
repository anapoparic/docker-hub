"""The key pair used to sign registry tokens.

Django signs tokens with the private key. The registry checks them with the certificate,
which holds the matching public key.
"""

import base64
import datetime
import hashlib
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from django.conf import settings

CERTIFICATE_VALIDITY = datetime.timedelta(days=3650)


def private_key_path():
    return Path(settings.REGISTRY_TOKEN_PRIVATE_KEY_FILE)


def certificate_path():
    return Path(settings.REGISTRY_TOKEN_CERTIFICATE_FILE)


def generate_key_pair():
    """Creates the private key and a self-signed certificate. Returns False if they exist."""
    key_file, cert_file = private_key_path(), certificate_path()
    if key_file.exists() and cert_file.exists():
        return False

    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, settings.REGISTRY_TOKEN_ISSUER)])
    now = datetime.datetime.now(datetime.timezone.utc)
    certificate = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(private_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now)
        .not_valid_after(now + CERTIFICATE_VALIDITY)
        .sign(private_key, hashes.SHA256())
    )

    key_file.parent.mkdir(parents=True, exist_ok=True)
    cert_file.parent.mkdir(parents=True, exist_ok=True)
    key_file.write_bytes(
        private_key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    key_file.chmod(0o600)
    cert_file.write_bytes(certificate.public_bytes(serialization.Encoding.PEM))
    return True


def load_private_key():
    return serialization.load_pem_private_key(private_key_path().read_bytes(), password=None)


def key_id(public_key):
    """Key ID in the libtrust format that the registry expects in the token's `kid` header.

    SHA-256 of the DER public key, first 240 bits, base32, in groups of 4 joined with ':'.
    """
    der = public_key.public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    encoded = base64.b32encode(hashlib.sha256(der).digest()[:30]).decode()
    return ':'.join(encoded[i : i + 4] for i in range(0, len(encoded), 4))
