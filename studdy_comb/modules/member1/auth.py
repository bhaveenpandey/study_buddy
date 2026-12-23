"""Member 1 authentication with separate local and PostgreSQL identities."""
import re
import sqlite3
from uuid import uuid4

import bcrypt
import psycopg

from core.db import get_connection
from modules.member2 import repository


class AuthenticationDatabaseError(Exception):
    """The account store is unavailable."""


def hash_password(password):
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("ascii")


def _local_accounts(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS local_accounts (
        id TEXT PRIMARY KEY, email TEXT UNIQUE NOT NULL, name TEXT NOT NULL,
        password_hash TEXT NOT NULL)""")


def register(name, email, password, *, local=False):
    name, email = name.strip(), email.strip().lower()
    if not name or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise ValueError("Enter your name and a valid email address.")
    if len(password) < 8 or len(password.encode()) > 72:
        raise ValueError("Use at least 8 characters and at most 72 UTF-8 bytes.")
    digest = hash_password(password)
    try:
        if local:
            uid = "local-" + uuid4().hex
            with repository.connect() as conn:
                _local_accounts(conn)
                conn.execute("INSERT INTO local_accounts (id,email,name,password_hash) VALUES (?,?,?,?)",
                             (uid, email, name, digest))
        else:
            with get_connection() as conn:
                row = conn.execute("""
                    INSERT INTO users (email, name, password_hash)
                    SELECT %s, %s, %s WHERE NOT EXISTS
                        (SELECT 1 FROM users WHERE lower(email) = %s)
                    RETURNING id""", (email, name, digest, email)).fetchone()
                if row is None:
                    raise ValueError("Email already registered. Try logging in.")
                uid = row[0]
    except (sqlite3.IntegrityError, psycopg.errors.UniqueViolation):
        raise ValueError("Email already registered. Try logging in.") from None
    except (RuntimeError, psycopg.Error, sqlite3.Error, OSError):
        raise AuthenticationDatabaseError("Cannot create account. Check account storage and permissions.") from None
    return {"id": uid, "name": name, "email": email}


def authenticate(email, password, *, local=False):
    """Return the student's public identity, or None for wrong credentials."""
    if len(password.encode()) > 72:
        return None
    try:
        if local:
            with repository.connect() as conn:
                _local_accounts(conn)
                row = conn.execute(
                    "SELECT id,email,name,password_hash FROM local_accounts WHERE email=?",
                    (email.strip().lower(),),
                ).fetchone()
        else:
            with get_connection() as connection:
                with connection.cursor() as cursor:
                    cursor.execute(
                        "SELECT id, email, name, password_hash FROM users WHERE lower(email) = lower(%s)",
                        (email.strip(),),
                    )
                    row = cursor.fetchone()
    except (RuntimeError, psycopg.Error, sqlite3.Error, OSError):
        raise AuthenticationDatabaseError("Login database unavailable. Check storage and account setup.") from None

    if row is None:
        return None
    try:
        matches = bcrypt.checkpw(password.encode("utf-8"), row[3].encode("ascii"))
    except (AttributeError, ValueError):
        raise AuthenticationDatabaseError("The stored password format is invalid.") from None
    if not matches:
        return None
    return {"id": row[0], "email": row[1], "name": row[2]}
