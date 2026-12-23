"""Study View owns only study_view_packs."""
import os
from contextlib import contextmanager

import psycopg
from psycopg.types.json import Jsonb

from core.schemas import CachedStudyContent


class CacheError(Exception):
    pass


@contextmanager
def connection():
    url = os.getenv("DATABASE_URL")
    if not url:
        raise CacheError("Set DATABASE_URL to enable PostgreSQL caching.")
    try:
        with psycopg.connect(url, connect_timeout=4, options="-c statement_timeout=5000") as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS study_view_packs (
                    source_hash text PRIMARY KEY,
                    prompt_version text NOT NULL,
                    content jsonb NOT NULL,
                    generated_at timestamptz NOT NULL
                )
            """)
            yield db
    except psycopg.Error:
        raise CacheError("Check the PostgreSQL connection and table permissions.") from None


def lookup(digest: str):
    with connection() as db:
        row = db.execute(
            "SELECT content, generated_at FROM study_view_packs WHERE source_hash = %s",
            (digest,),
        ).fetchone()
        if row:
            return CachedStudyContent.model_validate(row[0]), row[1]


def save(digest, version, content, timestamp):
    with connection() as db:
        db.execute("""
            INSERT INTO study_view_packs (source_hash, prompt_version, content, generated_at)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (source_hash) DO UPDATE SET
                content = excluded.content, generated_at = excluded.generated_at,
                prompt_version = excluded.prompt_version
        """, (digest, version, Jsonb(content.model_dump()), timestamp))
