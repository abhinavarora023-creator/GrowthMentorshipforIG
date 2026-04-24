from __future__ import annotations

from pathlib import Path
from typing import Literal, Optional

from dotenv import load_dotenv
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


load_dotenv()


DEFAULT_RSS_FEEDS = [
    "https://economictimes.indiatimes.com/industry/cons-products/rssfeeds/1335701.cms",
    "https://economictimes.indiatimes.com/small-biz/startups/rssfeeds/11993036.cms",
    "https://www.livemint.com/rss/companies",
    "https://www.livemint.com/rss/industry",
    "https://yourstory.com/feed",
    "https://inc42.com/feed/",
    "https://www.financialexpress.com/market/feed/",
]

DEFAULT_NEWS_TOPICS = [
    "D2C Funding",
    "D2C Sector Diagnostic",
    "Merger and Acquisition",
    "New Brand Launch",
    "Founder Quotes and Podcast Highlights",
]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    llm_provider: Literal["openai", "gemini"] = "openai"
    openai_api_key: Optional[str] = None
    openai_model: str = "gpt-4o-mini"
    gemini_api_key: Optional[str] = None
    gemini_model: str = "gemini-1.5-pro"

    news_rss_feeds: Optional[str] = None
    news_topics: Optional[str] = None
    output_dir: Path = Field(default=Path("outputs"))
    schedule_time_ist: str = "09:00"

    request_timeout_seconds: int = 20
    max_articles_per_run: int = 80
    min_relevance_score: int = 3
    min_viral_potential_score: int = 8

    @property
    def rss_feeds(self) -> list[str]:
        if not self.news_rss_feeds:
            return DEFAULT_RSS_FEEDS
        feeds = [feed.strip() for feed in self.news_rss_feeds.split(",")]
        return [feed for feed in feeds if feed]

    @property
    def enabled_news_topics(self) -> list[str]:
        if not self.news_topics:
            return DEFAULT_NEWS_TOPICS
        topics = [topic.strip() for topic in self.news_topics.split(",")]
        return [topic for topic in topics if topic]

    @property
    def news_dir(self) -> Path:
        return self.output_dir / "news"

    @property
    def content_dir(self) -> Path:
        return self.output_dir / "content"


settings = Settings()
