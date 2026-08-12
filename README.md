# Patient Vitals & Care Gap Dashboard

A clinician-facing dashboard that syncs patient vitals and conditions from a
public FHIR sandbox into a local Postgres database, computes care-gap alerts
with pure rule functions, and renders them in a React dashboard. 

> **Synthetic data only.** All patient data comes from a public FHIR test
> server and is synthetic (Synthea-generated or hand-seeded test records,
> depending on the resource). No real PHI is used anywhere in this project.
> The codebase is still written *as if* the data were real, because that's
> the habit that matters — see [HIPAA-aware design](#hipaa-aware-design-and-what-a-real-production-version-would-add).

---

## Architecture

```
/backend                  FastAPI app
  /app
    /core                 config, DB session, structured logging, auth
    /models                SQLAlchemy ORM models (Patient, Observation, Condition, CareGapFlag)
    /schemas               Pydantic v2 request/response schemas (separate from ORM)
    /services
      fhir_client.py        httpx client + defensive FHIR resource parsing
      fhir_models.py         internal Pydantic models for parsed FHIR data
      sync_service.py         upserts parsed FHIR data into Postgres
      care_gaps.py             pure, testable care-gap rule functions
      care_gap_service.py       persists rule outputs as CareGapFlag rows
    /routers                patients, observations, care-gaps, sync, auth
    /scripts/seed.py         first-run sync of a sandbox patient roster
  /alembic                 versioned migrations
  /tests                   pytest suite (rules, FHIR parsing, API routes)

/frontend                 React + TypeScript (Vite)
  /src
    /api/client.ts          typed fetch wrapper matching backend schemas
    /types/api.ts            shared types mirroring Pydantic schemas
    /components               CareGapBadge, CareGapList, VitalsTrendChart
    /pages                    PatientListPage, PatientDetailPage
    /hooks                    useCareGapsByPatient

/docker-compose.yml        postgres + backend (uvicorn) + frontend (vite)
/.env.example              all required configuration, documented
```

**Data flow:** FHIR sandbox → `fhir_client.py` (parse) → `sync_service.py`
(persist to Postgres) → `care_gaps.py` (pure rule evaluation) →
`care_gap_service.py` (persist flags) → FastAPI routers → typed API client →
React UI.

The API never proxies the FHIR server live on a page load. A sync step
(triggered on first container start via the seed script, or on demand via
`POST /sync/patients`) pulls and normalizes data into Postgres; all API
routes read only from Postgres. This mirrors how a real EHR-adjacent service
would behave — FHIR servers are slow, rate-limited, and not designed to be
your primary datastore for a UI that needs fast, filterable reads.

---

## Why HAPI FHIR over the SMART Health IT sandbox

The brief allowed either. I chose the **HAPI FHIR public R4 test server**
(`https://hapi.fhir.org/baseR4`) over the SMART Health IT launcher sandbox
(`https://launch.smarthealthit.org`) for two reasons:

1. **Reliability and volume.** HAPI's public server is a stable, always-on
   R4 endpoint with a large, continuously-populated set of Patient,
   Observation, and Condition resources — good for demonstrating pagination
   and defensive parsing against real (if messy) server behavior, not just
   a fixed demo dataset.
2. **No launch-context dependency.** The SMART Health IT sandbox is built
   around the EHR *launch* flow — it wants a `launch` token from a
   simulated EHR context, which is awkward to script reliably for an
   automated `docker compose up` seed job. HAPI's Patient/Observation/
   Condition search endpoints work with plain unauthenticated FHIR search,
   which let the sync job be simple and deterministic.

**Tradeoff:** HAPI's public server has no SMART-on-FHIR authorization
server behind it (it's an open test server), so the SMART launch flow
described below is *structurally* modeled but not backed by a real
authorization server. See [Auth](#auth-smart-on-fhir-shaped-not-a-full-implementation) below.

---

## Backend

### FastAPI + routers split by domain
`app/routers/{patients,observations,care_gaps,sync,auth}.py` — each router
owns one resource area, all depending on the shared `get_db` session
dependency and `require_scope(...)` auth dependency. No business logic
lives in route handlers; they call into `app/services/*`.

### SQLAlchemy models + Alembic
`app/models/*.py` defines `Patient`, `Observation`, `Condition`, and
`CareGapFlag` as SQLAlchemy 2.0-style typed ORM models (`Mapped[...]`).
Schema changes go through **Alembic** migrations (`backend/alembic/`) —
`alembic upgrade head` runs automatically on container start
(`docker-compose.yml`'s backend command), the same way a production
deployment would gate startup on migrations rather than relying on
`create_all()`.

### Pydantic v2 schemas, separate from ORM models
`app/schemas/*.py` are the FastAPI request/response contracts
(`PatientSummary`, `ObservationRead`, `CareGapFlagRead`, etc.), built with
`ConfigDict(from_attributes=True)` so they validate directly off ORM
instances without coupling API shape to database schema. A third layer,
`app/services/fhir_models.py` (`ParsedPatient`, `ParsedObservation`,
`ParsedCondition`), represents data immediately after FHIR parsing, before
persistence — so `fhir_client.py` has zero SQLAlchemy knowledge and the
sync service is the only place all three layers meet.

### FHIR client (`app/services/fhir_client.py`)
An async `httpx`-based client that:
- **Follows FHIR Bundle pagination** via `link.relation == "next"` (FHIR
  search results are paginated with opaque server-provided URLs, not
  simple offsets) — see `_iter_bundle_pages`.
- **Maps LOINC codes to normalized vital types** (`8480-6`/`8462-4` →
  systolic/diastolic BP, `4548-4` → A1c, `29463-7`/`3141-9` → weight), and
  **splits blood-pressure panel Observations** (systolic + diastolic as
  FHIR `component`s on one resource) into two separate normalized readings
  so each vital has a uniform time series.
- **Parses defensively.** Sandbox FHIR data is inconsistent — missing
  names, missing `valueQuantity`, unrecognized codes. Every parse function
  returns `None` (or skips the item) rather than raising, so one malformed
  resource in a page of hundreds doesn't abort a sync run. Covered by
  `tests/test_fhir_client.py`.
- **Retries transient failures** (`tenacity`, exponential backoff on
  `httpx.TransportError`) and caps pagination depth so a misbehaving server
  can't loop the sync forever.

### Care-gap rules (`app/services/care_gaps.py`)
Three rules, each a **pure function**: `(readings, now) -> CareGapResult | None`.
No DB session, no HTTP — this is what makes them independently unit-testable
and easy to read as clinical decision-support logic rather than inline
conditionals in a route handler.

| Rule | Logic |
|---|---|
| `rule_stale_blood_pressure` | No BP reading (or none in `CARE_GAP_BP_STALE_DAYS`, default 180 days) |
| `rule_high_a1c_without_followup` | Latest A1c > `CARE_GAP_A1C_HIGH_THRESHOLD` (default 9.0%) with no follow-up A1c within `CARE_GAP_A1C_FOLLOWUP_DAYS` (default 90 days) |
| `rule_missing_weight_history` | No weight observation on record at all |

`evaluate_all_rules` is the single place that knows the full rule list —
adding a rule means writing a new pure function and registering it there,
not touching a route. `care_gap_service.py` bridges these pure functions to
persistence: load a patient's synced observations, run the rules, replace
their `CareGapFlag` rows. Thresholds are configuration (`app/core/config.py`),
not magic numbers, so they're tunable without a code change.

### Auth: SMART-on-FHIR-shaped, not a full implementation
`app/core/security.py` implements a JWT bearer-token auth dependency shaped
like a SMART on FHIR access token (subject, `client_id`, `scope`, expiry),
issued via `POST /auth/token`. This **stands in for** a real SMART launch
flow — the module docstring spells out exactly what's simplified:

- No real authorization server or `/authorize` redirect — `POST /auth/token`
  issues a token directly from a hardcoded demo client_id/secret, standing
  in for the token-exchange step of a real `code` → `access_token` flow.
- No `launch` context token or `patient` claim from an EHR launch.
- Scope checking is presence-based (`require_scope("patient/*.read")`), not
  the full SMART scope grammar.

Swapping in a real SMART launch later means replacing `issue_demo_token`
with a real authorization-code exchange against `settings.smart_token_endpoint`
— the request pipeline (`get_current_user`, `require_scope`) doesn't change.

### Structured logging, PHI-safe by construction
`app/core/logging.py` configures `structlog` with a processor
(`_redact_phi_fields`) that redacts any log field named like PHI (`patient_name`,
`birth_date`, `address`, `ssn`, `mrn`, etc.) before it reaches the renderer.
The data in this project is synthetic, but the logging is written as if it
weren't — nothing patient-identifying is ever logged in plaintext, and the
redaction is enforced by the logging layer, not by developer discipline at
each call site.

### Tests
`backend/tests/`, 36 tests:
- `test_care_gaps.py` — all three rules, boundary conditions (exactly at
  threshold), multi-reading precedence, `evaluate_all_rules` aggregation.
- `test_fhir_client.py` — parsing well-formed and malformed FHIR resources
  (missing fields, unrecognized LOINC codes, BP panel splitting).
- `test_patients_api.py` — API routes against an in-memory SQLite session,
  **including a `POST /sync/patients` test with `FHIRClient` mocked** so the
  sync pipeline is verified without hitting the network.
- `test_auth.py` — token issuance, and that protected routes reject
  requests with no/invalid bearer token.

Run: `docker compose exec backend pytest -v`

---

## Frontend

- **React + TypeScript (Vite), functional components + hooks only.**
- `PatientListPage` — searchable/filterable patient list (debounced search
  against the backend), with a "Sync from FHIR" action, and care-gap badges
  fetched in one batched request (`GET /care-gaps`) rather than N+1 calls.
- `PatientDetailPage` — patient header, care-gap alert list with
  explanations, conditions panel, and a vitals trend chart.
- `VitalsTrendChart` (Recharts) — separate line charts for blood pressure
  (systolic + diastolic), A1c, and weight, each built from the backend's
  per-vital-type time series (`GET /patients/{id}/observations`).
- `CareGapBadge` / `CareGapList` — color-coded by severity (info / warning /
  critical), each with a `title` and an `explanation` string computed by the
  backend rule (not just a flag name) — so a clinician sees *why* something
  was flagged, not just that it was.
- **Typed API client** (`src/api/client.ts`) — a thin fetch wrapper, with
  types in `src/types/api.ts` hand-written to mirror the backend Pydantic
  schemas 1:1. For a larger codebase this would be generated from the
  OpenAPI schema FastAPI exposes at `/openapi.json` (e.g. via
  `openapi-typescript`); hand-written was the right tradeoff at this scope.
- **Design**: a small CSS design system (`src/styles/theme.css`) — no
  default browser styling, no dark patterns, consistent spacing/typography,
  color-coded severity that's still legible (not just a wash of red).

---

## Running it

```bash
cp .env.example .env
docker compose up
```

This starts:
- **postgres** (5432 inside the network; mapped to **5442** on the host in
  `docker-compose.yml` to avoid clashing with a local Postgres — change the
  host-side port mapping if 5442 is also taken on your machine, no other
  config needs to change since containers talk to each other on the
  internal Docker network regardless of host port mappings)
- **backend** — runs `alembic upgrade head`, then the seed script (syncs a
  roster of sandbox patients into Postgres, skipped if patients already
  exist), then `uvicorn` on `:8000`
- **frontend** — Vite dev server on `:5173`

Open `http://localhost:5173`. API docs (Swagger UI) at
`http://localhost:8000/docs`.

To re-sync: click "Sync from FHIR" in the UI, or `POST /sync/patients`
directly.

### Running tests
```bash
docker compose exec backend pytest -v
```

### Local (non-Docker) frontend dev
```bash
cd frontend
npm install
npm run dev
```

---

## HIPAA-aware design and what a real production version would add

This is a demo with synthetic data, but it's written with the constraints
of a real healthcare system in mind. Explicitly simplified vs. production:

| Area | This project | Production |
|---|---|---|
| **Auth** | JWT issued from a hardcoded demo client_id/secret, shaped like a SMART access token | Real SMART on FHIR launch (EHR or standalone) against a real authorization server — for Epic specifically, Epic's App Orchard / SMART launch registration, not a sandbox |
| **Scopes** | Presence check on one scope string | Full SMART scope grammar enforcement, per-resource and per-interaction (`patient/Observation.rs`) |
| **RBAC** | Single demo client, no role distinction | Per-user, per-role access control (clinician vs. front-desk vs. admin), tied to the authenticated `fhirUser` |
| **Audit logging** | Structured app logs, PHI fields redacted | Full audit trail of every access to patient data — who, when, which resource — per 45 CFR §164.312(b) |
| **Encryption** | Local Postgres, no encryption configured | Encryption at rest for DB and backups; TLS everywhere in transit |
| **Infra** | `docker-compose` on a laptop | Infra covered by a Business Associate Agreement (BAA) with the cloud provider; network isolation (VPC, no public DB access) |
| **Session security** | No session timeout, no MFA | MFA for clinician login, idle session timeout, break-glass access procedures |
| **Data source** | Public FHIR sandbox, synthetic patients | Real EHR FHIR endpoint (e.g. Epic) behind a signed BAA, with a real SMART launch context |

---

## Skills demonstrated, mapped to this codebase

- **FHIR** — `app/services/fhir_client.py`: Bundle pagination, LOINC-coded
  Observation parsing (including component-based BP panels), Condition and
  Patient resource parsing, defensive handling of inconsistent sandbox data.
- **SMART on FHIR** — `app/core/security.py`: SMART-shaped OAuth2/JWT
  token structure (client_id, scopes, token endpoint), with explicit
  documentation of what a real launch flow adds.
- **HIPAA-aware design** — PHI-redacting structured logging
  (`app/core/logging.py`), the [production gap table](#hipaa-aware-design-and-what-a-real-production-version-would-add)
  above, synthetic-data-only sourcing.
- **FastAPI** — domain-split routers, dependency-injected DB sessions and
  auth, `/docs` OpenAPI generation for free.
- **SQLAlchemy** — typed 2.0-style ORM models, relationships with cascade
  deletes, Alembic-managed schema evolution.
- **Pydantic** — v2 schemas separated from ORM models and from
  internal FHIR-parsing models (three distinct layers, each with a single
  responsibility).
- **React / TypeScript** — functional components, typed API client, no
  `any`, hooks for data fetching (no external state library needed at this
  scope).
- **Docker** — full stack (`postgres` + `backend` + `frontend`) up with one
  `docker compose up`, migrations and seeding run automatically on backend
  startup.
