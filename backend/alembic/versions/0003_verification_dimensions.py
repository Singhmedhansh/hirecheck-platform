"""store risk score, evidence coverage, availability and explanation per verification run

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-10 10:00:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table('verification_runs', schema=None) as batch_op:
        batch_op.add_column(sa.Column('risk_score', sa.Integer(), nullable=False, server_default='0'))
        batch_op.add_column(sa.Column('coverage_pct', sa.Integer(), nullable=False, server_default='0'))
        batch_op.add_column(sa.Column('availability', sa.String(length=20), nullable=False, server_default='unknown'))
        batch_op.add_column(sa.Column('explanation', sa.Text(), nullable=False, server_default=''))


def downgrade() -> None:
    with op.batch_alter_table('verification_runs', schema=None) as batch_op:
        batch_op.drop_column('explanation')
        batch_op.drop_column('availability')
        batch_op.drop_column('coverage_pct')
        batch_op.drop_column('risk_score')
