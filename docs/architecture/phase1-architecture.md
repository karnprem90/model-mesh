# ModelMesh — Phase 1: Architecture & Foundation Design

This document is the complete Phase 1 deliverable. It covers product understanding, architecture, design patterns, database schema, API contracts, request lifecycles, UI architecture, and the implementation roadmap. **No code will be written until you approve this plan.**

---

## 1. Product Understanding & Problem Framing

### What is ModelMesh?

ModelMesh is a **unified LLM gateway and control plane**. It sits between your applications and multiple LLM providers (OpenAI, Anthropic, Gemini, etc.) and acts as a single smart proxy that:

1. **Normalizes** — Your app speaks one API shape. ModelMesh translates to each provider.
2. **Routes** — Picks the best model/provider based on cost, speed, quality, or custom logic.
3. **Protects** — Rate limits, retries failures, falls back to alternate providers.
4. **Tracks** — Records every token, every dollar, every millisecond.
5. **Caches** — Avoids duplicate calls to save money and latency.
6. **Controls** — Gives operators a dashboard to see everything and change behavior.

### Why does this matter?

Without a gateway, every team that uses LLMs must independently:
- Integrate each provider's SDK
- Handle rate limits, retries, timeouts
- Track costs manually
- Hardcode model names everywhere
- Build their own logging

This is the exact problem products like **Portkey, OpenRouter, Helicone, LiteLLM, and AI Gateway by Cloudflare** solve. ModelMesh is our production-grade version, built for deep learning.

### How should you think about this as an engineer?

Think of ModelMesh like **NGINX or Envoy, but for LLM APIs**. It's a reverse proxy with domain-specific intelligence:
- NGINX routes HTTP traffic → ModelMesh routes LLM requests
- NGINX has rate limiting → ModelMesh has token-aware rate limiting
- NGINX has health checks → ModelMesh has provider health checks
- NGINX has caching → ModelMesh has response caching (and eventually semantic caching)

The key architectural insight: **separate the transport concern (talking to providers) from the business concern (which model to use, how to retry, what to track)**.

---

## 2. Architecture Overview

### High-Level Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                        Client Applications                       │
│                   (SDKs, curl, internal services)                 │
└─────────────────────────┬───────────────────────────────────────┘
                          │ POST /api/v1/chat/completions
                          ▼
