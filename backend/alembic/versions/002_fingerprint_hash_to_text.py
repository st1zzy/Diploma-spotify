"""Change fingerprint_hash from varchar(255) to text

Revision ID: 002_fp_text
Revises: 001_initial
Create Date: 2026-03-09

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '002_fp_text'
down_revision: Union[str, None] = '001_initial'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.alter_column(
        'audio_fingerprints',
        'fingerprint_hash',
        existing_type=sa.String(255),
        type_=sa.Text(),
        existing_nullable=False,
    )


def downgrade() -> None:
    op.alter_column(
        'audio_fingerprints',
        'fingerprint_hash',
        existing_type=sa.Text(),
        type_=sa.String(255),
        existing_nullable=False,
    )
