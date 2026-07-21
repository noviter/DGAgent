"""Initial MVP run, event, service card, review and import tables."""

from alembic import op
import sqlalchemy as sa


revision = "20260713_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    existing = set(sa.inspect(op.get_bind()).get_table_names())
    if "agent_run" not in existing:
        op.create_table(
            "agent_run",
            sa.Column("id", sa.String(64), primary_key=True),
            sa.Column("question", sa.Text(), nullable=False),
            sa.Column("target_user", sa.String(120), nullable=False),
            sa.Column("status", sa.String(32), nullable=False),
            sa.Column("scenario_type", sa.String(64), nullable=False),
            sa.Column("result", sa.JSON(), nullable=False),
            sa.Column("error_message", sa.Text(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("completed_at", sa.DateTime(timezone=True)),
        )
    if "agent_step" not in existing:
        op.create_table(
            "agent_step",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("run_id", sa.String(64), sa.ForeignKey("agent_run.id", ondelete="CASCADE"), nullable=False),
            sa.Column("sequence", sa.Integer(), nullable=False),
            sa.Column("step", sa.String(80), nullable=False),
            sa.Column("status", sa.String(32), nullable=False),
            sa.Column("message", sa.Text(), nullable=False),
            sa.Column("payload", sa.JSON(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
    for name, columns in {
        "generated_service_card": [sa.Column("id", sa.String(64), primary_key=True), sa.Column("run_id", sa.String(64), nullable=False), sa.Column("data", sa.JSON(), nullable=False)],
        "import_job": [sa.Column("id", sa.String(64), primary_key=True), sa.Column("file_name", sa.String(260), nullable=False), sa.Column("status", sa.String(32), nullable=False), sa.Column("summary", sa.JSON(), nullable=False), sa.Column("error_message", sa.Text(), nullable=False), sa.Column("completed_at", sa.DateTime(timezone=True))],
    }.items():
        if name not in existing:
            op.create_table(name, *columns, sa.Column("created_at", sa.DateTime(timezone=True), nullable=False))
    if "mapping_review" not in existing:
        op.create_table(
            "mapping_review",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("mapping_id", sa.String(64), nullable=False),
            sa.Column("decision", sa.String(32), nullable=False),
            sa.Column("target_concept", sa.String(120), nullable=False),
            sa.Column("comment", sa.Text(), nullable=False),
            sa.Column("reviewer", sa.String(120), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
    _ensure_index("ix_agent_step_run_id", "agent_step", ["run_id"])
    _ensure_index("ix_generated_service_card_run_id", "generated_service_card", ["run_id"])
    _ensure_index("ix_mapping_review_mapping_id", "mapping_review", ["mapping_id"])


def downgrade() -> None:
    existing = set(sa.inspect(op.get_bind()).get_table_names())
    for table in ["mapping_review", "import_job", "generated_service_card", "agent_step", "agent_run"]:
        if table in existing:
            op.drop_table(table)


def _ensure_index(name: str, table: str, columns: list[str]) -> None:
    inspector = sa.inspect(op.get_bind())
    existing = {item["name"] for item in inspector.get_indexes(table)}
    if name not in existing:
        op.create_index(name, table, columns, unique=False)
