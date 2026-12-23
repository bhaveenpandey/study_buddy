# StudyBuddy

## Member 2 - Vishnu, Notes Library

Run from studdy_comb with Python 3.12 and uv. For the existing Windows environment use

```powershell
$env:UV_PROJECT_ENVIRONMENT = (Resolve-Path ..\.venv).Path
..\.venv\Scripts\uv.exe sync --locked --inexact
..\.venv\Scripts\python -m pytest -q
..\.venv\Scripts\python -m streamlit run app.py
```

For a fresh checkout use `uv sync --locked`, then `uv run streamlit run app.py`.
requirements.txt is generated from uv.lock for pip users.

Upload or paste text, enter title, subject and date, then select an active study note.
PDF, DOCX, PPTX, XLSX, ODT, RTF, JSON, Markdown, HTML and common text formats
are supported up to 20 MB and 500,000 extracted characters. Convert legacy DOC to DOCX.
Scans require OCR. PDF previews preserve layout. Office previews show extracted text.
Download original preserves the exact source. Use trusted files.

## Integration

The entry point uses st.session_state.user_id or the local student profile until
Member 1 connects authentication. Pass that same ID explicitly to repository calls.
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
