from __future__ import annotations

from datetime import datetime
from typing import Any, Union

from pydantic import BaseModel, Field, HttpUrl


class NewsItem(BaseModel):
    date: datetime
    headline: str
    category: str
    company: str
    summary: str
    source: str
    link: Union[HttpUrl, str]
    key_insight: str
    relevance_score: int = Field(default=0, ge=0, le=10)

    def excel_row(self) -> dict[str, Any]:
        return {
            "Date": self.date.strftime("%Y-%m-%d %H:%M:%S"),
            "Headline": self.headline,
            "Category": self.category,
            "Company": self.company,
            "Summary": self.summary,
            "Source": self.source,
            "Link": str(self.link),
            "Key Insight": self.key_insight,
        }


class CarouselSlide(BaseModel):
    slide: int
    title: str
    body: str


class GrowthSuggestions(BaseModel):
    alternative_hooks: list[str]
    best_posting_time_ist: str
    suggested_reel_angle: str
    engagement_question: str
    viral_potential_score: int = Field(ge=1, le=10)
    viral_potential_reasoning: str


class ContentOutput(BaseModel):
    theme: str
    carousel: list[CarouselSlide]
    caption: str
    hashtags: list[str]
    growth_suggestions: GrowthSuggestions
    source_headlines: list[str]
