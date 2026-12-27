import argparse
import getpass

from pwdlib import PasswordHash
from sqlalchemy import select

from app.db.session import SessionLocal
from app.models import User, UserRole


def main() -> None:
    parser = argparse.ArgumentParser(description="Create a HireSphere platform administrator account.")
    parser.add_argument("email", help="Administrator email address")
    parser.add_argument("--name", required=True, help="Administrator display name")
    args = parser.parse_args()
    email = args.email.strip().lower()
    name = args.name.strip()
    if not name:
        parser.error("Name cannot be blank.")
    if "@" not in email:
        parser.error("Provide a valid email address.")

    with SessionLocal() as db:
        account = db.scalar(select(User).where(User.email == email))
        if account is not None:
            confirmation = input(
                f"Promote existing account {email} to platform administrator? Type the email to confirm: "
            ).strip().lower()
            if confirmation != email:
                parser.error("Email confirmation did not match; no account was changed.")

    password = getpass.getpass("Set administrator password (12+ characters): ")
    if len(password) < 12:
        parser.error("Password must contain at least 12 characters.")

    with SessionLocal() as db:
        admin = db.scalar(select(User).where(User.email == email))
        created = admin is None
        if admin is None:
            admin = User(name=name, email=email, password_hash="", role=UserRole.PLATFORM_ADMIN)
            db.add(admin)
        admin.name = name
        admin.password_hash = PasswordHash.recommended().hash(password)
        admin.role = UserRole.PLATFORM_ADMIN
        db.commit()
    action = "created" if created else "promoted"
    print(f"Platform administrator account {action} for {email}.")


if __name__ == "__main__":
    main()
