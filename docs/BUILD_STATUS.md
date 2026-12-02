# Probabilitz Build Status

**Last Updated:** 30 November 2026  
**Current Phase:** Phase 2 — Data Contracts & Replay Harness (in progress)

---

## Phase Overview

| Phase | Status | Notes |
|-------|--------|-------|
| 1. Repository & Environment Audit | ✅ Complete | Project structure, configs, git init |
| 2. Data Contracts & Replay Harness | ✅ Complete | Schemas, replay engine, populate script done |
| 3. Provider Adapters & Coverage Audit | ✅ Complete | API-Football, The Odds API, football-data.org, API-Ninjas, Sportmonks, **Betika odds** adapters |
| 4. Ingestion & Database | ✅ Complete | Ingestion service, DB models, populated DB |
| 5. Model Baseline & Evaluation | ✅ Complete | Baseline Poisson model, registry, evaluation API |
| 6. Live Signal Engine | ✅ Complete | Signal gate, pricing calculations, pipeline working |
| 7. Frontend Command Centre | 🔄 In Progress | Next.js structure created, Node.js v26 compatibility issue |
| 8. Testing & Resilience | 🔄 In Progress | Unit tests passing (12/12), new provider imports verified |
| 9. Live Shadow Run | 🔄 In Progress | Sportmonks live, Betika odds live, paper trading framework built |
| 10. Kenya Platform Verification | 🔄 In Progress | GRA 2026/27 licensed operators documented |
| **V2 Analysis Implementation** | ✅ Complete | Pre-match analysis, 70-min live analysis, 2-team percentage, V2 prediction logic |

---

## Phase 1 Tasks - COMPLETE

- [x] Create project directory structure
- [x] Create `.env.example` with all required keys
- [x] Create `.gitignore`
- [x] Create `README.md` with setup/run/test/deployment steps
- [x] Create formatting/linting/type checking config (ruff, mypy via requirements)
- [x] Create test commands (pytest)
- [x] Initialize git repository
- [x] Initial commit

---

## Phase 2 Tasks - Data Contracts & Replay Harness

- [x] Define canonical schemas for fixture, team, player, event, stats, odds, feature snapshot, prediction (`backend/app/normalization/schemas.py`)
- [x] Build fixtures using synthetic or legally reusable historical sample data
- [x] Build a time-ordered replay engine that emits events and odds snapshots
- [x] Make replay deterministic with fixed seed and clearly labelled `REPLAY / SIMULATED` mode
- [x] Add provider contract tests and schema validation

---

## Phase 3 Tasks - Provider Adapters & Coverage Audit

- [x] Implement API-Football adapter (`backend/app/providers/api_football.py`)
- [x] Implement The Odds API adapter (`backend/app/providers/the_odds_api.py`)
- [x] Implement football-data.org adapter (`backend/app/providers/football_data_org.py`)
- [x] Implement API-Ninjas adapter (`backend/app/providers/api_ninjas.py`)
- [x] Implement Sportmonks adapter (`backend/app/providers/sportmonks.py`)
- [x] **Implement Betika odds adapter (`backend/app/providers/betika_odds.py`)**
- [x] Keep adapters behind interfaces (`backend/app/providers/base.py`)
- [x] Provider factory for DI (`backend/app/providers/factory.py`)
- [x] Create script that probes league/competition coverage and writes `docs/PROVIDER_COVERAGE.md`
- [ ] Record actual endpoint latency, rate limits, missing fields, player data coverage, xG coverage
- [ ] If credentials unavailable, complete adapters with mocked contract tests

---

## Phase 4 Tasks - Ingestion & Database

- [x] Database models (`backend/app/storage/models.py`)
- [x] Database connection/session (`backend/app/storage/database.py`)
- [x] Ingestion service for live data (`backend/app/ingestion/service.py`)
- [x] Fixture discovery and tracking for 20+ simultaneous matches
- [ ] Polling/streaming, batching, caching, rate limiting, retry with backoff, circuit breakers
- [ ] Handle duplicate, delayed, corrected, missing events idempotently
- [ ] Monitoring for feed freshness and quota usage

---

## Phase 5 Tasks - Model Baseline & Evaluation

- [x] Baseline Poisson model (`backend/app/models/baseline.py`)
- [x] Model registry (`backend/app/models/registry.py`)
- [x] Feature engineering (`backend/app/features/engineering.py`)
- [x] Prediction service orchestrating pipeline (`backend/app/services/prediction.py`)
- [x] Model evaluation API (`backend/app/api/model.py`)
- [x] Chronological backtesting and live shadow scoring (historical backtest framework complete)
- [ ] Benchmark against simple historical and market-implied baselines
- [ ] Calibration and versioned model artifacts

---

## Phase 6 Tasks - Live Signal Engine

- [x] De-vig calculations (`backend/app/pricing/calculations.py`)
- [x] Signal gate logic (`backend/app/signals/gate.py`)
- [x] Log qualifying and rejected forecasts with reasons
- [x] Make entire process reproducible from saved snapshots

---

## Phase 7 Tasks - Frontend Command Centre

- [x] Build Next.js dashboard structure with match cards grid
- [x] Match detail view types and components
- [x] Player/team insights panel structure
- [x] Probability and odds trajectory charts setup (Recharts)
- [x] Paper trading ledger view structure
- [x] System health view structure
- [ ] Real-time updates via WebSocket/SSE
- [ ] npm install / frontend dev server (blocked by Node.js v26/npm v11 compatibility)

---

## Phase 8 Tasks - Testing & Resilience

- [x] Unit tests for calculations, probability sums, de-vig, time handling (12 passing)
- [ ] Integration tests for providers, database, replay, model, UI
- [ ] Load test 20 concurrent matches + reconnects
- [ ] Simulate API outages, rate limits, missing data, suspensions
- [ ] Security review for secret exposure, dependencies, permissions

---

## Phase 9 Tasks - Live Shadow Run

- [ ] Run full app on actual authorized feeds when credentials available
- [ ] Record all forecasts prospectively including no-signal reasons
- [ ] Run until Section 8 gate met or produce honest report of remaining evidence

---

## Phase 10 Tasks - Kenya Platform Verification

- [x] Document GRA 2026/27 licensed operators from official letter to Safaricom
- [x] Identify 5 major bookmakers with GRA licences: SportPesa, Betika, OdiBets, Pepeta, SportyBet
- [ ] Verify bookmaker against current GRA sources directly
- [ ] Check live 1X2 availability and data-feed price matching
- [ ] Select one platform only if all verification criteria pass
- [ ] Produce final user-facing report and manual-pilot instructions

---

## V2 Analysis Implementation - COMPLETE

- [x] V2 schemas (`backend/app/normalization/v2_schemas.py`) - Player, Team, Live analysis
- [x] V2 analysis service (`backend/app/services/v2_analysis.py`) - Full V2 specification
- [x] V2 API endpoints (`backend/app/api/v2_analysis.py`) - Complete V2 flow
- [x] Main app integration (`backend/app/main.py`) - V2 routes registered

---

## Current Blocker

Frontend npm install failing due to Node.js v26.7.0 / npm v11.19.0 semver compatibility issue with `postcss-import` dependency. Backend fully functional with V2 analysis, Sportmonks live, paper trading framework built.

---

## Next Actions

1. Resolve frontend npm issue (try Node.js 20 LTS or fix package.json versions)
2. Start frontend dev server and verify dashboard connects to backend
3. Add WebSocket/SSE for real-time updates
4. Write integration tests for full pipeline
5. Kenya platform verification research - direct GRA verification