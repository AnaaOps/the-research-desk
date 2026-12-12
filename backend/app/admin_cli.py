"""Explicit local command for promoting an existing account to administrator."""
import argparse
import sqlite3
import sys
from pathlib import Path

from . import database
from .config import settings


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Promote an existing Research Desk account to admin.")
    parser.add_argument("email", help="Exact email address of an existing account")
    args = parser.parse_args(argv)
    email = args.email.strip().casefold()
    if not email:
        print("An existing account email is required; no changes made.", file=sys.stderr)
        return 1

    db_path = Path(settings.database_path)
    if not db_path.is_file():
        print("Database file not found; no account was created or promoted.", file=sys.stderr)
        return 1

    try:
        user_id = database.user_id_by_email(email)
    except sqlite3.Error:
        print("Could not find an existing users table; no changes made.", file=sys.stderr)
        return 1
    if user_id is None:
        print("No existing account matches that email; no changes made.", file=sys.stderr)
        return 1

    try:
        database.init_db()  # safe, additive migration; only after the existing account is verified
        promoted = database.promote_user_to_admin(user_id)
    except sqlite3.Error:
        print("Could not promote the existing account; no account was created.", file=sys.stderr)
        return 1
    if not promoted:
        print("The account no longer exists; no account was created or promoted.", file=sys.stderr)
        return 1

    print(f"Promoted existing account {email} to admin.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
