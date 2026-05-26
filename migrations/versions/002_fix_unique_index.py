"""Fix: replace unique index with regular index for contradiction support.

The unique index ix_memories_subject_key prevents multiple memories
with the same (subject_id, key) — but contradiction resolution
requires allowing multiple versions of the same key.

Revision ID: 002
Revises: 001
Create Date: 2026-05-27
"""
from typing import Sequence, Union
from alembic import op

revision: str = "002"
down_revision: Union[str, None] = "001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_index("ix_memories_subject_key", table_name="memories")
    op.create_index("ix_memories_subject_key", "memories", ["subject_id", "key"])


def downgrade() -> None:
    op.drop_index("ix_memories_subject_key", table_name="memories")
    op.create_index("ix_memories_subject_key", "memories", ["subject_id", "key"], unique=True)
