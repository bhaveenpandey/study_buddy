# Study View

From studdy_comb, run `uv sync --frozen` then `uv run --frozen streamlit run app.py`.
Set these in the environment or an ignored studdy_comb/.env file.

```dotenv
GEMINI_MODEL=gemini-3.1-flash-lite
GROQ_MODEL=openai/gpt-oss-20b
GEMINI_API_KEY=<key>
GROQ_API_KEY=<key>
DATABASE_URL=postgresql://<user>:<password>@<host>:5432/<database>
```

Study View always starts with Gemini on a cache miss or regeneration.
A timeout, connection failure, HTTP 408, 429 or 5xx sends the full note to
Groq for one attempt. Invalid Gemini output gets one repair before Groq.
Credentials and permanent request errors stop generation. Each request
uses a 30-second SDK timeout with automatic SDK retries disabled.
Both providers use the same JSON schema. LLM_PROVIDER and LLM_MODEL
remain available to legacy callers of request_content only.
The standalone app also checks the repository and workspace .env in that order.
Process variables take precedence. Generation sends the selected text to the provider.

## Integration

The standalone app opens directly in Study View at http://localhost:8501/.
The original text is used internally for generation and caching. The app initializes the
active profile through Member 2's seed and list_notes APIs. Study View starts
with the active library note. The library owns its SQLite store and index.
PostgreSQL stores generated study packs. The default student profile is for
local use. A team host can set active_note_id in session state before rendering.

For a local snapshot, set KNOWLEDGE_BASE_PATH to the exported JSON file
before launching. This overrides the live library for the default student
in Study View only. Unset it to see live edits.

Call modules.member3.view.render(notes) with a list of core.schemas.Note objects
built from Member 2's authorized list_notes(user_id) and get_note(note_id).
Supply a globally unique string note_id (scope local IDs by user), title and content.
Pass an empty list for an empty library. Calling render() reads data/runtime/knowledge_base.json
or the file specified by KNOWLEDGE_BASE_PATH. Copy the latest Member 2 export
there only for direct render() calls without notes. Both flat lists and nested subject,
date, title and record lists are supported. Invalid records block the import.
The local file is shared across sessions. Use authorized notes for multi-user deployments. Clear study: session keys on logout.

Other callers can import get_or_generate_study_pack from modules.member3.
Pass a Note and optionally force_refresh=True. Handle core.llm_client.StudyError.
The result is a StudyPack. Use model_dump(mode="json") for transport.

## PostgreSQL

core/db.py initializes study_view_packs on first use. Grant schema CREATE
and table SELECT, INSERT and UPDATE to the app role. The primary key source_hash
is SHA-256 of a UTF-8 JSON array containing ID, exact content, prompt version and the optional exported content_hash.
prompt_version is text, generated_at is timestamptz and content is JSONB
containing summary, key_concepts, flashcards and optional provider and model metadata. Reads validate the payload.
Bump VERSION when changing the prompt. Regeneration replaces the matching row
only after validation. Database outages allow session-only generation.
Old hashes remain after edits or deletion. Agree on a cleanup policy before
processing private notes. Concurrent cache misses can generate twice.

Run `uv run --frozen python -m pytest -q -p no:cacheprovider`.
Set TEST_DATABASE_URL in the process to run the round-trip test against a
dedicated PostgreSQL database with DELETE permission. AI calls are mocked.
