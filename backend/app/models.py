from datetime import datetime
import unicodedata

from flask_login import UserMixin
from sqlalchemy import DateTime, String, Text, ForeignKey, Index, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from .extensions import db


class User(UserMixin, db.Model):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(512), nullable=False)
    timezone: Mapped[str] = mapped_column(
        String(64), nullable=False, server_default="Asia/Taipei"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    def public_data(self):
        return {"id": self.id, "email": self.email, "timezone": self.timezone}


class Word(db.Model):
    __tablename__ = "words"
    __table_args__ = (
        Index("uq_words_active", "user_id", "normalized_term", "normalized_reading",
              unique=True, postgresql_where=text("archived_at IS NULL")),
        Index("ix_words_user_created", "user_id", "created_at", "id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    term: Mapped[str] = mapped_column(String(100))
    reading: Mapped[str | None] = mapped_column(String(200))
    meaning: Mapped[str] = mapped_column(String(500))
    part_of_speech: Mapped[str | None] = mapped_column(String(30))
    example: Mapped[str | None] = mapped_column(String(800))
    notes: Mapped[str | None] = mapped_column(String(800))
    source: Mapped[str | None] = mapped_column(String(100))
    jlpt_level: Mapped[str | None] = mapped_column(String(2))
    tags: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    normalized_term: Mapped[str] = mapped_column(Text, nullable=False)
    normalized_reading: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    def public_data(self):
        fields = ("id", "term", "reading", "meaning", "part_of_speech", "example",
                  "notes", "source", "jlpt_level", "tags")
        result = {field: getattr(self, field) for field in fields}
        # Older rows retain their original storage; all clients see canonical text.
        for field in ("term", "reading"):
            if result[field] is not None:
                result[field] = unicodedata.normalize("NFKC", result[field])
        for field in ("created_at", "updated_at", "archived_at"):
            value = getattr(self, field)
            result[field] = value.isoformat() if value else None
        return result
