"""Fix fingerprint_hash index - use hash instead of btree

Revision ID: 003_fp_index
Revises: 002_fp_text
Create Date: 2026-03-09

"""
from typing import Sequence, Union

from alembic import op

revision: str = '003_fp_index'
down_revision: Union[str, None] = '002_fp_text'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Drop the composite index and btree index on fingerprint_hash
    op.drop_index('ix_fingerprint_hash_offset', table_name='audio_fingerprints')
    op.drop_index('ix_audio_fingerprints_fingerprint_hash', table_name='audio_fingerprints')

    # Create hash index instead (supports TEXT of any length)
    op.execute(
        'CREATE INDEX ix_audio_fingerprints_fingerprint_hash '
        'ON audio_fingerprints USING hash (fingerprint_hash)'
    )


def downgrade() -> None:
    op.drop_index('ix_audio_fingerprints_fingerprint_hash', table_name='audio_fingerprints')
    op.create_index(
        'ix_audio_fingerprints_fingerprint_hash',
        'audio_fingerprints',
        ['fingerprint_hash'],
    )
    op.create_index(
        'ix_fingerprint_hash_offset',
        'audio_fingerprints',
        ['fingerprint_hash', 'offset'],
    )
