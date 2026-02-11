"""Application-wide configuration via pydantic-settings.

All values are read from environment variables (or .env file).
See .env.example for the full list with comments.
"""

from __future__ import annotations

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # -- database --------------------------------------------------------------
    database_url: str = "sqlite:///./data/app.db"

    # -- Meta WhatsApp Cloud API -----------------------------------------------
    whatsapp_provider: str = "meta"
    meta_access_token: str = ""                # Permanent system user token from Meta Business
    meta_phone_number_id: str = ""             # Phone number ID from WhatsApp Business Manager
    meta_waba_id: str = ""                     # WhatsApp Business Account ID (optional, for reference)

    # -- scheduler -------------------------------------------------------------
    schedule_timezone: str = "UTC"
    # Discovery job time
    discovery_hour: int = 6
    discovery_minute: int = 0
    # Send job time
    send_hour: int = 9
    send_minute: int = 0

    # -- content sources -------------------------------------------------------
    # Comma-separated list of RSS feed URLs
    rss_feed_urls: str = (
        "https://feed.infoq.com/distributed_systems/,"
        "https://feed.infoq.com/architecture,"
        "https://allthingsdistributed.com/atom.xml,"
        "https://medium.com/feed/netflix-techblog,"
        "https://aws.amazon.com/blogs/architecture/feed/,"
        "https://encore.dev/rss/feed.xml,"
        "https://martinfowler.com/feed.atom,"
        "http://feeds.feedburner.com/HighScalability,"
        "https://blog.bytebytego.com/feed,"
        "http://www.brendangregg.com/blog/rss.xml"
    )
    # Comma-separated list of base URLs for domain crawling (scraping)
    scrape_urls: str = (
        "https://highscalability.com,"
        "https://www.allthingsdistributed.com"
    )

    # -- Tavily search ---------------------------------------------------------
    tavily_api_key: str = ""                       # Tavily API key for research search
    # Comma-separated list of search queries for Tavily
    tavily_search_queries: str = (
        "distributed systems research papers,"
        "system design architecture blog posts,"
        "scalability engineering articles,"
        "database systems research"
    )
    tavily_max_results: int = 10                   # Max results per search query
    tavily_search_depth: str = "advanced"          # "basic" or "advanced"

    # -- exports ---------------------------------------------------------------
    exports_dir: str = "./exports"                 # Directory for JSON/CSV exports

    # -- general ---------------------------------------------------------------
    debug: bool = False
    log_level: str = "INFO"

    model_config = {"env_file": ".env", "extra": "ignore"}


settings = Settings()
