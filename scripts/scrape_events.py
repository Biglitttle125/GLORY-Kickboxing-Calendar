#!/usr/bin/env python3
"""Retrieve GLORY event listings from the official Events page."""
from __future__ import annotations

import json
import re
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup, Tag

ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "docs" / "events.json"
SOURCE_URL = "https://glorykickboxing.com/events"
WATCH_URL = "https://glorykickboxing.com/watch"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; GLORY-Kickboxing-Calendar/1.0; authorized event schedule retrieval)"
}
MONTH = r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
DATE_RE = re.compile(
    rf"(?P<date>{MONTH}\s+\d{{1,2}},?\s+\d{{4}})"
    rf"(?:\s+(?P<time>(?:[01]\d|2[0-3]):[0-5]\d)\s+GMT)?",
    re.I,
)


def fetch(url: str) -> BeautifulSoup:
    response = requests.get(url, headers=HEADERS, timeout=40)
    response.raise_for_status()
    return BeautifulSoup(response.text, "html.parser")


def fetch_rendered(url: str) -> BeautifulSoup:
    """Load the Events archive in a real browser because its listings are JS-rendered."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page(user_agent=HEADERS["User-Agent"], locale="en-US")
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(7000)
            return BeautifulSoup(page.content(), "html.parser")
        finally:
            browser.close()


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


def event_details_url(heading: Tag, source_url: str, card: Tag | None = None) -> str | None:
    """Return this listing's official event page link.

    Watch cards use a button-wrapper; the Events archive can use a direct card
    link instead. Prefer the explicit button, then inspect only this event's
    local card so a neighbouring event link cannot be selected.
    """
    scopes = [card] if card is not None else []
    if not scopes:
        for parent in heading.parents:
            if not isinstance(parent, Tag) or parent.name in {"body", "html"}:
                break
            scopes.append(parent)
            if len(parent.find_all("h2")) > 1:
                break

    for scope in scopes:
        links = list(scope.select(".button-wrapper a[href]"))
        links.extend(scope.find_all("a", href=True))
        for link in links:
            candidate = urljoin(source_url, str(link["href"]))
            parsed = urlparse(candidate)
            if (
                parsed.scheme in {"http", "https"}
                and parsed.hostname == "glorykickboxing.com"
                and parsed.path.rstrip("/") != urlparse(source_url).path.rstrip("/")
                and re.search(r"/events/[^/]+/?$", parsed.path, re.I)
            ):
                return candidate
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
    """Parse upcoming and past event cards from the official Events archive."""
    cards = soup.select(".event-card")
    if cards:
        found: dict[str, dict] = {}
        for card in cards:
            link = card.select_one("a.heading[href*='/events/']")
            info = link.select_one(".info") if link else None
            heading = card.find("h2")
            if not link or not info or not heading:
                continue

            info_text = re.sub(r"\\s+", " ", info.get_text(" ", strip=True))
            match = DATE_RE.search(info_text)
            if not match:
                continue
            try:
                event_day = datetime.strptime(match.group("date").replace(",", ""), "%b %d %Y").date()
            except ValueError:
                continue

            name = clean_heading(heading)
            if not name or len(name) > 140:
                continue
            event_url = urljoin(source_url, str(link["href"]))
            parsed_url = urlparse(event_url)
            if (
                parsed_url.scheme not in {"http", "https"}
                or parsed_url.hostname != "glorykickboxing.com"
                or not re.search(r"/events/[^/]+/?$", parsed_url.path, re.I)
            ):
                continue

            event_slug = parsed_url.path.rstrip("/").split("/")[-1]
            item = {
                "id": f"glory-{event_day.isoformat()}-{slug(name)}",
                "event_title": re.sub(r"[-_]+", " ", event_slug).upper(),
                "name": name,
                "date": event_day.isoformat(),
                "start": match.group("time"),
                "timezone": "UTC" if match.group("time") else None,
                "venue": info_text[match.end():].strip(" ·|"),
                "city": "",
                "country": "",
                "url": event_url,
                "image": event_image_url(link, card, source_url),
                "description": "Event information retrieved from GLORY's official Events page.",
                "source": source_url,
                "_use_first_bout_as_name": bool(card.select_one(".left-wrapper")),
            }
            found[event_url] = item
        if found:
            return list(found.values())

    # Compatibility fallback for the simpler Watch-style markup used in tests.
    found: dict[tuple[str, str], dict] = {}
    for heading in soup.find_all("h2"):
        name = clean_heading(heading)
        if not name or name.casefold() in {"events", "past events", "tickets", "newsletter"}:
            continue
        result = event_card_for(heading)
        if result is None:
            continue
        card, match = result
        text = re.sub(r"\\s+", " ", card.get_text(" ", strip=True))
        try:
            event_day = datetime.strptime(match.group("date").replace(",", ""), "%b %d %Y").date()
        except ValueError:
            continue
        heading_position = text.casefold().find(name.casefold(), match.end())
        if heading_position < 0:
            continue
        venue = re.split(r"\\b(?:Tickets|Ticket resale|Watch|Fight Card|Coming Soon)\\b", text[match.end():heading_position], maxsplit=1, flags=re.I)[0]
        venue = re.sub(r"\\s+", " ", venue).strip(" ·|")
        event_url = event_details_url(heading, source_url, card)
        if not venue or not event_url or len(name) > 140:
            continue
        event_slug = urlparse(event_url).path.rstrip("/").split("/")[-1]
        item = {
            "id": f"glory-{event_day.isoformat()}-{slug(name)}",
            "event_title": re.sub(r"[-_]+", " ", event_slug).upper(),
            "name": name,
            "date": event_day.isoformat(),
            "start": match.group("time"),
            "timezone": "UTC" if match.group("time") else None,
            "venue": venue,
            "city": "",
            "country": "",
            "url": event_url,
            "image": event_image_url(heading, card, source_url),
            "description": "Event information retrieved from GLORY's official Events page.",
            "source": source_url,
        }
        found[(item["date"], slug(name))] = item
    return list(found.values())


def enrich_events_from_watch(events: list[dict], watch_events: list[dict]) -> int:
    """Fill in event venue and scheduled start time from matching Watch listings."""
    def event_key(event: dict) -> str:
        parsed = urlparse(event.get("url", ""))
        return parsed.path.rstrip("/").casefold()

    watch_by_url = {
        event_key(event): event
        for event in watch_events
        if event_key(event)
    }
    enriched = 0
    for event in events:
        watch_event = watch_by_url.get(event_key(event))
        if not watch_event:
            continue

        changed = False
        if watch_event.get("venue"):
            event["venue"] = watch_event["venue"]
            changed = True
        if watch_event.get("start"):
            event["start"] = watch_event["start"]
            event["timezone"] = watch_event.get("timezone") or "UTC"
            changed = True
        if changed:
            enriched += 1
    return enriched

def _rank_from_text(value: str) -> str | None:
    """Normalize GLORY's fighter ranking labels for calendar descriptions."""
    match = re.search(
        r"\bChampion\b|\bRank\s*#?\s*\d+\b|\bRank\s*-\s*|(?<!\w)#\d+",
        value,
        re.I,
    )
    if not match:
        return None
    label = re.sub(r"^Rank\s*", "", match.group(0), flags=re.I).strip()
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
        title = re.sub(r"\s+", " ", heading.get_text(" ", strip=True)).strip()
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
            fighter_name = re.sub(r"\s+", " ", fighter_heading.get_text(" ", strip=True)).strip()
            if fighter_name and fighter_name.casefold() not in fighter_names:
                fighters.append(fighter_heading)
                fighter_names.add(fighter_name.casefold())
            if len(fighters) == 2:
                break
        if len(fighters) != 2:
            continue

        first = re.sub(r"\s+", " ", fighters[0].get_text(" ", strip=True)).strip()
        second = re.sub(r"\s+", " ", fighters[1].get_text(" ", strip=True)).strip()
        key = (title.casefold(), first.casefold(), second.casefold())
        if key in seen:
            continue
        seen.add(key)

        rank1 = _fighter_rank(fighters[0])
        rank2 = _fighter_rank(fighters[1])
        if not rank1 or not rank2:
            all_ranks = re.findall(
                r"\bChampion\b|\bRank\s*#?\s*\d+\b|\bRank\s*-\s*|(?<!\w)#\d+",
                " ".join(segment_text),
                re.I,
            )
            normalized = [
                re.sub(r"^Rank\s*", "", item, flags=re.I).strip() or "-"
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
            f"{fight['title']}\n"
            f"--------------------\n"
            f"• {fight['fighter1']} vs. {fight['fighter2']}\n"
            f"{fight.get('rank1') or '-'} | {fight.get('rank2') or '-'}"
        )
    return "\n\n".join(sections)


