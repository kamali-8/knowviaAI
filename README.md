# KNOWVIA AI — Enterprise Knowledge & Intelligence Assistant

**Tagline:** *Turn Documents into Intelligence.*

KNOWVIA AI (Version 1) is a locally running PDF-based Retrieval-Augmented Generation (RAG) web application. It lets users upload English text-based PDFs (up to a configurable 100-page workspace limit), index them locally using Sentence Transformers and FAISS, and ask grounded questions answered by a local LLM served via Ollama—with exact document filename and page-level citations.

All document storage, embedding generation, vector search, and LLM inference run locally on your machine. No external paid AI APIs are used.

---

## Features

- **Private User Profiles (Name + Unique Password)**: Users sign in or create a profile using their name and password. Multiple users may share the same name, while passwords must be globally unique across profiles (enforced via keyed HMAC-SHA256 fingerprint without storing plaintext passwords). Clear notifications appear if a password is already taken or a name is already in use.
- **Strict Per-User Isolation**: Every profile has its own document records, 100-page workspace limit, chat history, and dedicated FAISS index file (`storage/indexes/user_<id>.index`). One user can never view, search, or delete another user's documents.
- **Unified Single-Page Workspace**: Upload PDFs, monitor processing status, process/retry, delete documents (with inline confirmation), ask questions, view citations, and clear chat — all on the same page.
- **PDF Upload & Validation**: Validates file type (`.pdf`), PDF magic header, file size, password protection, readability, and enforces each profile's page limit (`MAX_TOTAL_PAGES`, default `100`).
- **Page-by-Page Text Extraction**: Uses PyMuPDF to extract text while preserving original 1-based PDF page numbers and detecting empty or likely scanned image pages.
- **Overlapping Text Chunking**: Splits extracted text per page into chunks of approximately 500 tokens with ~80 tokens of overlap, preserving document ID, filename, and page number metadata.
- **Local Embedding Generation**: Uses Sentence Transformers (`all-MiniLM-L6-v2`) locally on CPU to create 384-dimensional normalized vectors.
- **Persistent Vector Search**: Stores vectors in per-user FAISS indexes (`IndexIDMap2` + `IndexFlatIP` for cosine similarity) with a 1:1 mapping to SQLite chunk IDs.
- **Grounded Question Answering**: Retrieves the most relevant chunks, checks a minimum relevance threshold, uses a compact context budget with internal streaming for faster local CPU answers, and responds strictly from the provided document context.
- **Accurate Source Citations**: Displays the exact PDF filename, original page number, relevance score, and text snippet for every supported answer.
- **Honest Insufficient-Information Handling**: Clearly responds when the uploaded documents do not contain enough information to answer a question.

---

## Technology Stack

| Layer | Technology |
|---|---|
| Frontend | Next.js 14, React 18, TypeScript, Tailwind CSS, Lucide Icons |
| Backend | Python, FastAPI, Uvicorn, Pydantic, HTTPX |
| PDF Processing | PyMuPDF (`fitz`) |
| Embeddings | Sentence Transformers (`all-MiniLM-L6-v2`) |
| Vector Store | FAISS (`faiss-cpu`) |
| Database | SQLite |
| Local LLM | Ollama |

---

## Architecture Overview

```mermaid
flowchart LR
    User["User Browser"] --> UI["Next.js Frontend\n(localhost:3000)"]
    UI -->|REST API| API["FastAPI Backend\n(localhost:8000)"]

    subgraph LocalPipeline["Local Processing & RAG Pipeline"]
        PDF["PyMuPDF\n(PDF Extraction)"]
        Chunk["Chunk Service\n(~500 tok / 80 overlap)"]
        Embed["Sentence Transformers\n(all-MiniLM-L6-v2)"]
        FAISS["FAISS Index\n(storage/indexes/knowvia.index)"]
        DB["SQLite DB\n(storage/knowvia.db)"]
        Files["Local PDF Storage\n(storage/uploads/)"]
        Ollama["Ollama Local LLM\n(localhost:11434)"]
    end

    API --> Files
    API --> PDF --> Chunk --> Embed
    Embed --> FAISS
    Chunk --> DB
    API -->|Top-5 Similarity Search| FAISS
    FAISS -->|Chunk IDs| DB
    API -->|Grounded Context + Question| Ollama
    Ollama -->|Answer + Source Citations| API
```

