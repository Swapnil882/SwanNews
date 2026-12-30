# SwanNews v2 — Fake News Detection & Verification Platform

SwanNews v2 is a full-stack news aggregation and claim-verification platform built with **FastAPI**, **PostgreSQL / SQLite + Alembic**, **scikit-learn**, **hybrid RAG**, a **pluggable LLM verifier**, and a **React + TypeScript + Tailwind CSS v4** frontend.

It replaces the original 2017/2022 standalone Python 3.6 scripts with an uncontaminated ML pipeline, live SSRF-safe RSS ingestion, evidence-grounded fact-checking, and an Apple Store India–inspired editorial UI.

---

## What Changed from the Legacy Repository

| Area | Legacy Repo (2017/2022) | SwanNews v2 |
| --- | --- | --- |
| **Dataset** | Corrupted CSV exports (`valid.csv` contained a git merge-conflict marker and 2,572 duplicated lines; `test.csv` had 2,568 duplicated lines; cross-split overlap) | Rebuilt directly from raw 14-column LIAR TSVs using `csv.QUOTE_NONE`; zero merge markers, zero nulls, zero cross-split overlap (12,836 raw → 12,810 clean rows) |
| **ML Pipeline** | Uncalibrated Bag-of-Words classifiers saved as incompatible `final_model.sav` / `model.pkl` artifacts for Python 3.6 | Calibrated text-only TF-IDF `FeatureUnion` (`word 1–3` + `char_wb 3–5`, `sublinear_tf=True`) selected on validation Brier score, Macro-F1, and ROC-AUC, with word-level term explanations |
| **Ingestion** | Manual headline prompt only (`prediction.py`) | Dynamic, SSRF-safe RSS/Atom scraper with 10 pre-seeded India & Global news/fact-check feeds (incl. AltNews & PolitiFact), full-article extraction, boilerplate filtering, URL/title deduplication, and batched RAG indexing |
| **Database** | None | SQLAlchemy 2.0 supporting both **PostgreSQL 18** (with connection pooling + timezone-aware `UTCDateTime`) and **SQLite (WAL)**, managed with **Alembic** migrations and a SQLite → PostgreSQL migration script |
| **Evidence / RAG** | None | Hybrid evidence index (`backend/artifacts/rag_index/`) combining TF-IDF cosine + normalized BM25 (plus optional Gemini/OpenAI dense embeddings) over LIAR fact-checks and scraped live news with source-diversity caps |
| **Verification** | Binary label from raw text alone | Pluggable LLM verifier (`gemini`, `openai`, `ollama`) producing structured JSON verdicts with inline evidence citations—plus an offline deterministic **extractive fallback** requiring zero API keys |
| **Frontend** | Unused Bootstrap/CSS templates & `front.py` | React 19 + Vite 6 + TypeScript + Tailwind CSS v4 web app with 6 routes (`/`, `/feed`, `/verify`, `/articles/:id`, `/channels`, `/models`), clean hairline cards, and live backend health status |

Legacy scripts and images are preserved read-only under `backend/legacy/`.

---

## Directory Structure

