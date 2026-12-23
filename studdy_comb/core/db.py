"""Shared PostgreSQL connection for StudyBuddy."""

import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv


# Load .env from the studdy_comb folder.
PROJECT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_DIR / ".env")


def get_connection():
    """Open a connection to the configured PostgreSQL database."""
    database_url = os.getenv("DATABASE_URL")

    if not database_url:
        raise RuntimeError(
            "DATABASE_URL is missing. Add it to studdy_comb/.env."
        )

    return psycopg.connect(database_url, connect_timeout=10)