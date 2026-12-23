"""Password login using the shared PostgreSQL connection."""

import bcrypt
import psycopg

from core.db import get_connection


class AuthenticationDatabaseError(Exception):
    """The database could not be reached or its users schema is unavailable."""


def hash_password(password):
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("ascii")


def authenticate(email, password):
    """Return the student's public identity, or None for wrong credentials."""
    try:
        with get_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT id, email, name, password_hash FROM users WHERE lower(email) = lower(%s)",
                    (email.strip(),),
                )
                row = cursor.fetchone()
    except (RuntimeError, psycopg.Error) as error:
        raise AuthenticationDatabaseError("Login database is unavailable. Check DATABASE_URL and the users table.") from error

    if row is None:
        return None
    try:
        matches = bcrypt.checkpw(password.encode("utf-8"), row[3].encode("ascii"))
    except (AttributeError, ValueError):
        raise AuthenticationDatabaseError("The stored password format is invalid. Ask the team to check the users table.") from None
    if not matches:
        return None
    return {"id": row[0], "email": row[1], "name": row[2]}
