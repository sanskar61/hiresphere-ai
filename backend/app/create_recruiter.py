import argparse
import getpass

from pwdlib import PasswordHash
from sqlalchemy import select

from app.db.session import SessionLocal
from app.models import User, UserRole


def main() -> None:
    parser = argparse.ArgumentParser(description="Create a HireSphere recruiter account.")
    parser.add_argument("email", help="Recruiter email address")
    parser.add_argument("--name", required=True, help="Recruiter display name")
    args = parser.parse_args()
    email = args.email.strip().lower()
    password = getpass.getpass("Set recruiter password (12+ characters): ")
    if len(password) < 12:
        parser.error("Password must contain at least 12 characters.")

    with SessionLocal() as db:
        if db.scalar(select(User.id).where(User.email == email)) is not None:
            parser.error("An account with this email already exists.")
        recruiter = User(
            name=args.name.strip(),
            email=email,
            password_hash=PasswordHash.recommended().hash(password),
            role=UserRole.RECRUITER,
        )
        db.add(recruiter)
        db.commit()
    print(f"Recruiter account created for {email}.")


if __name__ == "__main__":
    main()
