from datetime import timedelta

from app.models import Note, Tag, User
from app.services import note_service


def ids(response) -> list[int]:
    assert response.status_code == 200, response.text
    return [n["id"] for n in response.json()]


# --------------------------------------------------------------------------- #
# DELETE /notes/{id}  (soft delete)
# --------------------------------------------------------------------------- #
def test_delete_hides_note_from_list_and_get(client, user_a, make_note):
    nid = make_note(user_a)

    assert client.delete(f"/notes/{nid}", headers=user_a).status_code == 204

    assert nid not in ids(client.get("/notes", headers=user_a))
    assert client.get(f"/notes/{nid}", headers=user_a).status_code == 404


def test_delete_keeps_the_row_in_the_database(client, user_a, make_note, db):
    nid = make_note(user_a)
    client.delete(f"/notes/{nid}", headers=user_a)

    row = db.get(Note, nid)
    assert row is not None
    assert row.deleted_at is not None


def test_delete_note_appears_in_trash_with_deleted_at(client, user_a, make_note):
    nid = make_note(user_a)
    client.delete(f"/notes/{nid}", headers=user_a)

    r = client.get("/notes/trash", headers=user_a)  # must not be swallowed by /{note_id}
    assert r.status_code == 200
    assert ids(r) == [nid]
    assert r.json()[0]["deleted_at"] is not None


def test_delete_already_deleted_note_returns_404(client, user_a, make_note):
    nid = make_note(user_a)
    assert client.delete(f"/notes/{nid}", headers=user_a).status_code == 204
    assert client.delete(f"/notes/{nid}", headers=user_a).status_code == 404


def test_delete_missing_note_returns_404(client, user_a):
    assert client.delete("/notes/99999", headers=user_a).status_code == 404


# --------------------------------------------------------------------------- #
# Filtering: list / get / patch skip deleted notes
# --------------------------------------------------------------------------- #
def test_patch_deleted_note_returns_404(client, user_a, make_note):
    nid = make_note(user_a)
    client.delete(f"/notes/{nid}", headers=user_a)

    r = client.patch(f"/notes/{nid}", json={"title": "changed"}, headers=user_a)
    assert r.status_code == 404


def test_patch_active_note_still_works(client, user_a, make_note):
    nid = make_note(user_a)
    r = client.patch(f"/notes/{nid}", json={"title": "changed"}, headers=user_a)
    assert r.status_code == 200
    assert r.json()["title"] == "changed"


def test_list_keeps_existing_ordering_pinned_first(client, user_a, make_note):
    plain = make_note(user_a, "plain")
    pinned = make_note(user_a, "pinned", is_pinned=True)

    assert ids(client.get("/notes", headers=user_a)) == [pinned, plain]


# --------------------------------------------------------------------------- #
# GET /notes/trash
# --------------------------------------------------------------------------- #
def test_trash_contains_only_deleted_notes(client, user_a, make_note):
    active, trashed = make_note(user_a, "active"), make_note(user_a, "trashed")
    client.delete(f"/notes/{trashed}", headers=user_a)

    assert ids(client.get("/notes/trash", headers=user_a)) == [trashed]
    assert ids(client.get("/notes", headers=user_a)) == [active]


def test_trash_is_ordered_newest_deletion_first(client, user_a, make_note, db):
    first, second = make_note(user_a, "first"), make_note(user_a, "second")
    client.delete(f"/notes/{first}", headers=user_a)
    client.delete(f"/notes/{second}", headers=user_a)

    # Make the order independent of clock resolution: `first` was deleted earlier.
    db.get(Note, first).deleted_at = db.get(Note, second).deleted_at - timedelta(hours=1)
    db.commit()

    assert ids(client.get("/notes/trash", headers=user_a)) == [second, first]


# --------------------------------------------------------------------------- #
# POST /notes/{id}/restore
# --------------------------------------------------------------------------- #
def test_restore_brings_note_back_to_list(client, user_a, make_note):
    nid = make_note(user_a)
    client.delete(f"/notes/{nid}", headers=user_a)

    r = client.post(f"/notes/{nid}/restore", headers=user_a)

    assert r.status_code == 200
    assert r.json()["id"] == nid
    assert nid in ids(client.get("/notes", headers=user_a))
    assert nid not in ids(client.get("/notes/trash", headers=user_a))
    assert client.get(f"/notes/{nid}", headers=user_a).status_code == 200


def test_restore_active_note_returns_409(client, user_a, make_note):
    nid = make_note(user_a)
    assert client.post(f"/notes/{nid}/restore", headers=user_a).status_code == 409


def test_restore_missing_note_returns_404(client, user_a):
    assert client.post("/notes/99999/restore", headers=user_a).status_code == 404


# --------------------------------------------------------------------------- #
# DELETE /notes/{id}/permanent
# --------------------------------------------------------------------------- #
def test_permanent_delete_active_note_returns_409(client, user_a, make_note):
    nid = make_note(user_a)

    assert client.delete(f"/notes/{nid}/permanent", headers=user_a).status_code == 409
    assert client.get(f"/notes/{nid}", headers=user_a).status_code == 200  # still there


def test_permanent_delete_trashed_note_removes_it_everywhere(client, user_a, make_note, db):
    nid = make_note(user_a)
    client.delete(f"/notes/{nid}", headers=user_a)

    assert client.delete(f"/notes/{nid}/permanent", headers=user_a).status_code == 204

    assert nid not in ids(client.get("/notes/trash", headers=user_a))
    db.expire_all()
    assert db.get(Note, nid) is None  # gone from the database


