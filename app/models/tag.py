from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.associations import note_tags

if TYPE_CHECKING:
    from app.models.note import Note
    from app.models.user import User


class Tag(Base):
    __tablename__ = "tags"
    __table_args__ = (
        UniqueConstraint("user_id", "name", name="uq_tags_user_name"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(50))
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )

    user: Mapped["User"] = relationship(back_populates="tags")
    notes: Mapped[list["Note"]] = relationship(
        secondary=note_tags, back_populates="tags"
    )

    # Soft-delete safe view: only ACTIVE notes. `notes` above ignores deleted_at,
    # so use `active_notes` whenever notes of a tag are shown to a user.
    active_notes: Mapped[list["Note"]] = relationship(
        "Note",
        secondary=note_tags,
        primaryjoin="Tag.id == note_tags.c.tag_id",
        secondaryjoin="and_(Note.id == note_tags.c.note_id, Note.deleted_at.is_(None))",
        viewonly=True,
    )

    def __repr__(self) -> str:
        return f"<Tag id={self.id} name={self.name!r}>"