---

## Project Structure

```text
KNOWVIA AI/
├── frontend/
│   ├── app/
│   │   ├── globals.css
│   │   ├── layout.tsx
│   │   ├── page.tsx               # Dashboard
│   │   ├── documents/page.tsx     # PDF upload & management
│   │   ├── ask/page.tsx           # Chat Q&A with citations
│   │   └── settings/page.tsx      # System, Ollama & storage status
│   ├── components/
│   │   ├── AppShell.tsx
│   │   └── StatusBadge.tsx
│   ├── lib/
│   │   ├── api.ts
│   │   └── types.ts
│   ├── public/
│   │   └── knowvia-logo.svg
│   ├── .env.local.example
│   ├── next.config.mjs
│   ├── package.json
│   ├── postcss.config.mjs
│   ├── tailwind.config.ts
│   └── tsconfig.json
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── config.py
│   │   ├── database/
│   │   │   └── db.py
│   │   ├── models/
│   │   │   └── schemas.py
│   │   ├── routes/
│   │   │   ├── health.py
│   │   │   ├── documents.py
│   │   │   └── chat.py
│   │   └── services/
│   │       ├── pdf_service.py
│   │       ├── chunk_service.py
│   │       ├── embedding_service.py
│   │       ├── vector_service.py
│   │       ├── ollama_service.py
│   │       └── rag_service.py
│   ├── .env.example
│   └── requirements.txt
├── storage/
│   ├── uploads/
│   └── indexes/
├── .env.example
├── .gitignore
└── README.md
```

---

## Prerequisites

