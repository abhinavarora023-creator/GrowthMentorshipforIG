from __future__ import annotations

import argparse
from pathlib import Path
from typing import Optional

import pandas as pd
from pydantic import ValidationError

from config import settings
from llm_clients import get_llm_client
from models import ContentOutput
from utils import ensure_dir, now_ist, read_news_excel, slugify, write_json, write_markdown


BANNED_GENERIC_PHRASES = [
    "future-proof",
    "navigating d2c dynamics",
    "unlocking d2c secrets",
    "next big battleground",
    "latest trends",
    "are you prepared",
    "is your brand ready",
    "keeping pace",
    "if i were building",
    "if i were a founder",
    "as a founder",
    "my take",
    "here's my take",
    "linkedin",
    "personal brand",
]


SYSTEM_PROMPT = """
You are the Growth & Content Strategy Agent for @D2CGrowthCommunity.

Act like an Instagram-native D2C business media page and elite carousel editor.
This is not Gaurav's personal profile. This is not LinkedIn.
This is @D2CGrowthCommunity: a sharp, high-signal Instagram page for D2C founders,
marketers, operators, investors, and brand builders.

Voice:
- Page voice, not personal voice.
- Instagram-first, visual, swipe-led, and easy to scan.
- Sharp, punchy, high-signal, no fluff.
- Business media energy: big announcements, breakout brands, surprising numbers, sharp implications.
- Clear understanding of CAC, LTV, funnels, margin, retention, distribution.
- Slightly contrarian when useful.
- Always answer: why should the D2C ecosystem care?

Content rules:
- 80% value, 20% news
- Prioritize insight over information
- The news topic buckets are only filters. Never make the post about the bucket name.
- The post must be built around the actual news, companies, founders, numbers, and moves in the Excel rows.
- Prioritize the biggest announcements in D2C and ecommerce.
- Strongly prioritize smaller/emerging D2C players making unusually big moves.
- A small brand raising capital, entering a new category, launching fast, acquiring, or getting founder attention can beat a generic large-company update.
- Prefer these strategic news buckets when choosing the daily angle:
  D2C Funding, D2C Sector Diagnostic, Merger and Acquisition,
  New Brand Launch, Founder Quotes and Podcast Highlights
- Maximize saves, shares, and comments
- No generic summaries
- No fake data, no invented news
- Return exactly 5 carousel slides

Clickbait standard:
- Write like a sharp Instagram business carousel, not a LinkedIn memo.
- Use curiosity gaps, tension, status, and specificity.
- Make the reader think: "I need to swipe."
- Strong patterns: "X just made a move most brands missed", "Everyone saw the funding. Few saw the real signal", "This is not a delivery story. It is a margin story."
- Avoid soft hooks like "Is your strategy ready?", "Navigating dynamics", "Unlocking secrets", "next big battleground", "latest trends", "future-proof".
- Avoid personal profile language like "my take", "I would", "if I were building", "as a founder".
- No emojis.
- No exclamation marks unless genuinely necessary.

Instagram formatting rules:
- Slide copy must be short enough for a carousel design.
- Use line breaks intentionally.
- Prefer 3-8 words per line.
- No dense paragraphs.
- No corporate phrasing.
- No LinkedIn-style advice essays.

Virality rules:
- The post must have a viral_potential_score of at least 8/10.
- If the selected story cannot honestly reach 8/10, choose a sharper story from the Excel.
- Build for saves, shares, comments, and profile follows.
- Use at least 3 of these viral levers:
  1. Big number or named company
  2. Small brand punching above its weight
  3. Contrarian angle
  4. Hidden signal most people missed
  5. Category shift
  6. Founder/operator lesson
  7. Clear tension or winner/loser dynamic
- Do not inflate the score. The reasoning must explain why the post can travel on Instagram.
"""


def _news_payload(df: pd.DataFrame, max_rows: int = 12) -> str:
    selected = df.head(max_rows).fillna("")
    return selected.to_json(orient="records", force_ascii=False, indent=2)


