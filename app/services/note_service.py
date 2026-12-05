from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.models import Note, User
from app.schemas import NoteCreate, NoteUpdate


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _utcnow() -> datetime:
    """Current UTC time as a naive datetime (the DB column is a plain DATETIME)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _not_found() -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Note not found")


def _user_notes(user: User) -> Select[tuple[Note]]:
    """All notes owned by the user, active or trashed. Ownership is checked ONLY here."""
    return select(Note).where(Note.user_id == user.id)


def _owned_notes(user: User, *, trashed: bool = False) -> Select[tuple[Note]]:
    """THE shared soft-delete filter: the user's active notes (or trashed, if asked).

    Every normal read goes through this function, so the `deleted_at` condition
    exists in exactly one place.
    """
    stmt = _user_notes(user)
    if trashed:
        return stmt.where(Note.deleted_at.is_not(None))
    return stmt.where(Note.deleted_at.is_(None))


# --------------------------------------------------------------------------- #
# Lookups
# --------------------------------------------------------------------------- #
def get_owned_note(db: Session, user: User, note_id: int) -> Note:
    """Return an ACTIVE note of this user. Deleted / missing / not yours -> 404."""
    note = db.scalar(_owned_notes(user).where(Note.id == note_id))
    if note is None:
        raise _not_found()
    return note


def get_owned_note_any_state(db: Session, user: User, note_id: int) -> Note:
    """Return the user's note whether it is active OR in the trash.

    Needed by restore / permanent delete, which must be able to see trashed notes
    (and tell "not in the trash" apart from "does not exist"). Still owner-scoped.
    """
    note = db.scalar(_user_notes(user).where(Note.id == note_id))
    if note is None:
        raise _not_found()
    return note


# --------------------------------------------------------------------------- #
# Normal operations (active notes only)
# --------------------------------------------------------------------------- #
def list_notes(db: Session, user: User) -> list[Note]:
    stmt = _owned_notes(user).order_by(Note.is_pinned.desc(), Note.updated_at.desc())
    return list(db.scalars(stmt))


def create_note(db: Session, user: User, payload: NoteCreate) -> Note:
    note = Note(**payload.model_dump(), user_id=user.id)
    db.add(note)
    db.commit()
    db.refresh(note)
    return note


def update_note(db: Session, user: User, note_id: int, payload: NoteUpdate) -> Note:
    note = get_owned_note(db, user, note_id)  # hides trashed notes
    changes = payload.model_dump(exclude_unset=True, exclude_none=True)
    for field, value in changes.items():
        setattr(note, field, value)
    db.commit()
    db.refresh(note)
    return note


def delete_note(db: Session, user: User, note_id: int) -> None:
    """Soft delete: move the note to the trash. The row stays in the database.

    Uses the active-only lookup, so deleting an already-trashed note gives 404.
    """
    note = get_owned_note(db, user, note_id)
    note.deleted_at = _utcnow()
    db.commit()


# --------------------------------------------------------------------------- #
# Trash operations
# --------------------------------------------------------------------------- #
def list_trash(db: Session, user: User) -> list[Note]:
    """The user's trashed notes, most recently deleted first."""
    stmt = _owned_notes(user, trashed=True).order_by(
        Note.deleted_at.desc(), Note.id.desc()
    )
    return list(db.scalars(stmt))


def restore_note(db: Session, user: User, note_id: int) -> Note:
    note = get_owned_note_any_state(db, user, note_id)
    if note.deleted_at is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Note is not in the trash"
        )
    note.deleted_at = None
    db.commit()
    db.refresh(note)
    return note


def permanent_delete_note(db: Session, user: User, note_id: int) -> None:
    note = get_owned_note_any_state(db, user, note_id)
    if note.deleted_at is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Note must be in the trash before it can be permanently deleted",
        )
    db.delete(note)
    db.commit()


def empty_trash(db: Session, user: User) -> None:
    """Permanently delete ALL of this user's trashed notes. Active notes are untouched.

    Notes are deleted through the ORM one by one (not a bulk DELETE) so rows in
    the note_tags association table are removed as well.
    """
    for note in db.scalars(_owned_notes(user, trashed=True)):
        db.delete(note)
    db.commit()


# --------------------------------------------------------------------------- #
# Bonus: purge notes that have been in the trash for too long (all users)
# --------------------------------------------------------------------------- #
def purge_expired_notes(db: Session, days: int = 30, now: datetime | None = None) -> int:
    """Permanently delete notes trashed more than `days` days ago. Returns how many."""
    cutoff = (now or _utcnow()) - timedelta(days=days)
    expired = db.scalars(
        select(Note).where(Note.deleted_at.is_not(None), Note.deleted_at < cutoff)
    ).all()
    for note in expired:
        db.delete(note)
    db.commit()
    return len(expired)