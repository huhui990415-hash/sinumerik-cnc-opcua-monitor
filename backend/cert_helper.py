"""自动创建符合 SINUMERIK OPC UA 要求的客户端证书。

SINUMERIK 会校验客户端证书中的 ApplicationUri 与 CreateSession 时的
application_uri 是否一致，普通自签名证书会因 BadCertificateUriInvalid 被拒。
本模块生成的证书把 asyncua 默认 application_uri 写入 SubjectAlternativeName，
从而通过该校验。
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path

from asyncua import Client

CERT_DIR = Path(__file__).resolve().parent.parent / "data" / "pki"
CERT_FILE = CERT_DIR / "client_cert.pem"
KEY_FILE = CERT_DIR / "client_key.pem"

# asyncua 客户端默认 application_uri，证书必须包含它
APP_URI = "urn:example.org:FreeOpcUa:opcua-asyncio"


def ensure_client_cert() -> tuple[str, str]:
    """确保存在合规的客户端证书，返回 (证书路径, 私钥路径)。"""
    try:
        from cryptography import x509
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import rsa
        from cryptography.x509.oid import NameOID
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError("需要安装 cryptography: pip install cryptography") from exc

    CERT_DIR.mkdir(parents=True, exist_ok=True)

    # 已有证书且包含正确 URI 则直接复用
    if CERT_FILE.exists() and KEY_FILE.exists():
        try:
            existing = x509.load_pem_x509_certificate(CERT_FILE.read_bytes())
            san = existing.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
            if APP_URI in san.get_values_for_type(x509.UniformResourceIdentifier):
                return str(CERT_FILE), str(KEY_FILE)
        except Exception:  # noqa: BLE001
            pass  # 证书损坏，重新生成

    from urllib.parse import urlparse

    # 用真实 client 实例的 application_uri，避免版本差异
    uri = APP_URI
    try:
        probe = Client(url="opc.tcp://127.0.0.1:4840")
        uri = probe.application_uri or APP_URI
    except Exception:  # noqa: BLE001
        pass

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "CNC-OPCUA-Monitor")])
    now = dt.datetime.now(dt.timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - dt.timedelta(days=1))
        .not_valid_after(now + dt.timedelta(days=3650))
        .add_extension(
            x509.SubjectAlternativeName([x509.UniformResourceIdentifier(uri)]),
            critical=False,
        )
        .sign(key, hashes.SHA256())
    )
    KEY_FILE.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.TraditionalOpenSSL,
            serialization.NoEncryption(),
        )
    )
    CERT_FILE.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    return str(CERT_FILE), str(KEY_FILE)
