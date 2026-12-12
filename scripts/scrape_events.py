#!/usr/bin/env python3
"""Retrieve upcoming event facts from GLORY's authorized public pages."""
from __future__ import annotations

import json
import re
import sys
import unicodedata
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "docs" / "events.json"
EVENTS_URL = "https://glorykickboxing.com/en/events"
TICKETS_URL = "https://glorykickboxing.com/tickets"
HEADERS = {"User-Agent": "GLORY-Kickboxing-Calendar/1.0 (authorized event schedule retrieval)"}
DATE_RE = re.compile(
    r"(?P<date>(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+\d{1,2},\s+\d{4})"
    r"(?:\s+(?P<time>(?:[01]\d|2[0-3]):[0-5]\d)\s+GMT)?",
    re.I,
)


def fetch(url: str) -> BeautifulSoup:
    response = requests.get(url, headers=HEADERS, timeout=30)
    response.raise_for_status()
    return BeautifulSoup(response.text, "html.parser")


def slug(value: str) -> str:
    value = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")


def parse_page(soup: BeautifulSoup, source_url: str) -> list[dict]:
    found = {}
    for heading in soup.find_all("h2"):
        name = heading.get_text(" ", strip=True)
        if not name or name.lower() in {"events", "past events", "tickets"}:
            continue

        card = None
        for parent in heading.parents:
            if parent.name in {"body", "html"}:
                break
            if len(parent.find_all("h2")) == 1 and DATE_RE.search(parent.get_text(" ", strip=True)):
                card = parent
                break
        if card is None:
            continue

        text = card.get_text(" ", strip=True)
        match = DATE_RE.search(text)
        if not match:
            continue
        event_day = datetime.strptime(match.group("date"), "%b %d, %Y").date()
        if event_day < date.today():
            continue

        venue = text[match.end():].split(name, 1)[0]
        venue = re.split(r"\b(?:Tickets|Ticket resale|Watch|Fight Card)\b", venue, maxsplit=1, flags=re.I)[0]
        venue = re.sub(r"\s+", " ", venue).strip(" ·|")
        if not venue or len(name) > 140:
            continue

        link = heading.find_parent("a") or heading.find("a")
        event_url = source_url
        if link and link.get("href"):
            candidate = urljoin(source_url, link["href"])
            parsed = urlparse(candidate)
            if parsed.scheme in {"http", "https"} and parsed.netloc == "glorykickboxing.com":
                event_url = candidate

        item = {
            "id": f"glory-{event_day.isoformat()}-{slug(name)}",
            "name": name,
            "date": event_day.isoformat(),
            "start": match.group("time"),
            "timezone": "UTC" if match.group("time") else None,
            "venue": venue,
            "city": "",
            "country": "",
            "url": event_url,
            "description": "Event information retrieved from GLORY's official website.",
            "source": source_url,
        }
        key = (item["date"], slug(name))
        previous = found.get(key)
        if previous is None or item["start"]:
            found[key] = item
    return list(found.values())


def scrape() -> list[dict]:
    events = parse_page(fetch(EVENTS_URL), EVENTS_URL)
    tickets = parse_page(fetch(TICKETS_URL), TICKETS_URL)
    ticket_index = {(e["date"], slug(e["name"])): e for e in tickets}

    for event in events:
        ticket = ticket_index.get((event["date"], slug(event["name"])))
        if ticket and ticket.get("start"):
            # GLORY explicitly labels ticket-page times as GMT. UTC represents
            # the same instant and lets calendar apps render subscriber-local time.
            event["start"] = ticket["start"]
            event["timezone"] = "UTC"

    if not events:
        raise RuntimeError("No upcoming events were parsed; keeping the last known data.")
    return sorted(events, key=lambda e: (e["date"], e["name"].casefold()))


def main() -> None:
    events = scrape()
    payload = {
        "schema_version": 1,
        "source": "GLORY official events and tickets pages (authorized scraping)",
        "events": events,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
    }
    DATA_PATH.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Retrieved {len(events)} upcoming GLORY events.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"GLORY retrieval failed: {exc}", file=sys.stderr)
        raise
