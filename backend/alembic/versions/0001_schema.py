"""schema

Revision ID: 0001
Revises:
Create Date: 2026-07-19
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UUID = postgresql.UUID(as_uuid=True)
JSONB = postgresql.JSONB()
TIMESTAMPTZ = sa.DateTime(timezone=True)


def created_at() -> sa.Column[object]:
    return sa.Column("created_at", TIMESTAMPTZ, server_default=sa.text("now()"), nullable=False)


def updated_at() -> sa.Column[object]:
    return sa.Column("updated_at", TIMESTAMPTZ, server_default=sa.text("now()"), nullable=False)


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", UUID, nullable=False),
        created_at(),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "topics",
        sa.Column("user_id", UUID, nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("goal", sa.Text(), nullable=False),
        sa.Column("deleted_at", TIMESTAMPTZ),
        sa.Column("id", UUID, nullable=False),
        created_at(),
        updated_at(),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="topics_user_id_fkey", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "user_id", name="topics_id_user_id_key"),
    )
    op.create_index("ix_topics_user_id", "topics", ["user_id"], unique=False)

    op.create_table(
        "studies",
        sa.Column("user_id", UUID, nullable=False),
        sa.Column("topic_id", UUID),
        sa.Column("plan_item_id", UUID),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("language", sa.Text(), nullable=False),
        sa.Column("canvas_version", sa.Integer(), nullable=False),
        sa.Column("thread_summary", JSONB),
        sa.Column("summary_through_run_seq", sa.Integer()),
        sa.Column("last_activity_at", TIMESTAMPTZ, nullable=False),
        sa.Column("deleted_at", TIMESTAMPTZ),
        sa.Column("id", UUID, nullable=False),
        created_at(),
        updated_at(),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="studies_user_id_fkey", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["topic_id", "user_id"],
            ["topics.id", "topics.user_id"],
            name="studies_topic_id_user_id_fkey",
            ondelete="SET NULL (topic_id)",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "user_id", name="studies_id_user_id_key"),
    )
    op.create_index("ix_studies_user_id", "studies", ["user_id"], unique=False)
    op.create_index("ix_studies_topic_id", "studies", ["topic_id"], unique=False)
    op.create_index("ix_studies_plan_item_id", "studies", ["plan_item_id"], unique=False)
    op.create_index(
        "ix_studies_user_id_last_activity_at_standalone",
        "studies",
        ["user_id", sa.text("last_activity_at DESC")],
        unique=False,
        postgresql_where=sa.text("topic_id IS NULL AND deleted_at IS NULL"),
    )
    op.create_index(
        "ix_studies_topic_id_last_activity_at",
        "studies",
        ["topic_id", sa.text("last_activity_at DESC")],
        unique=False,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    op.create_table(
        "runs",
        sa.Column("study_id", UUID, nullable=False),
        sa.Column("run_seq", sa.Integer(), nullable=False),
        sa.Column("trigger", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("client_message_id", UUID),
        sa.Column("model_messages", JSONB, nullable=False),
        sa.Column("schema_version", sa.Integer(), nullable=False),
        sa.Column("usage", JSONB),
        sa.Column("error_code", sa.Text()),
        sa.Column("error_detail", sa.Text()),
        sa.Column("started_at", TIMESTAMPTZ),
        sa.Column("completed_at", TIMESTAMPTZ),
        sa.Column("id", UUID, nullable=False),
        created_at(),
        updated_at(),
        sa.CheckConstraint(
            "trigger IN ('message', 'interaction', 'lesson_start', 'source_ready')",
            name="runs_trigger_check",
        ),
        sa.CheckConstraint(
            "status IN ('queued', 'running', 'cancel_requested', 'completed', 'failed', 'cancelled')",
            name="runs_status_check",
        ),
        sa.ForeignKeyConstraint(["study_id"], ["studies.id"], name="runs_study_id_fkey", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("study_id", "run_seq", name="runs_study_id_run_seq_key"),
    )
    op.create_index(
        "ix_runs_one_running_per_study",
        "runs",
        ["study_id"],
        unique=True,
        postgresql_where=sa.text("status = 'running'"),
    )
    op.create_index(
        "ix_runs_study_id_run_seq_desc",
        "runs",
        ["study_id", sa.text("run_seq DESC")],
        unique=False,
    )

    op.create_table(
        "canvas_blocks",
        sa.Column("study_id", UUID, nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("type", sa.Text(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("semantic_label", sa.Text(), nullable=False),
        sa.Column("payload", JSONB, nullable=False),
        sa.Column("source_refs", JSONB),
        sa.Column("degraded_from", sa.Text()),
        sa.Column("created_by_run_id", UUID),
        sa.Column("id", UUID, nullable=False),
        created_at(),
        updated_at(),
        sa.CheckConstraint(
            "type IN ('heading', 'text', 'callout', 'key_points', 'table', 'comparison', "
            "'timeline', 'chart', 'formula', 'code', 'image', 'flow', 'illustration', "
            "'quiz', 'predict_reveal', 'worked_example', 'misconception', 'analogy', 'plan')",
            name="canvas_blocks_type_check",
        ),
        sa.CheckConstraint(
            "status IN ('active', 'pending', 'degraded', 'failed')",
            name="canvas_blocks_status_check",
        ),
        sa.ForeignKeyConstraint(
            ["study_id"], ["studies.id"], name="canvas_blocks_study_id_fkey", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["created_by_run_id"],
            ["runs.id"],
            name="canvas_blocks_created_by_run_id_fkey",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "study_id",
            "position",
            name="canvas_blocks_study_id_position_key",
            deferrable=True,
            initially="DEFERRED",
        ),
    )
    op.create_index("ix_canvas_blocks_created_by_run_id", "canvas_blocks", ["created_by_run_id"])

    op.create_table(
        "plans",
        sa.Column("origin_study_id", UUID),
        sa.Column("topic_id", UUID),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("latest_version", sa.Integer(), nullable=False),
        sa.Column("accepted_version", sa.Integer()),
        sa.Column("canvas_block_id", UUID),
        sa.Column("id", UUID, nullable=False),
        created_at(),
        updated_at(),
        sa.CheckConstraint("status IN ('draft', 'accepted')", name="plans_status_check"),
        sa.CheckConstraint(
            "status <> 'accepted' OR topic_id IS NOT NULL", name="plans_accepted_requires_topic_check"
        ),
        sa.ForeignKeyConstraint(
            ["origin_study_id"],
            ["studies.id"],
            name="plans_origin_study_id_fkey",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(["topic_id"], ["topics.id"], name="plans_topic_id_fkey", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["canvas_block_id"],
            ["canvas_blocks.id"],
            name="plans_canvas_block_id_fkey",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_plans_origin_study_id", "plans", ["origin_study_id"], unique=False)
    op.create_index("ix_plans_topic_id", "plans", ["topic_id"], unique=False)
    op.create_index("ix_plans_canvas_block_id", "plans", ["canvas_block_id"], unique=False)
    op.create_index(
        "ix_plans_one_accepted_per_topic",
        "plans",
        ["topic_id"],
        unique=True,
        postgresql_where=sa.text("status = 'accepted'"),
    )

    op.create_table(
        "plan_versions",
        sa.Column("plan_id", UUID, nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("snapshot", JSONB, nullable=False),
        sa.Column("id", UUID, nullable=False),
        created_at(),
        sa.ForeignKeyConstraint(
            ["plan_id"], ["plans.id"], name="plan_versions_plan_id_fkey", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("plan_id", "version", name="plan_versions_plan_id_version_key"),
    )

    op.create_table(
        "plan_items",
        sa.Column("plan_id", UUID, nullable=False),
        sa.Column("item_key", sa.Text(), nullable=False),
        sa.Column("retired_at", TIMESTAMPTZ),
        sa.Column("id", UUID, nullable=False),
        created_at(),
        updated_at(),
        sa.ForeignKeyConstraint(
            ["plan_id"], ["plans.id"], name="plan_items_plan_id_fkey", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("plan_id", "item_key", name="plan_items_plan_id_item_key_key"),
    )
    op.create_foreign_key(
        "plans_id_accepted_version_fkey",
        "plans",
        "plan_versions",
        ["id", "accepted_version"],
        ["plan_id", "version"],
        ondelete="RESTRICT",
    )
    op.create_foreign_key(
        "studies_plan_item_id_fkey", "studies", "plan_items", ["plan_item_id"], ["id"], ondelete="SET NULL"
    )

    op.create_table(
        "plan_item_coverage",
        sa.Column("plan_item_id", UUID, nullable=False),
        sa.Column("state", sa.Text(), nullable=False),
        sa.Column("evidence_summary", sa.Text()),
        sa.Column("evidence_study_id", UUID),
        created_at(),
        updated_at(),
        sa.CheckConstraint(
            "state IN ('not_started', 'in_progress', 'covered')", name="plan_item_coverage_state_check"
        ),
        sa.ForeignKeyConstraint(
            ["plan_item_id"],
            ["plan_items.id"],
            name="plan_item_coverage_plan_item_id_fkey",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["evidence_study_id"],
            ["studies.id"],
            name="plan_item_coverage_evidence_study_id_fkey",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("plan_item_id"),
    )
    op.create_index(
        "ix_plan_item_coverage_evidence_study_id", "plan_item_coverage", ["evidence_study_id"]
    )

    op.create_table(
        "study_messages",
        sa.Column("study_id", UUID, nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("run_id", UUID),
        sa.Column("role", sa.Text(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("pinned_block_id", UUID),
        sa.Column("id", UUID, nullable=False),
        created_at(),
        sa.CheckConstraint("role IN ('user', 'assistant')", name="study_messages_role_check"),
        sa.ForeignKeyConstraint(
            ["study_id"], ["studies.id"], name="study_messages_study_id_fkey", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["run_id"], ["runs.id"], name="study_messages_run_id_fkey", ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["pinned_block_id"],
            ["canvas_blocks.id"],
            name="study_messages_pinned_block_id_fkey",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("study_id", "seq", name="study_messages_study_id_seq_key"),
    )
    op.create_index("ix_study_messages_run_id", "study_messages", ["run_id"])
    op.create_index("ix_study_messages_pinned_block_id", "study_messages", ["pinned_block_id"])

    op.create_table(
        "run_events",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("study_id", UUID, nullable=False),
        sa.Column("event_seq", sa.Integer(), nullable=False),
        sa.Column("run_id", UUID),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("payload", JSONB, nullable=False),
        created_at(),
        sa.ForeignKeyConstraint(
            ["study_id"], ["studies.id"], name="run_events_study_id_fkey", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["run_id"], ["runs.id"], name="run_events_run_id_fkey", ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("study_id", "event_seq", name="run_events_study_id_event_seq_key"),
    )
    op.create_index("ix_run_events_run_id", "run_events", ["run_id"])

    op.create_table(
        "interaction_events",
        sa.Column("event_id", UUID, nullable=False),
        sa.Column("study_id", UUID, nullable=False),
        sa.Column("block_id", UUID, nullable=False),
        sa.Column("block_revision", sa.Integer(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("payload", JSONB, nullable=False),
        sa.Column("delivery", sa.Text(), nullable=False),
        sa.Column("claimed_by_run_id", UUID),
        sa.Column("claimed_at", TIMESTAMPTZ),
        sa.Column("consumed_at", TIMESTAMPTZ),
        sa.Column("occurred_at", TIMESTAMPTZ, nullable=False),
        created_at(),
        updated_at(),
        sa.CheckConstraint("delivery IN ('queued', 'immediate')", name="interaction_events_delivery_check"),
        sa.ForeignKeyConstraint(
            ["study_id"], ["studies.id"], name="interaction_events_study_id_fkey", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["block_id"],
            ["canvas_blocks.id"],
            name="interaction_events_block_id_fkey",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["claimed_by_run_id"],
            ["runs.id"],
            name="interaction_events_claimed_by_run_id_fkey",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("event_id"),
    )
    op.create_index("ix_interaction_events_study_id", "interaction_events", ["study_id"])
    op.create_index("ix_interaction_events_block_id", "interaction_events", ["block_id"])
    op.create_index(
        "ix_interaction_events_claimed_by_run_id", "interaction_events", ["claimed_by_run_id"]
    )
    op.create_index(
        "ix_interaction_events_closed_attempt_per_block_revision",
        "interaction_events",
        ["block_id", "block_revision"],
        unique=True,
        postgresql_where=sa.text("kind IN ('quiz_answer', 'predict_reveal_flip')"),
    )
    op.create_index(
        "ix_interaction_events_pending_by_study",
        "interaction_events",
        ["study_id"],
        unique=False,
        postgresql_where=sa.text("consumed_at IS NULL"),
    )

    op.create_table(
        "illustration_jobs",
        sa.Column("study_id", UUID, nullable=False),
        sa.Column("block_id", UUID, nullable=False),
        sa.Column("expected_block_revision", sa.Integer(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("request", JSONB, nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("error_code", sa.Text()),
        sa.Column("started_at", TIMESTAMPTZ),
        sa.Column("completed_at", TIMESTAMPTZ),
        sa.Column("id", UUID, nullable=False),
        created_at(),
        updated_at(),
        sa.CheckConstraint(
            "status IN ('queued', 'running', 'succeeded', 'failed', 'interrupted')",
            name="illustration_jobs_status_check",
        ),
        sa.ForeignKeyConstraint(
            ["study_id"], ["studies.id"], name="illustration_jobs_study_id_fkey", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["block_id"],
            ["canvas_blocks.id"],
            name="illustration_jobs_block_id_fkey",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_illustration_jobs_study_id", "illustration_jobs", ["study_id"])
    op.create_index("ix_illustration_jobs_block_id", "illustration_jobs", ["block_id"])
    op.create_index(
        "ix_illustration_jobs_active_by_study",
        "illustration_jobs",
        ["study_id"],
        unique=False,
        postgresql_where=sa.text("status IN ('queued', 'running')"),
    )

    op.create_table(
        "sources",
        sa.Column("user_id", UUID, nullable=False),
        sa.Column("study_id", UUID),
        sa.Column("topic_id", UUID),
        sa.Column("filename", sa.Text(), nullable=False),
        sa.Column("storage_key", sa.Text(), nullable=False),
        sa.Column("mime", sa.Text(), nullable=False),
        sa.Column("bytes", sa.BigInteger(), nullable=False),
        sa.Column("content_hash", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("error_code", sa.Text()),
        sa.Column("page_count", sa.Integer()),
        sa.Column("token_count", sa.Integer()),
        sa.Column("deleted_at", TIMESTAMPTZ),
        sa.Column("id", UUID, nullable=False),
        created_at(),
        updated_at(),
        sa.CheckConstraint("num_nonnulls(study_id, topic_id) = 1", name="sources_single_owner_check"),
        sa.CheckConstraint(
            "status IN ('uploaded', 'parsing', 'ready', 'failed')", name="sources_status_check"
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="sources_user_id_fkey", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["study_id", "user_id"],
            ["studies.id", "studies.user_id"],
            name="sources_study_id_user_id_fkey",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["topic_id", "user_id"],
            ["topics.id", "topics.user_id"],
            name="sources_topic_id_user_id_fkey",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_sources_user_id", "sources", ["user_id"])
    op.create_index("ix_sources_study_id", "sources", ["study_id"])
    op.create_index("ix_sources_topic_id", "sources", ["topic_id"])

    op.create_table(
        "source_pages",
        sa.Column("source_id", UUID, nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("title", sa.Text()),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("notes", sa.Text()),
        sa.Column("token_count", sa.Integer(), nullable=False),
        sa.Column("id", UUID, nullable=False),
        created_at(),
        sa.ForeignKeyConstraint(
            ["source_id"], ["sources.id"], name="source_pages_source_id_fkey", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("source_id", "number", name="source_pages_source_id_number_key"),
    )

    op.create_table(
        "source_assets",
        sa.Column("source_id", UUID, nullable=False),
        sa.Column("page_number", sa.Integer(), nullable=False),
        sa.Column("idx", sa.Integer(), nullable=False),
        sa.Column("path", sa.Text(), nullable=False),
        sa.Column("mime", sa.Text(), nullable=False),
        sa.Column("id", UUID, nullable=False),
        created_at(),
        sa.ForeignKeyConstraint(
            ["source_id"], ["sources.id"], name="source_assets_source_id_fkey", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "source_id", "page_number", "idx", name="source_assets_source_id_page_number_idx_key"
        ),
    )

    op.create_table(
        "learner_notes",
        sa.Column("user_id", UUID, nullable=False),
        sa.Column("scope", sa.Text(), nullable=False),
        sa.Column("topic_id", UUID),
        sa.Column("concept_key", sa.Text(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("observation", sa.Text(), nullable=False),
        sa.Column("basis", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("evidence_refs", JSONB, nullable=False),
        sa.Column("last_observed_at", TIMESTAMPTZ, nullable=False),
        sa.Column("id", UUID, nullable=False),
        created_at(),
        updated_at(),
        sa.CheckConstraint("scope IN ('user', 'topic')", name="learner_notes_scope_check"),
        sa.CheckConstraint(
            "kind IN ('struggle', 'misconception', 'clicked', 'prior_knowledge', 'goal_constraint', "
            "'preference')",
            name="learner_notes_kind_check",
        ),
        sa.CheckConstraint("basis IN ('stated', 'inferred')", name="learner_notes_basis_check"),
        sa.CheckConstraint(
            "status IN ('active', 'resolved', 'superseded')", name="learner_notes_status_check"
        ),
        sa.CheckConstraint(
            "(scope = 'user') = (topic_id IS NULL)", name="learner_notes_scope_topic_id_check"
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="learner_notes_user_id_fkey", ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["topic_id", "user_id"],
            ["topics.id", "topics.user_id"],
            name="learner_notes_topic_id_user_id_fkey",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_learner_notes_user_id", "learner_notes", ["user_id"])
    op.create_index(
        "ix_learner_notes_user_scope_active",
        "learner_notes",
        ["user_id"],
        postgresql_where=sa.text("scope = 'user' AND status = 'active'"),
    )
    op.create_index(
        "ix_learner_notes_topic_id_status", "learner_notes", ["topic_id", "status"], unique=False
    )
    op.create_index(
        "ix_learner_notes_user_scope_concept_kind",
        "learner_notes",
        ["user_id", "concept_key", "kind"],
        unique=True,
        postgresql_where=sa.text("scope = 'user'"),
    )
    op.create_index(
        "ix_learner_notes_topic_scope_concept_kind",
        "learner_notes",
        ["topic_id", "concept_key", "kind"],
        unique=True,
        postgresql_where=sa.text("scope = 'topic'"),
    )

    op.create_table(
        "patch_receipts",
        sa.Column("command_id", UUID, nullable=False),
        sa.Column("study_id", UUID, nullable=False),
        sa.Column("receipt", JSONB, nullable=False),
        created_at(),
        sa.ForeignKeyConstraint(
            ["study_id"], ["studies.id"], name="patch_receipts_study_id_fkey", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("command_id"),
    )
    op.create_index("ix_patch_receipts_study_id", "patch_receipts", ["study_id"])


def downgrade() -> None:
    op.drop_index("ix_patch_receipts_study_id", table_name="patch_receipts")
    op.drop_table("patch_receipts")
    op.drop_index("ix_learner_notes_topic_scope_concept_kind", table_name="learner_notes")
    op.drop_index("ix_learner_notes_user_scope_concept_kind", table_name="learner_notes")
    op.drop_index("ix_learner_notes_topic_id_status", table_name="learner_notes")
    op.drop_index("ix_learner_notes_user_scope_active", table_name="learner_notes")
    op.drop_index("ix_learner_notes_user_id", table_name="learner_notes")
    op.drop_table("learner_notes")
    op.drop_table("source_assets")
    op.drop_table("source_pages")
    op.drop_index("ix_sources_topic_id", table_name="sources")
    op.drop_index("ix_sources_study_id", table_name="sources")
    op.drop_index("ix_sources_user_id", table_name="sources")
    op.drop_table("sources")
    op.drop_index("ix_illustration_jobs_active_by_study", table_name="illustration_jobs")
    op.drop_index("ix_illustration_jobs_block_id", table_name="illustration_jobs")
    op.drop_index("ix_illustration_jobs_study_id", table_name="illustration_jobs")
    op.drop_table("illustration_jobs")
    op.drop_index("ix_interaction_events_pending_by_study", table_name="interaction_events")
    op.drop_index(
        "ix_interaction_events_closed_attempt_per_block_revision", table_name="interaction_events"
    )
    op.drop_index("ix_interaction_events_claimed_by_run_id", table_name="interaction_events")
    op.drop_index("ix_interaction_events_block_id", table_name="interaction_events")
    op.drop_index("ix_interaction_events_study_id", table_name="interaction_events")
    op.drop_table("interaction_events")
    op.drop_index("ix_run_events_run_id", table_name="run_events")
    op.drop_table("run_events")
    op.drop_index("ix_study_messages_pinned_block_id", table_name="study_messages")
    op.drop_index("ix_study_messages_run_id", table_name="study_messages")
    op.drop_table("study_messages")
    op.drop_index("ix_plan_item_coverage_evidence_study_id", table_name="plan_item_coverage")
    op.drop_table("plan_item_coverage")
    op.drop_constraint("studies_plan_item_id_fkey", "studies", type_="foreignkey")
    op.drop_constraint("plans_id_accepted_version_fkey", "plans", type_="foreignkey")
    op.drop_table("plan_items")
    op.drop_table("plan_versions")
    op.drop_index("ix_plans_one_accepted_per_topic", table_name="plans")
    op.drop_index("ix_plans_canvas_block_id", table_name="plans")
    op.drop_index("ix_plans_topic_id", table_name="plans")
    op.drop_index("ix_plans_origin_study_id", table_name="plans")
    op.drop_table("plans")
    op.drop_index("ix_canvas_blocks_created_by_run_id", table_name="canvas_blocks")
    op.drop_table("canvas_blocks")
    op.drop_index("ix_runs_study_id_run_seq_desc", table_name="runs")
    op.drop_index("ix_runs_one_running_per_study", table_name="runs")
    op.drop_table("runs")
    op.drop_index("ix_studies_topic_id_last_activity_at", table_name="studies")
    op.drop_index("ix_studies_user_id_last_activity_at_standalone", table_name="studies")
    op.drop_index("ix_studies_plan_item_id", table_name="studies")
    op.drop_index("ix_studies_topic_id", table_name="studies")
    op.drop_index("ix_studies_user_id", table_name="studies")
    op.drop_table("studies")
    op.drop_index("ix_topics_user_id", table_name="topics")
    op.drop_table("topics")
    op.drop_table("users")
