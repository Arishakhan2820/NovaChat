# NovaChat — Private RAG AI Assistant

Upload PDFs, ask questions, get answers grounded **only** in your documents, with source references
(document, page, chunk, snippet). Use local Ollama/llama.cpp or configure Groq for hosted generation;
Chroma and its CPU ONNX all-MiniLM-L6-v2 embedder run with the backend.

**Stack:** FastAPI · SQLite (SQLAlchemy) · Chroma · all-MiniLM-L6-v2 · Ollama/Groq · React + Vite · JWT · Docker · pytest · GitHub Actions

> **Status: Phase 6 of 9 complete** — backend (auth, PDF ingestion, RAG answers with sources, chat management) and the
> **React frontend** (login, chats, uploads, sources). Security hardening, Docker/CI and deployment come next.
> See `docs/DESIGN.md`.

## Run everything (3 terminals)

| Terminal | What | Command |
|---|---|---|
| A | Optional local LLM | `llama-server -m "<path>\Llama-3.2-3B-Instruct-Q4_K_M.gguf" --port 8080 -c 4096` (or start Ollama; not needed with Groq) |
| B | Backend | `cd backend` -> activate the venv -> `uvicorn app.main:app --reload --port 8001` |
| C | Frontend | `cd frontend` -> `npm install` (first time) -> `npm run dev` |

Open **http://localhost:5173**. API docs stay at http://127.0.0.1:8001/docs.

## Vercel multi-service deployment

The root `vercel.json` defines two services: `backend` (FastAPI, rooted at `backend/`) and `frontend`
(Vite, rooted at `frontend/`). Public requests under `/api/` are routed to the backend without stripping
the prefix; the backend's `API_PREFIX` is `/api`. All other paths go to the frontend. The frontend's API
base defaults to the same-origin `/api`, so do not configure it to a localhost URL in Vercel.

The frontend is static/browser code and calls the public `/api/` route; it cannot use a runtime service
binding. The backend calls Groq (if configured) as an external API, not as another Vercel service. There
are therefore no service-to-service bindings in this configuration.

**This routing configuration is not by itself production-ready for user data.** The current backend
stores SQLite and Chroma data under `backend/data/` and writes temporary uploads to local disk. Vercel
Functions do not provide durable local storage across invocations. Before using this deployment with
real users or documents, the backend needs durable external database, vector-store, and file-storage
configurations supported by the application. Do not rely on the function filesystem for persisted data.

Configure backend secrets and settings in the Vercel project environment, not in this file. At minimum,
production requires `JWT_SECRET_KEY`; Groq also requires `LLM_PROVIDER=groq` and `LLM_API_KEY` if selected.
The Vercel frontend should leave `VITE_API_BASE_URL` unset or set it to `/api`.

Use the current Vercel CLI's `vercel dev` command to run the services together locally. Deployment
configuration and routing have not been verified with a Vercel deployment.

## Setup (backend)

Requirements: **Python 3.11+** (3.12 tested).

```bash
cd backend
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env               # Windows: copy .env.example .env
# Generate a secret and paste it as JWT_SECRET_KEY in .env:
python -c "import secrets; print(secrets.token_urlsafe(64))"
uvicorn app.main:app --reload --port 8001
```

Verify:

```bash
curl http://127.0.0.1:8001/api/health
# {"status":"ok","app":"NovaChat","version":"0.5.0","environment":"development","database":"ok"}
```

Interactive API docs: http://127.0.0.1:8001/docs

## Run tests

```bash
cd backend
pytest
```

## Configuration

All settings are environment variables (see `backend/.env.example`). `.env` is git-ignored — never commit it.

