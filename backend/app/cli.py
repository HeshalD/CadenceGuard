"""Administration from the command line (the first admin must exist before anyone can sign in).

    python -m app.cli create-admin --email you@example.com --name "Your Name"
    python -m app.cli create-user  --email op@example.com  --name "An Operator" --role operator
    python -m app.cli set-password --email you@example.com

The password is read from a hidden prompt, or from standard input with --password-stdin
(`printf '%s' "$PW" | python -m app.cli create-admin ... --password-stdin`). It is never taken from an
argument, because arguments are visible to other users in the process list.
"""

from __future__ import annotations

import argparse
import getpass
import sys

from sqlalchemy import select

from app.db.models import User
from app.db.session import SessionLocal
from app.platform_services.users import service as users
from app.shared.accounts import UserError, audit, normalize_email, set_password


def _read_password(from_stdin: bool, confirm: bool = True) -> str:
    if from_stdin:
        return sys.stdin.readline().rstrip("\r\n")
    first = getpass.getpass("Password: ")
    if confirm and getpass.getpass("Repeat password: ") != first:
        raise SystemExit("The passwords do not match.")
    return first


def _create(args: argparse.Namespace, role: str) -> None:
    password = _read_password(args.password_stdin)
    with SessionLocal() as db:
        try:
            user = users.create_user(
                db, email=args.email, full_name=args.name, password=password, role=role
            )
            audit(db, "user_created_cli", subject=user.email, detail=f"role={role}")
            db.commit()
        except UserError as e:
            db.rollback()
            raise SystemExit(f"Error: {e.message}") from None
        print(f"Created {role} {user.email}")


def _set_password(args: argparse.Namespace) -> None:
    password = _read_password(args.password_stdin)
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == normalize_email(args.email)))
        if user is None:
            raise SystemExit("Error: no user with that email.")
        try:
            set_password(db, user, password)
            audit(db, "password_set_cli", subject=user.email)
            db.commit()
        except UserError as e:
            db.rollback()
            raise SystemExit(f"Error: {e.message}") from None
        print(f"Password updated for {user.email}; all their sessions were ended.")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m app.cli", description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)

    def common(p: argparse.ArgumentParser, name: bool) -> None:
        p.add_argument("--email", required=True)
        if name:
            p.add_argument("--name", required=True, help="full name")
        p.add_argument("--password-stdin", action="store_true", help="read the password from stdin")

    p = sub.add_parser("create-admin", help="create an administrator")
    common(p, True)
    p.set_defaults(run=lambda a: _create(a, "admin"))

    p = sub.add_parser("create-user", help="create a user")
    common(p, True)
    p.add_argument("--role", choices=["viewer", "operator", "admin"], default="viewer")
    p.set_defaults(run=lambda a: _create(a, a.role))

    p = sub.add_parser("set-password", help="set a user's password and end their sessions")
    common(p, False)
    p.set_defaults(run=_set_password)

    args = parser.parse_args(argv)
    args.run(args)


if __name__ == "__main__":
    main()
