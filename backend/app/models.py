from datetime import date, datetime, timezone

from sqlalchemy import Column, Date, DateTime, ForeignKey, Integer, String, Table, Text, UniqueConstraint, Boolean
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base

STATUSES = [
    "Not Reviewed", "Reviewed", "To Approach", "Drafted", "Message Sent", "Replied",
    "Follow-up Due", "In Discussion", "Referral Opportunity", "Closed", "Not Relevant",
]
CATEGORIES = [
    "Recruiter", "Hiring Manager", "Engineering Leader", "Cloud/DevOps Leader",
    "AWS/Azure Professional", "Former Colleague", "Alumni", "Referral Potential", "Other",
]


def now() -> datetime:
    return datetime.now(timezone.utc)


contact_tags = Table(
    "contact_tags", Base.metadata,
    Column("contact_id", ForeignKey("contacts.id", ondelete="CASCADE"), primary_key=True),
    Column("tag_id", ForeignKey("tags.id", ondelete="CASCADE"), primary_key=True),
)


class Profile(Base):
    __tablename__ = "profile"
    id: Mapped[int] = mapped_column(primary_key=True)
    headline: Mapped[str | None] = mapped_column(String(300))
    summary: Mapped[str | None] = mapped_column(Text)
    target_roles: Mapped[str | None] = mapped_column(Text)
    key_skills: Mapped[str | None] = mapped_column(Text)
    resume_path: Mapped[str | None] = mapped_column(String(500))
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now, onupdate=now)


class ImportBatch(Base):
    __tablename__ = "import_batches"
    id: Mapped[int] = mapped_column(primary_key=True)
    filename: Mapped[str] = mapped_column(String(300))
    status: Mapped[str] = mapped_column(String(30), default="previewed")
    rows_total: Mapped[int] = mapped_column(Integer, default=0)
    rows_new: Mapped[int] = mapped_column(Integer, default=0)
    rows_updated: Mapped[int] = mapped_column(Integer, default=0)
    rows_error: Mapped[int] = mapped_column(Integer, default=0)
    error_log: Mapped[str | None] = mapped_column(Text)
    progress: Mapped[int] = mapped_column(Integer, default=0)
    stage: Mapped[str] = mapped_column(String(30), default="previewed")
    zip_path: Mapped[str | None] = mapped_column(String(500))
    preview_json: Mapped[str | None] = mapped_column(Text)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class Tag(Base):
    __tablename__ = "tags"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True)


class Contact(Base):
    __tablename__ = "contacts"
    id: Mapped[int] = mapped_column(primary_key=True)
    dedupe_key: Mapped[str] = mapped_column(String(400), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(300), index=True)
    linkedin_url: Mapped[str | None] = mapped_column(String(500))
    email: Mapped[str | None] = mapped_column(String(300))
    company: Mapped[str | None] = mapped_column(String(300), index=True)
    position: Mapped[str | None] = mapped_column(String(300))
    location: Mapped[str | None] = mapped_column(String(300))
    connected_on: Mapped[date | None] = mapped_column(Date)
    skills: Mapped[str | None] = mapped_column(Text)
    category: Mapped[str | None] = mapped_column(String(60), index=True)
    relevance_score: Mapped[int | None] = mapped_column(Integer, index=True)
    score_reason: Mapped[str | None] = mapped_column(Text)
    recommended_approach: Mapped[str | None] = mapped_column(Text)
    priority: Mapped[str | None] = mapped_column(String(20))
    relationship_strength: Mapped[str | None] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(30), default="Not Reviewed", index=True)
    next_action: Mapped[str | None] = mapped_column(Text)
    next_follow_up: Mapped[date | None] = mapped_column(Date, index=True)
    notes: Mapped[str | None] = mapped_column(Text)
    research_text: Mapped[str | None] = mapped_column(Text)
    research_summary: Mapped[str | None] = mapped_column(Text)
    researched_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now, onupdate=now)

    messages = relationship("Message", cascade="all, delete-orphan", back_populates="contact")
    drafts = relationship("Draft", cascade="all, delete-orphan", back_populates="contact")
    activities = relationship("Activity", cascade="all, delete-orphan", back_populates="contact")
    tags = relationship("Tag", secondary=contact_tags)