def fetch_optional(url: str) -> BeautifulSoup | None:
    """Fetch an optional official fight-card announcement, ignoring a 404."""
    response = requests.get(url, headers=HEADERS, timeout=15)
    if response.status_code == 404:
        return None
    response.raise_for_status()
    return BeautifulSoup(response.text, "html.parser")


def parse_superfight_series(soup: BeautifulSoup) -> list[dict]:
    """Read additional bouts listed under the official Superfight Series section."""
    lines = [re.sub(r"\s+", " ", line).strip() for line in soup.get_text("\n").splitlines()]
    card_starts = [
        i for i, line in enumerate(lines) if "FIGHT CARD" in line.upper()
    ]
    card_start = card_starts[-1] if card_starts else None
    if card_start is None:
        return []
    start = next(
        (
            i for i, line in enumerate(lines[card_start + 1:], card_start + 1)
            if "SUPERFIGHT SERIES" in line.upper()
        ),
        None,
    )
    if start is None:
        return []

    fights: list[dict] = []
    pending_title: str | None = None
    for line in lines[start + 1:]:
        if not line:
            continue
        matchup = re.split(r"\s+vs\.?\s+", line, maxsplit=1, flags=re.I)
        if len(matchup) == 2 and pending_title:
            fighter1 = re.sub(r"\s*\([^)]*\)", "", matchup[0]).strip(" .")
            fighter2 = re.sub(r"\s*\([^)]*\)", "", matchup[1]).strip(" .")
            if fighter1 and fighter2:
                fights.append({
                    "title": pending_title,
                    "fighter1": fighter1,
                    "fighter2": fighter2,
                    "rank1": "-",
                    "rank2": "-",
                })
            pending_title = None
        elif "vs" not in line.casefold():
            pending_title = line

    return fights


