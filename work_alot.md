shubham - Tech Stack for Member 1UI & Routing: Streamlit (st.navigation / multi-page pages/ setup) with st.session_state for active user, page routing, and shared filters.Auth & Security Layer: bcrypt or argon2-cffi for password hashing (if you keep login), hmac.compare_digest for checks, and secrets for session/CSRF-style salts — never store API keys or plaintext credentials in Git.   Persistence: SQLite (sqlite3) or JSON-backed store on disk (plus optional Streamlit secrets/env config) so login state/profile, attempt history, and dashboard metrics survive a page refresh.   Charts & Metrics: st.metric, pandas, and Altair/Plotly for score trends, attempt history, and weak-topic bars.   
Auth & Session Edge CasesRefresh drops auth state: st.session_state resets on full browser reloads; back sessions with a signed token/cookie or persist the active profile in SQLite/URL/session store so reload persistence holds without asking for a password every time.Wrong credentials / brute-force spam: Normalize emails/usernames (.strip().lower()), use constant-time checks (hmac.compare_digest / argon2-cffi verify), and enforce a simple per-user/IP cooldown after repeated failures with a clear message (no stack traces).Empty or whitespace-only inputs: Reject blank usernames/passwords before hashing, and never leak whether the username or password was the part that failed.Expired or tampered session state: Validate user IDs against the DB on every page guard (require_auth()) so a stale session_state key cannot render protected views.Multi-user / role bleed: Scope every query by user_id so switching profiles never shows another student's notes, attempts, or weak topics.Secret/config misconfiguration: Check for missing env vars/secrets on startup and show a clean config error instead of crashing on import.   Persistence & Storage Edge CasesCorrupt or missing SQLite/JSON file: Initialize tables/schema idempotently (CREATE TABLE IF NOT EXISTS ...) and wrap DB reads/writes with recovery/backup notices instead of an unhandled OperationalError.Concurrent writes / Streamlit reruns: Two fast reruns or button double-clicks can write duplicate attempts; guard submissions with idempotency keys or DB transactions/WAL mode.Disk/permission failure or read-only deploy: Catch PermissionError / sqlite3.OperationalError and surface an explicit banner explaining that persistence failed (never silently claim "Saved").   Scoring, Charts & Dashboard Edge Cases0 or 1 quiz attempt: Render clean empty states for trend lines and weak-topic rankings instead of ZeroDivisionError, IndexError, or empty-DataFrame chart crashes.   Topic sub-score vs. total mismatch: Validate/recompute totals deterministically in Python; if a submission has rounding drift or missing topic tags, bucket under "Uncategorized" and flag the discrepancy rather than letting totals silently disagree.   Topic name casing/whitespace drift: Normalize labels ("OS", "os ", "Operating Systems") before grouping so weak-topic counts aren't split across duplicate bars.   Timezone & date formatting: Store timestamps in UTC ISO-8601 and format for display so attempt ordering never flips across reloads.Filter combinations returning 0 rows: Handle date/subject filters with zero matches gracefully (clear reset button, no broken Altair/Plotly specs).   