```text
Fake_News_Detection/
├── README.md
├── LICENSE
├── .gitignore                       # Protects all .env / .env.local files (keeps *.env.example)
├── docker-compose.yml               # Optional local PostgreSQL 17-alpine service
├── backend/
│   ├── .env.example                 # Template for backend environment variables
│   ├── .env                         # Local backend config (gitignored)
│   ├── alembic.ini                  # Alembic migration configuration
│   ├── requirements.txt             # Python dependencies (incl. psycopg2-binary, alembic)
│   ├── alembic/
│   │   ├── env.py                   # Uses settings.database_url & Base.metadata
│   │   ├── script.py.mako
│   │   └── versions/
│   │       └── 0001_initial_schema.py
│   ├── scripts/
│   │   ├── init_postgres.sql        # Creates swannews DB (and optional app role template)
│   │   ├── migrate_sqlite_to_postgres.py  # Idempotent SQLite -> PostgreSQL migration CLI
│   │   └── start.ps1                # PowerShell backend launcher reading backend/.env
│   ├── app/
│   │   ├── main.py                  # FastAPI app, CORS, lifespan startup, RAG bootstrap
│   │   ├── core/
│   │   │   ├── config.py            # Pydantic Settings loader (reads backend/.env)
│   │   │   └── db.py                # Dual Postgres/SQLite engine, UTCDateTime, get_db()
│   │   ├── models/
│   │   │   └── orm.py               # Channel, Article, VerificationReport ORM models
│   │   ├── schemas/
│   │   │   └── api.py               # Pydantic v2 request/response contracts
│   │   ├── api/
│   │   │   └── v1/                  # /api/v1/{health,channels,articles,verify,models}
│   │   ├── ml/                      # Clean LIAR data prep, training, predictor singleton, CLI
│   │   │   ├── data_prep.py
│   │   │   ├── train.py
│   │   │   ├── predictor.py
│   │   │   └── cli.py
│   │   ├── scraper/                 # Curated feeds, SSRF-safe fetcher, RSS/HTML parser, service
│   │   ├── rag/                     # Chunker, TF-IDF+BM25 / dense embeddings, hybrid store, retriever
│   │   └── llm/                     # Prompts, Gemini/OpenAI/Ollama/fallback providers, verifier
│   ├── artifacts/
│   │   ├── best_model.joblib        # Active production LogisticRegression pipeline
│   │   ├── metrics.json             # Model card, dataset report, benchmarks, legacy comparison
│   │   └── rag_index/               # Persisted hybrid RAG index (built automatically on API startup)
│   ├── data/
│   │   ├── liar_dataset/            # Raw LIAR benchmark TSV files (train/valid/test)
│   │   ├── processed/               # Cleaned CSVs + dataset_report.json
│   │   │   ├── train.csv
│   │   │   ├── valid.csv
│   │   │   ├── test.csv
│   │   │   └── dataset_report.json
│   │   └── fnd.db                   # Default SQLite database (gitignored)
│   ├── legacy/                      # Archived legacy scripts, notebook, and images
│   └── tests/                       # Pytest suite (data prep, ML, scraper, RAG/LLM, API)
└── frontend/
    ├── .env.example                 # Template for Vite environment variables
    ├── .env                         # Local frontend config (gitignored)
    ├── package.json
    ├── vite.config.ts               # Reads VITE_DEV_PORT & VITE_PROXY_TARGET via loadEnv()
    ├── index.html
    ├── public/
    │   └── favicon.svg              # SwanNews app icon
    └── src/
        ├── App.tsx
        ├── main.tsx
        ├── index.css                # Tailwind v4 + Apple Store India–inspired tokens
        ├── vite-env.d.ts            # ImportMetaEnv typings for VITE_*
        ├── config/
        │   └── env.ts               # Typed runtime env helper (appName, apiBaseUrl)
        ├── api/
        │   └── client.ts            # Typed fetch wrapper using env.apiBaseUrl
        ├── components/
        │   ├── layout/              # Layout (sticky translucent navbar, footer, scroll-to-top)
        │   ├── common/              # EmptyState, ErrorBanner, MetricCard, Toast
        │   ├── news/                # ArticleCard, ChannelCarousel, AddChannelModal
        │   └── verification/        # VerdictBadge, ConfidenceMeter, EvidenceList, TermWeights,
        │                            # VerificationReportView, ConfusionMatrix
        ├── hooks/                   # useHealth
        ├── lib/                     # cn, format (UTC parsing, humanized status labels)
        ├── pages/                   # Home, LiveFeed, Verify, ArticleDetail, Channels, Models
        └── types/                   # Shared API response TypeScript interfaces
```

---

## Dataset Integrity & ML Benchmarks

### Before vs. After Cleaning the LIAR Dataset

Source: **LIAR Benchmark Dataset** (William Yang Wang, ACL 2017). Binary mapping:
- `credible (1)`: `true`, `mostly-true`, `half-true`
- `misleading (0)`: `barely-true`, `false`, `pants-fire`

