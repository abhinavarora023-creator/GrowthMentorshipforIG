from __future__ import annotations

import argparse
import base64
import html
import json
import os
import subprocess
import threading
import traceback
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

import pandas as pd

from agent_1 import D2CNewsIntelligenceAgent
from agent_2 import GrowthContentStrategyAgent
from scheduler import daily_pipeline
from config import settings


BASE_DIR = Path(__file__).resolve().parent
OUTPUTS_DIR = BASE_DIR / settings.output_dir
NEWS_DIR = OUTPUTS_DIR / "news"
CONTENT_DIR = OUTPUTS_DIR / "content"
HOSTED_MODE = os.getenv("HOSTED_MODE", "").lower() in {"1", "true", "yes"} or bool(os.getenv("PORT"))
OPEN_EXCEL_ENABLED = (
    not HOSTED_MODE
    and os.getenv("ENABLE_OPEN_EXCEL", "1").lower() not in {"0", "false", "no"}
)
DASHBOARD_USERNAME = os.getenv("DASHBOARD_USERNAME", "")
DASHBOARD_PASSWORD = os.getenv("DASHBOARD_PASSWORD", "")

TASK_LOCK = threading.Lock()
TASK_STATE: dict[str, Any] = {
    "running": False,
    "name": "",
    "status": "Idle",
    "error": "",
    "result": "",
}


def _latest_file(directory: Path, suffix: str) -> Path | None:
    if not directory.exists():
        return None
    files = sorted(directory.glob(f"*{suffix}"), key=lambda path: path.stat().st_mtime, reverse=True)
    return files[0] if files else None


def _list_files(directory: Path, suffixes: tuple[str, ...]) -> list[Path]:
    if not directory.exists():
        return []
    files = [path for path in directory.iterdir() if path.is_file() and path.suffix in suffixes]
    return sorted(files, key=lambda path: path.stat().st_mtime, reverse=True)


def _safe_output_path(kind: str, filename: str) -> Path:
    root = NEWS_DIR if kind == "news" else CONTENT_DIR
    path = (root / filename).resolve()
    if root.resolve() not in path.parents or not path.exists():
        raise FileNotFoundError(filename)
    return path


def _set_task(**updates: Any) -> None:
    with TASK_LOCK:
        TASK_STATE.update(updates)


def _run_background(name: str, target: Any) -> bool:
    with TASK_LOCK:
        if TASK_STATE["running"]:
            return False
        TASK_STATE.update({"running": True, "name": name, "status": f"Running {name}...", "error": "", "result": ""})

    def _runner() -> None:
        try:
            result = target()
            _set_task(running=False, status=f"{name} completed", result=str(result), error="")
        except Exception as exc:
            _set_task(
                running=False,
                status=f"{name} failed",
                error=f"{exc}\n\n{traceback.format_exc()}",
                result="",
            )

    threading.Thread(target=_runner, daemon=True).start()
    return True


def _run_news() -> str:
    path = D2CNewsIntelligenceAgent().run(lookback_hours=24)
    return f"News Excel created: {path}"


def _run_content() -> str:
    latest_excel = _latest_file(NEWS_DIR, ".xlsx")
    if not latest_excel:
        raise ValueError("No news Excel found. Run Agent 1 first.")
    paths = GrowthContentStrategyAgent().run(latest_excel)
    return f"Content created: {paths['markdown']} and {paths['json']}"


def _run_full_pipeline() -> str:
    daily_pipeline()
    return "Full daily pipeline completed"


def _excel_preview() -> str:
    latest_excel = _latest_file(NEWS_DIR, ".xlsx")
    if not latest_excel:
        return "<p class='muted'>No Excel file yet. Run Agent 1 first.</p>"
    df = pd.read_excel(latest_excel).fillna("")
    if df.empty:
        return "<p class='muted'>Latest Excel exists, but has no rows.</p>"
    return df.head(25).to_html(index=False, classes="data-table", escape=True)


def _content_preview() -> str:
    latest_md = _latest_file(CONTENT_DIR, ".md")
    if not latest_md:
        return "<p class='muted'>No content file yet. Run Agent 2 after Agent 1.</p>"
    text = latest_md.read_text(encoding="utf-8")
    return f"<pre>{html.escape(text)}</pre>"


def _status_json() -> bytes:
    with TASK_LOCK:
        payload = dict(TASK_STATE)
    payload["latest_excel"] = str(_latest_file(NEWS_DIR, ".xlsx") or "")
    payload["latest_content"] = str(_latest_file(CONTENT_DIR, ".md") or "")
    return json.dumps(payload).encode("utf-8")


