# Probabilitz Build Status

**Last Updated:** 30 November 2026  
**Current Phase:** Phase 2 — Data Contracts & Replay Harness (in progress)

---

## Phase Overview

| Phase | Status | Notes |
|-------|--------|-------|
| 1. Repository & Environment Audit | ✅ Complete | Project structure, configs, git init |
| 2. Data Contracts & Replay Harness | 🔄 In Progress | Schemas done, need replay engine |
| 3. Provider Adapters & Coverage Audit | 🔄 In Progress | API-Football & The Odds API adapters done |
| 4. Ingestion & Database | 🔄 In Progress | Ingestion service, DB models done |
| 5. Model Baseline & Evaluation | 🔄 In Progress | Baseline Poisson model, registry, evaluation API |
| 6. Live Signal Engine | 🔄 In Progress | Signal gate, pricing calculations done |
| 7. Frontend Command Centre | ⏳ Pending | Next.js dashboard to build |
| 8. Testing & Resilience | ⏳ Pending | |
| 9. Live Shadow Run | ⏳ Pending | |
| 10. Kenya Platform Verification | ⏳ Pending | |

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
- [ ] Build fixtures using synthetic or legally reusable historical sample data
- [ ] Build a time-ordered replay engine that emits events and odds snapshots
- [ ] Make replay deterministic with fixed seed and clearly labelled `REPLAY / SIMULATED` mode
- [ ] Add provider contract tests and schema validation

---

## Phase 3 Tasks - Provider Adapters & Coverage Audit

- [x] Implement API-Football adapter (`backend/app/providers/api_football.py`)
- [x] Implement The Odds API adapter (`backend/app/providers/the_odds_api.py`)
- [x] Keep adapters behind interfaces (`backend/app/providers/base.py`)
- [x] Provider factory for DI (`backend/app/providers/factory.py`)
- [ ] Create script that probes league/competition coverage and writes `docs/PROVIDER_COVERAGE.md`
- [ ] Record actual endpoint latency, rate limits, missing fields, player data coverage, xG coverage
- [ ] If credentials unavailable, complete adapters with mocked contract tests

---

## Phase 4 Tasks - Ingestion & Database

- [x] Database models (`backend/app/storage/models.py`)
- [x] Database connection/session (`backend/app/storage/database.py`)
- [x] Ingestion service for live data (`backend/app/ingestion/service.py`)
- [ ] Fixture discovery and tracking for 20+ simultaneous matches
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
- [ ] Chronological backtesting and live shadow scoring
- [ ] Benchmark against simple historical and market-implied baselines
- [ ] Calibration and versioned model artifacts

---

## Phase 6 Tasks - Live Signal Engine

- [x] De-vig calculations (`backend/app/pricing/calculations.py`)
- [x] Signal gate logic (`backend/app/signals/gate.py`)
- [x] Log qualifying and rejected forecasts with reasons
- [ ] Make entire process reproducible from saved snapshots

---

## Phase 7 Tasks - Frontend Command Centre (NEXT)

- [ ] Build Next.js dashboard with match cards grid
- [ ] Match detail view with timelines
- [ ] Player/team insights panel
- [ ] Probability and odds trajectory charts
- [ ] Paper trading ledger view
- [ ] System health view
- [ ] Real-time updates via WebSocket/SSE

---

## Phase 8 Tasks - Testing & Resilience

- [ ] Unit tests for calculations, probability sums, de-vig, time handling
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

- [ ] Verify bookmaker against current GRA sources
- [ ] Check live 1X2 availability and data-feed price matching
- [ ] Select one platform only if all verification criteria pass
- [ ] Produce final user-facing report and manual-pilot instructions

---

## Current Blocker

Need API credentials for API-Football and The Odds API to test live ingestion. Adapters are built with mocked contract tests ready.

---

## Next Actions

1. Create replay engine with synthetic data for testing without API keys
2. Build frontend (Next.js + TypeScript) dashboard
3. Add WebSocket/SSE for real-time updates
4. Write unit tests for core calculations
5. Create provider coverage probe script