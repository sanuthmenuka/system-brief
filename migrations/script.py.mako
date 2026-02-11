"""${message}

Revision ID: ${up_revision}
Revises: ${down_revision | n,'None'}
Create Date: ${create_date}

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '${up_revision}'
down_revision = ${down_revision | repr}
branch_labels = ${branch_labels!r}
depends_on = ${depends_on!r}


def upgrade() -> None:
    ${upgrade()}


def downgrade() -> None:
    ${downgrade()}