def _render_dashboard() -> str:
    news_files = _list_files(NEWS_DIR, (".xlsx",))
    content_files = _list_files(CONTENT_DIR, (".md", ".json"))
    latest_excel = _latest_file(NEWS_DIR, ".xlsx")

    news_items = []
    for path in news_files:
        open_form = ""
        if OPEN_EXCEL_ENABLED:
            open_form = f"""
          <form method="post" action="/open-excel" class="inline-form">
            <input type="hidden" name="file" value="{html.escape(path.name)}">
            <button type="submit">Open Excel</button>
          </form>
            """
        news_items.append(
            f"""
        <li>
          <span>{html.escape(path.name)}</span>
          <a href="/download/news/{html.escape(path.name)}">Download</a>
          {open_form}
        </li>
        """
        )
    news_links = "\n".join(news_items) or "<li class='muted'>No Excel files yet</li>"

    content_links = "\n".join(
        f"""<li><span>{html.escape(path.name)}</span><a href="/download/content/{html.escape(path.name)}">Download</a></li>"""
        for path in content_files
    ) or "<li class='muted'>No content files yet</li>"

    excel_actions = ""
    if latest_excel:
        open_latest_form = ""
        if OPEN_EXCEL_ENABLED:
            open_latest_form = f"""
        <form method="post" action="/open-excel" class="inline-form">
          <input type="hidden" name="file" value="{html.escape(latest_excel.name)}">
          <button type="submit">Open Latest Excel</button>
        </form>
            """
        excel_actions = f"""
        {open_latest_form}
        <a class="button secondary" href="/download/news/{html.escape(latest_excel.name)}">Download Latest Excel</a>
        """

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>D2C Growth Intelligence Engine</title>
  <style>
    :root {{
      color-scheme: light;
      --ink: #17211b;
      --muted: #66736b;
      --line: #dce4de;
      --panel: #f7faf8;
      --accent: #146c43;
      --accent-dark: #0d4c2f;
      --warn: #9a3412;
      --error: #b42318;
      --white: #ffffff;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      background: #eef3ef;
      color: var(--ink);
    }}
    header {{
      background: var(--white);
      border-bottom: 1px solid var(--line);
      padding: 22px 28px;
      position: sticky;
      top: 0;
      z-index: 2;
    }}
    .header-inner {{
      max-width: 1240px;
      margin: 0 auto;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 20px;
    }}
    h1 {{ font-size: 22px; margin: 0; letter-spacing: 0; }}
    .subhead {{ margin: 6px 0 0; color: var(--muted); font-size: 14px; }}
    main {{
      max-width: 1240px;
      margin: 0 auto;
      padding: 24px 28px 48px;
    }}
    .grid {{
      display: grid;
      grid-template-columns: minmax(280px, 360px) 1fr;
      gap: 20px;
      align-items: start;
    }}
    section {{
      background: var(--white);
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 18px;
    }}
    h2 {{ font-size: 16px; margin: 0 0 14px; }}
    .stack {{ display: grid; gap: 12px; }}
    .button, button {{
      border: 0;
      border-radius: 6px;
      background: var(--accent);
      color: white;
      font-weight: 700;
      font-size: 14px;
      min-height: 42px;
      padding: 10px 14px;
      cursor: pointer;
      text-decoration: none;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 8px;
      white-space: nowrap;
    }}
    button:hover, .button:hover {{ background: var(--accent-dark); }}
    .secondary, .inline-form button {{
      background: #e8f1eb;
      color: var(--accent-dark);
      border: 1px solid #c9dbcf;
    }}
    .secondary:hover, .inline-form button:hover {{ background: #dcebe1; }}
    .status {{
      background: var(--panel);
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 12px;
      min-height: 86px;
      font-size: 14px;
      white-space: pre-wrap;
      overflow-wrap: anywhere;
    }}
    .error {{ color: var(--error); }}
    .muted {{ color: var(--muted); }}
    .tabs {{
      display: flex;
      gap: 8px;
      margin-bottom: 14px;
      flex-wrap: wrap;
    }}
    .tab {{
      background: #f1f5f2;
      color: var(--ink);
      border: 1px solid var(--line);
    }}
    .tab.active {{
      background: var(--ink);
      color: white;
      border-color: var(--ink);
    }}
    .panel {{ display: none; }}
    .panel.active {{ display: block; }}
    .table-wrap {{
      max-height: 560px;
      overflow: auto;
      border: 1px solid var(--line);
      border-radius: 8px;
    }}
    table.data-table {{
      width: 100%;
      border-collapse: collapse;
      min-width: 900px;
      font-size: 13px;
    }}
    table.data-table th, table.data-table td {{
      border-bottom: 1px solid var(--line);
      padding: 10px;
      vertical-align: top;
      text-align: left;
    }}
    table.data-table th {{
      position: sticky;
      top: 0;
      background: #f8fbf9;
      z-index: 1;
    }}
    pre {{
      margin: 0;
      background: #101815;
      color: #eff9f1;
      padding: 16px;
      border-radius: 8px;
      overflow: auto;
      max-height: 560px;
      white-space: pre-wrap;
    }}
    ul {{ list-style: none; padding: 0; margin: 0; display: grid; gap: 8px; }}
    li {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 10px;
      min-width: 0;
    }}
    li span {{
      min-width: 0;
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }}
    li a {{ color: var(--accent-dark); font-weight: 700; text-decoration: none; }}
    .inline-form {{ margin: 0; display: inline-flex; }}
    .actions-row {{ display: flex; gap: 10px; flex-wrap: wrap; margin-bottom: 14px; }}
    @media (max-width: 900px) {{
      .grid {{ grid-template-columns: 1fr; }}
      .header-inner {{ align-items: flex-start; flex-direction: column; }}
      li {{ align-items: flex-start; flex-direction: column; }}
    }}
  </style>
</head>
<body>
  <header>
    <div class="header-inner">
      <div>
        <h1>D2C Growth Intelligence Engine</h1>
        <p class="subhead">Run the agents, review news, and open outputs without memorizing terminal commands.</p>
      </div>
      <a class="button secondary" href="/">Refresh</a>
    </div>
  </header>
  <main>
    <div class="grid">
      <div class="stack">
        <section>
          <h2>Run Agents</h2>
          <div class="stack">
            <button data-action="/run-news">Run Agent 1: News Excel</button>
            <button data-action="/run-content">Run Agent 2: Carousel + Caption</button>
            <button data-action="/run-daily">Run Full Daily Pipeline</button>
            <div id="status" class="status">Idle</div>
          </div>
        </section>
        <section>
          <h2>Excel Files</h2>
          <div class="actions-row">{excel_actions}</div>
          <ul>{news_links}</ul>
        </section>
        <section>
          <h2>Content Files</h2>
          <ul>{content_links}</ul>
        </section>
      </div>
      <section>
        <div class="tabs">
          <button class="tab active" data-tab="excel">Excel Preview</button>
          <button class="tab" data-tab="content">Content Preview</button>
        </div>
        <div id="excel" class="panel active">
          <div class="table-wrap">{_excel_preview()}</div>
        </div>
        <div id="content" class="panel">{_content_preview()}</div>
      </section>
    </div>
  </main>
  <script>
    const statusBox = document.querySelector("#status");

    async function refreshStatus() {{
      const response = await fetch("/status");
      const data = await response.json();
      let text = data.status || "Idle";
      if (data.result) text += "\\n\\n" + data.result;
      if (data.error) text += "\\n\\n" + data.error;
      statusBox.textContent = text;
      statusBox.classList.toggle("error", Boolean(data.error));
      if (!data.running && window.lastRunning) window.location.reload();
      window.lastRunning = Boolean(data.running);
      document.querySelectorAll("[data-action]").forEach((button) => {{
        button.disabled = Boolean(data.running);
      }});
    }}

    document.querySelectorAll("[data-action]").forEach((button) => {{
      button.addEventListener("click", async () => {{
        const response = await fetch(button.dataset.action, {{ method: "POST" }});
        if (!response.ok) {{
          statusBox.textContent = await response.text();
          statusBox.classList.add("error");
          return;
        }}
        refreshStatus();
      }});
    }});

    document.querySelectorAll("[data-tab]").forEach((button) => {{
      button.addEventListener("click", () => {{
        document.querySelectorAll(".tab").forEach((tab) => tab.classList.remove("active"));
        document.querySelectorAll(".panel").forEach((panel) => panel.classList.remove("active"));
        button.classList.add("active");
        document.getElementById(button.dataset.tab).classList.add("active");
      }});
    }});

    refreshStatus();
    setInterval(refreshStatus, 2000);
  </script>
</body>
</html>"""


class DashboardHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        return

    def _authorized(self) -> bool:
        if not DASHBOARD_USERNAME or not DASHBOARD_PASSWORD:
            return True
        header = self.headers.get("Authorization", "")
        if not header.startswith("Basic "):
            return False
        try:
            decoded = base64.b64decode(header.removeprefix("Basic ")).decode("utf-8")
        except Exception:
            return False
        username, _, password = decoded.partition(":")
        return username == DASHBOARD_USERNAME and password == DASHBOARD_PASSWORD

    def _request_auth(self) -> None:
        body = b"Authentication required"
        self.send_response(HTTPStatus.UNAUTHORIZED)
        self.send_header("WWW-Authenticate", 'Basic realm="D2C Growth Dashboard"')
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send(self, body: bytes, status: int = 200, content_type: str = "text/html; charset=utf-8") -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _redirect(self, location: str = "/") -> None:
        self.send_response(HTTPStatus.SEE_OTHER)
        self.send_header("Location", location)
        self.end_headers()

    def do_GET(self) -> None:
        if not self._authorized():
            self._request_auth()
            return
        parsed = urlparse(self.path)
        path = parsed.path
        try:
            if path == "/":
                self._send(_render_dashboard().encode("utf-8"))
            elif path == "/status":
                self._send(_status_json(), content_type="application/json")
            elif path.startswith("/download/"):
                _, _, kind, filename = path.split("/", 3)
                file_path = _safe_output_path(kind, unquote(filename))
                content_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                if file_path.suffix == ".md":
                    content_type = "text/markdown; charset=utf-8"
                elif file_path.suffix == ".json":
                    content_type = "application/json"
                data = file_path.read_bytes()
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Disposition", f'attachment; filename="{file_path.name}"')
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            else:
                self._send(b"Not found", HTTPStatus.NOT_FOUND, "text/plain; charset=utf-8")
        except Exception as exc:
            self._send(str(exc).encode("utf-8"), HTTPStatus.INTERNAL_SERVER_ERROR, "text/plain; charset=utf-8")

    def do_POST(self) -> None:
        if not self._authorized():
            self._request_auth()
            return
        parsed = urlparse(self.path)
        path = parsed.path
        try:
            if path == "/run-news":
                started = _run_background("Agent 1", _run_news)
                self._send(b"Started" if started else b"Task already running", 200 if started else 409, "text/plain")
            elif path == "/run-content":
                started = _run_background("Agent 2", _run_content)
                self._send(b"Started" if started else b"Task already running", 200 if started else 409, "text/plain")
            elif path == "/run-daily":
                started = _run_background("Full pipeline", _run_full_pipeline)
                self._send(b"Started" if started else b"Task already running", 200 if started else 409, "text/plain")
            elif path == "/open-excel":
                if not OPEN_EXCEL_ENABLED:
                    self._send(b"Open Excel is only available in local mode. Use Download instead.", HTTPStatus.BAD_REQUEST, "text/plain; charset=utf-8")
                    return
                content_length = int(self.headers.get("Content-Length", "0"))
                raw_body = self.rfile.read(content_length).decode("utf-8")
                filename = parse_qs(raw_body).get("file", [""])[0]
                file_path = _safe_output_path("news", filename)
                subprocess.run(["open", str(file_path)], check=False)
                self._redirect("/")
            else:
                self._send(b"Not found", HTTPStatus.NOT_FOUND, "text/plain; charset=utf-8")
        except Exception as exc:
            self._send(str(exc).encode("utf-8"), HTTPStatus.INTERNAL_SERVER_ERROR, "text/plain; charset=utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Launch the D2C Growth Intelligence dashboard.")
    default_host = os.getenv("HOST", "0.0.0.0" if HOSTED_MODE else "127.0.0.1")
    default_port = int(os.getenv("PORT", "8000"))
    parser.add_argument("--host", default=default_host)
    parser.add_argument("--port", type=int, default=default_port)
    parser.add_argument("--no-browser", action="store_true", default=HOSTED_MODE)
    args = parser.parse_args()

    server = ThreadingHTTPServer((args.host, args.port), DashboardHandler)
    url = f"http://{args.host}:{args.port}"
    print(f"D2C Growth Intelligence dashboard running at {url}")
    print("Keep this terminal window open while using the dashboard.")
    if not args.no_browser:
        webbrowser.open(url)
    server.serve_forever()


if __name__ == "__main__":
    main()
