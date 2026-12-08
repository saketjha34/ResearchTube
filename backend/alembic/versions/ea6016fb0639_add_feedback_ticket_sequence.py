"""add_feedback_ticket_sequence

Revision ID: ea6016fb0639
Revises: 4ae5d99e3708
Create Date: 2026-12-08 12:17:47.556995

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import pgvector.sqlalchemy


# revision identifiers, used by Alembic.
revision: str = 'ea6016fb0639'
down_revision: Union[str, None] = '4ae5d99e3708'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        CREATE SEQUENCE IF NOT EXISTS feedback_ticket_number_seq
        START WITH 1
        INCREMENT BY 1;
        """
    )
    op.execute(
        """
        SELECT setval(
            'feedback_ticket_number_seq',
            COALESCE(
                (SELECT MAX(NULLIF(regexp_replace(ticket_number, '[^0-9]', '', 'g'), '')::bigint)
                 FROM feedback_tickets),
                0
            ) + 1,
            false
        );
        """
    )


def downgrade() -> None:
    op.execute("DROP SEQUENCE IF EXISTS feedback_ticket_number_seq;")
