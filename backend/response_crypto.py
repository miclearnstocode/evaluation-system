"""Application-side encryption and keyed lookup for submitted evaluations."""

from __future__ import annotations

import base64
import hmac
import json
import os

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from flask import current_app


def response_key(value: str) -> bytes:
    try:
        padded = value + "=" * (-len(value) % 4)
        key = base64.b64decode(padded, altchars=b"-_", validate=True)
        if len(key) != 32:
            raise ValueError
    except (ValueError, TypeError):
        raise RuntimeError("SUBMISSION_DATA_KEY must be a URL-safe base64 key encoding 32 random bytes.") from None
    return key


def _derive(purpose: bytes) -> bytes:
    return hmac.digest(current_app.config["RESPONSE_KEY_BYTES"], purpose, "sha256")


def ascii_text(value: str | bytes | bytearray) -> str:
    return value if isinstance(value, str) else value.decode("ascii")


def response_link(token: str | bytes | bytearray) -> str:
    return hmac.digest(_derive(b"submission-link-v1"), ascii_text(token).encode("ascii"), "sha256").hex()


def _cipher(field: str) -> AESGCM:
    return AESGCM(_derive(b"submission-data-v1:" + field.encode("ascii")))


def seal(field: str, value) -> str:
    payload = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()
    nonce = os.urandom(12)
    encrypted = _cipher(field).encrypt(nonce, payload, None)
    return "v1:" + base64.urlsafe_b64encode(nonce + encrypted).decode("ascii")


def unseal(field: str, value):
    value = ascii_text(value)
    if not value.startswith("v1:"):
        raise ValueError("Unexpected response ciphertext format.")
    data = base64.b64decode(value[3:], altchars=b"-_", validate=True)
    return json.loads(_cipher(field).decrypt(data[:12], data[12:], None))
