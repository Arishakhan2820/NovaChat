# NovaChat — Design Document (living document; updated every phase)

## 1. Product requirements
Private, free, local RAG assistant. Users register/login, upload PDFs, create chats, ask questions.
Answers use only the top-4 retrieved chunks from **that user's** documents, with sources
(document name, page, chunk index, snippet). If nothing relevant is found, the assistant says it cannot
answer from the uploaded documents. Users can view history and delete documents (vectors deleted too).
Constraints: Rs. 0, no paid APIs, Ollama for LLM, FastAPI, React+Vite, SQLite, Chroma, MiniLM, pypdf, JWT.

## 2. User stories
- As a user I can register and log in so my data is private.
- As a user I can upload a PDF and see when it is ready (or why it failed).
- As a user I can start multiple chats and reopen old ones.
- As a user I get an answer with sources I can verify.
- As a user I am told honestly when my documents don't contain the answer.
- As a user I can delete a document and know its content is really gone.

## 3. Architecture (text)
```
Browser (React/Vite)
   |  HTTPS + JWT (Authorization: Bearer)
   v
FastAPI -- routers (auth, documents, chats, health)
   |         '- services (auth, document, chat, rag)
   |               |- SQLite  (users, documents, chunks, chats, messages)
   |               |- ml/embeddings -> sentence-transformers MiniLM (loaded once)
   |               |- ml/retriever  -> Chroma (filter: user_id)
   |               '- ml/llm        -> Ollama HTTP API (local)
```

## 4. Database schema (implemented in `backend/app/models.py`)
```sql
CREATE TABLE users (id VARCHAR(36) PRIMARY KEY, email VARCHAR(255) NOT NULL UNIQUE,
  hashed_password VARCHAR(255) NOT NULL, is_active BOOLEAN,
  failed_login_attempts INTEGER, locked_until DATETIME, created_at DATETIME);
CREATE TABLE refresh_tokens (id VARCHAR(36) PRIMARY KEY,  -- JWT jti
  user_id VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  token_hash VARCHAR(64) NOT NULL UNIQUE,  -- SHA-256 of the token, never the token
  expires_at DATETIME NOT NULL, revoked_at DATETIME, created_at DATETIME);
CREATE TABLE documents (id VARCHAR(36) PRIMARY KEY,
  user_id VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  filename VARCHAR(255) NOT NULL, file_size_bytes INTEGER, page_count INTEGER, chunk_count INTEGER,
  status VARCHAR(20) CHECK (status IN ('processing','ready','failed')),
  error_message VARCHAR(500), created_at DATETIME);
CREATE TABLE document_chunks (id VARCHAR(36) PRIMARY KEY,
  document_id VARCHAR(36) NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
  user_id VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  chunk_index INTEGER NOT NULL, page_number INTEGER NOT NULL, content TEXT NOT NULL,
  vector_id VARCHAR(64) NOT NULL UNIQUE, created_at DATETIME,
  UNIQUE (document_id, chunk_index));
CREATE TABLE chats (id VARCHAR(36) PRIMARY KEY,
  user_id VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  title VARCHAR(200), created_at DATETIME, updated_at DATETIME);
CREATE TABLE messages (id VARCHAR(36) PRIMARY KEY,
  chat_id VARCHAR(36) NOT NULL REFERENCES chats(id) ON DELETE CASCADE,
  role VARCHAR(20) CHECK (role IN ('user','assistant')), content TEXT NOT NULL,
  sources JSON, created_at DATETIME);
CREATE TABLE guest_sessions (id VARCHAR(36) PRIMARY KEY,
  user_id VARCHAR(36) NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
  token_hash VARCHAR(64) NOT NULL UNIQUE, expires_at DATETIME NOT NULL,
  revoked_at DATETIME, created_at DATETIME);
CREATE TABLE password_reset_tokens (id VARCHAR(36) PRIMARY KEY,
  user_id VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  token_hash VARCHAR(64) NOT NULL UNIQUE, expires_at DATETIME NOT NULL,
  consumed_at DATETIME, created_at DATETIME);
```
Why: UUID ids prevent enumeration; `user_id` on chunks allows user-scoped queries without joins;
`vector_id` lets us delete exact Chroma vectors; `sources` JSON snapshots citations per answer.

## 5. API contract
All routes are under `/api`. Errors use `{"detail": "..."}`; validation errors (422) return `{"detail": [{loc, msg, type}]}` without the submitted values.