**Legacy Issues Fixed** (recorded in `backend/data/processed/dataset_report.json`):
- Rebuilt `train.csv`, `valid.csv`, and `test.csv` directly from raw 14-column TSV files using `csv.QUOTE_NONE`.
- Removed the git merge-conflict marker that broke legacy `valid.csv`.
- Eliminated duplicated rows in legacy `valid.csv` (`2,572` lines) and `test.csv` (`2,568` lines).
- Deduplicated exact normalized statements across splits with strict priority `train → valid → test`.
- Strictly excluded LIAR speaker credit-history count columns from all models to prevent target leakage.

| Split | Legacy State | Raw TSV Rows | Within-Split Dups Removed | Cross-Split Overlap Removed | Final Clean Rows | Credible (1) | Misleading (0) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `train` | Corrupted CSV export | 10,269 | 17 | 0 | **10,252** | 5,764 | 4,488 |
| `valid` | **2,572 lines** + merge conflict marker | 1,284 | 0 | 5 | **1,279** | 667 | 612 |
| `test` | **2,568 lines** (duplicated rows) | 1,283 | 0 | 4 | **1,279** | 725 | 554 |
| **Total** | — | **12,836** | **17** | **9** | **12,810** | **7,156** | **5,654** |

Post-cleaning integrity checks: `skipped_bad_cols = 0`, `merge_markers_found = 0`, `nulls_or_invalid_dropped = 0`, `cross_split_overlap_after_cleaning = 0`.

### Verified Text-Only ML Benchmarks

All production candidate models consume **raw text only** (`word 1–3` n-grams up to 60k + `char_wb 3–5` n-grams up to 40k, `sublinear_tf=True`) so there is zero train/serve skew when scoring live scraped articles. Selection criterion: well-calibrated on validation (`brier_score <= 0.24`), then highest validation `macro_f1`, `roc_auc`, and lowest `brier_score` (test set strictly held out).

Source: `backend/artifacts/metrics.json` (version `2.0.0`).

| Model | Valid Acc | Valid Macro-F1 | Valid ROC-AUC | Valid Brier | Test Acc | Test Bin-F1 | Test Macro-F1 | Test ROC-AUC | Test Brier |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **`LogisticRegression` (Active)** | **0.6224** | **0.6146** | **0.6779** | **0.2270** | **0.6294** | **0.6992** | **0.6083** | **0.6674** | **0.2256** |
| `CalibratedSoftVotingEnsemble` | 0.6177 | 0.6037 | 0.6797 | 0.2265 | 0.6216 | 0.7042 | 0.5896 | 0.6688 | 0.2245 |
| `CalibratedLinearSVC` | 0.6145 | 0.5957 | 0.6661 | 0.2302 | 0.6138 | 0.7028 | 0.5757 | 0.6562 | 0.2278 |
| `RandomForest` | 0.6059 | 0.5539 | 0.6800 | 0.2332 | 0.6013 | 0.7164 | 0.5226 | 0.6395 | 0.2333 |
| `MultinomialNB` (uncalibrated) | 0.6286 | 0.6202 | 0.6772 | 0.2593 | 0.6278 | 0.6991 | 0.6057 | 0.6704 | 0.2567 |
| `SGDModifiedHuber` | 0.5919 | 0.5884 | 0.6445 | 0.2647 | 0.5950 | 0.6565 | 0.5816 | 0.6318 | 0.2646 |
| *Metadata-Augmented LR (non-production ref.)* | *0.6396* | *0.6303* | *0.7024* | *0.2186* | *0.6755* | *0.7392* | *0.6550* | *0.7122* | *0.2121* |

