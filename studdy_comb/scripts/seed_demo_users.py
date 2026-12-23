"""Add weak demo accounts ONLY to a disposable development Neon branch."""

from core.db import get_connection
from modules.member1.auth import hash_password
from scripts.setup_users import require_development_branch


def main():
    branch = require_development_branch()
    print(f"Target branch declared: {branch}. Confirm DATABASE_URL points to that branch before continuing.")
    answer = input("Type the branch name again to add demo accounts: ")
    if answer != branch:
        raise SystemExit("Cancelled; no database changes made.")
    with get_connection() as connection:
        with connection.cursor() as cursor:
            for email, name in (("shubham@example.com", "Shubham"), ("student@example.com", "Student")):
                cursor.execute("SELECT 1 FROM public.users WHERE lower(email) = lower(%s)", (email,))
                if cursor.fetchone():
                    print(f"{email}: already exists; unchanged")
                    continue
                cursor.execute(
                    "INSERT INTO public.users (email, name, password_hash) VALUES (%s, %s, %s) "
                    "ON CONFLICT (email) DO NOTHING",
                    (email, name, hash_password("123")),
                )
                print(f"{email}: {'created' if cursor.rowcount else 'already exists; unchanged'}")


if __name__ == "__main__":
    main()
