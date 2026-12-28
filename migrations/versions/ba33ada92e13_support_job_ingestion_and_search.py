"""Support job ingestion and search

Revision ID: ba33ada92e13
Revises: ffdfbd7c15b5
Create Date: 2026-12-28 23:26:57.107781

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "ba33ada92e13"
down_revision: Union[str, Sequence[str], None] = "ffdfbd7c15b5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Existing listings require a deliberate normalization and hash backfill.
    op.execute("""
        DO $$ BEGIN
          IF EXISTS (SELECT FROM companies) OR EXISTS (SELECT FROM jobs)
             OR EXISTS (SELECT FROM job_sources) THEN
            RAISE EXCEPTION 'Expected empty baseline tables. Backfill required before migrating.';
          END IF;
        END $$;
    """)
    op.create_table(
        "ingest_runs",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("source_id", sa.BigInteger(), nullable=False),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.Text(), server_default="running", nullable=False),
        sa.Column("http_status", sa.Integer(), nullable=True),
        sa.Column("items_seen", sa.Integer(), server_default="0", nullable=False),
        sa.Column("inserted", sa.Integer(), server_default="0", nullable=False),
        sa.Column("updated", sa.Integer(), server_default="0", nullable=False),
        sa.Column("unchanged", sa.Integer(), server_default="0", nullable=False),
        sa.Column("rejected", sa.Integer(), server_default="0", nullable=False),
        sa.Column("error_message", sa.String(length=500), nullable=True),
        sa.Column("watermark", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('running','success','partial','failed','skipped')",
            name="ck_ingest_runs_status",
        ),
        sa.ForeignKeyConstraint(
            ["source_id"],
            ["job_sources.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "raw_payloads",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("run_id", sa.BigInteger(), nullable=False),
        sa.Column("source_id", sa.BigInteger(), nullable=False),
        sa.Column("external_id", sa.Text(), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("payload_hash", sa.String(length=64), nullable=False),
        sa.Column(
            "fetched_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["ingest_runs.id"],
        ),
        sa.ForeignKeyConstraint(
            ["source_id"],
            ["job_sources.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "source_id",
            "external_id",
            "payload_hash",
            name="uq_raw_payloads_source_item_hash",
        ),
    )

    op.execute("""
        ALTER TABLE companies ADD COLUMN name_normalized text NOT NULL
            CONSTRAINT uq_companies_name_normalized UNIQUE
    """)
    op.alter_column("job_sources", "base_url", new_column_name="site_url")
    op.execute("""
        ALTER TABLE job_sources
          ADD COLUMN code text NOT NULL CONSTRAINT uq_job_sources_code UNIQUE,
          ADD COLUMN terms_url text NOT NULL,
          ADD COLUMN attribution_text text NOT NULL,
          ADD COLUMN enabled boolean NOT NULL DEFAULT true,
          ADD COLUMN min_fetch_interval_s integer NOT NULL DEFAULT 21600,
          ADD COLUMN last_fetched_at timestamptz
    """)
    op.execute("""
        INSERT INTO job_sources (code,name,site_url,terms_url,attribution_text) VALUES
          ('remotive','Remotive','https://remotive.com/',
           'https://github.com/remotive-com/remote-jobs-api','via Remotive'),
          ('arbeitnow','Arbeitnow','https://www.arbeitnow.com/',
           'https://www.arbeitnow.com/blog/job-board-api','via Arbeitnow')
    """)
    for old, new in RENAMES:
        op.alter_column("jobs", old, new_column_name=new)
    op.execute("""
        ALTER TABLE jobs
          ALTER COLUMN published_at SET NOT NULL,
          ALTER COLUMN description_html SET NOT NULL,
          ALTER COLUMN description_html SET DEFAULT '',
          ALTER COLUMN employment_type SET NOT NULL,
          ALTER COLUMN employment_type SET DEFAULT 'unknown',
          ADD CONSTRAINT ck_jobs_employment_type CHECK (
            employment_type IN ('full_time','part_time','contract','freelance','internship','unknown')),
          ADD COLUMN description_text text NOT NULL DEFAULT '',
          ADD COLUMN category text,
          ADD COLUMN remote boolean NOT NULL,
          ADD COLUMN salary_raw text,
          ADD COLUMN tags text[] NOT NULL DEFAULT '{}',
          ADD COLUMN first_seen_at timestamptz NOT NULL DEFAULT now(),
          ADD COLUMN last_seen_at timestamptz NOT NULL DEFAULT now(),
          ADD COLUMN content_hash varchar(64) NOT NULL
    """)
    op.execute("""
        ALTER TABLE jobs ADD COLUMN search_vector tsvector GENERATED ALWAYS AS (
            setweight(to_tsvector('english',coalesce(title,'')),'A') ||
            setweight(to_tsvector('english',coalesce(description_text,'')),'B')
        ) STORED NOT NULL
    """)
    op.create_index("ix_jobs_company_id", "jobs", ["company_id"])
    for col in ("tags", "search_vector"):
        op.create_index(f"ix_jobs_{col}", "jobs", [col], postgresql_using="gin")
    op.execute(
        "CREATE INDEX ix_jobs_active_published ON jobs (published_at DESC, id DESC) WHERE is_active"
    )


RENAMES = (
    ("description", "description_html"),
    ("location", "location_raw"),
    ("posted_at", "published_at"),
    ("application_url", "url"),
)


def downgrade() -> None:
    # Only reverse a pristine bootstrap. Never discard imported data.
    op.execute("""
        DO $$ BEGIN
          IF EXISTS (SELECT FROM jobs) OR EXISTS (SELECT FROM companies)
             OR EXISTS (SELECT FROM ingest_runs)
             OR EXISTS (SELECT FROM job_sources WHERE code NOT IN ('remotive','arbeitnow')
                        OR last_fetched_at IS NOT NULL OR NOT enabled OR min_fetch_interval_s <> 21600) THEN
            RAISE EXCEPTION 'Refusing to downgrade a populated job board';
          END IF;
        END $$;
    """)
    op.drop_table("raw_payloads")
    op.drop_table("ingest_runs")
    op.drop_index("ix_jobs_active_published", table_name="jobs")
    op.drop_index("ix_jobs_company_id", table_name="jobs")
    # PostgreSQL removes the two GIN indexes with their columns.
    op.drop_column("jobs", "search_vector")
    op.execute("""
        ALTER TABLE jobs
          DROP COLUMN content_hash, DROP COLUMN last_seen_at, DROP COLUMN first_seen_at,
          DROP COLUMN tags, DROP COLUMN salary_raw, DROP COLUMN remote,
          DROP COLUMN category, DROP COLUMN description_text,
          DROP CONSTRAINT ck_jobs_employment_type,
          ALTER COLUMN employment_type DROP DEFAULT,
          ALTER COLUMN employment_type DROP NOT NULL,
          ALTER COLUMN published_at DROP NOT NULL,
          ALTER COLUMN description_html DROP DEFAULT,
          ALTER COLUMN description_html DROP NOT NULL
    """)
    for old, new in RENAMES:
        op.alter_column("jobs", new, new_column_name=old)
    op.execute("DELETE FROM job_sources WHERE code IN ('remotive','arbeitnow')")
    op.execute("""
        ALTER TABLE job_sources DROP COLUMN code, DROP COLUMN terms_url,
          DROP COLUMN attribution_text, DROP COLUMN enabled,
          DROP COLUMN min_fetch_interval_s, DROP COLUMN last_fetched_at
    """)
    op.alter_column("job_sources", "site_url", new_column_name="base_url")
    op.drop_column("companies", "name_normalized")