def test_permanent_delete_missing_note_returns_404(client, user_a):
    assert client.delete("/notes/99999/permanent", headers=user_a).status_code == 404


# --------------------------------------------------------------------------- #
# DELETE /notes/trash  (empty the trash)
# --------------------------------------------------------------------------- #
def test_empty_trash_removes_only_trashed_notes(client, user_a, make_note, db):
    keep = make_note(user_a, "keep")
    t1, t2 = make_note(user_a, "t1"), make_note(user_a, "t2")
    client.delete(f"/notes/{t1}", headers=user_a)
    client.delete(f"/notes/{t2}", headers=user_a)

    assert client.delete("/notes/trash", headers=user_a).status_code == 204

    assert client.get("/notes/trash", headers=user_a).json() == []
    assert ids(client.get("/notes", headers=user_a)) == [keep]
    db.expire_all()
    assert db.get(Note, t1) is None and db.get(Note, t2) is None
    assert db.get(Note, keep) is not None


def test_empty_trash_with_empty_trash_returns_204(client, user_a):
    assert client.delete("/notes/trash", headers=user_a).status_code == 204


# --------------------------------------------------------------------------- #
# Ownership: user B can never see or change user A's notes (incl. the trash)
# --------------------------------------------------------------------------- #
def test_user_b_cannot_see_restore_or_permanently_delete_a_trashed_note(
    client, user_a, user_b, make_note
):
    nid = make_note(user_a)
    client.delete(f"/notes/{nid}", headers=user_a)

    assert client.get("/notes/trash", headers=user_b).json() == []
    assert client.get("/notes", headers=user_b).json() == []
    assert client.get(f"/notes/{nid}", headers=user_b).status_code == 404
    assert client.post(f"/notes/{nid}/restore", headers=user_b).status_code == 404
    assert client.delete(f"/notes/{nid}/permanent", headers=user_b).status_code == 404

    # ... and the note is still safely in A's trash
    assert ids(client.get("/notes/trash", headers=user_a)) == [nid]


def test_user_b_cannot_delete_or_patch_user_a_active_note(client, user_a, user_b, make_note):
    nid = make_note(user_a)

    assert client.delete(f"/notes/{nid}", headers=user_b).status_code == 404
    assert client.patch(f"/notes/{nid}", json={"title": "hax"}, headers=user_b).status_code == 404
    assert client.delete(f"/notes/{nid}/permanent", headers=user_b).status_code == 404  # 404, not 409
    assert nid in ids(client.get("/notes", headers=user_a))


def test_user_b_emptying_trash_does_not_touch_user_a(client, user_a, user_b, make_note):
    nid = make_note(user_a)
    client.delete(f"/notes/{nid}", headers=user_a)

    assert client.delete("/notes/trash", headers=user_b).status_code == 204

    assert ids(client.get("/notes/trash", headers=user_a)) == [nid]


def test_endpoints_require_authentication(client):
    assert client.get("/notes/trash").status_code == 401
    assert client.delete("/notes/trash").status_code == 401
    assert client.post("/notes/1/restore").status_code == 401
    assert client.delete("/notes/1/permanent").status_code == 401


# --------------------------------------------------------------------------- #
# Relationship leaks: User.notes / Tag.notes ignore the filter, active_notes must not
# --------------------------------------------------------------------------- #
def test_active_notes_relationships_hide_trashed_notes(client, user_a, make_note, db):
    keep, trashed = make_note(user_a, "keep"), make_note(user_a, "trashed")
    client.delete(f"/notes/{trashed}", headers=user_a)

    user = db.query(User).filter_by(email="alice@example.com").one()
    tag = Tag(name="work", user_id=user.id)
    tag.notes = [db.get(Note, keep), db.get(Note, trashed)]
    db.add(tag)
    db.commit()
    db.refresh(user)
    db.refresh(tag)

    # the plain relationships still include the trashed note (that's the leak) ...
    assert {n.id for n in user.notes} == {keep, trashed}
    assert {n.id for n in tag.notes} == {keep, trashed}
    # ... the soft-delete-safe ones do not
    assert [n.id for n in user.active_notes] == [keep]
    assert [n.id for n in tag.active_notes] == [keep]


def test_permanent_delete_also_removes_note_tag_rows(client, user_a, make_note, db):
    nid = make_note(user_a)
    user = db.query(User).filter_by(email="alice@example.com").one()
    tag = Tag(name="work", user_id=user.id)
    tag.notes = [db.get(Note, nid)]
    db.add(tag)
    db.commit()

    client.delete(f"/notes/{nid}", headers=user_a)
    assert client.delete(f"/notes/{nid}/permanent", headers=user_a).status_code == 204

    db.expire_all()
    assert db.get(Note, nid) is None
    assert db.get(Tag, tag.id).notes == []  # association row cleaned up


# --------------------------------------------------------------------------- #
# Bonus: purge notes trashed more than 30 days ago
# --------------------------------------------------------------------------- #
def test_purge_removes_only_notes_deleted_more_than_30_days_ago(client, user_a, make_note, db):
    old, recent, active = make_note(user_a, "old"), make_note(user_a, "recent"), make_note(user_a, "active")
    client.delete(f"/notes/{old}", headers=user_a)
    client.delete(f"/notes/{recent}", headers=user_a)

    now = note_service._utcnow()
    db.get(Note, old).deleted_at = now - timedelta(days=31)
    db.get(Note, recent).deleted_at = now - timedelta(days=5)
    db.commit()

    assert note_service.purge_expired_notes(db, days=30) == 1

    db.expire_all()
    assert db.get(Note, old) is None
    assert db.get(Note, recent) is not None
    assert db.get(Note, active) is not None