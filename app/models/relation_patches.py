"""
TRAP 3 - relationships bypass the soft-delete filter.

Keep the ORIGINAL relationships (User.notes, Tag.notes) untouched: they are needed
for cascades (deleting a user / permanent delete must still reach trashed rows).
ADD a second, read-only relationship that only contains ACTIVE notes, and use it
anywhere you would have read `user.notes` / `tag.notes` for display.

Copy these into app/models/user.py and app/models/tag.py.
"""

# ---------------- app/models/user.py ----------------
# class User(Base):
#     ...
#     notes: Mapped[list["Note"]] = relationship(back_populates="owner",
#                                                cascade="all, delete-orphan")  # unchanged
#
#     active_notes: Mapped[list["Note"]] = relationship(
#         "Note",
#         primaryjoin="and_(User.id == Note.user_id, Note.deleted_at.is_(None))",
#         viewonly=True,
#     )

# ---------------- app/models/tag.py -----------------
# class Tag(Base):
#     ...
#     notes: Mapped[list["Note"]] = relationship(secondary=note_tags,
#                                                back_populates="tags")  # unchanged
#
#     active_notes: Mapped[list["Note"]] = relationship(
#         "Note",
#         secondary=note_tags,
#         primaryjoin="Tag.id == note_tags.c.tag_id",
#         secondaryjoin="and_(Note.id == note_tags.c.note_id, Note.deleted_at.is_(None))",
#         viewonly=True,
#     )