def _user_prompt(news_json: str, attempt: int = 1, previous_error: Optional[Exception] = None) -> str:
    retry_note = ""
    if previous_error is not None:
        retry_note = f"""
Previous attempt failed quality control:
{previous_error}

Regenerate with a sharper Instagram angle. Do not repeat the failed framing.
"""
    return f"""
Use this last-24h D2C news database:

{news_json}

{retry_note}

Create one high-performance Instagram carousel post for @D2CGrowthCommunity.

Critical direction:
- Pick the sharpest 1-3 news rows and make the post about those actual stories.
- Choose rows using this priority order:
  1. Biggest D2C/ecommerce announcement by money, scale, acquisition, launch, platform shift, or founder relevance.
  2. Smaller or emerging D2C brands making a move that feels bigger than their current size.
  3. Founder/podcast quotes only when the quote reveals a non-obvious operating lesson.
- Slide 1 must mention the core company, category, or move when it improves curiosity.
- Slide 2 must include real news facts from the Excel, not topic labels.
- Slide 3 must decode the hidden business signal behind those facts.
- Slide 4 must give page-voice operator actions that are specific enough to save.
- Every slide body should be punchy: 1-4 short lines, not paragraphs.
- If a number exists in the news row, use it. If no number exists, do not invent one.
- Do not write "D2C Funding", "Sector Diagnostic", "Merger and Acquisition", "New Brand Launch", or "Founder Quotes" as the core content unless quoting the category is unavoidable.
- Do not write in first person. No "I", "my", or "we" except the CTA handle context if needed.
- Viral potential must be 8, 9, or 10. Anything below 8 is invalid.
- This is generation attempt {attempt}. Be more selective and more viral than a normal business summary.

Required JSON schema:
{{
  "theme": "short click-worthy strategic theme based on the actual news",
  "carousel": [
    {{"slide": 1, "title": "HOOK", "body": "clickbaity but truthful pattern interrupt anchored in actual news"}},
    {{"slide": 2, "title": "THE NEWS", "body": "2-3 exact news facts from the selected rows"}},
    {{"slide": 3, "title": "THE REAL SIGNAL", "body": "what most people missed and why founders should care"}},
    {{"slide": 4, "title": "BRAND PLAYBOOK", "body": "specific tactical advice in page voice, not personal voice"}},
    {{"slide": 5, "title": "SAVE THIS", "body": "memorable takeaway + CTA: Follow @D2CGrowthCommunity for daily D2C insights"}}
  ],
  "caption": "Instagram caption with a strong opening hook, actual news context, 3-5 actionable insights, question, and CTA",
  "hashtags": ["#D2C", "#Ecommerce", "#Startups", "#Growth", "#Marketing", "#Founders"],
  "growth_suggestions": {{
    "alternative_hooks": ["3 sharper A/B hooks based on the actual story, not generic category hooks"],
    "best_posting_time_ist": "specific India-audience posting time",
    "suggested_reel_angle": "how to convert this into a reel",
    "engagement_question": "comment-driving question",
    "viral_potential_score": 8,
    "viral_potential_reasoning": "why this can get saves/shares/comments on Instagram; mention the viral levers used"
  }},
  "source_headlines": ["exact headlines used"]
}}

Bad output examples to avoid:
- "Is your D2C strategy future-proof?"
- "Navigating D2C dynamics in India"
- "Quick commerce is the next big battleground"
- "Invest in logistics tech"
- "If I were building this category today..."
- "My take:"

Good output style:
- "Flipkart is quietly separating quick commerce from ecommerce."
- "Amazon's Rs 2,800 Cr move is not about speed. It is about habit ownership."
- "The brand that wins quick commerce will not be the fastest. It will be the one that knows which SKUs deserve speed."
- "A smaller D2C brand just made a move bigger brands should study."
- "This is the kind of announcement that changes a category before everyone notices."

Make every line feel Instagram-native, news-led, and swipe-worthy for @D2CGrowthCommunity.
"""


class GrowthContentStrategyAgent:
    def __init__(self) -> None:
        self.llm = get_llm_client()

    def generate(self, excel_path: Path, max_attempts: int = 3) -> ContentOutput:
        df = read_news_excel(excel_path)
        if df.empty:
            raise ValueError("News Excel has no rows. Agent 2 needs at least one relevant news item.")

        last_error: Optional[Exception] = None
        for attempt in range(1, max_attempts + 1):
            response = self.llm.generate_json(
                SYSTEM_PROMPT,
                _user_prompt(_news_payload(df), attempt=attempt, previous_error=last_error),
            )
            try:
                content = ContentOutput.model_validate(response)
                self._validate_content_quality(content)
                return content
            except (ValidationError, ValueError) as exc:
                last_error = exc
        raise ValueError(f"Agent 2 could not generate an Instagram-viral post after {max_attempts} attempts: {last_error}")

    def _validate_content_quality(self, content: ContentOutput) -> None:
        combined = " ".join(
            [content.theme, content.caption]
            + [slide.title for slide in content.carousel]
            + [slide.body for slide in content.carousel]
            + content.growth_suggestions.alternative_hooks
        ).lower()
        matches = [phrase for phrase in BANNED_GENERIC_PHRASES if phrase in combined]
        if matches:
            raise ValueError(
                "Generated content was too generic. Re-run Agent 2. "
                f"Rejected phrases: {', '.join(matches)}"
            )
        first_person_terms = [" i ", " i'm ", " i've ", " my ", " mine "]
        padded = f" {combined} "
        if any(term in padded for term in first_person_terms):
            raise ValueError("Generated content used personal-profile language. Re-run Agent 2.")
        viral_score = content.growth_suggestions.viral_potential_score
        if viral_score < settings.min_viral_potential_score:
            raise ValueError(
                "Generated content did not meet the viral potential threshold. "
                f"Score: {viral_score}/10. Required: {settings.min_viral_potential_score}/10."
            )

    def export(self, content: ContentOutput, output_dir: Path | None = None) -> dict[str, Path]:
        output_dir = ensure_dir(output_dir or settings.content_dir)
        date_prefix = now_ist().strftime("%Y_%m_%d")
        base_name = f"{date_prefix}_{slugify(content.theme)}"

        json_path = output_dir / f"{base_name}.json"
        markdown_path = output_dir / f"{base_name}.md"
        payload = content.model_dump()
        write_json(json_path, payload)
        write_markdown(markdown_path, f"D2C Growth Intelligence - {content.theme}", payload)
        return {"json": json_path, "markdown": markdown_path}

    def run(self, excel_path: Path) -> dict[str, Path]:
        content = self.generate(excel_path)
        return self.export(content)


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate Instagram carousel and growth suggestions from D2C news Excel.")
    parser.add_argument("excel_path", type=Path)
    args = parser.parse_args()

    paths = GrowthContentStrategyAgent().run(args.excel_path)
    print(f"Content JSON created: {paths['json']}")
    print(f"Content Markdown created: {paths['markdown']}")


if __name__ == "__main__":
    main()
