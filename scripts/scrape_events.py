#!/usr/bin/env python3
"""Retrieve upcoming GLORY event listings from the authorized Watch page."""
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
SOURCE_URL = "https://glorykickboxing.com/watch"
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
    words = name.split()
    if len(words) >= 2 and len(words) % 2 == 0:
        midpoint = len(words) // 2
        if [w.casefold() for w in words[:midpoint]] == [w.casefold() for w in words[midpoint:]]:
            name = " ".join(words[:midpoint])
    return name


def event_card_for(heading: Tag) -> tuple[Tag, re.Match] | None:
    """Find a local card where a date/venue precedes its first event heading.

    Requiring the date to precede the heading prevents page sections such as
    the Newsletter from borrowing a date from a later event listing. Requiring
    the heading to be the first h2 after that date prevents fighter/content
    headings inside a card from becoming separate calendar events.
    """
    for parent in heading.parents:
        if not isinstance(parent, Tag) or parent.name in {"body", "html"}:
            break
        text = re.sub(r"\s+", " ", parent.get_text(" ", strip=True))
        match = DATE_RE.search(text)
        if not match:
            continue

        heading_text = clean_heading(heading)
        heading_position = text.casefold().find(heading_text.casefold(), match.end())
        if heading_position < 0 or heading_position - match.end() > 180:
            continue

        first_heading = None
        for candidate in parent.find_all("h2"):
            candidate_name = clean_heading(candidate)
            candidate_position = text.casefold().find(candidate_name.casefold(), match.end())
            if candidate_position >= 0:
                first_heading = candidate
                break

        if first_heading is heading:
            return parent, match
    return None


def event_details_url(heading: Tag, source_url: str) -> str | None:
    """Return the event-specific link from the nearest button-wrapper."""
    for parent in heading.parents:
        if not isinstance(parent, Tag) or parent.name in {"body", "html"}:
            break
        wrappers = parent.select(".button-wrapper")
        for wrapper in wrappers:
            for link in wrapper.find_all("a", href=True):
                candidate = urljoin(source_url, link["href"])
                parsed = urlparse(candidate)
                if (
                    parsed.scheme in {"http", "https"}
                    and parsed.netloc == "glorykickboxing.com"
                    and candidate.rstrip("/") != source_url.rstrip("/")
                ):
                    return candidate
        # Do not climb into a container that holds multiple event headings:
        # that could associate this event with a neighbouring event's button.
        if len(parent.find_all("h2")) > 1:
            break
    return None


def event_image_url(heading: Tag, card: Tag, source_url: str) -> str | None:
    """Extract the event artwork, preferring an image inside the heading block."""
    heading_block = heading.find_parent(
        class_=lambda value: value and "heading" in value.split()
    )
    candidates = []
    if heading_block:
        candidates.extend(heading_block.select("img"))
    candidates.extend(card.select(".heading img, img"))
    seen = set()
    for image in candidates:
        if id(image) in seen:
            continue
        seen.add(id(image))
        raw = (
            image.get("src")
            or image.get("data-src")
            or image.get("data-lazy-src")
            or image.get("data-original")
        )
        if not raw and image.get("srcset"):
            raw = str(image["srcset"]).split(",")[0].strip().split(" ")[0]
        if not raw:
            continue
        candidate = urljoin(source_url, str(raw))
        parsed = urlparse(candidate)
        if (
            parsed.scheme in {"http", "https"}
            and parsed.hostname in {"glory.pinkyellow.network", "glorykickboxing.com"}
        ):
            return candidate
    return None


def parse_page(soup: BeautifulSoup, source_url: str) -> list[dict]:
    found: dict[tuple[str, str], dict] = {}
    for heading in soup.find_all("h2"):
        name = clean_heading(heading)
        if not name or name.casefold() in {"events", "past events", "tickets", "newsletter"}:
            continue

        result = event_card_for(heading)
        if result is None:
            continue
        card, match = result

        text = re.sub(r"\s+", " ", card.get_text(" ", strip=True))
        try:
            event_day = datetime.strptime(match.group("date"), "%b %d, %Y").date()
        except ValueError:
            continue
        if event_day < date.today():
            continue

        heading_position = text.casefold().find(name.casefold(), match.end())
        if heading_position < 0:
            continue
        venue = text[match.end():heading_position]
        venue = re.split(
            r"\b(?:Tickets|Ticket resale|Watch|Fight Card|Coming Soon)\b",
            venue, maxsplit=1, flags=re.I
        )[0]
        venue = re.sub(r"\s+", " ", venue).strip(" ·|")
        if not venue or len(name) > 140:
            continue

        event_url = event_details_url(heading, source_url)
        if not event_url:
            raise RuntimeError(
                f"Could not find an event-specific link in the button-wrapper for: {name}"
            )

        image_url = event_image_url(heading, card, source_url)
        event_slug = urlparse(event_url).path.rstrip("/").split("/")[-1]
        event_title = re.sub(r"[-_]+", " ", event_slug).upper()
        item = {
            "id": f"glory-{event_day.isoformat()}-{slug(name)}",
            "event_title": event_title,
            "name": name,
            "date": event_day.isoformat(),
            "start": match.group("time"),
            "timezone": "UTC" if match.group("time") else None,
            "venue": venue,
            "city": "",
            "country": "",
            "url": event_url,
            "image": image_url,
            "description": "Event information retrieved from GLORY's official Watch page.",
            "source": source_url,
        }
        key = (item["date"], slug(name))
        previous = found.get(key)
        if previous is None or (not previous.get("start") and item.get("start")):
            found[key] = item

    return list(found.values())