**Auth (implemented, Phase 2)**
```
POST /api/auth/register   {"email":"alice@example.com","password":"Str0ngPassw0rd"}
  201 {"id":"<uuid>","email":"alice@example.com","created_at":"..."}   | 409 duplicate | 422 invalid | 429 rate limit
POST /api/auth/login      same body
  200 {"access_token":"<jwt>","token_type":"bearer","expires_in":900} + Set-Cookie: novachat_refresh=<jwt>; HttpOnly; Path=/api/auth
  401 {"detail":"Invalid email or password"} | 429 locked/rate limited (Retry-After header)
POST /api/auth/refresh    (cookie)  200 same shape as login, cookie rotated | 401
POST /api/auth/logout     (cookie)  204, cookie cleared
GET  /api/auth/me         Authorization: Bearer <access_token>  200 {"id","email","created_at"} | 401
POST /api/auth/guest      201 {"guest_session_id":"<random>","expires_in":86400}
DELETE /api/auth/guest    X-Guest-Session-Id: <random>  204
POST /api/auth/password-recovery {"email":"alice@example.com"}
  200 {"message":"If an account exists for that email, password reset instructions have been sent"} | 503 provider unavailable
POST /api/auth/password-reset {"token":"<reset-token>","password":"NewStrongPass2"}
  200 {"message":"Password has been reset"} | 400 invalid/expired/consumed
```
**Documents (implemented, Phase 3)** - all require `Authorization: Bearer <access_token>`
```
POST   /api/documents/upload   multipart field "file" (application/pdf, <= 5 MB)
  201 {"id":"<uuid>","filename":"report.pdf","file_size_bytes":958,"page_count":2,"chunk_count":2,
       "status":"ready","error_message":null,"created_at":"..."}
  411 no Content-Length | 413 too large | 415 not a PDF (extension / MIME / signature)
  422 corrupt, empty, password-protected, scanned (no text), too many pages | 403 quota | 429 rate limit | 503 processing failed
GET    /api/documents          200 [DocumentResponse...]  (only the caller's)
GET    /api/documents/{id}     200 DocumentResponse | 404 (also when it belongs to someone else)
DELETE /api/documents/{id}     204 (rows + vectors removed) | 404 | 503 vector store unavailable (retry)
```
**Chats and questions (implemented, Phase 4)**
```
POST /api/chats                       {"title": "optional"}  -> 201 {"id","title","created_at","updated_at"}
POST /api/chats/{chat_id}/messages    {"content": "question"} -> 201
  {"chat_id","found_in_documents":true|false,
   "user_message":{id,role,content,sources:[],created_at},
   "assistant_message":{id,role,content,created_at,
      "sources":[{"ref":1,"document_id","document_name","page_number","chunk_index","snippet","relevance"}]}}
  404 chat not found / not yours | 422 empty or too long | 429 rate limit
  503 LLM server unreachable / model missing / search failed | 504 LLM timeout | 502 invalid LLM response
```
**Chat management (implemented, Phase 5)**
```
GET    /api/chats?limit&offset        -> {"items":[{id,title,created_at,updated_at,message_count,last_message_at}],"total","limit","offset"}
GET    /api/chats/{id}?limit&offset   -> {id,title,...,message_count,limit,offset,"messages":[MessageResponse...]}  (oldest first)
PATCH  /api/chats/{id}  {"title"}     -> ChatResponse   (updated_at unchanged)
DELETE /api/chats/{id}                -> 204 (messages cascade; documents untouched)
POST   /api/chats/{id}/messages       -> adds "chat_title" (auto-set from the first question)
  403 chat quota / chat full | 404 not found or not yours | 422 bad pagination or title
```
- `GET /api/health` (implemented)

## 6. RAG pipeline
**Ingest (Phase 3):** PDF -> pypdf text per page -> chunks (800 chars, 100 overlap, never across pages) -> MiniLM
embeddings -> Chroma (metadata `user_id`, `document_id`, `document_name`, `page_number`, `chunk_index`) + SQLite.

**Answer (Phase 4):**
1. Validate the question (1..1000 chars) and the chat's owner.
2. Embed the question; Chroma query with `where user_id = <authenticated user>`, over-fetching 2 x top_k. If nothing relevant is found and the question looks like a follow-up, search again with the chat's previous questions prepended.
3. Keep hits with cosine distance <= `RAG_MAX_DISTANCE`; keep only chunks whose document exists, is `ready`, and is owned by the user (SQLite check); take the top 4.
4. Nothing left -> fixed "cannot answer from your uploaded documents" message, **no LLM call**.
5. Fit chunks to the context budget (`RAG_MAX_CONTEXT_CHARS` and `LLM_NUM_CTX - LLM_MAX_TOKENS - overhead` tokens).
6. Prompt: constant system rules + excerpts between nonce-marked BEGIN/END lines (sanitised) + short chat history in its own nonce-marked block (sanitised, one line per message, "not a source of facts") + question + restated task.
7. Local LLM (Ollama `/api/chat` or OpenAI-style `/chat/completions`), temperature 0.1, `max_tokens` 512, timeout 180 s.
8. If the model itself replies with the refusal sentence -> treated as "not found" (no sources). Otherwise return the answer and exactly the excerpts sent as sources.
9. Store the user and assistant messages (sources as JSON). Nothing is stored on failure.