┌─────────────────────────────────────────────────────────────────┐
│                     ModelMesh Gateway (FastAPI)                   │
│                                                                   │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌────────────────┐  │
│  │  Auth /   │  │   Rate   │  │  Cache   │  │  Observability │  │
│  │ API Key   │→ │ Limiter  │→ │  Check   │→ │   (Tracing)    │  │
│  └──────────┘  └──────────┘  └──────────┘  └────────────────┘  │
│        │                                                          │
│        ▼                                                          │
│  ┌──────────────────────────────────────────────────────────┐    │
│  │                   Chat Orchestrator                        │    │
│  │                                                            │    │
│  │  ┌─────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐  │    │
│  │  │  Route  │→ │ Provider │→ │  Retry / │→ │  Usage   │  │    │
│  │  │ Resolve │  │   Call   │  │ Fallback │  │ Tracking │  │    │
│  │  └─────────┘  └──────────┘  └──────────┘  └──────────┘  │    │
│  └──────────────────────────────────────────────────────────┘    │
│        │                                                          │
│        ▼                                                          │
│  ┌──────────────────────────────────────────────────────────┐    │
│  │                  Provider Adapter Layer                     │    │
│  │  ┌────────┐  ┌───────────┐  ┌────────┐  ┌────────────┐  │    │
│  │  │ OpenAI │  │ Anthropic │  │ Gemini │  │  Mock/Test │  │    │
│  │  └────────┘  └───────────┘  └────────┘  └────────────┘  │    │
│  └──────────────────────────────────────────────────────────┘    │
│                                                                   │
│  ┌──────────────┐  ┌───────┐  ┌────────────┐                    │
│  │  PostgreSQL   │  │ Redis │  │ Next.js UI │                    │
│  │  (persistent) │  │(cache)│  │ (dashboard)│                    │
│  └──────────────┘  └───────┘  └────────────┘                    │
└─────────────────────────────────────────────────────────────────┘
```

### Architectural Style: Modular Monolith

**What:** A single deployable unit (one FastAPI process), but internally organized into independent, well-bounded modules, each owning its own domain, services, and data access.

**Why modular monolith and not microservices:**

| Factor | Modular Monolith | Microservices |
|---|---|---|
| Deployment complexity | One container | Many containers, service mesh |
| Local dev experience | `docker-compose up` | K8s or complicated Docker setup |
| Inter-module calls | Function calls (nanoseconds) | HTTP/gRPC (milliseconds) |
| Data consistency | Single DB, transactions | Distributed transactions, eventual consistency |
| Team size required | 1–5 engineers | 5+ per service |
| Migration path | Can extract modules later | Already extracted |

**The key tradeoff:** We sacrifice independent deployability (not needed with a small team) for simplicity, speed, and transactional consistency. The module boundaries we draw now ARE the future service boundaries — when you need to extract, you have clean interfaces already.

**How to discuss in interviews:** "We started with a modular monolith because our team size and operational maturity didn't justify distributed deployment. But we drew module boundaries as if they were service boundaries — each module owns its domain, exposes a service interface, and doesn't reach into another module's internals. This means extraction to microservices is a deployment change, not an architecture change."

### Layered Architecture Within Each Module

```
┌─────────────────────────────────────────────────┐
│  API Layer (routes, schemas, dependencies)       │  ← HTTP concerns only
├─────────────────────────────────────────────────┤
│  Application Layer (services, orchestrators)     │  ← Use cases, orchestration
├─────────────────────────────────────────────────┤
│  Domain Layer (entities, value objects, rules)   │  ← Pure business logic
├─────────────────────────────────────────────────┤
│  Infrastructure Layer (repos, adapters, clients) │  ← External systems
└─────────────────────────────────────────────────┘
```

**Dependency rule:** Each layer may only depend on the layer below it, never above. The API layer never touches the database directly. The domain layer never imports FastAPI or SQLAlchemy.

**Why this matters:**
- **Testability** — You can test business logic without starting a web server or database.
- **Replaceability** — Swap PostgreSQL for DynamoDB by changing only the infrastructure layer.
- **Readability** — A new engineer knows exactly where to find routing logic vs. HTTP serialization.

**Alternatives considered:**
- **Flat structure (routes + utils):** Fast to start, impossible to maintain past 20 files. Business logic leaks into route handlers.
- **Hexagonal / Ports & Adapters:** Theoretically clean, but introduces too many abstractions for an MVP. We use the same spirit (dependency inversion) without the ceremony.
- **Full DDD:** Strategic DDD concepts (bounded contexts, aggregates) are useful. Tactical DDD (value objects for everything, event sourcing) is overkill here.

---

## 3. Module Breakdown

Each module is a bounded context that owns one slice of business capability.

| Module | Responsibility | Key Patterns |
|---|---|---|
| `core.config` | App configuration, env loading | Settings pattern (Pydantic) |
| `core.database` | DB engine, session management | Unit of Work |
| `core.cache` | Redis connection + caching abstraction | Strategy (exact → semantic) |
| `core.security` | API key validation, auth helpers | Middleware |
| `core.errors` | Unified error model + exception handlers | Error hierarchy |
| `core.logging` | Structured logging setup | |
| `core.telemetry` | OpenTelemetry tracing setup | Decorator/middleware |
| `modules.auth` | API key CRUD, validation | |
| `modules.projects` | Workspace/project management | |
| `modules.providers` | Provider adapter interface + implementations | **Adapter Pattern** |
| `modules.model_registry` | Model metadata, aliases, capabilities | Registry Pattern |
| `modules.routing` | Route resolution strategies | **Strategy Pattern** |
| `modules.chat` | Chat orchestration — the core flow | **Orchestrator + Pipeline** |
| `modules.usage` | Request logging + usage storage | Repository Pattern |
| `modules.rate_limit` | Redis-based rate limiting | Token Bucket / Sliding Window |
| `modules.prompts` | Prompt template/version CRUD | |
| `modules.analytics` | Aggregation queries, summary endpoints | |
| `modules.health` | Health, readiness, basic metrics | |

### Why these module boundaries?

Each module maps to a **business capability**, not a technical layer. This is critical:

- ❌ Bad: `models/`, `services/`, `controllers/` (organized by technical role)
- ✅ Good: `modules/chat/`, `modules/routing/`, `modules/providers/` (organized by business domain)

When you organize by business domain, adding a new feature means touching ONE module. When you organize by technical layer, adding a feature means touching EVERY layer folder.

---

## 4. Backend Repository Structure

```
backend/
├── app/
│   ├── __init__.py
│   ├── main.py                          # FastAPI app factory
│   └── dependencies.py                  # Global DI container
│
├── src/
│   ├── __init__.py
│   │
│   ├── api/
│   │   ├── __init__.py
│   │   └── v1/
│   │       ├── __init__.py
│   │       ├── router.py                # Aggregates all v1 routes
│   │       ├── routes/
│   │       │   ├── __init__.py
│   │       │   ├── chat.py              # POST /chat/completions
│   │       │   ├── projects.py
│   │       │   ├── api_keys.py
│   │       │   ├── models.py
│   │       │   ├── routing.py
│   │       │   ├── prompts.py
│   │       │   ├── analytics.py
│   │       │   └── health.py
│   │       ├── schemas/                  # Request/response Pydantic models
│   │       │   ├── __init__.py
│   │       │   ├── chat.py
│   │       │   ├── projects.py
│   │       │   ├── api_keys.py
│   │       │   ├── models.py
│   │       │   ├── routing.py
│   │       │   ├── prompts.py
│   │       │   ├── analytics.py
│   │       │   └── common.py
│   │       └── dependencies/             # Route-level DI
│   │           ├── __init__.py
│   │           └── auth.py
│   │
│   ├── core/
│   │   ├── __init__.py
│   │   ├── config.py                     # Pydantic Settings
│   │   ├── database.py                   # Engine, sessionmaker, base model
│   │   ├── cache.py                      # Redis client + cache interface
│   │   ├── security.py                   # API key hashing, validation
│   │   ├── errors.py                     # Error hierarchy + handlers
│   │   ├── logging.py                    # structlog setup
│   │   └── telemetry.py                  # OTel tracer setup
│   │
│   ├── modules/
│   │   ├── __init__.py
│   │   │
│   │   ├── auth/
│   │   │   ├── __init__.py
│   │   │   ├── service.py                # API key validation logic
│   │   │   ├── models.py                 # SQLAlchemy: APIKey
│   │   │   └── repository.py
│   │   │
│   │   ├── projects/
│   │   │   ├── __init__.py
│   │   │   ├── service.py
│   │   │   ├── models.py                 # SQLAlchemy: Workspace, Project
│   │   │   └── repository.py
│   │   │
│   │   ├── providers/
│   │   │   ├── __init__.py
│   │   │   ├── base.py                   # Abstract provider interface
│   │   │   ├── factory.py                # Provider resolution
│   │   │   ├── registry.py              # Provider registry
│   │   │   ├── errors.py                 # Provider-specific error mapping
│   │   │   ├── openai/
│   │   │   │   ├── __init__.py
│   │   │   │   ├── adapter.py
│   │   │   │   └── config.py
│   │   │   ├── anthropic/
│   │   │   │   ├── __init__.py
│   │   │   │   ├── adapter.py
│   │   │   │   └── config.py
│   │   │   ├── gemini/
│   │   │   │   ├── __init__.py
│   │   │   │   ├── adapter.py
│   │   │   │   └── config.py
│   │   │   └── mock/
│   │   │       ├── __init__.py
│   │   │       └── adapter.py
│   │   │
│   │   ├── model_registry/
│   │   │   ├── __init__.py
│   │   │   ├── service.py
│   │   │   ├── models.py                 # SQLAlchemy: Model
│   │   │   └── repository.py
│   │   │
│   │   ├── routing/
│   │   │   ├── __init__.py
│   │   │   ├── engine.py                 # Routing orchestrator
│   │   │   ├── strategies/
│   │   │   │   ├── __init__.py
│   │   │   │   ├── base.py               # Abstract strategy
│   │   │   │   ├── explicit.py
│   │   │   │   ├── cheapest.py
│   │   │   │   ├── fastest.py
│   │   │   │   ├── quality.py
│   │   │   │   └── fallback.py
│   │   │   ├── models.py                 # SQLAlchemy: RoutingPolicy
│   │   │   └── repository.py
│   │   │
│   │   ├── chat/
│   │   │   ├── __init__.py
│   │   │   ├── orchestrator.py           # The main chat flow
│   │   │   ├── request_builder.py        # Build provider-specific payloads
│   │   │   ├── response_normalizer.py    # Normalize provider responses
│   │   │   └── retry_handler.py          # Retry + fallback logic
│   │   │
│   │   ├── usage/
│   │   │   ├── __init__.py
│   │   │   ├── service.py
│   │   │   ├── models.py                 # SQLAlchemy: LLMRequestLog
│   │   │   ├── repository.py
│   │   │   └── cost_calculator.py
│   │   │
│   │   ├── rate_limit/
│   │   │   ├── __init__.py
│   │   │   ├── service.py
│   │   │   └── middleware.py
│   │   │
│   │   ├── prompts/
│   │   │   ├── __init__.py
│   │   │   ├── service.py
│   │   │   ├── models.py                 # SQLAlchemy: PromptTemplate, PromptVersion
│   │   │   └── repository.py
│   │   │
│   │   ├── analytics/
│   │   │   ├── __init__.py
│   │   │   ├── service.py
│   │   │   └── queries.py                # Raw SQL / aggregation queries
│   │   │
│   │   └── health/
│   │       ├── __init__.py
│   │       └── service.py
│   │
│   └── shared/
│       ├── __init__.py
│       ├── types.py                      # Common type aliases
│       ├── utils.py                      # Pure utility functions
│       └── pagination.py                 # Pagination helpers
│
├── tests/
│   ├── conftest.py
│   ├── unit/
│   ├── integration/
│   └── fixtures/
│
├── alembic/
│   ├── alembic.ini
│   ├── env.py
│   └── versions/
│
├── docker/
│   ├── Dockerfile
│   └── docker-compose.yml
│
├── docs/
│   └── architecture/                     # Architecture docs, updated alongside code
│
├── pyproject.toml
├── Makefile
├── .env.example
└── .pre-commit-config.yaml
```

### Key structure decisions explained

**Why `app/` is separate from `src/`?**
`app/main.py` is the entry point — it creates the FastAPI instance, mounts middleware, and includes routers. `src/` contains all business logic. This separation means the "application bootstrap" concern is isolated. You could write a CLI or a worker process that imports from `src/` without importing FastAPI.

**Why `api/v1/`?**
API versioning from day one. When you need `/v2/`, you add a `v1/` copy with changes while keeping `v1/` stable. Clients on `v1/` don't break.

**Why schemas live in `api/v1/schemas/` and not in modules?**
Schemas are HTTP contract definitions — they're part of the transport layer, not the domain. A module's `models.py` has SQLAlchemy models (persistence). The API schema shapes what clients see. These are different concerns and may diverge.

**Why each module has its own `models.py` and `repository.py`?**
Each module owns its data. The `projects` module doesn't reach into the `auth` module's tables. If module A needs data from module B, it calls B's service — like a microservice boundary, but with function calls.

---

## 5. Design Patterns and Where They Apply

### 5.1 Adapter Pattern — Provider Integrations

**What:** Define a common interface that all LLM providers must implement. Each provider has an "adapter" that translates between our internal format and the provider's API.

**Why:** Without this, every route handler would have `if provider == "openai": ... elif provider == "anthropic": ...`. Adding a new provider would mean editing every place that calls a provider.

**How it works:**

```
┌──────────────────────────┐
│   LLMProviderInterface   │  ← Abstract contract
│  ─────────────────────── │
│  + chat_completion()     │
│  + validate_model()      │
│  + normalize_response()  │
│  + estimate_cost()       │
│  + map_error()           │
└──────────┬───────────────┘
           │ implements
    ┌──────┼──────────┐
    ▼      ▼          ▼