Vishnu ---
Tech Stack for Member 2UI & File Intake: Streamlit (st.file_uploader, st.text_area, st.dataframe / cards, st.session_state) with strict client/server size and extension checks.Parsing & Normalization: Python standard library (pathlib, re, hashlib, datetime), markdown-it-py or simple heading chunker for .md files, and optional pypdf only if you actually allow PDF uploads alongside .md/.txt.Persistence Layer: SQLite (sqlite3) or shared repository helpers from Member 1 (notes table + note_chunks table if chunking) so notes survive full page refreshes and scope cleanly by user_id.Content Hashing & Deduplication: hashlib.sha256 over normalized text to detect exact or near-duplicate uploads.Do You Need Sentence Transformers, LangChain, LangGraph, or ReAct Here?Sentence Transformers: Optional / usually No for a hackathon build. Only add a lightweight embedding model if you want semantic "related notes" search; exact keyword/subject/tag filtering plus heading-based chunking is faster to ship and far easier to explain with AI chat closed.LangChain: No. Document loaders and text splitters are unnecessary overhead when you only have short .md notes and pasted text.LangGraph: No. Ingestion and CRUD don't need graph orchestration.ReAct: No. Agentic tool loops have no place in saving, listing, or deleting notes.Exact Scope & Integration Contract for Member 2Deliverables: Seed the three bundled notes (notes_computer_networks.md, notes_dbms.md, notes_operating_systems.md), file upload + paste-text form, note list with title/subject/date and delete action, and active note selector.   Shared contract to expose: list_notes(user_id), get_note(note_id), create_note(...), delete_note(note_id), and get_note_chunks(note_id) (if Member 3/4 use sections for grounding or "explain my mistake" anchors).   Edge Cases Member 2 Must TackleIngestion & Format Edge CasesEmpty, whitespace-only, or paste-only notes with no title (auto-derive a fallback title or block with a clear validation message).Unsupported file types, binary/corrupt files, or huge uploads (enforce max byte/character limits and UTF-8 decoding with errors="replace" + warning).Non-ASCII characters, Windows CRLF (\r\n) line endings, and Markdown frontmatter/tables breaking naive parsers.Duplicate uploads/pastes (warn or deduplicate via SHA-256 hash instead of silently polluting the library).Library, Filtering & Deletion Edge CasesDeleting a note that already has flashcards or quiz attempts (soft-delete or keep a "Deleted note" reference so historical scores/trends don't break).Special characters/SQL injection in search queries (always use parameterized SQL queries).Case/whitespace inconsistencies in subject tags ("OS", "operating systems ") breaking filters.Concurrent edits or double-click submits during Streamlit reruns (disable submit/use idempotency checks).Storage & Demo Edge CasesMissing bundled sample files on first run (guard seeding with try/except and surface a clear status message).Hard refresh losing newly added/deleted notes (confirm writes commit to SQLite/disk before rerendering).   Very short notes passed downstream to Study View or Quiz Setup (flag "Too short for 8+ flashcards / 10 questions" early).   






umesh--
Tech Stack for Member 3
UI & Interaction: Streamlit (st.selectbox / active note binding, expandable summary sections, interactive flip-card components using st.session_state or lightweight HTML/CSS card state, "Regenerate" action).

LLM & Structured Output: Direct SDK call (e.g., google-genai or OpenAI-compatible SDK with timeout & retry) using Structured Outputs / JSON Schema (pydantic BaseModel validation) so every response is strictly typed before rendering.

Caching & Persistence: Content-hash cache (SHA-256 of note_id + note_content + prompt_version) stored in SQLite/JSON alongside Member 1/2's persistence layer so switching tabs or refreshing does not re-burn API quota.

Grounding Checks: Deterministic Python checks (non-empty summary, len(flashcards) >= 8, optional substring/token overlap check against the note text to flag weak grounding).

Do You Need Sentence Transformers, LangChain, LangGraph, or ReAct Here?
Sentence Transformers: No for the core build. The sample notes (notes_computer_networks.md, notes_dbms.md, notes_operating_systems.md) easily fit inside a single prompt context; embeddings only add model-download latency and extra Q&A surface area.

LangChain: No. A direct SDK call + Pydantic schema validation is cleaner, faster to debug during the 12:15 change request, and much easier to explain with AI chat closed.

LangGraph: No. Summary + flashcards is a single-pass generation (plus one bounded repair retry if validation fails), not a multi-actor graph.

ReAct: No. Tool-calling loops aren't needed to summarize and generate flashcards from an already-selected note.

Exact Scope & Integration Contract for Member 3
Deliverables: AI summary, key concepts list, interactive flip flashcards (≥ 8 grounded in the selected note), regenerate/cache indicator, and graceful error/fallback banner.

Shared contract to expose: get_or_generate_study_pack(note, force_refresh=False) returning {summary, key_concepts, flashcards[], source_hash, generated_at, cache_hit}.

Edge Cases Member 3 Must Tackle
LLM & Schema Failure Edge Cases

Malformed JSON, markdown-fenced garbage, or missing keys (front/back/topic) → validate with Pydantic, trigger at most one bounded retry/repair prompt, then show a clear non-crashing error banner.

Fewer than 8 flashcards returned → explicitly warn/block "Done" state or top up via a scoped retry rather than silently rendering 2 cards.

