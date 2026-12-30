# SwanNews

**AI-powered news verification combining calibrated machine learning, hybrid RAG evidence retrieval, and citation-backed reasoning.**

[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-18-4169E1?logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![React](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)](https://react.dev/)
[![TypeScript](https://img.shields.io/badge/TypeScript-5-3178C6?logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![Tailwind CSS](https://img.shields.io/badge/Tailwind_CSS-v4-06B6D4?logo=tailwindcss&logoColor=white)](https://tailwindcss.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

SwanNews aggregates live journalism from trusted Indian and global newsrooms, screens headlines with a calibrated NLP classifier, retrieves corroborating or contradicting evidence across live articles and historical fact-checks, and synthesizes transparent, citation-backed verdicts inside a clean, minimalist web interface.

---

## Key Capabilities

- **Real-Time News Ingestion** — Tracks 10 curated India & Global RSS feeds (including fact-checkers AltNews and PolitiFact) with SSRF-protected fetching, full-article extraction, boilerplate removal, URL deduplication, and image quality checks.
- **Calibrated ML Credibility Scoring** — Evaluates text-only linguistic patterns using a `LogisticRegression` pipeline over word (`1–3`) and character (`3–5`) TF-IDF n-grams trained on the cleaned LIAR benchmark, returning calibrated probabilities and top contributing terms.
- **Hybrid RAG Evidence Engine** — Retrieves diverse, ranked citations from both live scraped articles and **10,252 historical PolitiFact/LIAR fact-checks** using TF-IDF + BM25 (with optional dense embeddings).
- **Pluggable LLM Verification** — Supports **Google Gemini**, **OpenAI**, and **local Ollama** for structured JSON verdicts with inline citations, plus an automatic deterministic fallback when no API key is configured.
- **Editorial Web Interface** — Six responsive pages: **Home**, **Live Feed** (filter, search, refresh, batch verify), **Fact-Check Studio** (paste claim or article URL), **Article Detail**, **Channels Manager**, and **Models & Insights**.
- **Production-Ready Storage** — Dual **PostgreSQL 18** and **SQLite** support via SQLAlchemy 2.0, connection pooling, timezone-aware UTC timestamps, and versioned **Alembic** migrations.

---

## Architecture

```mermaid
flowchart LR
    A["RSS / Atom News Feeds & Article URLs"] --> B["SSRF-Safe Scraper & Parser"]
    B --> C[("PostgreSQL / SQLite")]
    B --> D["Calibrated ML Model"]
    C --> E["Hybrid RAG Index"]
    D --> F["LLM / Extractive Verifier"]
    E --> F
    F --> G["FastAPI REST API (/api/v1)"]
    G <--> H["React + TypeScript Web App"]
```

---

## Tech Stack

| Layer | Technologies |
| --- | --- |
| **Backend** | Python 3.11+, FastAPI, Uvicorn, Pydantic v2, httpx, BeautifulSoup4, feedparser |
| **ML & RAG** | scikit-learn, SciPy, NumPy, pandas, joblib, Hybrid TF-IDF + BM25 |
| **LLM Providers** | Google Gemini, OpenAI, Ollama, deterministic extractive fallback |
| **Database** | PostgreSQL 18 (or SQLite fallback), SQLAlchemy 2.0, Alembic, psycopg2 |
| **Frontend** | React 19, Vite 6, TypeScript, Tailwind CSS v4, React Router, Lucide Icons |

---

## Quick Start

### Prerequisites
- Python 3.11+
- Node.js 18+
- *(Optional)* PostgreSQL 18 or Docker Desktop

### 1. Clone

```bash
git clone https://github.com/Swapnil882/SwanNews.git
cd SwanNews
```

### 2. Backend

```powershell
cd backend
python -m pip install -r requirements.txt
Copy-Item .env.example .env

# Optional: rebuild clean dataset & train ML model
python -m app.ml.data_prep
python -m app.ml.train

# Start API server (docs at http://127.0.0.1:8000/docs)
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

### 3. Frontend

```powershell
cd frontend
Copy-Item .env.example .env
npm.cmd install
npm.cmd run dev
```

Open **http://127.0.0.1:5173** in your browser. *(Use `npm` instead of `npm.cmd` on macOS/Linux.)*

---

## Configuration

Copy `.env.example` to `.env` inside both `backend/` and `frontend/`. Environment files are excluded from Git by default.

- **Database:** Defaults to SQLite for instant startup. Set `DB_ENGINE=postgresql` with `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_DB`, `POSTGRES_USER`, and `POSTGRES_PASSWORD` (or `DATABASE_URL`) and run `python -m alembic upgrade head` to use PostgreSQL. An optional `docker-compose.yml` is included (`docker compose up -d postgres`).
- **LLM Verification:** Set `GEMINI_API_KEY`, `OPENAI_API_KEY`, or `LLM_PROVIDER=ollama` in `backend/.env`. Without a key, SwanNews runs automatically in deterministic extractive fallback mode.

---

## CLI & Testing

Run from `backend/`:

```powershell
python -m app.scraper.cli                                  # Scrape enabled channels + ML score + RAG index
python -m app.scraper.cli --analyze --limit 25             # Scrape and verify pending articles
python -m app.ml.cli "Sample headline or claim to check"   # Single-claim ML prediction
python -m pytest -v                                        # Run automated test suite (34 tests)
```

---

## API Overview

Interactive OpenAPI documentation is available at **`http://127.0.0.1:8000/docs`**.

| Endpoint | Purpose |
| --- | --- |
| `GET /api/v1/health` | Service status, database dialect, ML & RAG health, active LLM provider |
| `GET / POST / PATCH /api/v1/channels` | List, add (SSRF-checked), and manage RSS news channels |
| `POST /api/v1/channels/scrape` | Trigger live scraping across all enabled channels (or `?channel_id=`) |
| `GET /api/v1/articles` | Filterable, searchable, paginated news feed |
| `GET /api/v1/articles/{id}` | Full article, ML explanation, verification report, and related coverage |
| `POST /api/v1/articles/{id}/analyze` | Run or refresh ML + RAG + verdict analysis for an article |
| `POST /api/v1/articles/analyze-pending` | Batch-verify unanalyzed scraped articles |
| `POST /api/v1/verify` | Verify custom claim text or an SSRF-validated article URL |
| `GET /api/v1/models` | Active model card, benchmarks, confusion matrix, and dataset report |

---

## Model Performance

Trained on the cleaned, deduplicated **LIAR Benchmark Dataset** (William Yang Wang, ACL 2017 — `10,252` train / `1,279` validation / `1,279` test, zero cross-split leakage, text-only features to avoid train/serve skew):

| Model | Test Accuracy | Test Macro-F1 | Test ROC-AUC | Test Brier |
| --- | ---: | ---: | ---: | ---: |
| **`LogisticRegression` (Active)** | **62.94%** | **0.6083** | **0.6674** | **0.2256** |
| `CalibratedSoftVotingEnsemble` | 62.16% | 0.5896 | 0.6688 | 0.2245 |
| `CalibratedLinearSVC` | 61.38% | 0.5757 | 0.6562 | 0.2278 |
| `MultinomialNB` | 62.78% | 0.6057 | 0.6704 | 0.2567 |
| `RandomForest` | 60.13% | 0.5226 | 0.6395 | 0.2333 |

> **Responsible AI Note:** Automated credibility scores capture statistical language patterns — **not objective ground truth**. SwanNews pairs ML signals with live source retrieval and cited reasoning to assist, not replace, human verification.

---

## License

Licensed under the [MIT License](LICENSE). The LIAR dataset remains subject to its original academic research terms.
