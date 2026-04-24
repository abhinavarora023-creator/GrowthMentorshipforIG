from __future__ import annotations

import argparse
from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Iterable

import feedparser
import pandas as pd
import requests
from bs4 import BeautifulSoup

from config import settings
from models import NewsItem
from utils import ensure_dir, normalize_headline, now_ist, stable_hash


D2C_KEYWORDS = {
    "d2c",
    "direct-to-consumer",
    "direct to consumer",
    "ecommerce",
    "e-commerce",
    "quick commerce",
    "q-commerce",
    "marketplace",
    "consumer brand",
    "beauty",
    "personal care",
    "fashion",
    "food",
    "beverage",
    "retail",
    "brand",
    "shopify",
    "amazon",
    "flipkart",
    "blinkit",
    "zepto",
    "swiggy instamart",
    "nykaa",
    "mamaearth",
    "boat",
    "lenskart",
    "wakefit",
    "snitch",
    "rare rabbit",
    "newme",
    "the whole truth",
    "plix",
    "wellbeing nutrition",
    "xyxx",
    "bombay shaving company",
    "rage coffee",
    "sleepy owl",
    "oziva",
    "minimalist",
    "foxtale",
    "pilgrim",
    "sugar cosmetics",
    "blissclub",
    "mokobara",
    "zouk",
    "neeman",
    "slurrp farm",
    "snackible",
}

BIG_ANNOUNCEMENT_KEYWORDS = {
    "raises",
    "raised",
    "funding",
    "acquires",
    "acquired",
    "merger",
    "launches",
    "launched",
    "unveils",
    "forays",
    "enters",
    "expands",
    "investment",
    "valuation",
    "ipo",
    "profit",
    "profitable",
    "revenue",
    "crore",
    "cr",
    "million",
    "mn",
}

BREAKOUT_BRAND_SIGNALS = {
    "startup",
    "d2c brand",
    "consumer brand",
    "homegrown",
    "bootstrapped",
    "emerging",
    "new-age",
    "challenger",
    "premium",
}


NEWS_TOPIC_PARAMETERS = {
    "D2C Funding": {
        "keywords": [
            "funding",
            "fundraise",
            "fund raise",
            "raises",
            "raised",
            "investment",
            "invests",
            "seed",
            "series a",
            "series b",
            "series c",
            "valuation",
            "term sheet",
            "venture",
            "capital",
        ],
        "insight": "Why it matters: capital follows categories where brand pull, repeat purchase, and margin potential are becoming visible.",
    },
    "D2C Sector Diagnostic": {
        "keywords": [
            "sector",
            "industry",
            "market",
            "trend",
            "report",
            "survey",
            "diagnostic",
            "slowdown",
            "growth",
            "demand",
            "consumer behaviour",
            "consumer behavior",
            "profitability",
            "margin",
            "cac",
            "ltv",
            "retention",
            "quick commerce",
            "ecommerce",
            "e-commerce",
        ],
        "insight": "Why it matters: sector shifts reveal where CAC, retention, channel mix, and margins are getting easier or harder.",
    },
    "Merger and Acquisition": {
        "keywords": [
            "merger",
            "acquisition",
            "acquires",
            "acquired",
            "buys",
            "buyout",
            "takeover",
            "consolidation",
            "stake sale",
            "strategic investment",
            "deal",
            "m&a",
        ],
        "insight": "Why it matters: M&A shows where distribution, brand trust, or category depth is becoming cheaper to buy than build.",
    },
    "New Brand Launch": {
        "keywords": [
            "launch",
            "launches",
            "launched",
            "unveils",
            "introduces",
            "debuts",
            "rolls out",
            "new brand",
            "new product",
            "product line",
            "enters",
            "forays",
            "expands into",
        ],
        "insight": "Why it matters: launches reveal category whitespace, pricing bets, and the distribution wedges brands are chasing.",
    },
    "Founder Quotes and Podcast Highlights": {
        "keywords": [
            "founder",
            "co-founder",
            "ceo",
            "interview",
            "podcast",
            "said",
            "says",
            "quote",
            "conversation",
            "episode",
            "newsletter",
            "playbook",
            "lessons",
            "operator",
        ],
        "insight": "Why it matters: strong founder commentary exposes the operating choices behind CAC, retention, distribution, and capital allocation.",
    },
}


def _entry_date(entry: dict) -> datetime:
    for key in ("published", "updated", "created"):
        value = entry.get(key)
        if not value:
            continue
        try:
            parsed = parsedate_to_datetime(value)
            return parsed.astimezone(now_ist().tzinfo)
        except (TypeError, ValueError, AttributeError):
            continue
    return now_ist()


def _clean_html(value: str) -> str:
    soup = BeautifulSoup(value or "", "html.parser")
    return " ".join(soup.get_text(" ").split())