- **Why `LogisticRegression` won over `MultinomialNB`**: Uncalibrated `MultinomialNB` scored slightly higher raw validation Macro-F1 (`0.6202`), but failed the probability calibration threshold (`brier_score = 0.2593 > 0.24`). `LogisticRegression` delivers well-calibrated probabilities (`valid brier = 0.2270`, `test brier = 0.2256`) and transparent linear term weights.
- **Test confusion matrix (`LogisticRegression`)**: `[[254, 300], [174, 551]]` (rows = actual `[misleading, credible]`, cols = predicted `[misleading, credible]`).
- **Metadata reference benchmark**: Adding LIAR speaker/party/subject/job/state/context (still excluding credit-history counts) raises test Macro-F1 to `0.6550` and ROC-AUC to `0.7122`, confirming metadata carries signal—but it is intentionally **not deployed** because live scraped news articles do not carry PolitiFact speaker metadata.

---

## Setup & Run Guide (Windows PowerShell)

### Prerequisites
- **Python 3.11+** on `PATH`
- **Node.js 18+ / npm** on `PATH`
- *(Optional)* **PostgreSQL 18** (local service) or **Docker Desktop** (for `docker-compose.yml`)

> **PowerShell note:** On Windows PowerShell where script execution policies block `npm.ps1`, use `npm.cmd` instead of `npm` (and `python -m pytest` instead of `pytest.exe`).

### 1. Backend Setup

```powershell
cd a:\projects\Fake_News_Detection\backend
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

`backend/.env` defaults to SQLite (`DB_ENGINE=sqlite`, `DB_PATH=data/fnd.db`) and offline extractive fallback so you can run immediately without configuring passwords or API keys.

### 2. Rebuild Dataset & Retrain Model (Optional)

Clean CSVs (`backend/data/processed/`) and the trained model (`backend/artifacts/best_model.joblib`, gitignored) can be reproduced anytime:

```powershell
cd a:\projects\Fake_News_Detection\backend
python -m app.ml.data_prep
python -m app.ml.train
```

### 3. Start the FastAPI Backend

```powershell
cd a:\projects\Fake_News_Detection\backend
uvicorn app.main:app --reload --port 8000
# Or use the launcher script that reads HOST/PORT from backend/.env:
.\scripts\start.ps1
```

On first startup, the API initializes the database, seeds the 10 default RSS channels (5 India, 5 Global), loads the ML model, and bootstraps the hybrid RAG index from `train.csv` in a background daemon thread. Interactive docs are available at **`http://127.0.0.1:8000/docs`**.

### 4. Start the React Frontend (Second PowerShell Window)

```powershell
cd a:\projects\Fake_News_Detection\frontend
Copy-Item .env.example .env   # if frontend/.env doesn't already exist
npm.cmd install
npm.cmd run dev
```

Open **`http://localhost:5173`**. Vite reads `VITE_DEV_PORT` and proxies `/api/*` to `VITE_PROXY_TARGET` (`http://127.0.0.1:8000`).

To verify a production build:

```powershell
cd a:\projects\Fake_News_Detection\frontend
npm.cmd run build
```

### 5. Run the Automated Test Suite

```powershell
cd a:\projects\Fake_News_Detection\backend
python -m pytest -v
```

### 6. Use the Standalone ML CLI

```powershell
cd a:\projects\Fake_News_Detection\backend
python -m app.ml.cli
# Or pass a claim directly:
python -m app.ml.cli "The reserve bank announced a new digital rupee pilot."
```

---

## Database (PostgreSQL 18 & SQLite)

SwanNews defaults to **SQLite** (`backend/data/fnd.db`, WAL mode) for zero-setup local development, and fully supports **PostgreSQL 18** (local Windows service `postgresql-x64-18`) or the optional Docker **PostgreSQL 17-alpine** container.

### Option A: Use Local PostgreSQL 18

1. Create the `swannews` database using `psql`:
   ```powershell
   psql -U postgres -h 127.0.0.1 -p 5432 -f a:\projects\Fake_News_Detection\backend\scripts\init_postgres.sql
   ```
2. Update `backend/.env` to point at PostgreSQL (either set `DB_ENGINE=postgresql` + `POSTGRES_*` fields, or set an explicit `DATABASE_URL`):
   ```env
   DB_ENGINE=postgresql
   POSTGRES_HOST=127.0.0.1
   POSTGRES_PORT=5432
   POSTGRES_DB=swannews
   POSTGRES_USER=postgres
   POSTGRES_PASSWORD=YOUR_PASSWORD
   # Or override directly:
   # DATABASE_URL=postgresql+psycopg2://postgres:YOUR_PASSWORD@127.0.0.1:5432/swannews
   ```
