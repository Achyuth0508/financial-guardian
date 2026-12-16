"""Foundation: roles, users, jobs, append-only audit_events, least-privilege grants.

Revision ID: 0001_foundation
Revises:
Create Date: 2026-12-17
"""

import os

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op
from app.security.permissions import ROLE_PERMISSIONS

revision = "0001_foundation"
down_revision = None
branch_labels = None
depends_on = None


def _app_role() -> str:
    role = os.environ.get("APP_DB_USER", "fg_app")
    if not role.replace("_", "").isalnum():  # it is interpolated into SQL below
        raise ValueError(f"Invalid APP_DB_USER: {role!r}")
    return role


def upgrade() -> None:
    op.create_table(
        "roles",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("name", sa.String(40), nullable=False, unique=True),
        sa.Column("description", sa.String(255), nullable=False, server_default=""),
        sa.Column("permissions", postgresql.JSONB, nullable=False, server_default="[]"),
    )
    op.create_table(
        "users",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("email", sa.String(255), nullable=False, unique=True),
        sa.Column("full_name", sa.String(120), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("role_id", sa.Integer, sa.ForeignKey("roles.id"), nullable=False),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_users_email", "users", ["email"])
    op.create_index("ix_users_role_id", "users", ["role_id"])

    job_status = postgresql.ENUM("queued", "running", "succeeded", "failed", name="job_status")
    op.create_table(
        "jobs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("job_type", sa.String(80), nullable=False),
        sa.Column("payload", postgresql.JSONB, nullable=False, server_default="{}"),
        sa.Column("status", job_status, nullable=False, server_default="queued"),
        sa.Column("attempts", sa.Integer, nullable=False, server_default="0"),
        sa.Column("result", postgresql.JSONB),
        sa.Column("error", sa.Text),
        sa.Column("created_by", sa.Integer, sa.ForeignKey("users.id")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_jobs_job_type", "jobs", ["job_type"])
    op.create_index("ix_jobs_status", "jobs", ["status"])

    op.create_table(
        "audit_events",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("ts", sa.DateTime(timezone=True), nullable=False),
        sa.Column("actor_id", sa.Integer),
        sa.Column("event_type", sa.String(80), nullable=False),
        sa.Column("entity_type", sa.String(60), nullable=False),
        sa.Column("entity_id", sa.String(80), nullable=False),
        sa.Column("payload", postgresql.JSONB, nullable=False, server_default="{}"),
        sa.Column("prev_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("hash", sa.String(64), nullable=False, unique=True),
    )
    op.create_index("ix_audit_events_ts", "audit_events", ["ts"])
    op.create_index("ix_audit_events_actor_id", "audit_events", ["actor_id"])
    op.create_index("ix_audit_events_event_type", "audit_events", ["event_type"])
    op.create_index("ix_audit_events_entity", "audit_events", ["entity_type", "entity_id"])

    # Append-only enforcement, layer 1: a trigger that rejects changes for
    # every role, including the owner (unless the owner disables it).
    op.execute("""
        CREATE FUNCTION audit_events_reject_mutation() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'audit_events is append-only (% rejected)', TG_OP;
        END
        $$ LANGUAGE plpgsql;
    """)
    op.execute("""
        CREATE TRIGGER audit_events_no_update_delete
        BEFORE UPDATE OR DELETE ON audit_events
        FOR EACH ROW EXECUTE FUNCTION audit_events_reject_mutation();
    """)
    op.execute("""
        CREATE TRIGGER audit_events_no_truncate
        BEFORE TRUNCATE ON audit_events
        FOR EACH STATEMENT EXECUTE FUNCTION audit_events_reject_mutation();
    """)

    # Seed roles (reference data, not demo data).
    roles = sa.table(
        "roles",
        sa.column("name", sa.String),
        sa.column("description", sa.String),
        sa.column("permissions", postgresql.JSONB),
    )
    op.bulk_insert(roles, [
        {"name": n, "description": r["description"], "permissions": r["permissions"]}
        for n, r in ROLE_PERMISSIONS.items()
    ])

    # Append-only enforcement, layer 2: the application role is not the
    # table owner, so it cannot disable triggers, and it gets no
    # UPDATE/DELETE/TRUNCATE on audit_events at all.
    app = _app_role()
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON roles, users, jobs TO {app}")
    op.execute(f"GRANT SELECT, INSERT ON audit_events TO {app}")
    op.execute(f"GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {app}")
    op.execute(f"GRANT SELECT ON alembic_version TO {app}")


def downgrade() -> None:
    op.drop_table("audit_events")
    op.execute("DROP FUNCTION IF EXISTS audit_events_reject_mutation()")
    op.drop_table("jobs")
    op.execute("DROP TYPE IF EXISTS job_status")
    op.drop_table("users")
    op.drop_table("roles")

