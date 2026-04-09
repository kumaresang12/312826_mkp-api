import os
import base64
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


def encrypt_key(data: str):
    try:
        databyte = data.encode("utf-8")
    except Exception:
        return "Invalid input", False

    key_b64 = os.getenv("ENCRYPTION_KEY")
    if not key_b64:
        return "Internal server error", False

    try:
        key = base64.urlsafe_b64decode(key_b64)
    except Exception:
        return "Invalid encryption key", False

    if len(key) not in (16, 24, 32):
        return "Invalid key length", False

    try:
        aesgcm = AESGCM(key)
        nonce = os.urandom(12)
        ciphertext = aesgcm.encrypt(nonce, databyte, None)
        encoded = base64.urlsafe_b64encode(nonce + ciphertext).decode()
        return encoded, True
    except Exception:
        return "Internal server error", False


def decrypt_key(data: str):
    key_b64 = os.getenv("ENCRYPTION_KEY")
    if not key_b64:
        return "Internal server error", False

    try:
        key = base64.urlsafe_b64decode(key_b64)
    except Exception:
        return "Invalid encryption key", False

    if len(key) not in (16, 24, 32):
        return "Invalid key length", False

    try:
        raw = base64.urlsafe_b64decode(data)
    except Exception:
        return "Invalid data", False

    if len(raw) < 12:
        return "Invalid data", False

    nonce = raw[:12]
    ciphertext = raw[12:]

    try:
        aesgcm = AESGCM(key)
        plaintext = aesgcm.decrypt(nonce, ciphertext, None)
        return plaintext.decode("utf-8"), True
    except Exception:
        return "Unauthorized or invalid token", False