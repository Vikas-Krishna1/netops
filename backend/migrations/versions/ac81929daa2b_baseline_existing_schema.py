"""baseline existing schema

Revision ID: ac81929daa2b
Revises: 
Create Date: 2026-12-22 17:38:45.757099

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision: str = 'ac81929daa2b'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    from app.models import Base
    Base.metadata.create_all(bind=op.get_bind(), tables=[t for t in Base.metadata.sorted_tables if t.name != "users"], checkfirst=True)


def downgrade() -> None:
    """Downgrade schema."""
    pass
