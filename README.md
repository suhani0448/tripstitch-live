# TripStitch Live

**A privacy-first, deterministic travel disruption recovery platform for multi-leg journeys.**

TripStitch Live stitches trains, flights, buses, and hotel check-ins into a single timeline, detects domino connection risks using exact UTC transfer and cutoff math, and guides stressed travelers through recovery — **without ever storing PNRs, passenger names, phone numbers, or scanning inboxes.**

---

## Key Features

### Privacy-First Architecture (Zero-PNR / Zero-PII)
* **Ephemeral Ticket Ingestion:** Uploaded PDFs and pasted booking text are parsed for schedule metadata only and immediately discarded — personal details and booking codes are redacted and never persisted.
* **Safe Booking Handoffs:** Official carrier and hotel links never contain personal details. All support templates use explicit local placeholders (`[INSERT YOUR PNR HERE]`, `[INSERT PASSENGER NAME]`).

### Deterministic Disruption Detection
* **UTC Domino Buffer Engine:** Evaluates multi-stop journeys across trains, flights, buses, and hotel check-in cutoffs using real hub-to-hub transfer times and carrier cutoffs (`GREEN` safe, `YELLOW` tight, `RED` connection at risk).
* **Manual "Report My Delay":** Travelers can report live gate or platform announcements directly on any flight, train, or bus card (quick presets or custom `0–720` mins + delay reason) to recalculate downstream connections immediately.
* **Live Hub Weather & Watchdog:** Displays real-time route weather risk along trip hubs and runs deduplicated Redis-backed alert queuing.

### End-to-End Recovery Workspace
* **Instant Backup Plan & 1-Click Timeline Updates:** Surfaces catchable alternate transit options (or hotel late check-in room-hold windows) with official booking links and one-click trip recalculation (`I Booked This — Update My Trip`).
* **Fast Help Kit:** Multi-channel support ordered by real-world response speed:
  1. **Official Self-Service Portals** (IndiGo Plan B, Air India Manage Booking, Akasa, SpiceJet, RailMadad, redBus, Google Maps hotel front desk).
  2. **1-Tap WhatsApp / Chat** pre-filled messages (including verified carrier bots like IndiGo 6Eskai and Air India AI.g).
  3. **30-Second Counter / Call Scripts** broken into Situation, Exact Ask, and Policy/Right with click-to-call helplines.
  4. **Written Proof / Refund Emails** for paper trails and room-hold confirmations.
* **Guided Action Checklist & Know Your Rights (Deterministic):** Zero-LLM, rule-based engine generating ordered 3–5 step action checklists (persisted per trip in `localStorage`) paired with **India DGCA CAR (Sec 3, Series M, Part IV)** flight delay rules, **IRCTC 3-hour TDR** rules, separate-ticket self-transfer guidance (unused airport tax refunds), hotel no-show protection, proof-capture checklists, and direct **AirSewa / RailMadad** links.
* **Live Trip Alerts Inbox:** Tracks active warnings, logs green **`Recovered`** events automatically, marks prior risks **`Resolved`**, supports per-trip or all-trips **`Clear`**, and automatically prunes alerts when a trip is deleted.

### Authentication & Isolation
* **Supabase Auth (PKCE):** Email + Password Sign In, Create Account with 4-rule password strength validation (8+ chars, capital letter, number, special character), Email Verification with 60-second resend cooldown, Forgot Password / Set New Password recovery flow, and feature-flagged **Continue with Google** OAuth.
* **Strict Per-User & Per-Trip Isolation:** Stateless JWT validation in FastAPI, Row Level Security (RLS) in Supabase Postgres, per-trip Redis alert/reason scoping, and reload-safe URL state (`?trip=<id>&view=backup-plan`).

---

## Tech Stack

