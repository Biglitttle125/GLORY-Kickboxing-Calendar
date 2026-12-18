#!/usr/bin/env python3
"""Validate the structured event list and generate an RFC 5545 calendar."""
from __future__ import annotations

import json
import re
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "docs" / "events.json"
ICS_PATH = ROOT / "docs" / "glory-kickboxing.ics"
REQUIRED = {"id", "name", "date", "start", "venue", "city", "country", "url"}


def escape_ics(value: str) -> str:
    """Escape text values according to RFC 5545."""
    return (
        str(value)
        .replace("\\", "\\\\")
        .replace("\r\n", "\n")
        .replace("\r", "\n")
        .replace("\n", "\\n")
        .replace(";", "\\;")
        .replace(",", "\\,")
    )


def fold_ics_line(line: str) -> list[str]:
    """Fold a content line at 75 UTF-8 octets without splitting characters."""
    if not line:
        return [""]

    segments: list[str] = []
    current = ""
    limit = 75
    for character in line:
        if current and len((current + character).encode("utf-8")) > limit:
            segments.append(current)
            current = character
            limit = 74  # The continuation line's leading space uses one octet.
        else:
            current += character
    segments.append(current)
    return [segments[0], *[f" {segment}" for segment in segments[1:]]]


def validate_event(event: dict, seen: set[str]) -> None:
    missing = REQUIRED - event.keys()
    if missing:
        raise ValueError(f"Event is missing fields: {', '.join(sorted(missing))}")
    if not isinstance(event["id"], str) or not event["id"].strip():
        raise ValueError("Event id must be a non-empty string")
    if event["id"] in seen:
        raise ValueError(f"Duplicate event id: {event['id']}")
    seen.add(event["id"])
    if not isinstance(event["name"], str) or not event["name"].strip():
        raise ValueError(f"{event['id']}: name must be a non-empty string")
    try:
        date.fromisoformat(event["date"])
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{event['id']}: date must use YYYY-MM-DD") from exc

    start = event["start"]
    if start is None:
        if event.get("timezone") not in (None, ""):
            raise ValueError(f"{event['id']}: omit timezone when start is unknown")
    else:
        if not isinstance(start, str) or not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", start):
            raise ValueError(f"{event['id']}: start must use 24-hour HH:MM format")
        try:
            ZoneInfo(event.get("timezone", ""))
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError(f"{event['id']}: a valid IANA timezone is required") from exc

    url = event["url"]
    if url:
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc or parsed.username or parsed.password:
            raise ValueError(f"{event['id']}: url must be an absolute HTTP(S) URL without credentials")


def build_event(event: dict) -> list[str]:
    event_date = date.fromisoformat(event["date"])
    uid = f"{event['id']}@glory-kickboxing-calendar"
    summary = escape_ics(f"{event['event_title']} | {event['name']}" if event.get("event_title") else event["name"])
    lines = ["BEGIN:VEVENT", f"UID:{uid}", f"DTSTAMP:{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}"]
    if event["start"] is None:
        lines.extend([
            f"DTSTART;VALUE=DATE:{event_date:%Y%m%d}",
            f"DTEND;VALUE=DATE:{event_date + timedelta(days=1):%Y%m%d}",
        ])
    else:
        hour, minute = map(int, event["start"].split(":"))
        local = datetime.combine(event_date, time(hour, minute), ZoneInfo(event["timezone"]))
        utc_start = local.astimezone(timezone.utc)
        lines.extend([
            f"DTSTART:{utc_start:%Y%m%dT%H%M%SZ}",
            f"DTEND:{(utc_start + timedelta(hours=3)):%Y%m%dT%H%M%SZ}",
        ])

    location = ", ".join(part for part in (event.get("venue"), event.get("city"), event.get("country")) if part)
    lines.extend([f"SUMMARY:{summary}"])
    if location:
        lines.append(f"LOCATION:{escape_ics(location)}")
    description = event.get("description", "")
    if description:
        lines.append(f"DESCRIPTION:{escape_ics(description)}")
    if event.get("url"):
        lines.append(f"URL:{event['url']}")
    lines.append("END:VEVENT")
    return lines


def main() -> None:
    payload = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    if payload.get("schema_version") != 1 or not isinstance(payload.get("events"), list):
        raise ValueError("events.json must contain schema_version 1 and an events array")
    seen: set[str] = set()
    for event in payload["events"]:
        if not isinstance(event, dict):
            raise ValueError("Each event must be a JSON object")
        validate_event(event, seen)

    now = datetime.now(timezone.utc)
    payload["generated_at"] = now.isoformat(timespec="seconds").replace("+00:00", "Z")
    DATA_PATH.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    lines = [
        "BEGIN:VCALENDAR", "VERSION:2.0",
        "PRODID:-//Biglitttle125//GLORY Kickboxing Calendar//EN",
        "CALSCALE:GREGORIAN", "METHOD:PUBLISH",
        "X-WR-CALNAME:GLORY Kickboxing",
        "NAME:GLORY Kickboxing",
        "X-WR-CALDESC:GLORY Kickboxing event schedule",
    ]
    for event in sorted(payload["events"], key=lambda item: (item["date"], item["id"])):
        lines.extend(build_event(event))
    lines.append("END:VCALENDAR")
    folded_lines = [physical for line in lines for physical in fold_ics_line(line)]
    ICS_PATH.write_text("\r\n".join(folded_lines) + "\r\n", encoding="utf-8")
    print(f"Generated {ICS_PATH.relative_to(ROOT)} with {len(payload['events'])} events")


if __name__ == "__main__":
    main()
