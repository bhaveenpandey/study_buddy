# StudyBuddy

## Run the integrated application

Use Python 3.12 and uv. From the repository root in PowerShell run

```powershell
Set-Location studdy_comb
uv sync --locked
if (!(Test-Path .env)) { Copy-Item .env.example .env }
uv run --frozen streamlit run app.py
```

Open http://localhost:8501 and choose Sign up or Log in. The dashboard opens
after authentication. The root main.py delegates to the same app. Use the
command above so Streamlit also loads the project theme and server settings.

### Settings and persistence

- Set GEMINI_API_KEY and GEMINI_MODEL in studdy_comb/.env. Set GROQ_API_KEY
  and GROQ_MODEL for failover. Keep credentials out of Git. Study AI sends
  the selected note and Quiz sends verified excerpts to the configured providers.
  Restart Streamlit after changing settings. No Qdrant service is required.
- Without DATABASE_URL, local accounts use bcrypt and a unique local ID in
  data/runtime/library.sqlite3. Generated study packs last for that session.
- With DATABASE_URL, Member 1 authenticates against the existing PostgreSQL
  users table. On a fresh development database run
  `uv run --frozen python -m scripts.setup_users --branch development`
  after checking the target URL and using the actual branch name. The study
  cache needs permission to create and read/write study_view_packs.
  Connection errors do not redirect accounts into the local store.
- Local and PostgreSQL accounts are separate. Switching stores does not migrate
  accounts. Keep one identity database paired with each runtime directory.
  Do not share the runtime directory between unrelated PostgreSQL deployments.
  Back up the SQLite database and private signing key together. This deployment
  requires persistent local disk for notes and quiz history.
- In-progress quizzes use Streamlit session state. Refreshing the browser or
  logging out can discard unsaved work. When the timer expires, recorded answers
  are locked and the student can submit them.

## Integration checklist

- [x] Reused Member 1's central layout, login, profile and navigation. The old
  root script imported modules from the wrong directory. Sign up now returns
  the same public identity as login. Logout clears all session-specific data.
- [x] Passed the authenticated owner to each library and study query. The
  integrated study page never falls back to the shared JSON snapshot.
- [x] Wired Member 4 to the Member 2 package for both readers. The repository
  alone lacks the vector query method. Subject and document filters use live records.
- [x] Added a quiz schema adapter to the existing Gemini/Groq client. Member 4
  retains prompt generation, validation, one repair, grading and review.
- [x] Fixed the timer that only updated with user input. Failed saves now
  leave the quiz open for retry. Results and dashboard read the same
  owner-scoped quiz_attempts rows, with legacy JSON read by ID for compatibility.
- [x] Mapped score and topic totals to the Member 1 dashboard contract.
  Personal counts exclude bundled samples. study_activity stores the last
  successful study time per note, without duplicating note contents.
- [x] Regenerated requirements.txt from uv.lock to include the SDK, bcrypt
  and PostgreSQL dependencies. No additional framework is needed.

### Verification

```powershell
uv pip check
uv run --frozen python -m pytest -q -p no:cacheprovider
```

tests/test_integrated.py exercises the central application with isolated storage,
real password hashing and mocked AI responses. Set TEST_DATABASE_URL in the
process only for a dedicated PostgreSQL test database with delete permission.

## Member 2 - Vishnu, Notes Library

Upload or paste text, enter title, subject and date, then select an active study note.
PDF, DOCX, PPTX, XLSX, ODT, RTF, JSON, Markdown, HTML and common text formats
are supported up to 20 MB and 500,000 extracted characters. Convert legacy DOC to DOCX.
Scans require OCR. PDF previews preserve layout. Office previews show extracted text.
Download original preserves the exact source. Use trusted files.

## Integration

The entry point passes str(st.session_state.student["id"]) to repository calls.
The selector sets st.session_state.active_note_id. Import modules.member2.repository
and call list_notes(user_id), get_note(note_id, user_id), get_note_chunks(note_id, user_id),
create_note(filename, bytes_data, title, subject, date_object, user_id=user_id)
or delete_note(note_id, user_id). Chunks include heading, index, note_id and text.

data/runtime/library.sqlite3 stores each original and its JSON record. Export JSON
downloads the current profile's live notes. SHA-256 deduplicates normalized text per
profile. The three Markdown seeds are imported once per profile. Deletion clears
the original, JSON and hash. Only ID and owner remain for historical attempts.
Deleted notes return a Deleted note marker and no chunks. Unknown IDs return None.
Quiz retrieval uses the signed local index described below.

The default student profile automatically refreshes data/knowledge_base.json on
save, deletion and library load. SQLite is authoritative. Manual JSON edits
are overwritten. This local file can contain personal uploads and is ignored
by Git. Other profiles use their own Export JSON button.

### Subject-based study and quiz retrieval

Both the live JSON file and Export JSON use subject → YYYY-MM-DD → topic → list of
full note records. Every record keeps its ID and metadata. The topic defaults to
the title for older notes and blank Topic inputs. Pass topic="Scheduling" to
create_note to override it. The export includes the whole profile even when
the library is filtered.

```python
from modules.member2.repository import list_notes

# Use the authenticated user ID in the integrated app.
notes = list_notes(user_id, subject="Operating Systems")
specific = list_notes(user_id, subject="OS", day="2026-12-23",
                      topic="CPU Scheduling and Deadlocks")
```

The Streamlit subject selector sets st.session_state.active_subject (None means
all subjects). Pass that value as subject to list_notes for subject-wide study.
The active_note_id still identifies one note. For offline consumers, read
tree["Operating Systems"]["2026-12-23"]["CPU Scheduling and Deadlocks"].

### Verified quiz retrieval

Member 2 provides both reader interfaces required by Member 4. Import
`from modules import member2` and pass `vector_reader=member2, notes_reader=member2`
to generate_validated_quiz or render_quiz_module with the current user ID.
Use `available_subjects=sorted(knowledge_base(list_notes(user_id)))` in the quiz UI
with knowledge_base imported from modules.member2.repository.

The SQLite index uses normalized word counts and cosine similarity, with no
external embedding service. Saves and deletions rebuild the profile index in
the same transaction. Queries check the HMAC-SHA256 signature, owner and
live note digest before returning chunks. Keep data/runtime/.index-key private.
Anyone with access to both this key and database can change signed data.
If verification fails, inspect the source notes before using **Quiz index**
→ **Rebuild and verify index**. This trusts the current SQLite contents.
