# GLORY Kickboxing Calendar

A public, automatically published iCalendar feed and website for GLORY Kickboxing events.

> **Data source:** GLORY has authorized scraping for this project. The scheduled workflow retrieves event names, dates and venues from GLORY's official events page and supplements confirmed start times from its official tickets page. If retrieval fails or the page structure changes, the workflow stops rather than publishing an empty calendar.

## Features

- One subscription-ready iCalendar feed for all events entered in the data file.
- GitHub Pages website with upcoming events, event details, event count, and calendar links.
- Venue-local event times, converted to UTC in the ICS output so calendar apps display the correct local time.
- All-day entries when a reliable start time has not been announced.
- Validation that prevents invalid event data from silently producing a broken feed.
- Automated retrieval from GLORY's official events and tickets pages.
- GitHub Actions validation and publishing, scheduled every 8 hours.

## Calendar links

Once GitHub Pages is enabled, the website will be:

`https://biglitttle125.github.io/GLORY-Kickboxing-Calendar/`

ICS feed:

`https://biglitttle125.github.io/GLORY-Kickboxing-Calendar/docs/calendar.ics`

## Adding or updating events

The scheduled workflow refreshes [docs/events.json](docs/events.json) automatically from GLORY's official pages. Manual edits are normally unnecessary.

Timed event example:

```json
{
  "id": "glory-example-2027-01-01",
  "name": "GLORY Example Event",
  "date": "2027-01-01",
  "start": "19:00",
  "timezone": "Europe/Amsterdam",
  "venue": "Example Arena",
  "city": "Amsterdam",
  "country": "Netherlands",
  "url": "https://example.com/event",
  "description": "Official event details."
}
```

If the start time is not confirmed, use `"start": null` and omit `timezone`. This creates an all-day calendar entry for the event date.

- `id` must be stable and unique.
- `date` uses `YYYY-MM-DD`.
- `start` is local venue time in 24-hour `HH:MM` format.
- `timezone` must be an IANA timezone such as `Europe/Amsterdam` or `Asia/Tokyo`.
- `url` should be an official event page when available.

After a change is pushed, Actions retrieves the latest official event information, validates it, generates the ICS file, and deploys the site. The scheduled workflow repeats this process every 8 hours. GLORY labels the ticket-page start times as GMT; these confirmed instants are stored as UTC so calendar apps can display them in each subscriber's local timezone. Events without a confirmed start time are listed as all-day entries.

## Local validation

Requires Python 3.11 or newer:

```bash
python scripts/generate_calendar.py
python -m unittest discover -s scripts/tests -v
```

## License

The project code is provided under the MIT License. Event facts and third-party marks remain the property of their respective owners.