<!-- banner -->
<a href="https://bizlens-steel.vercel.app">
  <picture>
    <source media="(prefers-color-scheme: light)" srcset="./.github/assets/banner-light.svg" />
    <img src="./.github/assets/banner.svg" width="100%" alt="Project banner" />
  </picture>
</a>

# BizLens — Quantum Horizon Enterprise Intelligence Ecosystem

> **Turn Your Data Into Decisions.**  
> *Analyze. Understand. Decide.*

**Live demo: [bizlens-steel.vercel.app](https://bizlens-steel.vercel.app)**

The demo opens with sample datasets already loaded. Files you upload there are kept only until the server restarts, so use it to try the app, not to store data.

BizLens is an enterprise business intelligence and decision-support platform designed around the **Quantum Horizon** design system (warm-black surfaces, glowing orange accents, glassy cards, 3D hero objects, and a comprehensive Dark / Light / Hybrid theme system).

---

## The Core Principle

> **Analytics calculates. GenAI explains.**  
> Gemini is not the calculator. Gemini is never allowed to invent dataset numbers.

Every KPI, segment total, period comparison, and forecast is derived deterministically by the analytics engine (DuckDB over immutable Parquet files). Google Gemini receives pre-computed, verified facts as structured JSON and provides narratives, summaries, and recommendations. Every AI-generated output is validated by a strict numerical guardrail.

---

## Bring Your Own Data

Upload any sales or transactions file (CSV, TSV, Excel, JSON or Parquet, up to 50 MB and 1,000,000 rows). BizLens cleans it on the way in and lists every change it made:

- **Encodings and layouts:** UTF-8, UTF-8 with BOM, UTF-16 and Windows-1252/Latin-1 files; comma, semicolon, tab or pipe separators; title lines above the header; blank rows, repeated headers and TOTAL rows; the data sheet of a multi-sheet workbook.
- **Amounts written as text:** `₹1,23,456`, `Rs. 4,500`, `$1,200.50`, `1.234,56 €`, `(1,200)` and `12%` become real numbers.
- **Dates in any common format:** `31/01/2024` vs `01/31/2024` (worked out from the data), `31-Jan-2024`, `Jan-2024`, `Q1 2024`, `20240131`, Excel serial numbers and Unix timestamps.
- **Line-item files:** when there is quantity and unit price but no sales column (for example the Online Retail dataset), revenue is calculated as quantity × unit price.
- **Column names in other languages:** common Spanish, Portuguese, French, German and Hindi (in English letters) names (`Ventas`, `Fecha`, `Coste`...) are recognised.

Files that are not business data (HR lists, stock prices, marks sheets) are rejected with a clear reason instead of showing made-up numbers.

---

## System Requirements

- **Python**: 3.12+ (tested up to 3.14)
- **Node.js**: 20+ (Node v24 supported)
- **Database**: SQLite (built-in development default) or PostgreSQL 16+ (production)
- **Docker & Docker Compose** (optional for containerized deployment)

---

## Quick Start (Single-Command)

The entire application (FastAPI backend + DuckDB analytics engine + compiled React UI) can now be launched with a single command from the project root:

```bash
# 1. Start everything with one command
python app.py
```
> **What this does:**
> - Launches the unified FastAPI server on `http://127.0.0.1:8000/`.
> - Serves both the backend REST APIs (`/api/v1/*`) and the production React Cyber-Glass frontend with full client-side SPA routing (`/dashboard`, `/reports`, `/observatory`, `/settings`).
> - Automatically opens your default web browser to `http://127.0.0.1:8000/`.

### Development Mode (Concurrent Vite + FastAPI)
If you are developing frontend components and want hot-reloading:
```bash
python app.py --dev
```
- **Backend API:** `http://127.0.0.1:8000`
- **Frontend UI (Vite):** `http://localhost:5173`
- **Interactive API Docs:** `http://127.0.0.1:8000/api/docs`

---

## Manual Multi-Process Setup (Alternative)

### 1. Configure Environment
```bash
cp .env.example .env
```

### 2. Backend Setup
```bash
cd backend
python -m venv venv
# Windows:
.\venv\Scripts\activate
# Linux/macOS:
source venv/bin/activate

pip install -r requirements.txt
alembic upgrade head
python -m app.data.demo_seed
uvicorn app.main:app --reload --port 8000
```

### 3. Frontend Setup
```bash
cd frontend
npm install
npm run dev
```
Open [http://localhost:5173](http://localhost:5173) in your browser.

---

## Architecture at a Glance

```
Raw Data (CSV/Excel)
       │
       ▼
Secure Ingestion (Magic bytes, OOXML zip-bomb check, PII scan)
       │
       ▼
Column Mapping Confirmation (User-confirmed semantic roles)
       │
       ▼
Data Quality Copilot & Deterministic Cleaning (Preview -> Apply -> Immutable Parquet Version)
       │
       ▼
Deterministic Analytics Engine (DuckDB SQL + Metric Registry) ──► Verified Facts & Lineage
       │                                                                  │
       │                                                                  ▼
       └────────────────────────────────────────────────────────► Google Gemini (Explain Only)
                                                                          │
                                                                          ▼
                                                               Strict Number Guardrail
                                                                          │
                                                                          ▼
                                                               Fact / Interpretation / Recommendation
```

---

## Documentation Index

- [`RULES.md`](./RULES.md) — Binding architectural rules and non-negotiables.
- [`ARCHITECTURE.md`](./ARCHITECTURE.md) — Deep architectural specification and data flow.
- [`DECISIONS.md`](./DECISIONS.md) — Architecture Decision Records (ADRs).
- [`METRICS.md`](./METRICS.md) — Metric registry catalog and mathematical formulas.
- [`SECURITY.md`](./SECURITY.md) — Threat model, security boundaries, and mitigations.
- [`LIMITATIONS.md`](./LIMITATIONS.md) — Documented constraints and honest limitations.
- [`BACKLOG.md`](./BACKLOG.md) — Scope backlog for deferred items and future enhancements.
