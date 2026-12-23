
import getpass
import sys

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models import User


def create_admin():
    username = input("Admin username: ").strip()
    email = input("Admin email: ").strip().lower()

    if not username or not email:
        print("Username and email are required.")
        return

    password = getpass.getpass("Admin password: ")
    confirmation = getpass.getpass("Confirm password: ")

    if password != confirmation:
        print("Passwords do not match.")
        return

    if len(password) < 12:
        print("Password must contain at least 12 characters.")
        return

    db = SessionLocal()

    try:
        existing_admin = db.scalar(
            select(User.id).where(User.role == "admin").limit(1)
        )

        if existing_admin is not None:
            print("An administrator already exists. Bootstrap refused.")
            return

        duplicate = db.scalar(
            select(User.id).where(
                (func.lower(User.username) == username.lower())
                | (func.lower(User.email) == email)
            ).limit(1)
        )

        if duplicate is not None:
            print("That username or email is already registered.")
            return

        admin = User(
            username=username,
            email=email,
            hashed_password=hash_password(password),
            role="admin",
            is_active=True,
        )

        db.add(admin)
        db.commit()

        print(f"Administrator '{username}' created successfully.")

    except IntegrityError:
        db.rollback()
        print("Account creation failed: username or email may already exist.")

    except Exception:
        db.rollback()
        print("Account creation failed. Check the database configuration.")
        sys.exit(1)

    finally:
        db.close()


if __name__ == "__main__":
    create_admin()