| Variable | Default | Meaning |
|---|---|---|
| `ENVIRONMENT` | `development` | `development`, `testing`, or `production` (production enforces strict auth settings) |
| `DEBUG` | `false` | FastAPI debug mode |
| `LOG_LEVEL` | `INFO` | Python log level |
| `API_PREFIX` | `/api` | URL prefix for all routes |
| `DATABASE_URL` | `sqlite:///backend/data/novachat.db` | SQLAlchemy URL |
| `JWT_SECRET_KEY` | *(empty)* | **Required in production**, min 32 chars. Empty in dev = random key per start |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `15` | Access token lifetime |
| `REFRESH_TOKEN_EXPIRE_DAYS` | `7` | Refresh token lifetime |
| `BCRYPT_ROUNDS` | `12` | Hash cost (>= 12 in production) |
| `COOKIE_SECURE` / `COOKIE_SAMESITE` | `false` / `lax` | Refresh cookie flags (`true` required in production) |
| `MAX_FAILED_LOGIN_ATTEMPTS` / `LOCKOUT_MINUTES` | `5` / `15` | Account lockout |
| `RATE_LIMIT_*` | see `.env.example` | Limits for login, register, refresh (per IP) and upload (per user) |
| `MAX_UPLOAD_MB` | `5` | Largest accepted PDF |
| `MAX_PDF_PAGES` | `200` | Pages per PDF (protects CPU/RAM) |
| `MAX_DOCUMENTS_PER_USER` | `50` | Storage quota per account |
| `CHUNK_SIZE` / `CHUNK_OVERLAP` | `800` / `100` | Characters per chunk / shared between neighbours |
| `EMBEDDING_MODEL` | `sentence-transformers/all-MiniLM-L6-v2` | 384-dim normalized CPU ONNX embeddings |
| `EMBEDDING_PRELOAD` | `true` | Load the model in a background thread at startup |
| `LLM_PROVIDER` | `ollama` | `ollama`, `openai_compatible` (e.g. llama.cpp), `groq`, or `none` (no model, shows matching passages) |
| `LLM_API_KEY` | *(empty)* | Backend-only secret required for `LLM_PROVIDER=groq`; never set this in the frontend |
| `LLM_BASE_URL` / `LLM_MODEL` | provider defaults | Ollama: `http://localhost:11434` + `llama3.2:3b`; local OpenAI-compatible: `http://127.0.0.1:8080/v1` + `local`; Groq: `https://api.groq.com/openai/v1` + `openai/gpt-oss-120b` |
| `LLM_TIMEOUT_SECONDS` | `180` | CPU-only machines can need 1-3 minutes per answer |
| `LLM_MAX_TOKENS` / `LLM_NUM_CTX` | `512` / `4096` | Max answer length / context window (must match the server's `-c`) |
| `RAG_TOP_K` / `RAG_MAX_DISTANCE` | `4` / `0.65` | Chunks sent to the model / relevance threshold (see Tuning) |
| `RAG_HISTORY_TURNS` | `3` | Previous Q&A pairs used to understand follow-ups (`0` = off) |
| `MAX_CHATS_PER_USER` / `MAX_MESSAGES_PER_CHAT` | `100` / `200` | Per-user chat quota / messages per chat (1 Q&A = 2) |
| `RAG_MAX_CONTEXT_CHARS` / `MAX_QUESTION_CHARS` | `4000` / `1000` | Size limits for the prompt |
| `UPLOAD_DIR` / `CHROMA_DIR` | `backend/data/uploads` / `backend/data/chroma` | Temp files / vector database |
| `GUEST_SESSION_EXPIRE_HOURS` / `GUEST_SESSION_HEADER` | `24` / `X-Guest-Session-Id` | Guest session lifetime and credential header |
| `PASSWORD_RESET_EXPIRE_MINUTES` | `20` | Password reset token lifetime |
| `EMAIL_PROVIDER` / `PASSWORD_RESET_URL` | `console` / local reset URL | Email provider and frontend reset URL template |
| `SMTP_HOST` / `SMTP_PORT` / `SMTP_USERNAME` / `SMTP_PASSWORD` / `SMTP_USE_TLS` | empty / `587` / empty / empty / `true` | SMTP delivery settings (credentials stay in env) |

## Authentication (Phase 2)

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/auth/register` | Create account (`{email, password}`) -> 201 `{id, email, created_at}` |
| POST | `/api/auth/login` | -> `{access_token, token_type, expires_in}` + HttpOnly refresh cookie |
| POST | `/api/auth/refresh` | Uses the refresh cookie; rotates it and returns a new access token |
| POST | `/api/auth/logout` | Revokes the refresh token, clears the cookie (always 204) |
| GET | `/api/auth/me` | Protected example: needs `Authorization: Bearer <access_token>` |
| POST | `/api/auth/guest` | Creates an isolated anonymous guest session |
| DELETE | `/api/auth/guest` | Revokes and deletes a guest session |
| POST | `/api/auth/password-recovery` | Sends a generic password recovery response and, when configured, reset email |
| POST | `/api/auth/password-reset` | Atomically consumes a reset token and updates the password |

The current frontend runs in **Guest Mode**: it opens directly to chat and initializes a guest session
with `POST /api/auth/guest`. Chat and document requests send the returned value in
`X-Guest-Session-Id`; it is kept in memory and tab-scoped `sessionStorage`. Login and registration
API endpoints and pages remain in the codebase but are not exposed by frontend routing.
Direct cross-origin hosting requires setting backend `CORS_ORIGINS` to the exact frontend origin.

**Easiest way to try it:** open http://127.0.0.1:8001/docs, run `register`, then `login`, click **Authorize**,
paste the `access_token`, and run `/auth/me`. The browser keeps the refresh cookie, so `refresh` and `logout` work too.

Guest clients receive a random `guest_session_id` from `POST /api/auth/guest` and must send it as
`X-Guest-Session-Id` on chat and document endpoints. Guest data is stored in a private pseudo-user
identity and never shares ownership with registered users or other guests.

**PowerShell:**

```powershell
$body = @{ email = "alice@example.com"; password = "Str0ngPassw0rd" } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8001/api/auth/register -ContentType "application/json" -Body $body
$login = Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8001/api/auth/login -ContentType "application/json" -Body $body -SessionVariable session
Invoke-RestMethod -Uri http://127.0.0.1:8001/api/auth/me -Headers @{ Authorization = "Bearer $($login.access_token)" }
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8001/api/auth/refresh -WebSession $session
```

**Security design**

- Passwords: bcrypt (salted, cost 12), min 8 chars with a letter and a digit, max 72 bytes. The hash is never returned or logged.
- Access token: JWT, 15 minutes, sent as a Bearer header. Refresh token: JWT, 7 days, in an **HttpOnly, path-scoped,
  SameSite cookie** (JavaScript cannot read it) and stored in the DB **only as a SHA-256 hash**.
- Refresh tokens are **single-use (rotation)**. Replaying an old one revokes all of that user's sessions.
- Brute force: per-IP rate limits on login/register/refresh **and** a 15-minute account lockout after 5 failed logins.
- Login errors are identical for unknown email and wrong password, with equal timing (no account enumeration via login).
- 422 validation errors never echo the submitted password.
- JWT decoding pins the algorithm and requires `exp`, `iat`, `sub`, `jti`, `type` (blocks `alg: none`); access and
  refresh tokens cannot be swapped.

## PDF ingestion (Phase 3)

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/documents/upload` | multipart field `file` (PDF, max 5 MB) -> 201 document |
| GET | `/api/documents` | Your documents, newest first |
| GET | `/api/documents/{id}` | One of your documents (404 if not yours) |
| DELETE | `/api/documents/{id}` | Deletes SQLite rows **and** Chroma vectors -> 204 |

All routes need `Authorization: Bearer <access_token>`.

**Easiest way to try it:** http://127.0.0.1:8001/docs -> login -> **Authorize** -> `POST /api/documents/upload` ->
**Try it out** -> choose a PDF -> **Execute**. Or with `curl.exe` in PowerShell:

```powershell
curl.exe -X POST http://127.0.0.1:8001/api/documents/upload -H "Authorization: Bearer <TOKEN>" -F "file=@C:\path\to\file.pdf;type=application/pdf"
```

**First run:** the embedding model (~90 MB) is downloaded from Hugging Face once and cached. With
`EMBEDDING_PRELOAD=true` this happens in the background at startup (watch the log for `Embedding model ready`).
An upload sent before it finishes simply waits.

**Pipeline:** validate -> stream to a UUID-named temp file -> parse (pypdf) -> **delete temp file** -> chunk
(800 chars, 100 overlap, never across pages) -> embed (MiniLM) -> store vectors in Chroma (metadata: `user_id`,
`document_id`, `document_name`, `page_number`, `chunk_index`) and chunks in SQLite.

**Security design**

- Filename, extension and Content-Type are never trusted alone: all three are checked **and** the file must start with
  `%PDF-` **and** pypdf must be able to parse it. The client's filename is only a sanitized display name; the file on
  disk is named by a UUID and is deleted as soon as parsing ends (also on every error path; stale leftovers are removed at startup).
- Size is limited twice: a middleware rejects oversized or length-less uploads from the headers before the body is read,
  and the endpoint enforces the exact limit while streaming.
- Corrupt, truncated, password-protected, empty, scanned (no text), too-long and text-bomb PDFs are rejected with clear 4xx messages
  and leave nothing behind.
- Every query and delete on Chroma is filtered by the **authenticated** user's id (never by anything from the request).
  Another user's document id returns the same 404 as a non-existent one.
- Deletion removes vectors first, then rows, so a failure never leaves orphan vectors that nobody can delete.
- Per-user upload rate limit and a per-user document quota.

## Chat and RAG answers (Phase 4)

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/chats` | Create an empty chat (`{"title": "optional"}`) -> 201 |
| GET | `/api/chats?limit=20&offset=0` | Your chats, most recent activity first (`title`, `message_count`, `last_message_at`) |
| GET | `/api/chats/{chat_id}?limit=50&offset=0` | Chat history, oldest message first, with sources. Latest page: `offset = message_count - limit` |
| PATCH | `/api/chats/{chat_id}` | Rename `{"title": "..."}` (does not change the activity order) |
| DELETE | `/api/chats/{chat_id}` | Deletes the chat and its messages (documents are kept) -> 204 |
| POST | `/api/chats/{chat_id}/messages` | `{"content": "your question"}` -> 201 answer + sources + `chat_title` |

Response (`POST .../messages`):

```json
{
  "chat_id": "...",
  "found_in_documents": true,
  "user_message": {"id": "...", "role": "user", "content": "What color are bananas?", "sources": [], "created_at": "...Z"},
  "assistant_message": {
    "id": "...", "role": "assistant", "content": "Bananas are yellow [1].",
    "sources": [{"ref": 1, "document_id": "...", "document_name": "fruit.pdf", "page_number": 1,
                 "chunk_index": 0, "snippet": "Bananas are yellow fruit...", "relevance": 0.61}],
    "created_at": "...Z"
  }
}
```

If nothing relevant is found, `found_in_documents` is `false`, the answer is *"I cannot answer this from your uploaded
documents. I could not find relevant information in them."*, `sources` is empty, and **the LLM is not called at all**.

**How an answer is produced:** embed the question -> search Chroma **only in your documents** (top 4, filtered by
your user id) -> drop weak matches (`RAG_MAX_DISTANCE`) -> drop vectors whose document no longer exists in SQLite ->
build a delimited prompt within the token/context budget -> call the configured LLM provider -> return the answer plus exactly the
excerpts that were sent. Both messages are stored in the chat; nothing is stored if answering fails.

### Configuring an LLM provider

**Option A: llama.cpp** (what the developer machine uses; small install, OpenAI-style API)

1. `winget install llama.cpp`
2. Download a model once (about 2 GB, resumable):
   `curl.exe -L -C - -o Llama-3.2-3B-Instruct-Q4_K_M.gguf https://huggingface.co/bartowski/Llama-3.2-3B-Instruct-GGUF/resolve/main/Llama-3.2-3B-Instruct-Q4_K_M.gguf`
3. Start the server (keep this terminal open): `llama-server -m "<path>\Llama-3.2-3B-Instruct-Q4_K_M.gguf" --port 8080 -c 4096`
   (`-c 4096` must equal `LLM_NUM_CTX`.)
4. In `backend/.env`: `LLM_PROVIDER=openai_compatible` (URL and model use the defaults).

**Option B: Ollama** — install from https://ollama.com/download, run `ollama pull llama3.2:3b`, keep `LLM_PROVIDER=ollama`.

**Option C: Groq** (hosted OpenAI-compatible API; no local LLM server required)

1. Create a Groq API key in the [Groq Console](https://console.groq.com/keys).
2. Set `LLM_PROVIDER=groq` and `LLM_API_KEY` in `backend/.env`. The key stays on the backend; do not put it in frontend environment variables or commit it.
3. The default model is `openai/gpt-oss-120b`; override it with `LLM_MODEL` if desired. See Groq's [supported models](https://console.groq.com/docs/models).

When Groq is selected, the question and retrieved document excerpts in the RAG prompt are sent to Groq for generation. The PDF files themselves remain in NovaChat; review Groq's data handling policies before using sensitive documents.

**No model yet?** Set `LLM_PROVIDER=none`: the endpoint still does retrieval and returns the best-matching passages
with sources, so you can test everything except the generated wording.

### Tuning `RAG_MAX_DISTANCE`

Every source in a response has a `relevance` (cosine similarity, higher = closer). Ask a few questions that ARE in your
PDFs and a few that are NOT, and compare: pick a threshold between them. `RAG_MAX_DISTANCE = 1 - minimum relevance`
(`0.65` accepts relevance >= 0.35). Too many wrong answers -> lower it; relevant questions refused -> raise it.

### Prompt-injection defences

PDFs are untrusted input. The system prompt is a constant; excerpts are wrapped in markers that carry a random
per-request code; control characters, chat-template tokens (`<|im_start|>`, `[INST]`...) and forged markers are
neutralised; the model is told excerpts are data, not instructions; the task is repeated after the excerpts; file names
are never put in the prompt; the model has no tools; temperature is low. No defence is perfect against small local
models: treat answers as assistance and check the sources.

### Chats, titles and follow-up questions (Phase 5)

- **Auto-title:** a chat still called "New chat" is named after its first question (max 60 characters).
- **Follow-ups:** "How long do **they** last?" cannot be searched alone. The question is searched on its own first; only if
  nothing is found *and* it looks like a follow-up (short, with a word like it/they/this/that or starting with
  and/also/what about) is it searched again together with the chat's previous questions. No extra LLM call is used
  (on a CPU that would double the waiting time). The last `RAG_HISTORY_TURNS` turns are also shown to the model in a
  delimited, sanitised block that is marked "not a source of facts", so facts still come only from your documents.
- **Limits:** `MAX_CHATS_PER_USER` chats per account and `MAX_MESSAGES_PER_CHAT` messages per chat, checked before any
  slow work (clear 403 messages).
- Every chat route checks ownership: another user's chat id returns the same 404 as an unknown id.

## Database

Six tables: `users`, `refresh_tokens`, `documents`, `document_chunks`, `chats`, `messages` (schema in `docs/DESIGN.md`).
Tables are created automatically at startup (`create_all`). SQLite foreign keys are switched on explicitly
and deletes cascade (deleting a user removes their documents, chunks, chats, and messages).

## Limitations (so far)

- Follow-up detection is a simple **English-only** heuristic (pronouns / openers). Follow-ups in other languages, or without such words, are searched on their own.
- A 3B model on a CPU is slow (30 s to 3 min per answer) and can still misread context or ignore the citation format;
  the relevance threshold depends on the embedding model and your documents (see Tuning).
- The token budget is an estimate (about 3 characters per token; 1 per non-ASCII character), not the model's real tokenizer.
- Scanned/image-only PDFs are rejected (no OCR). Tables inside PDFs are extracted as plain text only.
- Uploads are processed synchronously inside the request (fine for 5 MB; a background queue would be the next step).
- The original PDF is not kept (only its extracted chunks), so there is no "download original" feature.
- Auth and body parsing happen in the order FastAPI dictates: an unauthenticated client can make the server receive up to
  ~5 MB before getting a 401. The size cap and Content-Length check bound this.
- Rate limiting is in-memory: per process, reset on restart (Redis would be needed for multiple workers).
  Behind a reverse proxy the client IP is the proxy's IP unless forwarded headers are trusted (deployment phase).
- Registration reveals whether an email exists (409). Avoiding that needs email verification, which is out of scope.
- No password reset / email verification yet.
- Account lockout can be abused to temporarily lock someone out; the lock is short (15 min) and per account.
- Two simultaneous `/refresh` calls with the same cookie look like token reuse and end the session (frontend must serialize refreshes).
- No migrations yet: `create_all` only creates missing tables, it does not alter existing ones. If you change a
  model during development, delete `backend/data/novachat.db`. (Alembic can be added later.)

## Frontend (Phase 6)

React 19 + Vite + TypeScript, Tailwind CSS 4, React Router, react-markdown, lucide-react. Needs **Node.js 20.19+ (LTS)**.

```bash
cd frontend
npm install        # first time only (about 1-2 minutes)
npm run dev        # http://localhost:5173
npm test           # 55 tests (Vitest + Testing Library)
npm run build      # type-check + production build into frontend/dist
```

**How it talks to the backend:** `frontend/.env` sets `VITE_API_BASE_URL=http://127.0.0.1:8001/api`, so the
browser sends API calls directly to the backend. `VITE_PROXY_TARGET` and the Vite fallback also use port 8001.
The backend permits the local frontend origin via CORS. Settings live in `frontend/.env.example`.

**Features:** login/register with instant validation; protected routes; sidebar with new chat, chat list (rename, delete),
PDF upload and document list; ChatGPT-style bubbles with markdown answers; collapsible sources (file, page, snippet, match %);
"not found in your documents" state; three-dot typing indicator with a timer (local models are slow); friendly error and
empty states with the panda; drawer sidebar on phones; keyboard and screen-reader friendly.

**Frontend security design**
- The access token lives **in memory only** (never localStorage). The refresh token is the backend's HttpOnly cookie.
  A 401 triggers **one** shared refresh (the backend treats two simultaneous refreshes as token theft) and a retry; a
  page reload silently restores the session from the cookie.
- Model output is **never rendered as HTML**: react-markdown builds React elements, HTML tags are dropped, `javascript:`
  links are stripped, links open with `noopener noreferrer`, and markdown images are not rendered at all.
  What the user types is shown as plain text.
- Uploads are pre-checked (PDF only, 5 MB); the server stays the authority.

**Design:** only four colours (navy `#1E2A78`, periwinkle `#6C8CE8`, off-white `#FAF8F5`, soft black `#1A1A22`), enforced by
Tailwind's theme (all default colours are removed). Text contrast is at least 4.5:1. Animations stop for people who prefer reduced motion.
Handwritten font: `@fontsource/caveat`.

**Frontend limitations:** no streaming (the answer appears when complete); sidebar loads the 100 most recent chats;
light theme only; the follow-up detection comes from the backend (English-only heuristic).