3. Run Alembic migrations:
   ```powershell
   cd a:\projects\Fake_News_Detection\backend
   python -m alembic upgrade head
   ```

### Option B: Use Docker PostgreSQL (Optional)

```powershell
cd a:\projects\Fake_News_Detection
docker compose up -d postgres
```

This starts `swannews-postgres` (`postgres:17-alpine`) on port `5432` with default credentials `postgres` / `swannews` and database `swannews` (overridable via environment variables). Then configure `backend/.env` as above and run `python -m alembic upgrade head`.

### Migrating Existing SQLite Data to PostgreSQL

Once your PostgreSQL database is created and `backend/.env` points to it, preview and run the idempotent migration script:

```powershell
cd a:\projects\Fake_News_Detection\backend
# 1. Dry run (no writes):
python scripts/migrate_sqlite_to_postgres.py --dry-run

# 2. Live migration (preserves IDs and resets PostgreSQL sequences):
python scripts/migrate_sqlite_to_postgres.py
```

You can also pass explicit `--source path\to\fnd.db` and `--target postgresql+psycopg2://...` flags.

---

## Environment Variables

Both `.env` files are **gitignored** by root `.gitignore` (`**/.env`, `**/.env.local`, `**/.env.*.local`), while `*.env.example` templates stay tracked.

### Backend (`backend/.env` — copy from `backend/.env.example`)

| Variable | Default | Purpose |
| --- | --- | --- |
| `APP_NAME` | `SwanNews` | Application display name |
| `APP_ENV` | `development` | Environment label (`development` \| `production`) |
| `DEBUG` | `false` | Enable debug mode |
| `HOST` | `127.0.0.1` | Server bind host (used by `scripts/start.ps1`) |
| `PORT` | `8000` | Server bind port (used by `scripts/start.ps1`) |
| `DATABASE_URL` | *(empty)* | Explicit SQLAlchemy URL (takes highest precedence when set) |
| `DB_ENGINE` | `sqlite` | `sqlite` \| `postgresql` (used when `DATABASE_URL` is empty) |
| `POSTGRES_HOST` | `127.0.0.1` | PostgreSQL server host |
| `POSTGRES_PORT` | `5432` | PostgreSQL server port |
| `POSTGRES_DB` | `swannews` | PostgreSQL database name |
| `POSTGRES_USER` | `postgres` | PostgreSQL username |
| `POSTGRES_PASSWORD` | *(empty)* | PostgreSQL password (URL-encoded automatically) |
| `DB_PATH` | `data/fnd.db` | SQLite file path (relative to `backend/`) |
| `DB_POOL_SIZE` | `5` | SQLAlchemy connection pool size (PostgreSQL) |
| `DB_MAX_OVERFLOW` | `10` | Max overflow connections (PostgreSQL) |
| `DB_POOL_RECYCLE` | `1800` | Connection recycle interval in seconds (PostgreSQL) |
| `LLM_PROVIDER` | `auto` | Provider mode: `auto` \| `gemini` \| `openai` \| `ollama` \| `fallback` |
| `GEMINI_API_KEY` | *(empty)* | Google Gemini REST API key (`x-goog-api-key`) |
| `GEMINI_MODEL` | `gemini-2.0-flash` | Gemini model name |
| `OPENAI_API_KEY` | *(empty)* | OpenAI REST API key |
| `OPENAI_MODEL` | `gpt-4o-mini` | OpenAI model name |
| `OLLAMA_BASE_URL` | `http://127.0.0.1:11434` | Local Ollama server base URL (used when `LLM_PROVIDER=ollama`) |
| `OLLAMA_MODEL` | `llama3.2` | Local Ollama model name |
| `EMBEDDING_PROVIDER` | `tfidf` | RAG embedding mode: `tfidf` (zero-install TF-IDF + BM25) \| `gemini` \| `openai` |
| `SCRAPE_INTERVAL_MINUTES` | `0` | Periodic background RSS scraping interval in minutes (`0` = disabled) |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Comma-separated allowed CORS origins |