def _score_relevance(text: str) -> int:
    lowered = text.lower()
    hits = sum(1 for keyword in D2C_KEYWORDS if keyword in lowered)
    topic_hits = sum(
        1
        for topic in settings.enabled_news_topics
        for keyword in NEWS_TOPIC_PARAMETERS.get(topic, {}).get("keywords", [])
        if keyword in lowered
    )
    announcement_hits = sum(1 for keyword in BIG_ANNOUNCEMENT_KEYWORDS if keyword in lowered)
    breakout_hits = sum(1 for keyword in BREAKOUT_BRAND_SIGNALS if keyword in lowered)
    total_hits = hits + topic_hits + min(announcement_hits, 3) + min(breakout_hits, 2)
    if hits == 0 and topic_hits > 0:
        total_hits -= 1
    if total_hits >= 6:
        return 10
    if total_hits >= 4:
        return 7
    if total_hits >= 2:
        return 5
    if total_hits == 1:
        return 3
    return 0


def _topic_match_count(text: str, topic: str) -> int:
    lowered = text.lower()
    keywords = NEWS_TOPIC_PARAMETERS.get(topic, {}).get("keywords", [])
    return sum(1 for keyword in keywords if keyword in lowered)


def _category(text: str) -> str:
    topic_scores = {
        topic: _topic_match_count(text, topic)
        for topic in settings.enabled_news_topics
        if topic in NEWS_TOPIC_PARAMETERS
    }
    if topic_scores:
        best_topic, best_score = max(topic_scores.items(), key=lambda item: item[1])
        if best_score > 0:
            return best_topic
    return "D2C Sector Diagnostic"


def _guess_company(headline: str) -> str:
    stop_words = {"The", "A", "An", "India", "Indian", "D2C", "Startup", "Startups"}
    candidates = []
    for token in headline.replace(":", " ").replace("-", " ").split():
        cleaned = token.strip(" ,.'\"()[]")
        if cleaned[:1].isupper() and cleaned not in stop_words and len(cleaned) > 2:
            candidates.append(cleaned)
    return candidates[0] if candidates else "Multiple / Market"


def _key_insight(headline: str, summary: str, category: str) -> str:
    topic = NEWS_TOPIC_PARAMETERS.get(category)
    if topic:
        return topic["insight"]
    return "Why it matters: this could shift category attention, distribution, pricing power, or brand-building playbooks."


class D2CNewsIntelligenceAgent:
    def __init__(self, feeds: Iterable[str] | None = None) -> None:
        self.feeds = list(feeds or settings.rss_feeds)

    def collect(self, lookback_hours: int = 24) -> list[NewsItem]:
        cutoff = now_ist() - timedelta(hours=lookback_hours)
        items: list[NewsItem] = []

        for feed_url in self.feeds:
            parsed = feedparser.parse(feed_url)
            source = parsed.feed.get("title", feed_url)
            for entry in parsed.entries:
                published_at = _entry_date(entry)
                if published_at < cutoff:
                    continue

                headline = _clean_html(entry.get("title", "")).strip()
                summary = _clean_html(entry.get("summary", ""))[:550]
                link = entry.get("link", feed_url)
                text = f"{headline} {summary}"
                score = _score_relevance(text)
                if score < settings.min_relevance_score:
                    continue

                category = _category(text)
                items.append(
                    NewsItem(
                        date=published_at,
                        headline=headline,
                        category=category,
                        company=_guess_company(headline),
                        summary=summary or headline,
                        source=source,
                        link=link,
                        key_insight=_key_insight(headline, summary, category),
                        relevance_score=score,
                    )
                )

        return self._deduplicate(items)[: settings.max_articles_per_run]

    def _deduplicate(self, items: list[NewsItem]) -> list[NewsItem]:
        seen: set[str] = set()
        deduped: list[NewsItem] = []
        for item in sorted(items, key=lambda news: (news.relevance_score, news.date), reverse=True):
            fingerprint = stable_hash(normalize_headline(item.headline))
            if fingerprint in seen:
                continue
            seen.add(fingerprint)
            deduped.append(item)
        return deduped

    def export_excel(self, items: list[NewsItem], output_path: Path | None = None) -> Path:
        ensure_dir(settings.news_dir)
        if output_path is None:
            output_path = settings.news_dir / f"d2c_news_{now_ist().strftime('%Y_%m_%d')}.xlsx"

        rows = [item.excel_row() for item in items]
        df = pd.DataFrame(rows, columns=["Date", "Headline", "Category", "Company", "Summary", "Source", "Link", "Key Insight"])
        df.to_excel(output_path, index=False)
        return output_path

    def run(self, lookback_hours: int = 24) -> Path:
        items = self.collect(lookback_hours=lookback_hours)
        return self.export_excel(items)


def validate_sources_online() -> None:
    for feed_url in settings.rss_feeds:
        response = requests.get(feed_url, timeout=settings.request_timeout_seconds)
        response.raise_for_status()


def main() -> None:
    parser = argparse.ArgumentParser(description="Collect D2C news and export an Excel database.")
    parser.add_argument("--lookback-hours", type=int, default=24)
    args = parser.parse_args()

    output_path = D2CNewsIntelligenceAgent().run(lookback_hours=args.lookback_hours)
    print(f"News Excel created: {output_path}")


if __name__ == "__main__":
    main()
