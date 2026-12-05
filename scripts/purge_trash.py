"""Bonus: permanently delete notes that have been in the trash for more than N days.

Run from the project root:

    uv run python -m scripts.purge_trash            # default: 30 days
    uv run python -m scripts.purge_trash --days 14

Schedule it with cron / Task Scheduler to run daily.
"""
import argparse

from app.database import SessionLocal
from app.services.note_service import purge_expired_notes


def main() -> None:
    parser = argparse.ArgumentParser(description="Purge notes deleted more than N days ago.")
    parser.add_argument("--days", type=int, default=30, help="age in days (default: 30)")
    args = parser.parse_args()

    with SessionLocal() as db:
        count = purge_expired_notes(db, days=args.days)
    print(f"Purged {count} note(s) deleted more than {args.days} days ago.")


if __name__ == "__main__":
    main()