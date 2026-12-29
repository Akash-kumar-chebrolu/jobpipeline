from datetime import datetime
from typing import Annotated

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Computed,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
    true,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, TSVECTOR
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

PrimaryKey = Annotated[int, mapped_column(BigInteger, Identity(), primary_key=True)]
Timestamp = Annotated[datetime, mapped_column(DateTime(timezone=True))]
Created = Annotated[
    datetime, mapped_column(DateTime(timezone=True), server_default=func.now())
]
Counter = Annotated[int, mapped_column(server_default="0")]


class Base(DeclarativeBase):
    type_annotation_map = {str: Text}


class Company(Base):
    __tablename__ = "companies"
    id: Mapped[PrimaryKey]
    name: Mapped[str] = mapped_column(String(255))
    name_normalized: Mapped[str] = mapped_column(unique=True)
    website: Mapped[str | None]
    created_at: Mapped[Created]
    jobs: Mapped[list["Job"]] = relationship(back_populates="company")


class JobSource(Base):
    __tablename__ = "job_sources"
    id: Mapped[PrimaryKey]
    code: Mapped[str] = mapped_column(unique=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    site_url: Mapped[str]
    terms_url: Mapped[str]
    attribution_text: Mapped[str]
    enabled: Mapped[bool] = mapped_column(server_default=true())
    min_fetch_interval_s: Mapped[int] = mapped_column(server_default="21600")
    last_fetched_at: Mapped[Timestamp | None]
    created_at: Mapped[Created]
    jobs: Mapped[list["Job"]] = relationship(back_populates="source")


class Job(Base):
    __tablename__ = "jobs"
    id: Mapped[PrimaryKey]
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"))
    source_id: Mapped[int] = mapped_column(ForeignKey("job_sources.id"))
    external_id: Mapped[str]
    title: Mapped[str] = mapped_column(String(255))
    description_html: Mapped[str] = mapped_column(server_default="")
    description_text: Mapped[str] = mapped_column(server_default="")
    url: Mapped[str]
    category: Mapped[str | None]
    employment_type: Mapped[str] = mapped_column(String(50), server_default="unknown")
    location_raw: Mapped[str | None]
    remote: Mapped[bool]
    salary_raw: Mapped[str | None]
    tags: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default="{}")
    published_at: Mapped[Timestamp]
    first_seen_at: Mapped[Created]
    last_seen_at: Mapped[Created]
    is_active: Mapped[bool] = mapped_column(server_default=true())
    content_hash: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[Created]
    updated_at: Mapped[Created]
    search_vector: Mapped[str] = mapped_column(
        TSVECTOR,
        Computed(
            "setweight(to_tsvector('english', coalesce(title,'')),'A') || "
            "setweight(to_tsvector('english', coalesce(description_text,'')),'B')",
            persisted=True,
        ),
    )
    company: Mapped[Company] = relationship(back_populates="jobs")
    source: Mapped[JobSource] = relationship(back_populates="jobs")
    __table_args__ = (
        UniqueConstraint("source_id", "external_id", name="uq_jobs_source_external_id"),
        CheckConstraint(
            "employment_type IN ('full_time','part_time','contract','freelance','internship','unknown')",
            name="ck_jobs_employment_type",
        ),
        Index("ix_jobs_search_vector", "search_vector", postgresql_using="gin"),
        Index("ix_jobs_tags", "tags", postgresql_using="gin"),
        Index("ix_jobs_company_id", "company_id"),
        Index(
            "ix_jobs_active_published",
            text("published_at DESC"),
            text("id DESC"),
            postgresql_where=text("is_active"),
        ),
    )


class IngestRun(Base):
    __tablename__ = "ingest_runs"
    id: Mapped[PrimaryKey]
    source_id: Mapped[int] = mapped_column(ForeignKey("job_sources.id"))
    started_at: Mapped[Created]
    finished_at: Mapped[Timestamp | None]
    status: Mapped[str] = mapped_column(server_default="running")
    http_status: Mapped[int | None]
    items_seen: Mapped[Counter]
    inserted: Mapped[Counter]
    updated: Mapped[Counter]
    unchanged: Mapped[Counter]
    rejected: Mapped[Counter]
    error_message: Mapped[str | None] = mapped_column(String(500))
    watermark: Mapped[Timestamp | None]

    @property
    def duplicates(self) -> int | None:
        # Failed runs never committed their output counts.
        if self.status not in {"success", "partial"}:
            return None
        return (
            self.items_seen
            - self.inserted
            - self.updated
            - self.unchanged
            - self.rejected
        )

    __table_args__ = (
        CheckConstraint(
            "status IN ('running','success','partial','failed','skipped')",
            name="ck_ingest_runs_status",
        ),
    )


class RawPayload(Base):
    __tablename__ = "raw_payloads"
    id: Mapped[PrimaryKey]
    run_id: Mapped[int] = mapped_column(ForeignKey("ingest_runs.id"))
    source_id: Mapped[int] = mapped_column(ForeignKey("job_sources.id"))
    external_id: Mapped[str]
    payload: Mapped[dict] = mapped_column(JSONB)
    payload_hash: Mapped[str] = mapped_column(String(64))
    fetched_at: Mapped[Created]
    __table_args__ = (
        UniqueConstraint(
            "source_id",
            "external_id",
            "payload_hash",
            name="uq_raw_payloads_source_item_hash",
        ),
    )


class Application(Base):
    __tablename__ = "applications"
    id: Mapped[PrimaryKey]
    job_id: Mapped[int | None] = mapped_column(
        ForeignKey("jobs.id", ondelete="SET NULL"), unique=True
    )
    title: Mapped[str]
    company: Mapped[str]
    status: Mapped[str]
    created_at: Mapped[Created]


class ApplicationEvent(Base):
    __tablename__ = "application_events"
    id: Mapped[PrimaryKey]
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id"))
    status: Mapped[str]
    created_at: Mapped[Created]
