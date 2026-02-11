# CS Article Digest

Discovers, scores, and delivers **2 curated system-design articles per day** to WhatsApp subscribers via Twilio.

---

## Architecture Diagram

```
┌─────────────────────────────────────────────────────────────────────────┐
│                          FastAPI  (admin API)                           │
│   /admin/articles   /admin/subscribers   /health                        │
└────────────┬────────────────────────┬───────────────────────────────────┘
             │ depends on             │ depends on
┌────────────▼────────────────────────▼───────────────────────────────────┐
│                      APPLICATION LAYER  (use cases)                     │
│                                                                         │
│   DiscoverArticles   ScoreArticles   SelectDailyDigest   SendDigest     │
│                                                                         │
│   (orchestrate domain logic; know nothing about infra)                  │
└──────┬──────────┬──────────┬─────────────┬──────────────────────────────┘
       │ uses     │ uses     │ uses        │ uses
┌──────▼──────────▼──────────▼─────────────▼──────────────────────────────┐
│                       DOMAIN LAYER                                      │
│                                                                         │
│   Entities:  Article  Source  Subscriber  Delivery  OutboxMessage       │
│   Values:    NormalizedURL  ContentHash  ArticleStatus  Tag             │
│   Ports:     ArticleRepo  SourceRepo  SubscriberRepo  DeliveryRepo     │
│              OutboxRepo  ContentAcquirer  ScoringPolicy  WhatsAppProvider│
└──────────────────────────────────────────────────────────────────────────┘
       ▲ implemented by
┌──────┴──────────────────────────────────────────────────────────────────┐
│                   INFRASTRUCTURE LAYER                                  │
│                                                                         │
│   database/          repositories.py   models.py   session.py          │
│   acquisition/       rss_acquirer.py   scraper_acquirer.py  (Strategy) │
│   scoring/           default_scorer.py                       (Strategy) │
│   whatsapp/          twilio_adapter.py  factory.py           (Adapter) │
│   scheduler/         jobs.py  (APScheduler)                            │
└──────────────────────────────────────────────────────────────────────────┘
```

### Daily Job Flow

```
06:00 ── run_discovery ──────────────────────────────────────────────────►
         │
         ├─► RSSAcquirer.acquire()        ┐
         │     feedparser + trafilatura    │  Strategy Pattern
         ├─► ScraperAcquirer.acquire()    ┘    (ContentAcquirer)
         │
         ├─► Deduplicate (canonical → normalized → content_hash)
         ├─► Persist new articles
         │
         └─► ScoreArticles.execute()
               └─► DefaultScoringPolicy.score()   (Strategy: ScoringPolicy)
                     trust · recency · relevance · novelty  → [0-100]

09:00 ── run_send ───────────────────────────────────────────────────────►
         │
         ├─► SelectDailyDigest  → top-2 unsent articles
         │
         ├─► Stage OutboxMessages (idempotency_key per article+subscriber+date)
         │
         └─► Drain Outbox
               ├─► TwilioWhatsAppAdapter.send_message()   (Adapter)
               ├─► Mark outbox row "sent"
               └─► Record Delivery (audit trail)
```

---

## Folder Structure

```
system-brief/
├── .env.example                  # All env vars with comments
├── docker-compose.yml            # postgres + app + migrate services
├── Dockerfile                    # Multi-stage Python 3.11 image
├── pyproject.toml                # Dependencies & tooling
├── README.md                     # This file
│
├── app/
│   ├── config.py                 # pydantic-settings (all env-driven)
│   │
│   ├── domain/                   # ── Pure domain; zero infra imports ──
│   │   ├── entities.py           # Article, Source, Subscriber, Delivery, OutboxMessage
│   │   ├── value_objects.py      # NormalizedURL, ContentHash, ArticleStatus, Tag
│   │   └── ports.py              # ABCs: repos, acquirers, scorer, WhatsApp provider
│   │
│   ├── application/              # ── Use cases; depend only on domain ──
│   │   ├── discover_articles.py  # Fetch → dedupe → persist
│   │   ├── score_articles.py     # Score NEW articles via strategy
│   │   ├── select_daily_digest.py# Pick top-2 (pinned first, then score)
│   │   └── send_digest.py        # Outbox stage → drain → deliver
│   │
│   ├── infrastructure/           # ── Concrete adapters ──
│   │   ├── database/
│   │   │   ├── session.py        # Async engine (Postgres or SQLite)
│   │   │   ├── models.py         # SQLAlchemy ORM tables
│   │   │   └── repositories.py   # SQL*Repository — implements every port
│   │   ├── acquisition/
│   │   │   ├── rss_acquirer.py   # Strategy: feedparser + trafilatura
│   │   │   └── scraper_acquirer.py # Strategy: crawl + robots.txt + rate-limit
│   │   ├── scoring/
│   │   │   └── default_scorer.py # Strategy: weighted 4-factor scorer
│   │   ├── whatsapp/
│   │   │   ├── twilio_adapter.py # Adapter: Twilio REST → WhatsApp
│   │   │   └── factory.py        # Factory: provider selection from config
│   │   └── scheduler/
│   │       └── jobs.py           # APScheduler cron job registration
│   │
│   └── api/
│       ├── main.py               # FastAPI app factory + lifespan
│       ├── dependencies.py       # DI wiring (repos → use cases)
│       └── routes/
│           ├── articles.py       # Admin: list, pin, blacklist, score-override
│           └── subscribers.py    # Admin: add, opt-out, delivery history
│
└── migrations/
    ├── env.py                    # Alembic async runner
    ├── script.py.mako            # Template
    └── versions/
        └── 0001_initial.py       # Creates all 5 tables + indexes
```

