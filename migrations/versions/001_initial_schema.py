"""Initial schema — memories, events, relations, subjects + indexes

Revision ID: 001
Revises:
Create Date: 2026-05-26
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from pgvector.sqlalchemy import Vector

from api.config import settings

revision: str = "001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "subjects",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("type", sa.String(16), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("extra", sa.JSON(), server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    op.create_table(
        "memories",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("subject_id", sa.String(64), nullable=False, index=True),
        sa.Column("scope", sa.String(16), nullable=False),
        sa.Column("type", sa.String(16), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="active"),
        sa.Column("key", sa.String(255), nullable=False),
        sa.Column("value", sa.Text(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False, server_default="0.5"),
        sa.Column("importance", sa.Float(), nullable=False, server_default="0.5"),
        sa.Column("access_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("source", sa.String(16), nullable=False, server_default="inferred"),
        sa.Column("valid_from", sa.DateTime(timezone=True), nullable=True),
        sa.Column("valid_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), onupdate=sa.func.now()),
        sa.Column("embedding", Vector(settings.embedding_dim), nullable=True),
        sa.Column("recency_score", sa.Float(), nullable=False, server_default="1.0"),
        sa.Column("frequency_score", sa.Float(), nullable=False, server_default="0.0"),
    )

    op.create_table(
        "memory_events",
        sa.Column("id", sa.BigInteger(), autoincrement=True, primary_key=True),
        sa.Column("memory_id", sa.String(32), nullable=False),
        sa.Column("event_type", sa.String(32), nullable=False),
        sa.Column("previous_value", sa.JSON(), nullable=True),
        sa.Column("new_value", sa.JSON(), nullable=True),
        sa.Column("actor", sa.String(64), nullable=False),
        sa.Column("timestamp", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    op.create_table(
        "memory_relations",
        sa.Column("from_memory_id", sa.String(32), nullable=False),
        sa.Column("to_memory_id", sa.String(32), nullable=False),
        sa.Column("relation_type", sa.String(32), nullable=False),
        sa.Column("weight", sa.Float(), nullable=False, server_default="1.0"),
        sa.PrimaryKeyConstraint("from_memory_id", "to_memory_id", "relation_type"),
    )

    # Indexes (Section 13.1)
    op.create_index("ix_memories_subject_scope_status", "memories", ["subject_id", "scope", "status"])
    op.execute("CREATE INDEX ix_memories_embedding_ivfflat ON memories USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100)")
    op.create_index("ix_memories_subject_key", "memories", ["subject_id", "key"], unique=True)
    op.create_index("ix_memories_session_active", "memories", ["scope", "status"], postgresql_where=sa.text("scope = 'session' AND status = 'active'"))
    op.create_index("ix_memory_relations_from", "memory_relations", ["from_memory_id"])
    op.create_index("ix_memory_relations_to", "memory_relations", ["to_memory_id"])
    op.create_index("ix_memory_events_memory_ts", "memory_events", ["memory_id", sa.text("timestamp DESC")])
    op.execute("CREATE INDEX ix_memory_events_ts_brin ON memory_events USING BRIN (timestamp)")


def downgrade() -> None:
    op.drop_table("memory_relations")
    op.drop_table("memory_events")
    op.drop_table("memories")
    op.drop_table("subjects")
    op.execute("DROP EXTENSION IF EXISTS vector")
