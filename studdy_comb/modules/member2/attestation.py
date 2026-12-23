"""Authenticate the local retrieval index independently of SQLite."""
import hashlib
import hmac
import json
import os
import secrets


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def content_hash(notes):
    return hashlib.sha256(encode(notes)).hexdigest()


def _key(folder, create=False):
    path = folder / ".index-key"
    if create and not path.exists():
        # Index writers hold the database write lock.
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0),
                               0o600), "wb") as stream:
            stream.write(secrets.token_bytes(32))
    key = path.read_bytes()
    if len(key) != 32:
        raise ValueError("Invalid local signing key.")
    return key


def sign(folder, payload):
    return hmac.digest(_key(folder, create=True), payload, "sha256")


def verify(folder, payload, signature):
    try:
        expected = hmac.digest(_key(folder), payload, "sha256")
        return hmac.compare_digest(expected, signature)
    except (OSError, ValueError, TypeError):
        return False
