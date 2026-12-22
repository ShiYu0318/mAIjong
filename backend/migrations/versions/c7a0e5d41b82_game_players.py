"""per-player hand results for profile statistics and history

Revision ID: c7a0e5d41b82
Revises: 9c41e2b7d5a3
Create Date: 2026-10-10 12:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from backend.history import backfill


revision: str = 'c7a0e5d41b82'
down_revision: Union[str, Sequence[str], None] = '9c41e2b7d5a3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('game_players',
    sa.Column('game_id', sa.String(length=36), nullable=False),
    sa.Column('seat', sa.SmallInteger(), nullable=False),
    sa.Column('user_id', sa.String(length=36), nullable=False),
    sa.Column('match_id', sa.String(length=36), nullable=False),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.Column('taken_over', sa.Boolean(), nullable=False),
    sa.Column('won', sa.Boolean(), nullable=False),
    sa.Column('self_draw', sa.Boolean(), nullable=False),
    sa.Column('dealt_in', sa.Boolean(), nullable=False),
    sa.Column('tai', sa.Integer(), nullable=False),
    sa.Column('score_change', sa.Integer(), nullable=False),
    sa.Column('tai_types', sa.JSON(), nullable=False),
    sa.Column('placement', sa.SmallInteger(), nullable=True),
    sa.ForeignKeyConstraint(['game_id'], ['games.id'], ),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
    sa.PrimaryKeyConstraint('game_id', 'seat')
    )
    op.create_index('ix_game_players_user_created', 'game_players', ['user_id', 'created_at'])
    if not op.get_context().as_sql:  # nothing to read when only printing the SQL
        backfill(op.get_bind())


def downgrade() -> None:
    op.drop_index('ix_game_players_user_created', table_name='game_players')
    op.drop_table('game_players')
