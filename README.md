# Probabilitz

A live, player-aware football probability and odds-intelligence platform. Monitors concurrent matches, produces continuously updated full-time outcome probabilities, compares with timestamped bookmaker prices, records every forecast, evaluates outcomes, and provides a researched recommendation for a Kenyan-licensed betting platform for controlled manual verification.

## Architecture

```
probabilitz/
├── frontend/           # Next.js + TypeScript command centre
├── backend/            # Python FastAPI for data aggregation & predictions
│   ├── app/
│   │   ├── api/           # REST endpoints
│   │   ├── providers/     # Data provider adapters
│   │   ├── ingestion/     # Live data ingestion
│   │   ├── normalization/ # Canonical schemas
│   │   ├── features/      # Feature engineering
│   │   ├── models/        # Probability models
│   │   ├── pricing/       # De-vig, odds processing
│   │   ├── signals/       # Signal gate logic
│   │   ├── evaluation/    # Model evaluation & paper ledger
│   │   ├── safety/        # Guardrails & compliance
│   │   └── storage/       # Database models & queries
├── tests/              # Unit & integration tests
├── scripts/            # Utility scripts
├── docs/               # Documentation
└── data/               # Sample/replay data (no secrets)
```

## Quick Start

### Prerequisites

- **Python 3.11+** (for backend)
- **Node.js 20+** (for frontend)
- **PostgreSQL 15+** (production) or SQLite (development)
- **Redis 7+** (optional, for caching/WebSocket)

### Backend Setup

```bash
cd backend
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp ../.env.example .env
# Edit .env with your API keys
python -m app.main
```

The API will be available at `http://localhost:8000` with docs at `http://localhost:8000/docs`.

### Frontend Setup

```bash
cd frontend
npm install
npm run dev
```

The dashboard will be available at `http://localhost:3000`.

### Database

**Development (SQLite):** Automatic - creates `data/probabilitz.db` on first run.

**Production (PostgreSQL):**
```bash
createdb probabilitz
# Set DATABASE_URL in .env to postgresql://user:pass@host:5432/probabilitz
alembic upgrade head
```

## Commands

### Backend

```bash
# Run API server
python -m app.main

# Run with auto-reload (dev)
uvicorn app.main:app --reload

# Run tests
pytest tests/

# Run type checking
mypy app/

# Run linting
ruff check app/

# Database migrations
alembic revision --autogenerate -m "description"
alembic upgrade head

# Run ingestion worker
python -m app.workers.ingestion

# Run model training
python -m scripts.train_model
```

### Frontend

```bash
# Development server
npm run dev

# Production build
npm run build
npm start

# Type checking
npm run type-check

# Linting
npm run lint

# Tests
npm test
```

## Environment Variables

See `.env.example` for all required variables. Key ones:

| Variable | Description | Required |
|----------|-------------|----------|
| `FOOTBALL_DATA_PROVIDER` | `api_football` or `sportmonks` | Yes |
| `API_FOOTBALL_KEY` | API-Football API key | If using API-Football |
| `SPORTMONKS_TOKEN` | Sportmonks API token | If using Sportmonks |
| `ODDS_PROVIDER` | `the_odds_api` or `the_odd_api` | Yes |
| `ODDS_API_KEY` | Odds API key | Yes |
| `DATABASE_URL` | Database connection string | Yes |
| `REDIS_URL` | Redis connection string | No |

## Data Providers

### Football Data
- **API-Football** (default): https://www.api-football.com/documentation-v3
- **Sportmonks**: https://www.sportmonks.com/football-api/

### Odds Data
- **The Odds API**: https://the-odds-api.com/liveapi/guides/v4/
- **The Odd API**: https://the-odd-api.com/docs

## Model

**Version 1 (Baseline):** Time-aware Poisson goal model using:
- Pre-match team strength & home advantage
- Historical scoring/conceding rates
- Time remaining & current score
- Red card state
- Competition effects

**Version 2 (Live):** Adds live performance features where available:
- Rolling shots/shots on target
- xG (where licensed)
- Player-level match contributions
- Substitution & role changes

## Signal Statuses

| Status | Meaning |
|--------|---------|
| `NO SIGNAL` | Stale/incomplete data, suspended market, insufficient confidence |
| `WATCH` | Interesting gap but below evidence threshold |
| `REVIEW` | All conditions met - user should inspect evidence |
| `CLOSED` | Fixture ended or market closed |

## Paper Trading Ledger

All forecasts are logged prospectively with:
- Timestamp, match minute, score, features
- Model probabilities & version
- Odds, bookmaker, market status
- Signal status & reason
- Final result & hypothetical P&L

**Minimum shadow-mode gate:** 500+ prospective forecasts with calibration metrics before any real-money recommendation.

## Kenya Platform Verification

The system researches Kenyan-licensed operators (GRA 2026/2027 register) and verifies:
1. Current GRA licence number & trading period
2. Legal entity & official domain
3. Live 1X2 market availability
4. Odds feed coverage for that operator
5. Deposit/withdrawal methods & responsible gambling controls

**Output:** Exactly one verified platform recommendation OR `NO PLATFORM RECOMMENDED YET` with blocker.

## Safety & Compliance

- ❌ No automated betting, deposits, or account access
- ❌ No guaranteed wins, sure bets, or risk-free claims
- ✅ All forecasts labelled with uncertainty & data freshness
- ✅ Paper mode by default - `PAPER — NO MONEY WAGERED`
- ✅ User controls all account/payment decisions
- ✅ Responsible gambling controls (loss cap, time limit, pause alerts)

## Documentation

- `docs/BUILD_STATUS.md` - Current build progress
- `docs/PROVIDER_COVERAGE.md` - API coverage matrix
- `docs/MODEL_EVALUATION.md` - Model metrics & calibration
- `docs/SHADOW_MODE_RESULTS.md` - Paper trading results
- `docs/KENYA_PLATFORM_VERIFICATION.md` - Platform research
- `docs/OPERATIONS_AND_SECURITY.md` - Ops & security guide
- `FINAL_REPORT.md` - Final build report

## License

Proprietary - Internal use only.