def _rank_from_text(value: str) -> str | None:
    """Normalize GLORY's fighter ranking labels for calendar descriptions."""
    match = re.search(
        r"\\bChampion\\b|\\bRank\\s*#?\\s*\\d+\\b|\\bRank\\s*-\\b|(?<!\\w)#\\d+",
        value,
        re.I,
    )
    if not match:
        return None
    label = re.sub(r"^Rank\\s*", "", match.group(0), flags=re.I).strip()
    return label or "-"


def _fighter_rank(heading: Tag) -> str | None:
    """Find the ranking label inside the smallest single-fighter container."""
    for parent in heading.parents:
        if not isinstance(parent, Tag) or parent.name in {"body", "html"}:
            break
        if len(parent.find_all("h5")) != 1:
            continue
        rank = _rank_from_text(parent.get_text(" ", strip=True))
        if rank:
            return rank
    return None


def parse_fight_card(soup: BeautifulSoup) -> list[dict]:
    """Extract every bout from the event page, including both card sections."""
    fights: list[dict] = []
    seen: set[tuple[str, str, str]] = set()
    headings = soup.find_all("h4")

    for index, heading in enumerate(headings):
        title = re.sub(r"\\s+", " ", heading.get_text(" ", strip=True)).strip()
        if not title:
            continue

        fighter_headings: list[Tag] = []
        segment_text: list[str] = []
        for node in heading.next_elements:
            if isinstance(node, Tag) and node.name == "h4":
                break
            if isinstance(node, Tag) and node.name == "h5":
                fighter_headings.append(node)
            if isinstance(node, str) and node.strip():
                segment_text.append(node.strip())

        fighters: list[Tag] = []
        fighter_names: set[str] = set()
        for fighter_heading in fighter_headings:
            fighter_name = re.sub(r"\\s+", " ", fighter_heading.get_text(" ", strip=True)).strip()
            if fighter_name and fighter_name.casefold() not in fighter_names:
                fighters.append(fighter_heading)
                fighter_names.add(fighter_name.casefold())
            if len(fighters) == 2:
                break
        if len(fighters) != 2:
            continue

        first = re.sub(r"\\s+", " ", fighters[0].get_text(" ", strip=True)).strip()
        second = re.sub(r"\\s+", " ", fighters[1].get_text(" ", strip=True)).strip()
        key = (title.casefold(), first.casefold(), second.casefold())
        if key in seen:
            continue
        seen.add(key)

        rank1 = _fighter_rank(fighters[0])
        rank2 = _fighter_rank(fighters[1])
        if not rank1 or not rank2:
            all_ranks = re.findall(
                r"\\bChampion\\b|\\bRank\\s*#?\\s*\\d+\\b|\\bRank\\s*-\\b|(?<!\\w)#\\d+",
                " ".join(segment_text),
                re.I,
            )
            normalized = [
                re.sub(r"^Rank\\s*", "", item, flags=re.I).strip() or "-"
                for item in all_ranks
            ]
            if not rank1 and normalized:
                rank1 = normalized[0]
            if not rank2 and len(normalized) > 1:
                rank2 = normalized[1]

        fights.append({
            "title": title,
            "fighter1": first,
            "fighter2": second,
            "rank1": rank1 or "-",
            "rank2": rank2 or "-",
        })

    return fights


def format_fight_card_description(fights: list[dict]) -> str:
    """Create a readable plain-text description supported by calendar apps."""
    sections = []
    for fight in fights:
        sections.append(
            f"{fight['title']}\\n"
            f"----------\\n"
            f"{fight['fighter1']} vs {fight['fighter2']}\\n"
            f"{fight.get('rank1') or '-'} | {fight.get('rank2') or '-'}"
        )
    return "\\n----------\\n".join(sections)

def scrape() -> list[dict]:
    soup = fetch(SOURCE_URL)
    events = parse_page(soup, SOURCE_URL)
    print(f"{SOURCE_URL}: {len(events)} upcoming GLORY event listings parsed")
    if not events:
        raise RuntimeError("No upcoming GLORY event listings were parsed; keeping last known data.")

    for event in events:
        detail_soup = fetch(event["url"])
        fights = parse_fight_card(detail_soup)
        event["fight_card"] = fights
        if fights:
            event["description"] = format_fight_card_description(fights)
        print(f"{event['event_title']}: extracted {len(fights)} bouts")

    return sorted(events, key=lambda event: (event["date"], event["name"].casefold()))


def main() -> None:
    events = scrape()
    payload = {
        "schema_version": 1,
        "source": "GLORY official Watch page (authorized scraping)",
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
