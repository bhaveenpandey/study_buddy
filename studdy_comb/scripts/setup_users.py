"""Create the agreed minimal users table on a DEVELOPMENT Neon branch only."""

import argparse

from core.db import get_connection


def require_development_branch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--branch", required=True, help="Name of the Neon branch targeted by DATABASE_URL")
    args = parser.parse_args()
    if args.branch.strip().lower() in {"production", "main", "master"}:
        parser.error("Refusing to run against a production branch.")
    return args.branch


def main():
    branch = require_development_branch()
    print(f"Target branch declared: {branch}. Confirm DATABASE_URL points to that branch before continuing.")
    answer = input("Type the branch name again to create/check the users table: ")
    if answer != branch:
        raise SystemExit("Cancelled; no database changes made.")
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute("SELECT to_regclass('public.users')")
            exists = cursor.fetchone()[0] is not None
            if exists:
                cursor.execute("""SELECT column_name FROM information_schema.columns
                                  WHERE table_schema = 'public' AND table_name = 'users'""")
                columns = {row[0] for row in cursor.fetchall()}
                if not {"id", "email", "name", "password_hash"} <= columns:
                    raise SystemExit("Existing users table has a different schema. Ask the team before changing it.")
                print("Compatible users table already exists; nothing changed.")
                return
            cursor.execute("""CREATE TABLE public.users (
                id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                email TEXT NOT NULL UNIQUE,
                name TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                created_at TIMESTAMPTZ NOT NULL DEFAULT now()
            )""")
    print("Users table created.")


if __name__ == "__main__":
    main()