| Layer | Technologies |
| :--- | :--- |
| **Frontend** | React, Vite, Tailwind CSS, Lucide React, `@supabase/supabase-js` |
| **Backend API** | Python 3.10+, FastAPI, Uvicorn, Pydantic v2 |
| **Recovery Agent & AI** | LangGraph, Groq (primary LLM), OpenRouter (fallback LLM) |
| **Database & Auth** | Supabase (PostgreSQL + Row Level Security + Supabase Auth PKCE) |
| **Cache & Alert Queue** | Upstash Redis (parse cache, alert deduplication/feed, fail-open delay reasons) |
| **Testing** | Pytest (83 offline unit & API tests), Vite production build checks |

---

## Project Structure

```text
tripstitch-live/
├── backend/
│   ├── app/
│   │   ├── api/            # FastAPI routers (trips, ingestion, recovery, simulator, alerts)
│   │   ├── core/           # Config & stateless Supabase JWT auth verification
│   │   ├── models/         # Strict Pydantic request/response schemas
│   │   └── services/       # Buffer engine, Fast Help Kit, Rights/Checklist, Redis cache, LangGraph agent
│   └── tests/              # 83 offline pytest unit & route tests
├── worker/                 # Background weather watchdog & async recovery worker
└── frontend/
    └── src/
        ├── components/     # TripTimeline, BackupPlanPage, FastHelpKit, ActionChecklistAndRights, AuthScreen
        └── lib/            # API client, Supabase PKCE client, authHelpers, tripSelection, travelDisplay
```

---

## Environment Variables Setup

Create two `.env` files locally (**never commit real `.env` files to Git**):

### 1. Backend (`backend/.env` or project root `.env`)

```env
# Supabase
SUPABASE_URL=https://<your-project-ref>.supabase.co
SUPABASE_ANON_KEY=<your-supabase-anon-key>
SUPABASE_SERVICE_ROLE_KEY=<your-supabase-service-role-key>

# Upstash Redis (rediss://...)
UPSTASH_REDIS_URL=rediss://default:<your-redis-password>@<your-redis-host>:6379

# LLM Providers (Ticket parsing & recovery plan synthesis)
GROQ_API_KEY=<your-groq-api-key>
OPENROUTER_API_KEY=<your-openrouter-api-key>
```

### 2. Frontend (`frontend/.env`)

```env
VITE_SUPABASE_URL=https://<your-project-ref>.supabase.co
VITE_SUPABASE_ANON_KEY=<your-supabase-anon-key>
VITE_API_BASE_URL=[http://127.0.0.1:8000](http://127.0.0.1:8000)

# Optional: Set to true after configuring Google OAuth in Supabase Auth Providers
VITE_ENABLE_GOOGLE_AUTH=false
```

> **Supabase Auth Redirect Note:** Under **Supabase Dashboard -> Authentication -> URL Configuration**, add `http://localhost:5173` to **Site URL** and **Redirect URLs** so email verification and password reset links redirect cleanly during local development.

---

## Running Locally

### Prerequisites
* **Python 3.10+**
* **Node.js 18+** and `npm`
* Configured **Supabase** project (with schema & RLS enabled) and **Upstash Redis** instance

### 1. Clone the Repository
```bash
git clone [https://github.com/](https://github.com/)<your-username>/tripstitch-live.git
cd tripstitch-live
```

### 2. Start the FastAPI Backend
```bash
# Create and activate a virtual environment
python -m venv .venv

# Windows (PowerShell)
.\.venv\Scripts\Activate.ps1

# macOS / Linux
source .venv/bin/activate

# Install backend dependencies
pip install -r backend/requirements.txt

# Run the API server on port 8000
uvicorn app.main:app --app-dir backend --reload --port 8000
```
API docs are available at `http://127.0.0.1:8000/docs`.

### 3. Start the React Frontend
Open a second terminal from the project root:
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173` in your browser.

---

## Verification & Testing

Run the full offline backend test suite (requires no live Supabase, Redis, or LLM calls):
```bash
pytest backend/tests/ -v
```

Verify the frontend production bundle:
```bash
cd frontend
npm run build
```

---

## License

MIT License — built as a privacy-first travel disruption recovery platform.
