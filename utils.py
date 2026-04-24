from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd


IST = ZoneInfo("Asia/Kolkata")


def now_ist() -> datetime:
    return datetime.now(tz=IST)


def slugify(value: str, max_length: int = 80) -> str:
    value = value.lower().strip()
    value = re.sub(r"[^a-z0-9]+", "-", value)
    value = re.sub(r"-+", "-", value).strip("-")
    return value[:max_length].strip("-") or "daily-output"


def stable_hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:16]


def normalize_headline(value: str) -> str:
    value = value.lower()
    value = re.sub(r"https?://\S+", "", value)
    value = re.sub(r"[^a-z0-9 ]+", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def ensure_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def write_json(path: Path, payload: dict) -> None:
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def write_markdown(path: Path, title: str, payload: dict) -> None:
    lines = [f"# {title}", ""]
    for slide in payload.get("carousel", []):
        lines.extend([f"## Slide {slide['slide']}: {slide['title']}", slide["body"], ""])
    lines.extend(["## Caption", payload.get("caption", ""), ""])
    suggestions = payload.get("growth_suggestions", {})
    lines.extend(
        [
            "## Growth Suggestions",
            f"- Alternative hooks: {' | '.join(suggestions.get('alternative_hooks', []))}",
            f"- Best posting time IST: {suggestions.get('best_posting_time_ist', '')}",
            f"- Reel angle: {suggestions.get('suggested_reel_angle', '')}",
            f"- Engagement question: {suggestions.get('engagement_question', '')}",
            f"- Viral potential: {suggestions.get('viral_potential_score', '')}/10",
            f"- Reasoning: {suggestions.get('viral_potential_reasoning', '')}",
            "",
        ]
    )
    path.write_text("\n".join(lines), encoding="utf-8")


def read_news_excel(path: Path) -> pd.DataFrame:
    required = ["Date", "Headline", "Category", "Company", "Summary", "Source", "Link", "Key Insight"]
    df = pd.read_excel(path)
    missing = [column for column in required if column not in df.columns]
    if missing:
        raise ValueError(f"News Excel is missing columns: {', '.join(missing)}")
    return df[required]
