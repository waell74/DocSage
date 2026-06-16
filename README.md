# DocSage 🌿

A local, privacy-first document chatbot powered by Retrieval-Augmented Generation (RAG).
Upload your PDFs, research papers, or company documents and ask questions in natural
language — DocSage answers using only what's in your documents, with source citations.

No cloud APIs. No data leaving your machine. Everything runs locally.

![Python](https://img.shields.io/badge/Python-3.12-blue?logo=python)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115-green?logo=fastapi)
![LangChain](https://img.shields.io/badge/LangChain-0.3.7-orange)
![ChromaDB](https://img.shields.io/badge/ChromaDB-0.5.18-red)
![Docker](https://img.shields.io/badge/Docker-ready-blue?logo=docker)

---

## What it does

DocSage lets you have a conversation with your documents. Instead of searching through
pages manually, you ask a question and get a precise answer backed by exact excerpts
from your source material.

- **Upload** PDFs, Word documents, or plain text files
- **Ask** questions in natural language
- **Get answers** grounded strictly in your documents, never hallucinated
- **See sources** — every answer shows exactly which page and file it came from
- **Follow up** — conversation history is maintained for multi-turn dialogue

---

## Architecture

DocSage implements a full RAG pipeline:

```
Document Upload
      │
      ▼
 Load & Parse          (PyPDF, Docx2txt, TextLoader)
      │
      ▼
  Chunk Text           (RecursiveCharacterTextSplitter, 500 chars, 100 overlap)
      │
      ▼
 Generate Embeddings   (all-MiniLM-L6-v2, runs locally on CPU)
      │
      ▼
  Store Vectors        (ChromaDB, persisted to disk)

User Question
      │
      ▼
 Embed Query           (same MiniLM model)
      │
      ▼
 Similarity Search     (Chroma top-3 chunks)
      │
      ▼
 Build Prompt          (system instructions + chunks + chat history)
      │
      ▼
 Generate Answer       (Phi-3-mini via Ollama, streamed token by token)
      │
      ▼
 Response + Citations
```

---

## Tech stack

| Layer | Technology | Reason |
|---|---|---|
| Backend | FastAPI | Async-native, streaming support, auto API docs |
| Frontend | Vanilla HTML/CSS/JS | No framework overhead, demonstrates fundamentals |
| RAG orchestration | LangChain | Document loaders, text splitters, retriever abstraction |
| Vector database | ChromaDB | Persistent, embedded, zero infrastructure required |
| Embeddings | all-MiniLM-L6-v2 | 80MB, runs on CPU, strong retrieval quality |
| LLM | Phi-3-mini (Q4) via Ollama | Free, local, fits in 4GB VRAM / 8GB RAM |
| Deployment | Docker + docker-compose | Reproducible, portable, production-ready |

---

## Hardware requirements

DocSage is optimized for modest consumer hardware:

| Resource | Minimum | Recommended |
|---|---|---|
| RAM | 8 GB | 16 GB |
| VRAM | 0 GB (CPU works) | 4 GB |
| Disk | 10 GB free | 20 GB free |
| OS | Windows / macOS / Linux | Any |

On 8 GB RAM with no GPU, expect response times of 30–90 seconds per answer.
With a 4 GB GPU, Ollama will partially offload layers and responses arrive in 10–30 seconds.

---

## Prerequisites

Install these before running DocSage:

- [Python 3.12](https://www.python.org/downloads/release/python-3129/)
- [Docker Desktop](https://www.docker.com/products/docker-desktop/)
- [Ollama](https://ollama.com) — runs the local LLM

---

## Quick start

### 1. Clone the repository

```bash
git clone https://github.com/your-username/docsage.git
cd docsage
```

### 2. Install and start Ollama

Download Ollama from https://ollama.com, then pull the model:

```bash
ollama pull phi3:mini
```

Verify it works:

```bash
ollama run phi3:mini "Say hello."
```

Ollama runs as a background service and starts automatically after installation.

### 3. Run with Docker (recommended)

```bash
docker compose up
```

First run takes 5–10 minutes to build the image and download dependencies.
Subsequent starts are instant.

Open your browser:
- **Chat**: http://localhost:8000
- **Upload**: http://localhost:8000/upload-page
- **API docs**: http://localhost:8000/docs

### 4. Run locally (development)

```bash
cd backend
python -m venv venv

# Windows
venv\Scripts\activate
# macOS / Linux
source venv/bin/activate

pip install torch --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements.txt

python -m uvicorn app.main:app --reload --port 8000
```

Create a `.env` file in `backend/`:

```env
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=phi3:mini
```

---

## Usage

### Uploading a document

1. Go to http://localhost:8000/upload-page
2. Drag and drop a PDF, DOCX, or TXT file (max 20 MB)
3. Wait for the status to change from **processing** to **ready**
4. The document is now searchable

### Asking questions

1. Go to http://localhost:8000
2. Optionally select a specific document from the sidebar (or leave on "All documents")
3. Type your question and press Enter or click Send
4. Watch the answer stream in token by token
5. Click the source chips below the answer to expand the exact excerpts used

### Tips for best results

- Ask specific factual questions rather than open-ended ones
- If the answer seems off, try rephrasing — retrieval is sensitive to wording
- Use "Search in: [specific document]" when you know which file contains the answer
- The model will say "I don't have enough information" if the answer isn't in your documents — this is intentional, not a bug

---

## Project structure

```
docsage/
├── docker-compose.yml
├── .env.example
├── .gitignore
├── README.md
├── backend/
│   ├── Dockerfile
│   ├── requirements.txt
│   └── app/
│       ├── main.py              # FastAPI app, router registration, static files
│       ├── config.py            # Centralized settings via pydantic-settings
│       ├── logging_config.py    # Structured logging setup
│       ├── routers/
│       │   ├── upload.py        # /upload, /status, /documents endpoints
│       │   └── chat.py          # /chat (streaming), /chat/sources endpoints
│       ├── services/
│       │   ├── ingestion.py     # Load → chunk → embed → store pipeline
│       │   ├── retrieval.py     # Query embedding + Chroma similarity search
│       │   ├── llm.py           # Prompt construction + Ollama streaming
│       │   └── registry.py      # In-memory document status tracking
│       └── models/
│           └── schemas.py       # Pydantic request/response models
└── frontend/
    ├── index.html               # Chat interface
    ├── upload.html              # Document upload interface
    ├── css/style.css            # Dark theme UI
    └── js/
        ├── chat.js              # Streaming response, source citations
        └── upload.js            # Drag-and-drop, progress polling
```

---

## Configuration

All settings are in `backend/app/config.py` and can be overridden via environment
variables or a `.env` file:

| Variable | Default | Description |
|---|---|---|
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Ollama API endpoint |
| `OLLAMA_MODEL` | `phi3:mini` | Model to use for generation |
| `EMBEDDING_MODEL_NAME` | `all-MiniLM-L6-v2` | Sentence-transformers model |
| `CHUNK_SIZE` | `500` | Characters per chunk |
| `CHUNK_OVERLAP` | `100` | Overlap between chunks |
| `RETRIEVAL_TOP_K` | `3` | Chunks retrieved per query |
| `MAX_UPLOAD_SIZE_MB` | `20` | Maximum file upload size |

---

## API reference

The full interactive API documentation is available at http://localhost:8000/docs
when the server is running.

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/upload` | Upload and process a document |
| `GET` | `/status/{document_id}` | Check processing status |
| `GET` | `/documents` | List all uploaded documents |
| `POST` | `/chat` | Stream a RAG answer (SSE) |
| `POST` | `/chat/sources` | Get source chunks without LLM generation |
| `GET` | `/health` | Health check |

---

## Design decisions

**Why Phi-3-mini instead of a larger model?**
Optimized for 8 GB RAM / 4 GB VRAM. At Q4 quantization it uses ~2.3 GB, leaving
headroom for the embedding model, ChromaDB, and the OS. Phi-3-mini's instruction
following is strong relative to its size, which matters for RAG where the model
needs to stay grounded in provided context.

**Why ChromaDB instead of FAISS?**
ChromaDB handles persistence, metadata filtering, and LangChain integration with
minimal boilerplate. FAISS's advantages (raw speed at massive scale) don't apply
at portfolio data volumes. The vector store is abstracted behind LangChain's
interface, so migration is possible without rewriting the pipeline.

**Why run Ollama natively instead of in Docker?**
On an 8 GB system, Docker Desktop's overhead (~0.5–1 GB) combined with the LLM's
memory footprint would leave insufficient headroom. Running Ollama natively lets it
use GPU offloading efficiently and keeps the containerized backend lean.

**Why vanilla JS instead of React?**
The frontend is two pages with straightforward state. A framework would add build
tooling complexity without improving the user experience. Vanilla JS demonstrates
that you can choose the right tool for the scope, not default to frameworks.

**Why no relational database?**
Document metadata is tracked in an in-memory registry intentionally scoped to
single-user local deployment. A production extension would add SQLAlchemy +
SQLite for persistence across restarts, or PostgreSQL for multi-user isolation.

---

## Known limitations

- **Single user only** — no authentication or document isolation between users
- **No OCR** — scanned/image-only PDFs won't extract text; use text-based PDFs
- **Document registry resets on restart** — re-upload documents after restarting
  the server (vectors remain in ChromaDB; only the status metadata resets)
- **Response speed** — 30–90 seconds on CPU-only hardware; plan demos accordingly
- **Context window** — Phi-3-mini uses a 4K context window; very long documents
  will have reduced retrieval coverage

---

## Future improvements

- [ ] SQLite-backed document registry (survives server restarts)
- [ ] User authentication and per-user document isolation
- [ ] OCR support for scanned PDFs (Tesseract integration)
- [ ] Hybrid search (vector + keyword BM25) for better exact-term recall
- [ ] Re-ranking retrieved chunks with a cross-encoder
- [ ] Streaming response cancellation
- [ ] Document deletion endpoint
- [ ] Support for additional file types (HTML, CSV, Markdown)
- [ ] Swap Ollama for Groq API for faster demos (provider abstraction already in place)

---

## Troubleshooting

**Ollama request timed out**
The model is loading into memory. Run `ollama run phi3:mini "hello"` in a terminal
to pre-warm it, then retry your question.

**Frontend shows 404 in Docker**
Make sure you're using the updated `docker-compose.yml` with `context: .` and the
updated `Dockerfile` with `COPY frontend/ ./frontend/`.

**`chroma-hnswlib` fails to install on Windows**
Install Microsoft C++ Build Tools from https://visualstudio.microsoft.com/visual-cpp-build-tools/
(select "Desktop development with C++"), restart your terminal, then retry.

**Status stays "processing" forever**
Check the server logs for an error message. Common causes: unsupported file format,
scanned PDF with no extractable text, or file exceeding the 20 MB limit.

**Very slow responses**
Normal on CPU-only inference. Consider switching to `phi3:mini` (already default)
if you changed the model, or use Groq's free API tier for faster generation.

---

## License

MIT License — see [LICENSE](LICENSE) for details.

---

## Acknowledgements

Built with [LangChain](https://langchain.com), [ChromaDB](https://trychroma.com),
[Ollama](https://ollama.com), [FastAPI](https://fastapi.tiangolo.com), and
[Sentence Transformers](https://sbert.net).
