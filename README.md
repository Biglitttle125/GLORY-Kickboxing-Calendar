# GLORY Kickboxing Calendar

A public, automatically refreshed iCalendar feed and website for GLORY Kickboxing events.

> **Data source:** GLORY has authorized scraping for this project. The scheduled workflow retrieves event listings from GLORY's official Events archive and supplements matching venue and confirmed start-time information from its official Watch page. Event-specific pages and official fight-card announcements are used for bout details. If the primary Events archive cannot be retrieved or parsed, the workflow stops rather than publishing an empty calendar.

## Features

- One subscription-ready iCalendar feed containing upcoming and past events listed in GLORY's Events archive.
- GitHub Pages website with newest-first event listings, artwork, event details, and calendar statistics.
- LIVE and ENDED indicators based on event dates and confirmed start times.
- Confirmed GMT start times stored as UTC in the ICS feed so calendar apps can display them in each subscriber's local timezone.
- All-day calendar entries when a reliable start time has not been announced.
- Fight-card descriptions with bout titles, fighter names, and available rankings.
- Validation and automated tests before every publication.
- GitHub Actions refresh and deployment every 8 hours.

## Calendar links

**Website**

https://biglitttle125.github.io/GLORY-Kickboxing-Calendar/

**ICS subscription / download**

https://biglitttle125.github.io/GLORY-Kickboxing-Calendar/docs/glory-kickboxing.ics

The website's download button saves the feed as `GLORYKickboxing.ics`.

## How event data is updated

The workflow runs every 8 hours or can be started manually from GitHub Actions. It:

1. Retrieves the official Events archive, including its upcoming and past event listings.
2. Checks the official Watch page for matching venue and confirmed start-time details.
3. Retrieves event-page fight cards and available official fight-card announcements.
4. Validates the collected event data and generates `docs/glory-kickboxing.ics`.
5. Runs the automated test suite.
6. Publishes the website and generated calendar through GitHub Pages.

`docs/events.json` and `docs/glory-kickboxing.ics` are generated files. Manual edits to them are overwritten by the next refresh. Event facts are taken from GLORY's official pages; the project does not use an API.

## Local development and validation

The GitHub Actions workflow uses Python 3.12. Install the scraper dependencies and Playwright's Chromium browser:

```bash
python -m pip install requests beautifulsoup4 playwright
python -m playwright install chromium
```

Run the scraper, generate the calendar, and execute the tests:

```bash
python scripts/scrape_events.py
python scripts/generate_calendar.py
python -m unittest discover -s scripts/tests -v
```

## License

The project code is provided under the MIT License. Event facts and third-party marks remain the property of their respective owners.