---

## Key Interfaces & Abstractions

All ports live in `app/domain/ports.py`. Infrastructure **never** leaks into the domain or application layers.

| Port (ABC) | Implemented by | Pattern |
|---|---|---|
| `ArticleRepository` | `SQLArticleRepository` | Repository |
| `SourceRepository` | `SQLSourceRepository` | Repository |
| `SubscriberRepository` | `SQLSubscriberRepository` | Repository |
| `DeliveryRepository` | `SQLDeliveryRepository` | Repository |
| `OutboxRepository` | `SQLOutboxRepository` | Repository |
| `ContentAcquirer` | `RSSAcquirer`, `ScraperAcquirer` | Strategy |
| `ScoringPolicy` | `DefaultScoringPolicy` | Strategy |
| `WhatsAppProvider` | `TwilioWhatsAppAdapter` | Adapter |
| — | `create_whatsapp_provider()` | Factory |
| — | `OutboxMessage` staging + drain | Outbox |

---

## Data Model Overview

```
┌──────────┐   1:N   ┌────────────┐
│ articles │ ───────► │ deliveries │
└──────────┘         └────────────┘
     ▲                     ▲
     │ references          │ references
┌────┴────────────────────┴─────────┐
│            outbox                  │  ← staging table (Outbox Pattern)
│  idempotency_key = UNIQUE         │
│  status: pending → sent | failed  │
└───────────────────────────────────┘

┌─────────────┐         ┌─────────────┐
│   sources   │         │ subscribers │
│ (RSS/crawl) │         │ (E.164 tel) │
└─────────────┘         └─────────────┘
```

### Deduplication priority

1. **canonical_url** — exact match on the original URL from the source.
2. **normalized_url** — scheme-stripped, tracking-params-removed, query-sorted canonical form.
3. **content_hash** — SHA-256 of whitespace-normalised body text (catches reposts with different URLs).

### Scoring dimensions (DefaultScoringPolicy)

| Dimension | Weight | How |
|---|---|---|
| Domain trust | 30 % | `Source.domain_trust_weight` (configurable per source) |
| Recency | 25 % | Exponential decay, half-life = 7 days |
| Topic relevance | 30 % | √(matching tags / total target tags) |
| Novelty | 15 % | 1.0 if not sent in last 30 days, else 0 |

---

## Scheduling & Delivery Flow

```
APScheduler (BackgroundScheduler, timezone-aware)
│
├── 06:00  run_discovery()
│     └── DiscoverArticles.execute()   → new rows in articles table
│     └── ScoreArticles.execute()      → quality_score updated
│
└── 09:00  run_send()
      └── SendDigest.execute()
            ├── SelectDailyDigest      → 2 articles (pinned first, then top score)
            ├── Stage outbox           → 1 OutboxMessage per (article × subscriber)
            │     idempotency_key = "{article_id}:{subscriber_id}:{date}"
            │     skip if key already exists  ← prevents double-send
            └── Drain outbox
                  ├── MetaWhatsAppAdapter.send_message()
                  ├── On success → outbox.status = "sent", create Delivery(delivered)
                  └── On failure → retry up to 3×, then outbox.status = "failed"
```

---

## Setup

### Local development (SQLite, no Docker required)

```bash
# 1. Clone and create venv
python -m venv .venv
source .venv/bin/activate          # or .venv\Scripts\activate on Windows

# 2. Install deps
pip install -e ".[dev]"

# 3. Configure
cp .env.example .env
# Edit .env — at minimum set META_ACCESS_TOKEN and META_PHONE_NUMBER_ID (or leave blank to skip sends)

# 4. Run migrations (creates data/app.db automatically)
alembic upgrade head

# 5. Start the server (includes the scheduler)
uvicorn app.api.main:app --reload
# → http://localhost:8000/docs
```

### Production (Docker + Postgres)

```bash
# 1. Configure
cp .env.example .env
# Edit .env with real Meta WhatsApp creds and Supabase/Postgres DATABASE_URL

# 2. Build + run
docker compose up --build -d

# 3. Migrations run automatically via the 'migrate' service
# 4. Verify
curl http://localhost:8000/health   # → {"status":"ok"}
```

