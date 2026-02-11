You are a senior Python engineer and system designer. Build a production-ready app that (1) discovers high-quality CS / system design articles, (2) stores and deduplicates them with metadata and scoring, and (3) sends ~2 curated links per day to WhatsApp subscribers on a schedule.

IMPORTANT PLATFORM CONSTRAINTS

- Do NOT assume we can post to arbitrary WhatsApp “group chats”.
- Design for one of the following compliant models:
  A) Broadcast to individual WhatsApp subscribers (1:1 messages)
  B) Twilio Conversations (group-like distribution list)
- Do NOT use unofficial WhatsApp Web automation libraries.
- WhatsApp is used only for link delivery (no chatbot / no Q&A).

CORE REQUIREMENTS

1. Content acquisition

- Discover “important” CS system design articles.
- Support two acquisition modes:
  Mode 1 (Primary – document-based):
  - RSS feeds
  - Curated source lists
  - Whitelisted domains
    Mode 2 (Secondary – scraping):
  - Crawl only selected domains
  - Respect robots.txt
  - Rate limiting and retries
- For each article store:
  - canonical_url
  - normalized_url
  - title
  - author (if available)
  - site/domain
  - published_date (if available)
  - short description / summary
  - tags (system design topics)
  - content_hash
  - discovered_at
  - quality_score
  - status flags (new, sent, archived, blacklisted)
- Deduplicate using:
  - canonical URL
  - normalized URL
  - content hash

2. Ranking + curation

- Score articles using a pluggable strategy:
  - Domain trust / whitelist weight
  - Recency
  - Topic relevance (distributed systems, scalability, caching, consistency, CAP, queues, databases, microservices, SRE)
  - Novelty vs previously sent content
- Support manual overrides:
  - Pin article
  - Blacklist domain or URL
  - Adjust score
- Select exactly 2 articles per day that have not been sent recently.

3. Scheduling + WhatsApp delivery

- Send 2 links per day at a configurable time (timezone-aware).
- Message format:
  - Title
  - 1–2 sentence description
  - Link
- Ensure idempotency so messages are never double-sent.
- Maintain:
  - subscriber list
  - opt-in / opt-out status
  - delivery history per subscriber

4. Observability + reliability

- Structured logging and metrics
- Retry policies for network calls
- Rate limiting for scraping
- Secure secret management
- Graceful failure handling (e.g., if WhatsApp API is down)

NON-FUNCTIONAL REQUIREMENTS

Architecture

- Use Clean Architecture / Hexagonal Architecture:
  - Domain layer:
    Article, Source, Subscriber, Delivery, ScoringPolicy
  - Application layer (use cases):
    DiscoverArticles
    ScoreArticles
    SelectDailyDigest
    SendDigest
  - Infrastructure layer:
    RSS ingest
    Scraper
    Database repositories
    WhatsApp provider
    Scheduler
- Apply SOLID principles throughout.
- Explicitly use these patterns:
  - Strategy Pattern: scoring algorithms, acquisition modes
  - Adapter Pattern: WhatsApp provider (Twilio / Meta)
  - Repository Pattern: DB access
  - Factory Pattern: provider creation via config
  - Outbox Pattern: reliable message delivery

Implementation defaults

- Python 3.11+
- FastAPI (for admin + webhooks)
- SQLAlchemy + Postgres(supabase) (SQLite for local dev)
- Alembic migrations
- APScheduler (simple) OR Celery + Redis (scalable)
- Article extraction: trafilatura or readability-lxml
- Config: pydantic settings
- Docker + docker-compose

Deliverables

- Folder structure following clean architecture
- Core data models and interfaces
- Pseudocode for:
  - daily discovery + scoring job
  - daily send job
- .env.example
- README with setup and WhatsApp provider instructions

Output format

- Architecture diagram (ASCII ok)
- Folder structure
- Key interfaces and abstractions
- Data model overview
- Scheduling + delivery flow
- Risk notes (WhatsApp limits, scraping compliance)