API timeout, HTTP 429 rate limit, or missing/invalid API key → surface a readable message and keep any previously cached study pack visible.

Grounding & Content Edge Cases

Note edited or deleted in Notes Library after a study pack was cached → invalidate via content hash (SHA-256) so stale summaries don't linger.

Very short, empty, or noisy notes (e.g., 1–2 sentences) → return a low-confidence notice instead of hallucinating textbook filler.

Duplicate or near-identical flashcards → deduplicate normalized front prompts before display.

UI & State Edge Cases

Flip-card state colliding across notes → key card flip toggles by (note_id, card_index) in st.session_state.

Long code blocks, math/symbols, or Markdown tables inside flashcards → escape/sanitize HTML properly so layout doesn't break.

Rapid "Regenerate" clicks → lock the button during in-flight requests to prevent duplicate API spend.




bhaveen ---
Tech Stack for Member 4UI & Timer State: Streamlit (st.selectbox, st.slider / radio for 5–10 questions, MCQ/True-False toggles, st.session_state for active question index, answers, and per-question/total timestamps).LLM & Validation: Direct SDK call with timeouts/retries + Pydantic (BaseModel / TypeAdapter) aligned to sample_quiz_format.json (plus topic tag and optional source-anchor fields), paired with a deterministic 1-shot repair/retry path when output is malformed.   Grading & Integrity: Pure Python deterministic grader (no LLM grading) that computes score, checks exact topic sub-score sums, and records an AttemptRecord into Member 1's persistence layer.   Demo / Reliability Hook: A small "Simulate malformed LLM output" toggle (in dev/demo mode only, clearly labeled) so your team can reliably demonstrate non-crashing error recovery during the 8-minute demo.   Do You Need Sentence Transformers, LangChain, LangGraph, or ReAct Here?Sentence Transformers: No for the core build. Grounding checks can use deterministic heading/keyword/citation verification against the selected note text without adding heavy embedding models.LangChain: No. Output parsers/chains add indirection when the panel asks "why can't we remove validation?"—a plain Pydantic validator + explicit retry function is clearer and faster to defend.   LangGraph: No. A simple generate -> validate -> (optional 1x repair) -> render pipeline covers the brief without graph boilerplate.ReAct: No. Quiz generation should be bounded and deterministic, not an open-ended reasoning loop.Exact Scope & Integration Contract for Member 4Deliverables: Quiz Setup form (5–10 questions, difficulty, MCQ/True-False), one-at-a-time quiz runner with timer, strict JSON/Pydantic validator + error/retry banner, deterministic grader, and Results view handoff (plus co-owning PROMPTS.md / final freeze checks with Member 1).   Shared contract to expose: generate_quiz(note, count, difficulty, q_type) returning validated questions, and submit_attempt(quiz_id, answers, elapsed_sec) writing a persisted AttemptRecord whose per-topic scores sum to the total.   Edge Cases Member 4 Must TackleLLM & Schema Validation Edge CasesInvalid JSON, truncated arrays, wrong count (e.g., 3 instead of 5), or missing/empty answer or explanation → block rendering, run at most one bounded repair retry, and fall back to a clear error banner (never crash).   MCQ option bugs (fewer/more than 4 options, duplicate options, answer not matching any option) → reject in validator before showing the question.   True/False drift (LLM emits A/B/C/D options for a T/F quiz) → enforce format-specific schema rules.   Unanchored/off-note questions → flag or filter items lacking a topic tag or note relevance.   Timer & Runner State Edge CasesTimer expires on the current or final question → auto-lock/advance or auto-submit with explicit "Time expired" marker instead of dropping answers.Page refresh mid-quiz → persist active quiz draft & elapsed time in storage/session or clearly warn and restore safely.Navigating Back/Next or double-clicking Submit → prevent duplicate AttemptRecord writes via idempotency keys.Scoring & Downstream Math Edge CasesCase/whitespace mismatches in answers ("true" vs "True", trailing spaces) → normalize before grading.Missing or inconsistent topic labels → normalize to canonical topic names and verify sum(topic_scores) == total_score before saving.   Very short selected note → warn before generation instead of fabricating filler questions.   