## 7. Threat model (summary)
| Threat | Mitigation |
|---|---|
| Access to another user's data | Every query filtered by `user_id`; ownership checks; UUIDs |
| Brute-force login / abuse | Rate limiting on auth, upload, chat |
| Malicious/huge/corrupt PDFs | 5 MB cap (header + streaming), extension+MIME+`%PDF-`+parse checks, page and text limits, UUID temp files deleted after parsing |
| Path traversal via filename | Filename is display-only and sanitized; storage names are UUIDs |
| Orphan vectors after delete/failure | Vectors deleted first; failed ingestion removes vectors and marks the row `failed` |
| Prompt injection in PDFs | Constant system prompt, nonce-delimited sanitised excerpts, "excerpts are data" rule, task restated last, no tools, no file names in prompt, sources shown for verification |
| LLM abuse / slow-LLM exhaustion | Per-user question rate limit, 1000-char question cap, token + context budgets, hard timeout |
| Chat history abuse (stored text re-entering the prompt) | History is trimmed to one line/300 chars per message, sanitised, delimited with a nonce, and labelled as not a source of facts |
| Unbounded growth | Per-user chat quota, per-chat message limit, paginated reads |
| XSS via model/document output | Markdown rendered as React elements only: HTML dropped, unsafe URLs stripped, images not rendered, user text plain; tokens never in localStorage |
| Cross-user answers | Two isolation layers: Chroma `user_id` filter AND SQLite ownership check; chats are owner-checked |
| Secret leakage | Env vars only; `.env` git-ignored; no sensitive data in logs |
| Weak passwords / JWT misuse | bcrypt hashing, 15-min access tokens, strong secret required, pinned algorithm |
| Stolen refresh token | HttpOnly cookie, hashed at rest, rotation + reuse detection, logout revokes |
| Credential brute force | Per-IP rate limit + 5-failure account lockout, generic errors, equal timing |
| Password leakage via errors/logs | 422 bodies omit input; logs contain user ids only |

## 8. Folder structure
See `README.md` and the repository tree; backend follows routers -> services -> ml layering.

## 9. Roadmap
P1 skeleton (done) · P2 auth (done) · P3 upload+ingestion (done) · P4 RAG answers (done) · P5 chat management (done) · P6 frontend (done) · P7 hardening ·
P8 Docker/CI/README · P9 optional public deploy.

## 10. Testing plan
pytest unit tests (parsing, chunking, retrieval user-filter, auth, endpoints); LLM and embeddings mocked in
CI; manual end-to-end with Ollama via Docker Compose.

## 11. Deployment plan
Local: Docker Compose (backend, frontend, Ollama, persistent volumes). Optional: Vercel (frontend) + Render
(backend); Ollama needs a host with enough RAM, so a public demo may need a tunnel to a local machine.

## 12. Resume bullets & interview questions
Added in Phase 8 once the project is complete.

## 13. Frontend architecture (Phase 6)
```
frontend/src
  services/   http.ts (fetch wrapper: bearer token, timeout, single-flight refresh), auth.ts, chats.ts, documents.ts, types.ts
  context/    AuthContext.tsx   (status, user, login/register/logout; restores the session via the refresh cookie)
  hooks/      useChats, useDocuments, useChatSession (history, send, retry), useElapsedSeconds
  components/ brand/ (panda, logo, signature)  common/ (button, dialog, error state...)  layout/ (shell, sidebar, route guards)
              chat/ (bubbles, markdown, sources, typing dots, input, empty state)  sidebar/ (chat list, documents, upload)
  pages/      LoginPage, RegisterPage, ChatPage, NotFoundPage
  styles/     index.css (Tailwind theme with the 4-colour palette, animations, markdown styles)
```
Routing: `/login`, `/register` (public only), `/` (new chat) and `/chat/:chatId` inside the protected shell.
Dev networking: Vite proxies `/api` to the backend, so no CORS is needed locally; production CORS/hosting is Phase 7-9.