class Message(Base):
    __tablename__ = "messages"
    id: Mapped[int] = mapped_column(primary_key=True)
    contact_id: Mapped[int] = mapped_column(ForeignKey("contacts.id", ondelete="CASCADE"), index=True)
    source_hash: Mapped[str] = mapped_column(String(64), unique=True)
    direction: Mapped[str] = mapped_column(String(10))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime)
    content: Mapped[str | None] = mapped_column(Text)
    conversation_id: Mapped[str | None] = mapped_column(String(100), index=True)
    folder: Mapped[str | None] = mapped_column(String(20))
    contact = relationship("Contact", back_populates="messages")


class Draft(Base):
    __tablename__ = "drafts"
    id: Mapped[int] = mapped_column(primary_key=True)
    contact_id: Mapped[int] = mapped_column(ForeignKey("contacts.id", ondelete="CASCADE"), index=True)
    approach: Mapped[str] = mapped_column(String(60))
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    contact = relationship("Contact", back_populates="drafts")


class Activity(Base):
    __tablename__ = "activities"
    id: Mapped[int] = mapped_column(primary_key=True)
    contact_id: Mapped[int] = mapped_column(ForeignKey("contacts.id", ondelete="CASCADE"), index=True)
    type: Mapped[str] = mapped_column(String(60))
    detail: Mapped[str | None] = mapped_column(Text)
    source_key: Mapped[str | None] = mapped_column(String(64), unique=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    contact = relationship("Contact", back_populates="activities")


class OwnPosition(Base):
    __tablename__ = "own_positions"
    id: Mapped[int] = mapped_column(primary_key=True)
    company: Mapped[str] = mapped_column(String(300), index=True)
    title: Mapped[str | None] = mapped_column(String(300))
    location: Mapped[str | None] = mapped_column(String(300))
    started_on: Mapped[str | None] = mapped_column(String(40))
    finished_on: Mapped[str | None] = mapped_column(String(40))


class OwnEducation(Base):
    __tablename__ = "own_education"
    id: Mapped[int] = mapped_column(primary_key=True)
    school: Mapped[str] = mapped_column(String(300))
    degree: Mapped[str | None] = mapped_column(String(300))


class CompanySignal(Base):
    __tablename__ = "company_signals"
    __table_args__ = (UniqueConstraint("kind", "company_norm"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(20))
    company: Mapped[str] = mapped_column(String(300))
    company_norm: Mapped[str] = mapped_column(String(300), index=True)
    count: Mapped[int] = mapped_column(Integer, default=0)


class AppSetting(Base):
    __tablename__ = "app_settings"
    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[str | None] = mapped_column(Text)


class CompanyBoard(Base):
    __tablename__ = "company_boards"
    __table_args__ = (UniqueConstraint("company_norm", "vendor"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    company_norm: Mapped[str] = mapped_column(String(300), index=True)
    company: Mapped[str] = mapped_column(String(300))
    vendor: Mapped[str] = mapped_column(String(20))
    slug: Mapped[str | None] = mapped_column(String(200))
    board_name: Mapped[str | None] = mapped_column(String(300))
    status: Mapped[str] = mapped_column(String(20))  # found, confirmed, rejected, not_found
    verified: Mapped[bool] = mapped_column(Boolean, default=False)
    checked_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    postings = relationship("JobPosting", cascade="all, delete-orphan", back_populates="board")


class JobPosting(Base):
    __tablename__ = "job_postings"
    __table_args__ = (UniqueConstraint("board_id", "external_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    board_id: Mapped[int] = mapped_column(ForeignKey("company_boards.id", ondelete="CASCADE"), index=True)
    company_norm: Mapped[str] = mapped_column(String(300), index=True)
    external_id: Mapped[str] = mapped_column(String(100))
    title: Mapped[str] = mapped_column(String(300))
    location: Mapped[str | None] = mapped_column(String(300))
    department: Mapped[str | None] = mapped_column(String(300))
    url: Mapped[str | None] = mapped_column(String(600))
    matches_target: Mapped[bool] = mapped_column(Boolean, default=False)
    us_ok: Mapped[bool] = mapped_column(Boolean, default=True)
    first_seen: Mapped[datetime] = mapped_column(DateTime, default=now)
    last_seen: Mapped[datetime] = mapped_column(DateTime, default=now)
    board = relationship("CompanyBoard", back_populates="postings")