- **Python**: 3.10 – 3.12 recommended (for prebuilt `faiss-cpu`, `PyMuPDF`, and `torch`/`sentence-transformers` wheels)
- **Node.js**: v18+ (v20/v22 recommended) and `npm`
- **Ollama**: Installed locally ([https://ollama.com/download](https://ollama.com/download))

---

## Installation Instructions

### 1. Clone / Open Project Directory

```powershell
git clone <repository-url>
cd knowviaAI
```

### 2. Backend Setup (Python Dependencies)

Create and activate a virtual environment inside `backend/`:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

> **Windows Note:** If `python` points to the Microsoft Store alias, use `py -3.12 -m venv .venv` (or whichever Python 3.10–3.12 version you have installed) instead of `python`.
>
> **Note on first embedding run:** `all-MiniLM-L6-v2` (~90 MB) is downloaded once from Hugging Face to your local cache the first time you process a document or ask a question. After caching, embedding runs completely offline and no document text is ever sent externally.

### 3. Frontend Setup (Node Dependencies)

Open a new terminal in the project root:

```powershell
cd frontend
npm install
```

### 4. Ollama Installation & Model Setup

1. Install Ollama from [https://ollama.com/download](https://ollama.com/download).
2. Ensure Ollama is running (it usually runs in the background; you can also start it manually):

```powershell
ollama serve
```

3. Pull the configured model (default is `llama3.2`):

```powershell
ollama pull llama3.2
```

4. Verify the model is available:

```powershell
ollama list
```

> You can use any other local Ollama model (e.g., `mistral`, `gemma2`, `qwen2.5:3b`) by setting `OLLAMA_MODEL` in your `.env` file.

---

## Environment Variable Configuration

Copy `.env.example` to `.env` in the project root (or `backend/.env`), and copy `frontend/.env.local.example` to `frontend/.env.local`:

```powershell
Copy-Item .env.example .env
Copy-Item frontend\.env.local.example frontend\.env.local
```

Key environment variables:

| Variable | Default | Description |
|---|---|---|
| `MAX_TOTAL_PAGES` | `100` | Maximum total PDF pages allowed in the workspace |
| `MAX_FILE_SIZE_MB` | `25` | Maximum upload size per PDF file in MB |
| `CHUNK_SIZE_TOKENS` | `500` | Approximate target chunk size in tokens |
| `CHUNK_OVERLAP_TOKENS` | `80` | Approximate overlap between consecutive chunks |
| `TOP_K_RESULTS` | `3` | Number of relevant chunks retrieved per query |
| `MIN_RELEVANCE_SCORE` | `0.25` | Minimum cosine similarity score to treat context as relevant |
| `AUTH_SECRET` | *(auto-generated)* | Secret used for HMAC password-uniqueness fingerprints (set explicitly in production) |
| `SESSION_TTL_HOURS` | `168` | Profile session expiry duration in hours |
| `EMBEDDING_MODEL` | `all-MiniLM-L6-v2` | Local Sentence Transformers model name |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Local Ollama API base URL |
| `OLLAMA_MODEL` | `llama3.2` | Ollama model used for answer generation |
| `OLLAMA_TIMEOUT_SECONDS` | `240` | Request timeout for Ollama generation |
| `CORS_ORIGINS` | `http://localhost:3000,http://127.0.0.1:3000` | Allowed frontend origins |
| `NEXT_PUBLIC_API_URL` | `http://localhost:8000` | Backend URL used by the Next.js frontend |

---

## Startup Commands

### Option 1 — Single Command (Recommended)

Run **both** the FastAPI backend (`:8000`) and Next.js frontend (`:3000`) together in one PowerShell terminal from the project root:

```powershell
cd knowviaAI
npm run dev
```

*(Or run `.\start.ps1` directly — `npm run dev` calls it under the hood.)*

Press `CTRL+C` once to stop both servers cleanly.

### Option 2 — Separate Terminals

#### Terminal 1 — Backend API (FastAPI)

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --reload --reload-dir app --host 0.0.0.0 --port 8000
```

- API root: `http://localhost:8000`
- Interactive API docs (Swagger UI): `http://localhost:8000/docs`

#### Terminal 2 — Frontend Dashboard (Next.js)

```powershell
cd frontend
npm run dev
```

- Web application: `http://localhost:3000`

---

## Backend API Endpoints

- `POST /auth/register` — Create a profile (common names allowed with notice; duplicate passwords rejected with `409`).
- `POST /auth/login` — Sign in with name and password, returning a bearer session token.
- `GET /auth/me` — Return the authenticated user's profile.
- `POST /auth/logout` — Revoke the current session token.
- `POST /documents/upload` — Validate and store a PDF file for the signed-in profile.
- `POST /documents/{document_id}/process` — Extract text with PyMuPDF, chunk, generate embeddings, and index in SQLite + the user's FAISS index.
- `GET /documents` — List only the signed-in user's documents and capacity summary.
- `DELETE /documents/{document_id}` — Delete only a user-owned document, its SQLite chunks, and its FAISS vectors.
- `POST /chat/ask` — Run RAG query strictly against the signed-in user's documents and return answer + citations.
- `GET /health` — Public system health endpoint returning aggregate counts only (no user documents exposed).

---

## How to Use the Application

1. Open `http://localhost:3000` and review workspace capacity and system readiness on the **Dashboard**.
2. Open **Settings** to confirm that the backend API, SQLite database, FAISS index, and Ollama model are ready.
3. Open **Documents** and drag-and-drop (or select) an English text-based PDF.
   - KNOWVIA AI validates and uploads the file, then automatically extracts text, splits it into overlapping chunks, generates local embeddings, and updates the FAISS index.
   - If a document contains empty or scanned pages, warnings are shown clearly.
4. Open **Ask KNOWVIA**, type a question about your uploaded PDFs, and press **Enter** (or click **Send**).
   - Supported answers display citation cards showing the source PDF filename, exact page number, match score, and snippet.
   - If the documents do not contain enough information, KNOWVIA AI responds honestly:
     > *"I could not find sufficient information in your uploaded documents to answer this question."*
5. Return to **Documents** at any time to delete files and free workspace page capacity.

---

## Known Version 1 Limitations

- **PDF Only**: Only `.pdf` documents are supported (no DOCX, TXT, CSV, or images).
- **No OCR for Scanned PDFs**: Scanned image-based PDFs are detected and flagged with clear warnings/errors, but text is not OCR-extracted.
- **English Text Focus**: Optimized for English text-based PDFs using `all-MiniLM-L6-v2`.
- **Unique Password Policy**: Enforcing globally unique passwords allows determining whether a chosen password is already in use; for strict production security, prefer email + unique username authentication instead.
- **Workspace Page Limit**: Capped at 100 total PDF pages per profile by default (configurable via `MAX_TOTAL_PAGES`).
- **Chat Persistence**: Conversation history is kept in browser `localStorage` scoped per profile ID (not stored in SQLite).
- **Token Estimation**: Chunk sizing uses a fast word-to-token approximation (`~1.3 tokens/word`) instead of downloading an external tokenizer vocabulary.
