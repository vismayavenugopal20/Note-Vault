Soft Delete for Notes
Deleting a note now moves it to a trash instead of permanently removing it from the database. From the trash, a note can either be restored or permanently deleted.

Design Decisions
Note.deleted_at
Note.deleted_at is a nullable DateTime column with no default value and an index.

NULL = active note
UTC timestamp = note is in the trash
The column was added through an Alembic migration:

uv run alembic revision --autogenerate -m "add deleted_at to notes"
uv run alembic upgrade head
Existing notes remain active because the new column defaults to NULL.

Service-Layer Implementation
All soft-delete logic is implemented inside:

app/services/note_service.py
Route handlers remain thin and only call service functions.

This keeps business logic centralized and prevents duplication.

Shared Query Filter
A shared helper:

_owned_notes(user, trashed=False)
builds the base query containing:

Ownership filter
Active/trashed state filter
All note operations use this helper:

List notes
Get note
Update note
Delete note
Trash listing
This ensures the soft-delete condition is maintained in one place.

Ownership filtering is also centralized in:

_user_notes()
Two Separate Lookups
Active Notes Only
get_owned_note()
Returns only active notes.

Used by:

GET /notes/{id}
PATCH /notes/{id}
DELETE /notes/{id}
A trashed note is treated as:

404 Not Found
Any State
get_owned_note_any_state()
Returns notes regardless of deletion status.

Used by:

POST /notes/{id}/restore
DELETE /notes/{id}/permanent
This allows the API to correctly return:

409 Conflict
when the note exists but is in the wrong state.

Status Code Strategy
For security reasons:

Missing note → 404 Not Found
Another user's note → 404 Not Found
The API never reveals whether another user's note exists.

Additional rules:

Situation	Status
Restore active note	409 Conflict
Permanently delete active note	409 Conflict
Delete already-trashed note	404 Not Found
Empty Trash
Empty trash deletes notes one at a time through the ORM:

session.delete(note)
instead of using a bulk SQL delete.

This ensures related rows in note_tags are removed correctly through ORM cascading.

Leak Points Found and How They Were Handled
1. Direct Database Lookups
Some endpoints originally used:

db.get(Note, id)
which bypasses soft-delete filtering.

Affected operations:

GET
PATCH
DELETE
Solution
All note access now goes through:

_owned_notes()
which applies ownership and deletion-state filtering.

2. Route Ordering
Routes such as:

GET /notes/trash
DELETE /notes/trash
can conflict with:

GET /notes/{note_id}
if declared afterward.

Problem
FastAPI may attempt to parse:

trash
as:

note_id: int
producing:

422 Validation Error
Solution
Trash routes are declared before parameterized routes.

3. Relationship Loading
Relationships such as:

User.notes
Tag.notes
load all related notes and do not automatically apply:

deleted_at IS NULL
This could expose trashed notes.

Solution
The original relationships were left unchanged because:

cascade="all, delete-orphan"
must continue to reach trashed rows.

Additional read-only relationships were added:

User.active_notes
Tag.active_notes
These include:

deleted_at IS NULL
in their join condition.

Any code displaying notes through relationships should use:

active_notes
instead of:

notes
4. Restore Operations
Restore operations must detect whether a note exists but is already active.

Using only active-note lookups would incorrectly return:

404 Not Found
Solution
Restore operations use:

get_owned_note_any_state()
allowing the API to return:

409 Conflict
for invalid state transitions.

API Endpoints
Method	Endpoint	Behaviour
DELETE	/notes/{id}	Move note to trash (204)
GET	/notes	List active notes only
GET	/notes/{id}	Get active note only
PATCH	/notes/{id}	Update active note only
GET	/notes/trash	List trashed notes
DELETE	/notes/trash	Permanently delete all trashed notes
POST	/notes/{id}/restore	Restore note (200)
DELETE	/notes/{id}/permanent	Permanently delete a trashed note (204)
Behaviour Details
Active Notes
Active notes satisfy:

deleted_at IS NULL
Ordering remains unchanged:

Pinned notes first
Most recently updated notes next
Trashed Notes
Trashed notes satisfy:

deleted_at IS NOT NULL
Trash listing is ordered by:

Newest deletion first
and includes:

{
  "deleted_at": "2026-12-05T14:38:21"
}
Soft Delete
Deleting a note sets:

note.deleted_at = datetime.utcnow()
instead of deleting the database row.

Response:

204 No Content
Restore
Restoring a note sets:

note.deleted_at = None
Response:

200 OK
Permanent Delete
Permanent delete removes the record entirely:

session.delete(note)
Response:

204 No Content
Running the Project
Apply migrations:

uv run alembic upgrade head
Rollback the most recent migration:

uv run alembic downgrade -1
Install test dependencies:

uv add --dev pytest
Run tests:

uv run pytest
Test Database Setup
Create a dedicated test database:

CREATE DATABASE notes_test
CHARACTER SET utf8mb4
COLLATE utf8mb4_unicode_ci;
Grant your database user permissions on the test database.

If required, override the connection string using:

TEST_DATABASE_URL
Safety measures:

Tests refuse to run unless the database name contains test
Test configuration replaces DATABASE_URL before the application imports
Development data is never touched during testing
Manual Testing Performed
The following scenarios were verified successfully:

Create Note
POST /notes
✅ Success

Soft Delete
DELETE /notes/{id}
✅ Returned 204 No Content

Active Notes
GET /notes
✅ Deleted notes are hidden

Trash
GET /notes/trash
✅ Deleted notes appear in trash

Restore
POST /notes/{id}/restore
✅ Returned 200 OK

Invalid Restore
POST /notes/{id}/restore
on an active note

✅ Returned 409 Conflict

Permanent Delete
DELETE /notes/{id}/permanent
✅ Returned 204 No Content

Final Verification
GET /notes/{id}
✅ Returned 404 Not Found

GET /notes/trash
✅ Returned []

Bonus: Purge Old Trash
A maintenance script is included:

uv run python -m scripts.purge_trash --days 30
The script permanently deletes notes that have remained in the trash for more than 30 days.

Implementation:

note_service.purge_expired_notes()
This functionality is covered by automated tests and can be scheduled through:

Cron (Linux/macOS)
Task Scheduler (Windows)
for automatic cleanup.Assignment submission update
