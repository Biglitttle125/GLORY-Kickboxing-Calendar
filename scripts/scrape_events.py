#!/usr/bin/env python3
"""Retrieve upcoming event facts from GLORY's authorized public pages.

The parser deliberately uses event headings plus nearby date/venue text instead
of assuming a particular card wrapper or a fixed number of headings per card.
"""
from __future__ import annotations

import json
import re
import sys
import unicodedata
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup, Tag

ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "docs" / "events.json"
SOURCES = (
    "https://glorykickboxing.com/en/events",
    "https://glorykickboxing.com/watch",
    "https://glorykickboxing.com/tickets",
)
HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; GLORY-Kickboxing-Calendar/1.0; authorized event schedule retrieval)"
}
DATE_RE = re.compile(
    r"(?P<date>(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+\d{1,2},\s+\d{4})"
    r"(?:\s+(?P<time>(?:[01]\d|2[0-3]):[0-5]\d)\s+GMT)?",
    re.I,
)


def fetch(url: str) -> BeautifulSoup:
    response = requests.get(url, headers=HEADERS, timeout=40)
    response.raise_for_status()
    return BeautifulSoup(response.text, "html.parser")


def slug(value: str) -> str:
    value = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")


def clean_heading(heading: Tag) -> str:
    name = re.sub(r"\s+", " ", heading.get_text(" ", strip=True)).strip()
    # Some GLORY card layouts repeat the accessible title inside the same h2.
    words = name.split()
    if len(words) >= 2 and len(words) % 2 == 0:
        midpoint = len(words) // 2
        if [w.casefold() for w in words[:midpoint]] == [w.casefold() for w in words[midpoint:]]:
            name = " ".join(words[:midpoint])
    return name


def event_card_for(heading: Tag) -> Tag | None:
    # Pick the nearest ancestor containing a date, not a wrapper selected by
    # brittle assumptions such as "exactly one h2 in this element".
    for parent in heading.parents:
        if not isinstance(parent, Tag) or parent.name in {"body", "html"}:
            break
        text = parent.get_text(" ", strip=True)
        if DATE_RE.search(text):
            return parent
    return None


def parse_page(soup: BeautifulSoup, source_url: str) -> list[dict]:
    found: dict[tuple[str, str], dict] = {}
    for heading in soup.find_all(["h2", "h3"]):
        name = clean_heading(heading)
        if not name or name.casefold() in {"events", "past events", "tickets"}:
            continue

        card = event_card_for(heading)
        if card is None:
            continue

        text = re.sub(r"\s+", " ", card.get_text(" ", strip=True))
        match = DATE_RE.search(text)
        if not match:
            continue

        try:
            event_day = datetime.strptime(match.group("date"), "%b %d, %Y").date()
        except ValueError:
            continue
        if event_day < date.today():
            continue

        # Venue is the text between the date/time and this event's heading.
        heading_position = text.casefold().find(name.casefold(), match.end())
        if heading_position < 0:
            # Some pages render a title with accessibility text variations.
            heading_position = match.end()
        venue = text[match.end():heading_position]
        venue = re.split(r"\b(?:Tickets|Ticket resale|Watch|Fight Card|Coming Soon)\b",
                         venue, maxsplit=1, flags=re.I)[0]
        venue = re.sub(r"\s+", " ", venue).strip(" ·|")
        if not venue or len(name) > 140:
            continue

        event_url = source_url
        for link in [heading, *heading.find_all("a"), *card.find_all("a")]:
            href = link.get("href") if isinstance(link, Tag) else None
            if not href:
                continue
            candidate = urljoin(source_url, href)
            parsed = urlparse(candidate)
            if parsed.scheme in {"http", "https"} and parsed.netloc == "glorykickboxing.com":
                # Prefer a specific event detail link over a generic source page.
                if candidate.rstrip("/") != source_url.rstrip("/"):
                    event_url = candidate
                    break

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
        if previous is None or (not previous.get("start") and item.get("start")):
            found[key] = item

    return list(found.values())


def scrape() -> list[dict]:
    merged: dict[tuple[str, str], dict] = {}
    diagnostics = []
    errors = []

    for source_url in SOURCES:
        try:
            soup = fetch(source_url)
            parsed = parse_page(soup, source_url)
            diagnostics.append(f"{source_url}: {len(parsed)} upcoming event cards parsed")
            for event in parsed:
                key = (event["date"], slug(event["name"]))
                current = merged.get(key)
                if current is None:
                    merged[key] = event
                else:
                    # Prefer the richer listing (start time and specific event URL).
                    for field in ("start", "timezone"):
                        if event.get(field):
                            current[field] = event[field]
                    if event.get("venue"):
                        current["venue"] = event["venue"]
                    if event.get("url") and event["url"] != source_url:
                        current["url"] = event["url"]
        except Exception as exc:
            errors.append(f"{source_url}: {type(exc).__name__}: {exc}")
            diagnostics.append(f"{source_url}: FAILED ({type(exc).__name__}: {exc})")

    for line in diagnostics:
        print(line)

    if not merged:
        details = "; ".join(errors) if errors else "pages returned no recognizable upcoming event cards"
        raise RuntimeError(f"No upcoming events were parsed; keeping last known data. Details: {details}")

    return sorted(merged.values(), key=lambda event: (event["date"], event["name"].casefold()))


def main() -> None:
    events = scrape()
    payload = {
        "schema_version": 1,
        "source": "GLORY official events, watch and tickets pages (authorized scraping)",
        "events": events,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
    }
    DATA_PATH.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Retrieved {len(events)} unique upcoming GLORY events.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"GLORY retrieval failed: {exc}", file=sys.stderr)
        raise
