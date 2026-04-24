# D2C Growth Intelligence Engine

Automated two-agent system for growing `@D2CGrowthCommunity` with daily, Instagram-native D2C news carousels.

The system is optimized for:

- Biggest D2C and ecommerce announcements
- Smaller or emerging D2C brands making unusually big moves
- Funding, M&A, launches, category shifts, and founder/podcast moments
- Short, swipe-friendly Instagram carousel copy
- Page voice for `@D2CGrowthCommunity`, not LinkedIn or a personal founder profile
- Viral potential score of at least 8/10 before content is saved

## Agents

- `agent_1.py`: D2C News Intelligence Agent. Collects last-24h D2C/ecommerce news from RSS feeds, filters, deduplicates, and exports Excel.
- `agent_2.py`: Instagram Growth & Content Strategy Agent. Turns the Excel into a 5-slide Instagram carousel, caption, hashtags, and growth suggestions.
- `scheduler.py`: Runs the full pipeline daily at `09:00` IST.

## News Topics

Agent 1 scores and classifies news into these strategic buckets:

- D2C Funding
- D2C Sector Diagnostic
- Merger and Acquisition
- New Brand Launch
- Founder Quotes and Podcast Highlights

Customize the buckets with `NEWS_TOPICS` in `.env` as a comma-separated list.

## Setup

Python 3.10+ is recommended for production.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Add either `OPENAI_API_KEY` or `GEMINI_API_KEY` to `.env`, and set `LLM_PROVIDER`.

Agent 2 rejects posts below `MIN_VIRAL_POTENTIAL_SCORE=8`. You can adjust this in `.env`.

## Run Once

```bash
python run_daily.py
```

Or run agents separately:

```bash
python agent_1.py --lookback-hours 24
python agent_2.py outputs/news/d2c_news_YYYY_MM_DD.xlsx
```

## Run Dashboard

```bash
python dashboard.py
```

Then open `http://127.0.0.1:8000` in your browser. Keep the terminal window open while using the dashboard.

## Share With A Colleague

For a quick same-day share from your Mac, use a tunnel such as ngrok or Cloudflare Tunnel to expose `http://127.0.0.1:8000`. Keep your laptop and terminal running while your colleague uses it.

For a proper hosted dashboard, deploy this repo as a Python web service on a host such as Render, Railway, Fly.io, or a small VPS.

Required production settings:

```bash
LLM_PROVIDER=openai
OPENAI_API_KEY=your_key_here
DASHBOARD_USERNAME=choose_a_username
DASHBOARD_PASSWORD=choose_a_strong_password
HOSTED_MODE=1
ENABLE_OPEN_EXCEL=0
```

Use this start command if the host asks for one:

```bash
python dashboard.py --host 0.0.0.0 --no-browser
```

Most platforms provide `PORT` automatically. The dashboard reads it automatically.

Important: hosted mode disables `Open Excel`, because that would open the file on the server. Your colleague should use `Download Latest Excel` instead.

If you want files to survive app restarts, enable persistent storage on your hosting platform and point `OUTPUT_DIR` to that mounted folder.

## Schedule Daily

```bash
python scheduler.py
```

The scheduler runs every day at `09:00` IST by default. Change `SCHEDULE_TIME_IST` in `.env` if needed.

## Outputs

- `outputs/news/*.xlsx`: News database with `Date | Headline | Category | Company | Summary | Source | Link | Key Insight`
- `outputs/content/*.json`: Structured content output
- `outputs/content/*.md`: Ready-to-review Instagram carousel and caption

## Notes

RSS feeds can be customized with `NEWS_RSS_FEEDS` as a comma-separated list. For production, run `scheduler.py` under a process manager such as `systemd`, Docker, or a managed worker.