---

## WhatsApp Provider Setup (Meta Cloud API)

This app uses **Meta's WhatsApp Cloud API** (not Twilio) for sending messages.

### 1. Create Meta Business Account & App

1. Go to [business.facebook.com](https://business.facebook.com) and create a **Meta Business Account** (if you don't have one).
2. Navigate to [developers.facebook.com/apps](https://developers.facebook.com/apps) and click **Create App**.
3. Choose **Business** as the app type.
4. In the app dashboard, click **Add Product** and select **WhatsApp**.

### 2. Get a Phone Number

1. In the WhatsApp product settings, go to **API Setup**.
2. You'll see a test phone number provided by Meta (valid for 90 days, limited to 5 recipients).
3. For production, add your own phone number via **WhatsApp Manager** → **Phone Numbers** → **Add Phone Number**.

### 3. Create System User & Get Permanent Access Token

1. Go to **Business Settings** (gear icon in business.facebook.com).
2. Navigate to **Users** → **System Users** → **Add**.
3. Create a system user (e.g., "WhatsApp Digest Bot").
4. Click on the system user, then **Add Assets**.
5. Select your app and grant **Manage WhatsApp Business Account** permission.
6. Click **Generate New Token**:
   - Select your app
   - Check **whatsapp_business_messaging** and **whatsapp_business_management** permissions
   - Copy the token — **this never expires** (save it securely).

### 4. Get Phone Number ID

1. Back in your app dashboard, go to **WhatsApp** → **API Setup**.
2. Under **From**, you'll see your test/production phone number with a **Phone number ID** below it.
3. Copy the **Phone number ID** (a long numeric string like `123456789012345`).

### 5. Configure `.env`

```bash
WHATSAPP_PROVIDER=meta

# Permanent token from step 3
META_ACCESS_TOKEN=your_permanent_access_token_here

# Phone number ID from step 4
META_PHONE_NUMBER_ID=123456789012345

# Optional: WhatsApp Business Account ID (found in Business Settings)
META_WABA_ID=your_waba_id_here
```

### 6. Add Subscribers

- **Test mode:** Add test recipient numbers in **WhatsApp** → **API Setup** → **To** field (limited to 5 numbers).
- **Production:** Once approved, you can send to any WhatsApp number. Add subscribers via the `/admin/subscribers/add` API endpoint.

### 7. Test Your Setup

```bash
# Start the app
uvicorn app.api.main:app --reload

# Add a test subscriber via API
curl -X POST http://localhost:8000/admin/subscribers/add \
  -H "Content-Type: application/json" \
  -d '{"phone_number": "+15551234567"}'

# Manually trigger the send job (or wait for scheduled time)
# Check logs for "Meta WhatsApp message sent successfully"
```

### Important Notes

- **Rate limits:** Meta's test number has low limits. Production numbers support much higher throughput.
- **Message templates:** This app sends plain text utility messages (no template approval needed). For marketing messages, you'd need to create and get approval for message templates via the Meta dashboard.
- **Webhooks:** This implementation is **send-only** (no webhook handling for delivery receipts or incoming messages). To track delivery status, you'd need to implement webhook routes.

---

## Risk Notes

| Risk | Severity | Mitigation |
|---|---|---|
| **Meta WhatsApp rate limits** | High | Test numbers are heavily limited (~5 recipients). Production numbers support 1,000 messages per day (tier 1), scaling to 100,000+/day with verification. Monitor usage in Meta Business Manager. |
| **Meta test number limitations** | Medium | Test phone numbers expire after 90 days and limited to 5 recipients. Add your own verified phone number for production use. |
| **Scraping compliance** | Medium | `ScraperAcquirer` checks `robots.txt` and rate-limits at 3 s/domain. Still, scraping ToS may conflict with some sites — prefer RSS (Mode 1) as primary. |
| **APScheduler single-instance** | Medium | `BackgroundScheduler` runs in-process; if the pod restarts mid-job, the job is lost. Mitigation: keep jobs idempotent (outbox pattern) and add a Kubernetes `CronJob` fallback or switch to Celery for multi-replica deployments. |
| **WhatsApp API downtime** | Medium | Outbox pattern + 3-retry loop. Failed messages stay in `outbox` with `status=failed` and can be manually retried or drained on next run. |
| **Duplicate sends** | Low | Three-layer defence: (1) `idempotency_key` uniqueness in outbox, (2) `exists_by_idempotency_key` check before staging, (3) Delivery table audit. |
| **Secret exposure** | Low | All secrets live in `.env` (git-ignored). Pydantic-settings reads them at startup. For production, use Supabase/AWS Secrets Manager and inject as env vars in the container. |
| **Content quality drift** | Low | Scoring is pluggable (Strategy). Swap `DefaultScoringPolicy` for an LLM-based scorer or an ensemble without touching use cases. |
