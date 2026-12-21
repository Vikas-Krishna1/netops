
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

DATABASE_URL = "postgresql+psycopg://vikaskrishna@localhost:5432/netops"

engine = create_engine(
    DATABASE_URL,
    echo=True
)

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False
)


def get_db():
    """Provide a database session to API endpoints."""
    db = SessionLocal()

    try:
        yield db
    finally:
        db.close()
