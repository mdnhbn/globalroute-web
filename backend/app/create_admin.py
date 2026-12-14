import logging
from argparse import ArgumentParser
from getpass import getpass

from email_validator import EmailNotValidError, validate_email
from sqlalchemy.exc import IntegrityError

from app.config import settings
from app.database import SessionLocal, initialize_database
from app.models.user import AccountStatus, User, UserRole
from app.security import hash_password

logger = logging.getLogger(__name__)


def _create_admin(db, email: str, name: str, password: str) -> None:
    db.add(
        User(
            full_name=name,
            email=email,
            whatsapp_number="",
            country="",
            preferred_language="en",
            hashed_password=hash_password(password),
            role=UserRole.ADMIN,
            status=AccountStatus.ACTIVE,
            is_active=True,
        )
    )
    db.commit()


def ensure_admin_from_env() -> None:
    """Create the first administrator from ADMIN_EMAIL/ADMIN_PASSWORD.

    No-op unless both settings are present. Never modifies an existing
    account and never raises: a bad bootstrap value must not stop the API
    from starting. Call after initialize_database().
    """
    email_raw = settings.ADMIN_EMAIL.strip()
    password = settings.ADMIN_PASSWORD
    if not email_raw or not password:
        return

    try:
        email = validate_email(email_raw, check_deliverability=False).normalized.lower()
    except EmailNotValidError:
        logger.warning("ADMIN_EMAIL is not a valid email address; admin bootstrap skipped.")
        return
    if not 16 <= len(password) <= 128 or not password.strip():
        logger.warning("ADMIN_PASSWORD must contain 16 to 128 characters; admin bootstrap skipped.")
        return
    name = settings.ADMIN_NAME.strip() or "GlobalRoute Admin"
    if not 2 <= len(name) <= 150:
        name = "GlobalRoute Admin"

    try:
        with SessionLocal() as db:
            existing = db.query(User).filter(User.email == email).first()
            if existing is not None:
                if existing.role != UserRole.ADMIN:
                    logger.warning(
                        "ADMIN_EMAIL belongs to a non-admin account; admin bootstrap skipped."
                    )
                return
            _create_admin(db, email, name, password)
    except IntegrityError:
        logger.warning("Admin bootstrap hit a conflicting account; skipped.")
        return
    logger.info("An administrator was created for %s from environment settings.", email)


def main():
    parser = ArgumentParser(description="Create a new GlobalRoute administrator.")
    parser.add_argument("--email", required=True, help="Email address for a new account")
    parser.add_argument("--name", default="GlobalRoute Admin", help="Display name")
    args = parser.parse_args()

    try:
        email = validate_email(args.email.strip(), check_deliverability=False).normalized.lower()
    except EmailNotValidError as exc:
        parser.error(str(exc))

    name = args.name.strip()
    if not 2 <= len(name) <= 150:
        parser.error("the display name must contain 2 to 150 characters")

    password = getpass("New admin password: ")
    if not 16 <= len(password) <= 128 or not password.strip():
        parser.error("the password must contain 16 to 128 characters")
    if password != getpass("Confirm admin password: "):
        parser.error("the passwords do not match")

    initialize_database()
    with SessionLocal() as db:
        if db.query(User).filter(User.email == email).first() is not None:
            parser.error("an account with this email already exists")

        try:
            _create_admin(db, email, name, password)
        except IntegrityError:
            parser.error("could not create the account; confirm the email is unused")

    print(f"An administrator was created for {email}.")


if __name__ == "__main__":
    main()
