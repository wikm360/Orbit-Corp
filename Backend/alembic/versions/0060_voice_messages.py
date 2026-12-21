"""chat voice messages: audio_path/audio_duration_seconds/audio_peaks/transcription_status on messages

Revision ID: 0060_voice_messages
Revises: 0059_dp_project_match
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql as pg

revision: str = "0060_voice_messages"
down_revision: Union[str, None] = "0059_dp_project_match"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # A voice message is a regular Message whose `content` holds the transcript; these columns carry the clip itself.
    op.add_column("messages", sa.Column("audio_path", sa.String(512), nullable=True))
    op.add_column("messages", sa.Column("audio_duration_seconds", sa.Float(), nullable=True))
    op.add_column("messages", sa.Column("audio_peaks", pg.JSONB(), nullable=True))
    # completed | failed; NULL for text-only messages. A plain string like `status`, so a new state never needs an ALTER TYPE.
    op.add_column("messages", sa.Column("transcription_status", sa.String(16), nullable=True))


def downgrade() -> None:
    op.drop_column("messages", "transcription_status")
    op.drop_column("messages", "audio_peaks")
    op.drop_column("messages", "audio_duration_seconds")
    op.drop_column("messages", "audio_path")