**URL Precedence:** explicit `DATABASE_URL` → `DB_ENGINE=postgresql` built from `POSTGRES_*` → SQLite `DB_PATH`.

**How `LLM_PROVIDER=auto` and Extractive Fallback work:**
- In `auto` mode, SwanNews prefers `GEMINI_API_KEY` if set, then `OPENAI_API_KEY` if set, and otherwise activates **`fallback_extractive`** (local Ollama is used when you explicitly set `LLM_PROVIDER=ollama`).
- If a configured provider key is missing or an API/Ollama call fails at runtime, the verifier gracefully falls back to `fallback_extractive`—which scores retrieved live-news corroboration, LIAR fact-check matches, and the ML signal into a structured report with explicit limitations.

### Frontend (`frontend/.env` — copy from `frontend/.env.example`)

| Variable | Default | Purpose |
| --- | --- | --- |
| `VITE_APP_NAME` | `SwanNews` | Brand name rendered in navbar/footer |
| `VITE_API_BASE_URL` | `/api/v1` | Base URL used by `src/api/client.ts` |
| `VITE_PROXY_TARGET` | `http://127.0.0.1:8000` | Backend target for Vite dev server `/api` proxy |
| `VITE_DEV_PORT` | `5173` | Vite dev server port |

---

## REST API Endpoints

All endpoints are mounted under `/api/v1`. Interactive Swagger UI: **`http://127.0.0.1:8000/docs`**. Root `GET /` returns basic API metadata.

| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/api/v1/health` | Service status, DB dialect/counts, ML model loaded flag, RAG index stats, and active LLM provider |
| `GET` | `/api/v1/channels` | List all configured RSS news channels with live article counts |
| `POST` | `/api/v1/channels` | Add a custom RSS channel (SSRF-validated; `400` on unsafe URL, `409` on duplicate slug/RSS URL) |
| `PATCH` | `/api/v1/channels/{channel_id}` | Update a channel's `enabled`, `name`, or `category` |
| `POST` | `/api/v1/channels/scrape` | Trigger scraping for all enabled channels (or one via `?channel_id=<id>`), batch-indexing new articles once at the end |
| `GET` | `/api/v1/articles` | Paginated feed (`channel`, `region`, `verdict`, `q`, `sort=newest\|oldest\|credibility_desc\|credibility_asc`, `page`, `page_size`) |
| `GET` | `/api/v1/articles/{article_id}` | Full article text, ML credibility breakdown + term weights, saved verification report, and RAG-powered related articles |
| `POST` | `/api/v1/articles/{article_id}/analyze` | Run ML scoring → RAG evidence retrieval → LLM/fallback verification on a stored article and persist the report |
| `POST` | `/api/v1/verify` | Verify arbitrary claim text and/or an SSRF-checked URL (`400` on unsafe URL, `502` on fetch error); persists and returns `VerificationReportOut` |
| `GET` | `/api/v1/models` | Active model card, dataset integrity report, benchmark comparison table, and metadata reference metrics |

---

## Epistemic Note & Limitations

Text-only machine learning scores reflect **linguistic and stylistic patterns** learned from short U.S. political statements in the 2017 LIAR (PolitiFact) benchmark—**they do not measure objective ground truth**. Expect realistic ~0.61–0.63 Macro-F1 and ~0.67 ROC-AUC on clean text-only LIAR; much higher numbers in legacy repos almost always indicate data leakage or duplicated rows.

SwanNews pairs the ML heuristic with live RSS corroboration, hybrid RAG retrieval, and cited LLM (or extractive) synthesis to help surface relevant context, contradictions, and missing evidence. Domain shift still applies to international or long-form journalism, and retrieved/generated reports **assist—rather than replace—critical human judgment**. Always inspect the cited primary sources directly.
