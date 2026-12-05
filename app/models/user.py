from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

if TYPE_CHECKING:
    from app.models.note import Note
    from app.models.tag import Tag


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(100))
    hashed_password: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    bio: Mapped[str | None] = mapped_column(String(255))

    notes: Mapped[list["Note"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    tags: Mapped[list["Tag"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )

    # Soft-delete safe view: only ACTIVE notes. `notes` above ignores deleted_at
    # (it is still needed for cascades), so use `active_notes` when displaying.
    active_notes: Mapped[list["Note"]] = relationship(
        "Note",
        primaryjoin="and_(User.id == Note.user_id, Note.deleted_at.is_(None))",
        viewonly=True,
    )

    def __repr__(self) -> str:
        return f"<User id={self.id} email={self.email}>"