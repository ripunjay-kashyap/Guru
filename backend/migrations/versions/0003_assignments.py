"""problems that a teacher sets for a class"""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "assignments",
        sa.Column("id", sa.String(length=32), nullable=False),
        sa.Column("class_id", sa.String(length=32), nullable=False),
        sa.Column("title", sa.String(length=80), nullable=False),
        sa.Column("problem_text", sa.Text(), nullable=False),
        sa.Column("due_on", sa.Date(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["class_id"], ["classrooms.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_assignments_class_id", "assignments", ["class_id"])
    # Plain SQL, because Alembic would copy the table to add a foreign key, and dropping the old copy would take the
    # turns, boards and mistakes that point to it along.
    op.execute("ALTER TABLE worksheets ADD COLUMN assignment_id VARCHAR(32) REFERENCES assignments (id)")
    op.create_index("ix_worksheets_assignment_student", "worksheets", ["assignment_id", "student_id"], unique=True)


def downgrade() -> None:
    raise NotImplementedError("Restore a backup to go back before assignments.")