def fetch_additional_fights(event_url: str) -> list[dict]:
    """Find the event's official fight-card announcement and collect extra bouts."""
    event_slug = urlparse(event_url).path.rstrip("/").split("/")[-1]
    article_slug = event_slug if event_slug.startswith("glory-") else f"glory-{event_slug}"
    suffixes = ("fight-card-complete",)
    for suffix in suffixes:
        article_url = f"https://glorykickboxing.com/news/{article_slug}-{suffix}"
        article = fetch_optional(article_url)
        if article is not None:
            return parse_superfight_series(article)
    return []

def scrape() -> list[dict]:
    soup = fetch_rendered(SOURCE_URL)
    events = parse_page(soup, SOURCE_URL)
    print(f"{SOURCE_URL}: {len(events)} GLORY event listings parsed")
    if not events:
        raise RuntimeError("No GLORY event listings were parsed; keeping last known data.")

    # The Events archive is the complete source of event listings. The Watch
    # page is used only to enrich matching events with confirmed venue/start data.
    try:
        watch_soup = fetch_rendered(WATCH_URL)
        watch_events = parse_page(watch_soup, WATCH_URL)
        if not watch_events:
            headings = [(tag.name, clean_heading(tag)) for tag in watch_soup.find_all(["h1", "h2", "h3"])][:30]
            event_links = [
                (a.get("href"), a.get_text(" ", strip=True), a.parent.get_text(" ", strip=True)[:240])
                for a in watch_soup.select("a[href*='/events/']")[:20]
            ]
            print(f"Watch page headings: {headings}")
            print(f"Watch page event links: {event_links}")
            for heading in watch_soup.find_all("h2"):
                if "vs" in clean_heading(heading).casefold():
                    result = event_card_for(heading)
                    print(f"Watch parse candidate {clean_heading(heading)!r}: {result is not None}")
                    if result:
                        card, match = result
                        print(f"Watch candidate card: {card.name}.{card.get('class')} text={card.get_text(' ', strip=True)!r}")
                        print(f"Watch candidate URL: {event_details_url(heading, WATCH_URL, card)}")
            for heading in watch_soup.find_all("h2"):
                for parent in heading.parents:
                    if not isinstance(parent, Tag) or parent.name in {"body", "html"}:
                        break
                    candidate_text = re.sub(r"\\s+", " ", parent.get_text(" ", strip=True))
                    candidate_date = DATE_RE.search(candidate_text)
                    if candidate_date:
                        print(
                            f"Watch candidate: {clean_heading(heading)!r}; "
                            f"parent={parent.name}.{parent.get('class')}; "
                            f"date={candidate_date.group(0)!r}; "
                            f"text={candidate_text[:500]!r}; "
                            f"h2s={[clean_heading(x) for x in parent.find_all('h2')]}"
                        )
                        break
        enriched = enrich_events_from_watch(events, watch_events)
        print(f"{WATCH_URL}: {len(watch_events)} listings parsed; {enriched} events enriched")
    except requests.RequestException as exc:
        print(f"Watch-page enrichment unavailable; keeping Events-page details: {exc}")

    for event in events:
        detail_soup = fetch(event["url"])
        fights = parse_fight_card(detail_soup)
        additional_fights = fetch_additional_fights(event["url"])
        known_matchups = {
            (fight["fighter1"].casefold(), fight["fighter2"].casefold())
            for fight in fights
        }
        for fight in additional_fights:
            key = (fight["fighter1"].casefold(), fight["fighter2"].casefold())
            if key not in known_matchups:
                fights.append(fight)
                known_matchups.add(key)

        if event.pop("_use_first_bout_as_name", False) and fights:
            event["name"] = f"{fights[0]['fighter1']} vs {fights[0]['fighter2']}"
            event["id"] = f"glory-{event['date']}-{slug(event['name'])}"
        event["fight_card"] = fights
        if fights:
            event["description"] = format_fight_card_description(fights)
        print(
            f"{event['event_title']}: extracted {len(fights)} bouts "
            f"({len(additional_fights)} from official fight-card announcement)"
        )

    return sorted(events, key=lambda event: (event["date"], event["name"].casefold()))


def main() -> None:
    events = scrape()
    payload = {
        "schema_version": 1,
        "source": "GLORY official Events page (authorized scraping)",
        "events": events,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
    }
    DATA_PATH.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Retrieved {len(events)} GLORY events.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"GLORY retrieval failed: {exc}", file=sys.stderr)
        raise