┌────────┐┌─────────┐┌────────┐
│ OpenAI ││Anthropic││ Gemini │
│Adapter ││ Adapter ││Adapter │
└────────┘└─────────┘└────────┘
```

**Alternative:** Direct SDK calls scattered in business logic. This works for 1 provider; it's unmanageable for 5+.

**Interview talking point:** "We used the Adapter pattern for provider integrations. Each provider implements a common interface (`chat_completion`, `normalize_response`, etc.), so the orchestrator is provider-agnostic. Adding a new provider means implementing one class — zero changes to routing, retry, or tracking logic."

### 5.2 Strategy Pattern — Routing Policies

**What:** Define a family of routing algorithms (cheapest, fastest, quality, fallback) that are interchangeable at runtime.

**Why:** Routing logic is the most likely thing to change and expand. Hardcoding `if strategy == "cheapest": ...` in the routing engine means every new strategy requires editing the engine.

**How:**

```
┌─────────────────────────────┐
│    RoutingStrategy (ABC)    │
│  ────────────────────────── │
│  + resolve(request, models) │
│    → ResolvedRoute          │
└──────────┬──────────────────┘
           │
    ┌──────┼──────────────┐
    ▼      ▼              ▼
┌────────┐┌──────────┐┌──────────┐
│Cheapest││ Fastest  ││ Quality  │
│Strategy││ Strategy ││ Strategy │
└────────┘└──────────┘└──────────┘
```

**Alternative:** A big `switch` statement inside the routing engine. Works initially, violates Open-Closed Principle, and becomes a merge-conflict magnet.

### 5.3 Factory Pattern — Provider Resolution

**What:** A `ProviderFactory` that, given a provider name, returns the correct adapter instance.

**Why:** Decouples the "which adapter do I need?" question from the code that uses the adapter. The chat orchestrator says `factory.get("openai")` and gets back something that implements the interface, without knowing how it was constructed.

### 5.4 Repository Pattern — Data Access

**What:** Each module's `repository.py` encapsulates all database queries for that module's entities.

**Why:** Keeps SQLAlchemy out of service logic. Services express intent ("get active models for provider X"), repositories translate to SQL. When you write tests, you can mock the repository.

**Alternative:** Inline SQLAlchemy queries in services. Fine for tiny apps, but it means your business logic is coupled to SQLAlchemy's API, making it hard to test and hard to migrate.

### 5.5 Orchestrator Pattern — Chat Flow

**What:** The `ChatOrchestrator` coordinates the entire chat request lifecycle: validate → route → cache check → provider call → retry/fallback → track usage → return response.

**Why:** This is the most complex flow in the system. Without a clear orchestrator, the route handler becomes a 200-line mess. The orchestrator calls small, focused components (router, provider, retry handler, usage tracker) in sequence.

---

## 6. Database Schema Design

### 6.1 Entity Relationship Diagram

```mermaid
erDiagram
    WORKSPACE ||--o{ PROJECT : contains
    PROJECT ||--o{ API_KEY : has
    PROJECT ||--o{ PROMPT_TEMPLATE : owns
    PROJECT ||--o{ ROUTING_POLICY : configures

    PROMPT_TEMPLATE ||--o{ PROMPT_VERSION : versions

    MODEL ||--o{ LLM_REQUEST_LOG : used_in
    PROJECT ||--o{ LLM_REQUEST_LOG : generates
    API_KEY ||--o{ LLM_REQUEST_LOG : authenticates

    WORKSPACE {
        uuid id PK
        string name
        string slug
        boolean is_active
        timestamp created_at
        timestamp updated_at
    }

    PROJECT {
        uuid id PK
        uuid workspace_id FK
        string name
        string slug
        jsonb settings
        boolean is_active
        timestamp created_at
        timestamp updated_at
    }

    API_KEY {
        uuid id PK
        uuid project_id FK
        string name
        string key_hash
        string key_prefix
        boolean is_active
        timestamp last_used_at
        timestamp expires_at
        timestamp created_at
    }

    MODEL {
        uuid id PK
        string provider
        string model_id
        string display_name
        string internal_alias
        string quality_tier
        string latency_tier
        integer context_window
        decimal input_price_per_1k
        decimal output_price_per_1k
        boolean is_active
        boolean supports_streaming
        boolean supports_tools
        boolean supports_vision
        jsonb capabilities
        timestamp created_at
        timestamp updated_at
    }

    ROUTING_POLICY {
        uuid id PK
        uuid project_id FK
        string name
        string strategy
        jsonb config
        integer priority
        boolean is_active
        timestamp created_at
        timestamp updated_at
    }

    PROMPT_TEMPLATE {
        uuid id PK
        uuid project_id FK
        string name
        string description
        boolean is_active
        timestamp created_at
        timestamp updated_at
    }

    PROMPT_VERSION {
        uuid id PK
        uuid template_id FK
        integer version_number
        text template_content
        jsonb variables_schema
        string created_by
        boolean is_published
        timestamp created_at
    }

    LLM_REQUEST_LOG {
        uuid id PK
        uuid project_id FK
        uuid api_key_id FK
        string request_id
        string provider
        string model
        string resolved_model
        string routing_strategy
        string status
        integer input_tokens
        integer output_tokens
        integer total_tokens
        decimal estimated_cost
        integer latency_ms
        boolean cache_hit
        integer retry_count
        integer fallback_count
        jsonb request_metadata
        jsonb response_metadata
        text error_message
        string error_type
        timestamp created_at
    }

    RATE_LIMIT_POLICY {
        uuid id PK
        uuid project_id FK
        string scope
        integer requests_per_minute
        integer tokens_per_minute
        boolean is_active
        timestamp created_at
        timestamp updated_at
    }
```

### 6.2 Schema Design Decisions

**UUIDs as primary keys:**
- ✅ Globally unique, safe for future distributed systems, no sequence contention
- ❌ Slightly larger index size, non-sequential inserts (use `uuid7` for time-ordered UUIDs)
- Alternative: `BIGINT` auto-increment — simpler, faster, but leaks info about table size and doesn't work across services

**`jsonb` for flexible fields (settings, capabilities, metadata):**
- ✅ Evolve schema without migrations for non-critical fields
- ❌ No type safety, harder to query, can't enforce constraints
- We use it ONLY for truly flexible, non-queried data. Anything we filter/sort on gets a real column.

**Separate `PROMPT_TEMPLATE` and `PROMPT_VERSION`:**
- Supports version history without mutating the template record
- Each version is immutable once published

**`LLM_REQUEST_LOG` is the single source of truth for analytics:**
- All analytics queries aggregate from this table
- No separate summary tables for MVP (can add materialized views later)
- Indexes on `project_id`, `created_at`, `provider`, `model`, `status` for query performance

### 6.3 Key Indexes

| Table | Index | Purpose |
|---|---|---|
| `api_key` | `key_hash` (unique) | O(1) auth lookup |
| `api_key` | `project_id` | List keys per project |
| `model` | `provider, model_id` (unique) | Prevent duplicates |
| `model` | `internal_alias` (unique, nullable) | Alias resolution |
| `model` | `is_active, quality_tier` | Routing queries |
| `llm_request_log` | `project_id, created_at` | Usage queries |
| `llm_request_log` | `provider, created_at` | Provider analytics |
| `llm_request_log` | `status` | Error tracking |
| `prompt_template` | `project_id, name` (unique) | Name uniqueness |
| `prompt_version` | `template_id, version_number` (unique) | Version uniqueness |

### 6.4 Migration Strategy

- **Alembic** for all migrations
- Auto-generate from SQLAlchemy models
- Each migration should be small and focused
- Never write raw SQL in application code for schema changes
- Convention: one migration per feature PR

---

## 7. API Contract List

### 7.1 Core Chat API

| Method | Path | Description |
|---|---|---|
| `POST` | `/api/v1/chat/completions` | Unified chat completion endpoint |

### 7.2 Project / Workspace Management

| Method | Path | Description |
|---|---|---|
| `POST` | `/api/v1/workspaces` | Create workspace |
| `GET` | `/api/v1/workspaces` | List workspaces |
| `GET` | `/api/v1/workspaces/{id}` | Get workspace |
| `POST` | `/api/v1/projects` | Create project |
| `GET` | `/api/v1/projects` | List projects |
| `GET` | `/api/v1/projects/{id}` | Get project |
| `PATCH` | `/api/v1/projects/{id}` | Update project |

### 7.3 API Key Management

| Method | Path | Description |
|---|---|---|
| `POST` | `/api/v1/api-keys` | Create API key |
| `GET` | `/api/v1/api-keys` | List API keys (for a project) |
| `DELETE` | `/api/v1/api-keys/{id}` | Revoke API key |

### 7.4 Model Registry

| Method | Path | Description |
|---|---|---|
| `POST` | `/api/v1/models` | Register model |
| `GET` | `/api/v1/models` | List models (with filters) |
| `GET` | `/api/v1/models/{id}` | Get model details |
| `PATCH` | `/api/v1/models/{id}` | Update model |
| `DELETE` | `/api/v1/models/{id}` | Deactivate model |

### 7.5 Routing Policies

| Method | Path | Description |
|---|---|---|
| `POST` | `/api/v1/routing-policies` | Create routing policy |
| `GET` | `/api/v1/routing-policies` | List policies |
| `PATCH` | `/api/v1/routing-policies/{id}` | Update policy |
| `DELETE` | `/api/v1/routing-policies/{id}` | Deactivate policy |

### 7.6 Prompt Management

| Method | Path | Description |
|---|---|---|
| `POST` | `/api/v1/prompts` | Create prompt template |
| `GET` | `/api/v1/prompts` | List prompts |
| `GET` | `/api/v1/prompts/{id}` | Get prompt with versions |
| `POST` | `/api/v1/prompts/{id}/versions` | Create new version |
| `GET` | `/api/v1/prompts/{id}/versions/{ver}` | Get specific version |
| `PATCH` | `/api/v1/prompts/{id}/versions/{ver}/publish` | Publish version |

### 7.7 Usage & Analytics

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/v1/logs` | List request logs (paginated) |
| `GET` | `/api/v1/logs/{id}` | Get single request log detail |
| `GET` | `/api/v1/analytics/usage` | Usage summary (tokens, requests) |
| `GET` | `/api/v1/analytics/costs` | Cost summary |
| `GET` | `/api/v1/analytics/providers` | Provider distribution |
| `GET` | `/api/v1/analytics/models` | Model distribution |
| `GET` | `/api/v1/analytics/latency` | Latency stats |
| `GET` | `/api/v1/analytics/errors` | Error summary |

### 7.8 Health & Operations

| Method | Path | Description |
|---|---|---|
| `GET` | `/health` | Liveness check |
| `GET` | `/ready` | Readiness check (DB + Redis) |
| `GET` | `/metrics` | Basic metrics |

---

## 8. Request Lifecycle — Chat Completion

This is the heart of ModelMesh. Here's exactly what happens when `POST /api/v1/chat/completions` is called:

```
Client Request
     │
     ▼
┌─────────────────────────┐
│ 1. AUTHENTICATE         │  Extract API key from header → validate → resolve project
│    (middleware/dep)      │  If invalid → 401
└────────┬────────────────┘
         │
         ▼
┌─────────────────────────┐
│ 2. RATE LIMIT CHECK     │  Check Redis: requests/min & tokens/min for this key/project
│    (middleware)          │  If exceeded → 429 with Retry-After header
└────────┬────────────────┘
         │
         ▼
┌─────────────────────────┐
│ 3. VALIDATE REQUEST     │  Pydantic validation of the request body
│    (schema)             │  If invalid → 422
└────────┬────────────────┘
         │
         ▼
┌─────────────────────────┐
│ 4. RESOLVE ROUTE        │  Given model/strategy/preferences, determine:
│    (routing engine)     │  → target provider + model
│                         │  → fallback chain
│                         │  Uses Model Registry for lookup
└────────┬────────────────┘
         │
         ▼
┌─────────────────────────┐
│ 5. CACHE CHECK          │  Hash the request → check Redis
│    (cache service)      │  If hit → return cached response (skip to step 10)
│                         │  If miss or cache disabled → continue
└────────┬────────────────┘
         │
         ▼
┌─────────────────────────┐
│ 6. BUILD PROVIDER REQ   │  Transform normalized request into provider-specific format
│    (request builder)    │  OpenAI format ≠ Anthropic format ≠ Gemini format
└────────┬────────────────┘
         │
         ▼
┌─────────────────────────┐
│ 7. CALL PROVIDER        │  HTTP call via httpx to provider API
│    (provider adapter)   │  Measure latency, capture raw response
│                         │  If error → go to step 8
│                         │  If success → go to step 9
└────────┬────────────────┘
         │
    ┌────┴────┐
    │ ERROR   │
    ▼         │
┌─────────────────────────┐
│ 8. RETRY / FALLBACK     │  Classify error (retryable? client error? server error?)
│    (retry handler)      │  If retryable + retries left → exponential backoff → step 7
│                         │  If retries exhausted → try next fallback model → step 6
│                         │  If no fallbacks → return error to client
└────────┬────────────────┘
         │
    ┌────┘
    ▼
┌─────────────────────────┐
│ 9. NORMALIZE RESPONSE   │  Transform provider response to unified format
│    (response normalizer)│  Extract: content, tokens, finish_reason
└────────┬────────────────┘
         │
         ▼
┌─────────────────────────┐
│ 10. STORE CACHE         │  If cacheable → hash + store response in Redis with TTL
│     (cache service)     │
└────────┬────────────────┘
         │
         ▼
┌─────────────────────────┐
│ 11. TRACK USAGE         │  Write to LLM_REQUEST_LOG:
│     (usage service)     │  tokens, cost, latency, status, retry/fallback count
│                         │  (async / non-blocking to not slow response)
└────────┬────────────────┘
         │
         ▼
┌─────────────────────────┐
│ 12. RETURN RESPONSE     │  Return normalized response with:
│                         │  id, model, choices, usage, metadata
└─────────────────────────┘
```

### Why this step order matters

- **Auth first** — No work happens for unauthenticated requests. Cheapest check.
- **Rate limit second** — Reject before we do any computation. Fail fast.
- **Routing before cache** — We need to know which model to cache against.
- **Cache before provider call** — Saves money and latency.
- **Usage tracking is async** — We don't delay the response to write a database row.

---

## 9. Retry & Fallback Lifecycle

```
Provider call fails
     │
     ▼
┌──────────────────────┐
│ Classify Error        │
│ ───────────────────── │
│ • 429 Rate Limited    │→ Retryable (with backoff)
│ • 500/502/503 Server  │→ Retryable (with backoff)
│ • Timeout             │→ Retryable (with backoff)
│ • 400 Bad Request     │→ NOT retryable (client error)
│ • 401 Auth Error      │→ NOT retryable (our config is wrong)
│ • 404 Model Not Found │→ NOT retryable (try fallback)
└──────────┬───────────┘
           │
     ┌─────┴─────┐
     │ Retryable? │
     └─────┬─────┘
       Yes │        No
           ▼         ▼
┌──────────────┐  ┌──────────────┐
│ Retry with   │  │ Try fallback │
│ exp backoff  │  │ model/provdr │
│ ──────────── │  │ ──────────── │
│ Attempt 1:0s │  │ Next in chain│
│ Attempt 2:1s │  │ → step 6     │
│ Attempt 3:2s │  │ If none left │
│ Attempt 4:4s │  │ → return err │
└──────┬───────┘  └──────────────┘
       │
  Still failing?
       │
       ▼
  Try fallback →
```

**Design decision:** Retry and fallback are separate concepts:
- **Retry** = Try the SAME provider again (transient error)
- **Fallback** = Try a DIFFERENT provider/model (persistent error)

This distinction matters because retry uses backoff (the provider might recover), while fallback uses a pre-defined chain (the provider is down, try another).

---

## 10. Cache Lifecycle

```
Incoming Request
     │
     ▼
┌──────────────────────────────┐
│ Is caching enabled?          │  Check: request.cache_config.enabled
│ (per-request opt-in/out)     │  AND project-level cache config
└──────────┬───────────────────┘
           │ Yes
           ▼
┌──────────────────────────────┐
│ Generate Cache Key           │  Hash of: model + messages + temperature
│                              │  + max_tokens (deterministic params only)
│                              │  NOT: metadata, project_id, timestamps
└──────────┬───────────────────┘
           │
           ▼
┌──────────────────────────────┐
│ Redis GET cache_key          │
│ ──────────────────────────── │
│ Hit  → deserialize, return   │  Mark response: cache_hit = true
│ Miss → proceed to provider   │  Continue normal flow
└──────────┬───────────────────┘
           │ (after provider response)
           ▼
┌──────────────────────────────┐
│ Redis SET cache_key          │
│ with TTL from config         │  Default: 1 hour
│ (only for successful resp)   │  Don't cache errors
└──────────────────────────────┘
```

**MVP: Exact-match hashing.** Same messages + same params = cache hit.

**Future: Semantic caching.** Embed the prompt, compare with vector similarity. "What is Python?" and "Tell me about Python" would be a semantic cache hit. This requires pgvector or a vector store — designed for later.

**Why the cache key excludes metadata and timestamps:** These vary per request but don't affect the LLM output. Including them would make every request a cache miss.

---

## 11. Observability Lifecycle

```
Request Arrives
     │
     ├──→ Generate correlation_id (request_id)
     │      Attach to all logs for this request
     │
     ├──→ Start OpenTelemetry span: "chat.completion"
     │
     │    ┌─ Child span: "auth.validate"
     │    ├─ Child span: "rate_limit.check"
     │    ├─ Child span: "routing.resolve"
     │    ├─ Child span: "cache.lookup"
     │    ├─ Child span: "provider.openai.call" (with attributes: model, tokens)
     │    ├─ Child span: "retry.attempt" (if retried)
     │    ├─ Child span: "usage.track"
     │    └─ Child span: "cache.store"
     │
     ├──→ Structured log entries at each step:
     │      {"request_id": "...", "step": "routing", "strategy": "cheapest", ...}
     │
     └──→ Record latency_ms = end - start
           Record in LLM_REQUEST_LOG
```

**Key principle:** Every log and span includes `request_id`. This lets you trace a single request through the entire system, even when debugging production issues.

**Why OpenTelemetry and not custom tracing:**
OTel is vendor-neutral. You can export to Jaeger, Zipkin, Datadog, or Grafana Tempo without changing code. If you build custom tracing, you're locked into your own tooling.

---

## 12. Frontend — UI Information Architecture

### Navigation Structure

```
ModelMesh Dashboard
├── Overview (home / summary)
├── Projects
│   ├── List projects
│   └── Project detail
│       ├── Settings
│       └── API Keys
├── Models
│   ├── Model registry (table)
│   └── Model detail
├── Playground
│   └── Chat interface (test completions)
├── Request Logs
│   ├── Log list (filterable table)
│   └── Log detail (full request/response, retry trace)
├── Routing Rules
│   ├── Policy list
│   └── Policy editor
├── Prompts
│   ├── Template list
│   ├── Template detail + versions
│   └── Version editor
├── Analytics
│   ├── Usage dashboard (tokens over time)
│   ├── Cost dashboard ($ over time)
│   ├── Provider health
│   └── Model distribution
└── Settings
    └── Global configuration
```

### Frontend Repository Structure

```
frontend/
├── src/
│   ├── app/                          # Next.js App Router pages
│   │   ├── layout.tsx                # Root layout with sidebar
│   │   ├── page.tsx                  # Dashboard home
│   │   ├── projects/
│   │   │   ├── page.tsx
│   │   │   └── [id]/page.tsx
│   │   ├── models/
│   │   │   ├── page.tsx
│   │   │   └── [id]/page.tsx
│   │   ├── playground/page.tsx
│   │   ├── logs/
│   │   │   ├── page.tsx
│   │   │   └── [id]/page.tsx
│   │   ├── routing/page.tsx
│   │   ├── prompts/
│   │   │   ├── page.tsx
│   │   │   └── [id]/page.tsx
│   │   ├── analytics/page.tsx
│   │   └── settings/page.tsx
│   │
│   ├── components/
│   │   ├── ui/                       # shadcn/ui primitives
│   │   ├── layout/
│   │   │   ├── sidebar.tsx
│   │   │   ├── header.tsx
│   │   │   └── page-shell.tsx
│   │   ├── data-table/               # Reusable table component
│   │   ├── charts/                   # Recharts wrappers
│   │   └── forms/                    # Reusable form components
│   │
│   ├── features/                     # Feature-specific components
│   │   ├── projects/
│   │   ├── models/
│   │   ├── playground/
│   │   ├── logs/
│   │   ├── routing/
│   │   ├── prompts/
│   │   └── analytics/
│   │
│   ├── lib/
│   │   ├── api-client.ts             # Typed fetch wrapper
│   │   ├── utils.ts
│   │   └── constants.ts
│   │
│   ├── hooks/                        # Shared React hooks
│   │
│   ├── services/                     # API service functions
│   │   ├── projects.ts
│   │   ├── models.ts
│   │   ├── logs.ts
│   │   ├── analytics.ts
│   │   └── prompts.ts
│   │
│   ├── types/                        # TypeScript types
│   │
│   └── styles/
│       └── globals.css
│
├── public/
├── next.config.ts
├── tailwind.config.ts
├── tsconfig.json
├── package.json
└── .eslintrc.json
```

### Data Fetching Strategy

| Data Type | Strategy | Why |
|---|---|---|
| Project list | TanStack Query (`useQuery`) | Server data, needs refetch, shared across pages |
| Model registry | TanStack Query | Same — server state that multiple components read |
| Request logs | TanStack Query with pagination | Paginated, filterable — needs key-based caching |
| Analytics charts | TanStack Query with `staleTime: 60s` | Expensive queries, OK to be slightly stale |
| Forms (create/edit) | React Hook Form + Zod | Local form state, validated client-side |
| Sidebar open/closed | React state (local) | Pure UI state, no server involvement |
| Current project | URL param or React context | Derived from URL, shared across page |

**Why TanStack Query and not Redux/Zustand for server state:**
TanStack Query is purpose-built for server state (caching, refetching, pagination, optimistic updates). Redux is for client state. Using Redux for server state means manually implementing what TanStack Query gives you for free.

---

## 13. Implementation Roadmap

### Phase 2 — Bootstrap (est. ~2-3 sessions)
1. Initialize backend Python project with `pyproject.toml`
2. Initialize frontend Next.js project
3. Create `docker-compose.yml` (PostgreSQL 16, Redis 7)
4. Set up FastAPI app factory with health endpoint
5. Set up SQLAlchemy 2.0 + Alembic
6. Set up config (Pydantic Settings, `.env`)
7. Set up structured logging
8. Set up Ruff, pre-commit, Makefile
9. Verify everything works end-to-end

### Phase 3 — Core Domain (est. ~3-4 sessions)
1. Define base error hierarchy
2. Define base response schemas
3. Implement `Workspace` + `Project` models, repos, services, routes
4. Implement `APIKey` model, hashing, validation
5. Define `LLMProviderInterface` (abstract base)
6. Implement `MockProvider` for testing
7. Implement `Model` registry (model, repo, service, routes)
8. Define `RoutingStrategy` interface + `ExplicitStrategy`
9. First Alembic migration with all tables

### Phase 4 — Chat Flow (est. ~3-4 sessions)
1. Implement chat request/response schemas
2. Build `ChatOrchestrator`
3. Build `RequestBuilder` (normalize → provider format)
4. Implement `OpenAIAdapter`
5. Implement `AnthropicAdapter`
6. Implement `GeminiAdapter`
7. Build `RetryHandler` with exponential backoff
8. Build fallback chain logic
9. Implement `ResponseNormalizer`
10. Implement `UsageService` + `LLMRequestLog`
11. Wire everything together in `/chat/completions` route
12. Test end-to-end with mock provider

### Phase 5 — Cross-cutting Concerns (est. ~2 sessions)
1. Implement Redis cache service with exact-hash matching
2. Implement Redis rate limiter (sliding window)
3. Add OpenTelemetry tracing spans
4. Add `/health`, `/ready`, `/metrics` endpoints

### Phase 6 — Prompts & Analytics (est. ~2 sessions)
1. Implement prompt template/version CRUD
2. Implement analytics aggregation queries
3. Build analytics endpoints

### Phase 7 — UI (est. ~4-5 sessions)
1. Dashboard shell (sidebar, layout, navigation)
2. Projects + API keys pages
3. Model registry page
4. Playground page
5. Request logs page (table + detail)
6. Analytics dashboard (charts)
7. Routing rules page
8. Prompt registry page
9. Provider health page

### Phase 8 — Testing & Hardening (est. ~2 sessions)
1. Unit tests for services and domain logic
2. Provider adapter tests (mock HTTP)
3. API integration tests
4. Frontend component tests
5. Production readiness checklist

---

## 14. Verification Plan

Since Phase 1 is pure architecture and planning (no code), verification is:

### Architecture Review
- Review this document with the user for completeness and correctness
- Confirm module boundaries match user's mental model
- Confirm database schema covers all requirements
- Confirm API contract list is complete

### Phase 2+ Verification (documented here for completeness)
- **Phase 2:** `docker-compose up` starts all services; `curl /health` returns 200; Alembic migration runs
- **Phase 3:** CRUD operations for projects, API keys, models via API; mock provider returns responses
- **Phase 4:** End-to-end chat completion with mock provider; retry/fallback works; usage logged
- **Phase 5:** Cache hit/miss verified; rate limit returns 429; traces visible
- **Phase 6:** Prompt CRUD works; analytics return correct aggregations
- **Phase 7:** All UI pages render; data loads from API; forms submit
- **Phase 8:** `pytest` passes; coverage adequate for critical paths

---

## User Review Required

> [!IMPORTANT]
> **This is a large, multi-session project.** Please review the following key decisions and confirm you're aligned before we start writing code:
>
> 1. **Module boundaries** — Are you comfortable with the module breakdown (Section 3)?
> 2. **Database design** — Does the schema (Section 6) cover your needs? Any entities missing?
> 3. **API contracts** — Does the API list (Section 7) match your expectations?
> 4. **Repository structure** — Are you comfortable with the backend/frontend layout (Sections 4 & 12)?
> 5. **Phase ordering** — Does the implementation roadmap (Section 13) sequence make sense to you?
>
> If anything needs adjustment, let me know and I'll update this plan before we start Phase 2.
