"""Make a student account a helper (may upload and delete library books), or undo it.

Usage (from backend/, after the person has created an account on the website):
    python -m scripts.helpers add <username>
    python -m scripts.helpers remove <username>
    python -m scripts.helpers list
"""

import argparse
import sys

from sqlalchemy import select

from app.db.database import session_scope
from app.db.migrate import upgrade_to_head
from app.models import User


def set_role(username: str, role: str) -> int:
    with session_scope() as session:
        user = session.scalar(select(User).where(User.username == username.strip().lower()))
        if user is None:
            print(f"No account named {username!r}. Create it on the website first.")
            return 1
        user.role = role
    print(f"{username}: {'helper' if role == 'admin' else 'student'}")
    return 0


def list_helpers() -> int:
    with session_scope() as session:
        names = session.scalars(select(User.username).where(User.role == "admin")).all()
    print("\n".join(names) if names else "No helpers yet.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("add").add_argument("username")
    sub.add_parser("remove").add_argument("username")
    sub.add_parser("list")
    args = parser.parse_args()
    upgrade_to_head()
    if args.command == "list":
        return list_helpers()
    return set_role(args.username, "admin" if args.command == "add" else "student")


if __name__ == "__main__":
    sys.exit(main())
