"""Local TLS server certificate, generated inside Home Assistant.

The device was observed to accept a locally generated RSA-2048 certificate for
the broker host name over TLS 1.2 (ECDHE-RSA-AES128-GCM-SHA256). The key never
leaves the HA private storage directory. ``cryptography`` ships with HA Core.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import ipaddress

from .protocol_core.local_services import MQTT_HOST


def generate(ha_ip: str, *, days: int = 3650) -> tuple[bytes, bytes]:
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

    ip = ipaddress.IPv4Address(ha_ip)
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, MQTT_HOST)])
    now = datetime.now(timezone.utc) - timedelta(days=1)
    pub = key.public_key()
    cert = (x509.CertificateBuilder()
            .subject_name(name).issuer_name(name).public_key(pub)
            .serial_number(x509.random_serial_number())
            .not_valid_before(now).not_valid_after(now + timedelta(days=days))
            .add_extension(x509.SubjectAlternativeName([x509.DNSName(MQTT_HOST), x509.IPAddress(ip)]), critical=False)
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(pub), critical=False)
            .sign(key, hashes.SHA256()))
    return (cert.public_bytes(serialization.Encoding.PEM),
            key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL,
                              serialization.NoEncryption()))
