"""Encrypts what a citizen answered, before it reaches the database.

Protects a stolen backup or a leaked database. Not against someone who controls this server, which
has the key: no text on the site may promise more.
"""

import base64
import binascii
import hashlib
import json
import secrets

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from pydantic import SecretStr

from .configuration import settings

NONCE = 12


class Unreadable(Exception):
    """The key is gone, or the row was changed or copied from someone else's. Says nothing about the content."""


def _key(secret: SecretStr) -> bytes | None:
    """32 bytes, written as base64. None: there is no usable one."""
    try:
        key = base64.b64decode(secret.get_secret_value().strip(), validate=True)
    except (binascii.Error, ValueError):
        return None
    return key if len(key) == 32 else None


def _name(key: bytes) -> str:
    return hashlib.sha256(b"answers key " + key).hexdigest()[:8]


def _whose(citizen_id: int) -> bytes:
    return f"answers of citizen {citizen_id}".encode()


def can_seal() -> bool:
    return _key(settings.security.answers_key) is not None


def seal(citizen_id: int, value: object) -> str:
    key = _key(settings.security.answers_key)
    if key is None:
        raise RuntimeError("There is no key for the answers")
    nonce = secrets.token_bytes(NONCE)
    hidden = AESGCM(key).encrypt(nonce, json.dumps(value).encode(), _whose(citizen_id))
    return f"{_name(key)}.{base64.b64encode(nonce + hidden).decode()}"


def unseal(citizen_id: int, sealed: str) -> object:
    name, _, rest = sealed.partition(".")
    for secret in (settings.security.answers_key, settings.security.answers_old_key):
        key = _key(secret)
        if key and _name(key) == name:
            try:
                raw = base64.b64decode(rest, validate=True)
                return json.loads(AESGCM(key).decrypt(raw[:NONCE], raw[NONCE:], _whose(citizen_id)))
            except (InvalidTag, ValueError):
                break
    # Without the cause, which could hold part of the content.
    raise Unreadable from None
