import importlib.util
import unittest
from unittest.mock import patch
from pathlib import Path

from bs4 import BeautifulSoup

MODULE_PATH = Path(__file__).resolve().parents[1] / "scrape_events.py"
SPEC = importlib.util.spec_from_file_location("scrape_events", MODULE_PATH)
scraper = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(scraper)


class GloryScraperTests(unittest.TestCase):
    def test_parses_event_when_card_contains_multiple_headings(self):
        html = """
        <section>
          <div class="event-card">
            <p>Dec 12, 2026 GelreDome</p>
            <h2>Kromah vs Plazibat Kromah vs Plazibat</h2>
            <h3>Heavyweight World Title Fight</h3>
            <div class="button-wrapper"><a href="/events/collision-10">WATCH</a></div>
          </div>
          <div class="event-card">
            <p>Jan 16, 2027 17:00 GMT Topsportcentrum</p>
            <h2>Smaili vs Afakir</h2>
            <div class="button-wrapper"><a href="/events/glory-rivals-7">COMING SOON</a></div>
          </div>
        </section>
        """
        events = scraper.parse_page(BeautifulSoup(html, "html.parser"), scraper.SOURCE_URL)
        self.assertEqual(len(events), 2)
        self.assertEqual(events[0]["event_title"], "COLLISION 10")
        self.assertEqual(events[0]["name"], "Kromah vs Plazibat")
        self.assertEqual(events[0]["venue"], "GelreDome")
        self.assertIsNone(events[0]["start"])
        self.assertEqual(events[1]["event_title"], "GLORY RIVALS 7")
        self.assertEqual(events[1]["start"], "17:00")
        self.assertEqual(events[1]["timezone"], "UTC")
        self.assertEqual(events[1]["venue"], "Topsportcentrum")

    def test_ignores_fight_headings_without_event_dates(self):
        html = """
        <div>
          <p>Dec 12, 2026 GelreDome</p>
          <h2>Kromah vs Plazibat</h2>
          <h3>Heavyweight World Title Fight</h3>
          <div class="button-wrapper"><a href="/events/collision-10">WATCH</a></div>
        </div>
        """
        events = scraper.parse_page(BeautifulSoup(html, "html.parser"), scraper.SOURCE_URL)
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["name"], "Kromah vs Plazibat")

    def test_includes_past_events_still_listed_on_watch_page(self):
        html = """
        <div class="event-card">
          <p>Dec 12, 2026 19:00 GMT GelreDome</p>
          <h2>Kromah vs Plazibat</h2>
          <div class="button-wrapper"><a href="/events/collision-10">WATCH</a></div>
        </div>
        """
        events = scraper.parse_page(BeautifulSoup(html, "html.parser"), scraper.SOURCE_URL)
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["date"], "2026-12-12")
        self.assertEqual(events[0]["name"], "Kromah vs Plazibat")

    def test_deduplicates_repeated_accessible_heading_text(self):
        html = """
        <div>
          <p>Feb 6, 2027 17:00 GMT RTM Stage</p>
          <h2>Demirkapu vs Peposhi Demirkapu vs Peposhi</h2>
          <div class="button-wrapper"><a href="/events/glory-111">COMING SOON</a></div>
        </div>
        """
        events = scraper.parse_page(BeautifulSoup(html, "html.parser"), scraper.SOURCE_URL)
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["event_title"], "GLORY 111")
        self.assertEqual(events[0]["name"], "Demirkapu vs Peposhi")

    def test_extracts_artwork_from_heading_class(self):
        html = """
        <section>
          <div class="event-card">
            <div class="heading"><img src="https://glory.pinkyellow.network/assets/c10-web.png" alt=""></div>
            <p>Dec 12, 2026 19:00 GMT GelreDome</p>
            <h2>Kromah vs Plazibat</h2>
            <div class="button-wrapper"><a href="/events/collision-10">WATCH</a></div>
          </div>
        </section>
        """
        events = scraper.parse_page(BeautifulSoup(html, "html.parser"), scraper.SOURCE_URL)
        self.assertEqual(events[0]["image"], "https://glory.pinkyellow.network/assets/c10-web.png")

    def test_prefers_explicit_fight_card_button_destination(self):
        html = """
        <section class="events">
          <div class="card event-card">
            <a class="heading" href="/events/collision-10">
              <div class="info">Dec 12, 2026 GelreDome</div>
            </a>
            <h2>Kromah vs Plazibat</h2>
            <div class="button-wrapper">
              <a href="/events/collision-10#fight-card">FIGHT CARD</a>
            </div>
          </div>
        </section>
        """
        events = scraper.parse_page(BeautifulSoup(html, "html.parser"), scraper.SOURCE_URL)
        self.assertEqual(events[0]["url"], "https://glorykickboxing.com/events/collision-10")
        self.assertEqual(
            events[0]["fight_card_url"],
            "https://glorykickboxing.com/events/collision-10#fight-card",
        )
    def test_uses_event_details_link_from_button_wrapper(self):
        html = """
        <section>
          <div class="event-card">
            <p>Dec 12, 2026 19:00 GMT GelreDome</p>
            <h2>Kromah vs Plazibat</h2>
            <div class="button-wrapper">
              <a href="/events/collision-10">WATCH</a>
            </div>
          </div>
        </section>
        """
        events = scraper.parse_page(BeautifulSoup(html, "html.parser"), scraper.SOURCE_URL)
        self.assertEqual(events[0]["url"], "https://glorykickboxing.com/events/collision-10")


    def test_enriches_events_with_matching_watch_venue_and_start_time(self):
        events = [
            {
                "url": "https://glorykickboxing.com/events/glory-rivals-7",
                "venue": "",
                "start": None,
                "timezone": None,
            },
            {
                "url": "https://glorykickboxing.com/events/collision-10",
                "venue": "Original venue",
                "start": None,
                "timezone": None,
            },
        ]
        watch_events = [
            {
                "url": "https://glorykickboxing.com/events/glory-rivals-7",
                "venue": "Topsportcentrum",
                "start": "17:00",
                "timezone": "UTC",
            },
            {
                "url": "https://glorykickboxing.com/events/unlisted-event",
                "venue": "Do not copy",
                "start": "18:00",
                "timezone": "UTC",
            },
        ]

        enriched = scraper.enrich_events_from_watch(events, watch_events)

        self.assertEqual(enriched, 1)
        self.assertEqual(events[0]["venue"], "Topsportcentrum")
        self.assertEqual(events[0]["start"], "17:00")
        self.assertEqual(events[0]["timezone"], "UTC")
        self.assertEqual(events[1]["venue"], "Original venue")
        self.assertIsNone(events[1]["start"])

    def test_parses_upcoming_and_past_events_archive_cards(self):
        html = """
        <section class="events">
          <div class="card red event-card">
            <div class="left-side">
              <a class="heading" href="/events/glory-rivals-7">
                <img src="https://glory.pinkyellow.network/assets/r7.png">
                <div class="info"><span>Jan 16, 2027</span><span>Topsportcentrum</span></div>
              </a>
              <h2>Smaili vs Afakir Smaili vs Afakir</h2>
            </div>
          </div>
        </section>
        <section class="past-events">
          <div class="card gold event-card multiple">
            <div class="left-wrapper">
              <a class="heading" href="/events/collision-10">
                <img src="https://glory.pinkyellow.network/assets/c10-web.png">
                <span class="info">Dec 12, 2026</span>
              </a>
              <div class="title"><h2>Heavyweight World Title Fight</h2></div>
            </div>
          </div>
        </section>
        """
        events = scraper.parse_page(BeautifulSoup(html, "html.parser"), scraper.SOURCE_URL)
        self.assertEqual(len(events), 2)
        upcoming = next(event for event in events if event["event_title"] == "GLORY RIVALS 7")
        past = next(event for event in events if event["event_title"] == "COLLISION 10")
        self.assertEqual(upcoming["name"], "Smaili vs Afakir")
        self.assertEqual(upcoming["date"], "2027-01-16")
        self.assertEqual(upcoming["venue"], "Topsportcentrum")
        self.assertEqual(upcoming["image"], "https://glory.pinkyellow.network/assets/r7.png")
        self.assertEqual(past["date"], "2026-12-12")
        self.assertEqual(past["name"], "Heavyweight World Title Fight")
        self.assertNotIn("_use_first_bout_as_name", past)
        self.assertEqual(past["url"], "https://glorykickboxing.com/events/collision-10")

    def test_parses_past_events_with_a_different_wrapper_class(self):
        html = """
        <section class="events">
          <div class="card event-card">
            <a class="heading" href="/events/glory-rivals-7">
              <div class="info">Jan 16, 2027 Topsportcentrum</div>
            </a>
            <h2>Smaili vs Afakir</h2>
          </div>
        </section>
        <section class="past-events">
          <div class="archive-item">
            <a class="heading" href="/events/glory-109">
              <div class="info">Sep 5, 2026</div>
            </a>
            <h2>Kwasi vs Hristov</h2>
          </div>
          <div class="archive-item">
            <a class="heading" href="/events/glory-110">
              <div class="info">Oct 17, 2026</div>
            </a>
            <h2>Trindade vs Demirkapu</h2>
          </div>
        </section>
        """
        events = scraper.parse_page(BeautifulSoup(html, "html.parser"), scraper.SOURCE_URL)
        self.assertEqual(len(events), 3)
        self.assertEqual(
            {event["event_title"] for event in events},
            {"GLORY RIVALS 7", "GLORY 109", "GLORY 110"},
        )

    def test_extracts_all_fights_and_rankings_from_event_page(self):
        html = """
        <section id="main-card">
          <h4>Heavyweight World Title Fight</h4>
          <div class="fighter"><h5>Kromah</h5><span>Champion</span></div>
          <span>vs</span>
          <div class="fighter"><h5>Plazibat</h5><span>Rank#1</span></div>
          <h4>Welterweight Final</h4>
          <div class="fighter"><h5>Ouled-Chaib</h5><span>Rank-</span></div>
          <span>vs</span>
          <div class="fighter"><h5>Kwasi</h5><span>Champion</span></div>
        </section>
        <section id="superfight-series">
          <h4>Featherweight Fight</h4>
          <div class="fighter"><h5>Fighter A</h5><span>Rank#3</span></div>
          <span>vs</span>
          <div class="fighter"><h5>Fighter B</h5><span>Rank#4</span></div>
        </section>
        """
        fights = scraper.parse_fight_card(BeautifulSoup(html, "html.parser"))
        self.assertEqual(len(fights), 3)
        self.assertEqual(fights[0], {
            "title": "Heavyweight World Title Fight",
            "fighter1": "Kromah",
            "fighter2": "Plazibat",
            "rank1": "Champion",
            "rank2": "#1",
        })
        self.assertEqual(fights[1]["rank1"], "-")
        self.assertEqual(fights[1]["rank2"], "Champion")
        self.assertEqual(fights[2]["title"], "Featherweight Fight")

    def test_formats_fight_card_description(self):
        fights = [
            {
                "title": "Heavyweight World Title Fight",
                "fighter1": "Kromah",
                "fighter2": "Plazibat",
                "rank1": "Champion",
                "rank2": "#1",
            },
            {
                "title": "Welterweight Final",
                "fighter1": "Ouled-Chaib",
                "fighter2": "Kwasi",
                "rank1": "Champion",
                "rank2": "-",
            },
        ]
        self.assertEqual(
            scraper.format_fight_card_description(fights),
            "Heavyweight World Title Fight\n"
            "--------------------\n"
            "• Kromah vs. Plazibat\nChampion | #1\n\n"
            "Welterweight Final\n"
            "--------------------\n"
            "• Ouled-Chaib vs. Kwasi\nChampion | -",
        )

    def test_extracts_superfight_series_from_official_announcement(self):
        html = """
        <article>
          <h1>GLORY COLLISION 10 Fight Card Complete</h1>
          <p>The tournament matchups launch during the SuperFight Series.</p>
          <h2>GLORY COLLISION 10 FIGHT CARD</h2>
          <h2>GLORY 110 SUPERFIGHT SERIES</h2>
          <h3>Welterweight Grand Prix Quarter-Final 4</h3>
          <p>Chico Kwasi (47-6-2, 23 KO) vs. Mohammed Hamdi (23-5, 11 KO)</p>
          <h3>Welterweight Reserve Fight</h3>
          <p>Hamicha (43-2, 31 KO) vs. Nikola Todorovic (32-4, 17 KO)</p>
        </article>
        """
        fights = scraper.parse_superfight_series(BeautifulSoup(html, "html.parser"))
        self.assertEqual(len(fights), 2)
        self.assertEqual(fights[0], {
            "title": "Welterweight Grand Prix Quarter-Final 4",
            "fighter1": "Chico Kwasi",
            "fighter2": "Mohammed Hamdi",
            "rank1": "-",
            "rank2": "-",
        })
        self.assertEqual(fights[1]["title"], "Welterweight Reserve Fight")


    def test_missing_event_detail_page_keeps_event_in_calendar(self):
        event = {
            "id": "glory-2026-09-05-kwasi-vs-hristov",
            "event_title": "GLORY 109",
            "name": "Kwasi vs Hristov",
            "date": "2026-09-05",
            "start": None,
            "timezone": None,
            "venue": "TBC",
            "url": "https://glorykickboxing.com/events/glory-109",
            "description": "Event information retrieved from GLORY's official Events page.",
            "source": scraper.SOURCE_URL,
        }
        empty_soup = BeautifulSoup("<html></html>", "html.parser")
        with (
            patch.object(scraper, "fetch_rendered", return_value=empty_soup),
            patch.object(scraper, "parse_page", side_effect=[[event], []]),
            patch.object(
                scraper,
                "fetch",
                side_effect=scraper.requests.HTTPError("404 Client Error"),
            ),
            patch.object(scraper, "fetch_additional_fights", return_value=[]),
        ):
            events = scraper.scrape()

        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["event_title"], "GLORY 109")
        self.assertEqual(events[0]["name"], "Kwasi vs Hristov")
        self.assertEqual(events[0]["fight_card"], [])
        self.assertEqual(
            events[0]["description"],
            "Event information retrieved from GLORY's official Events page.",
        )

    def test_optional_fight_card_announcement_failure_does_not_abort(self):
        with patch.object(
            scraper,
            "fetch_optional",
            side_effect=scraper.requests.Timeout("temporary timeout"),
        ):
            self.assertEqual(
                scraper.fetch_additional_fights(
                    "https://glorykickboxing.com/events/collision-10"
                ),
                [],
            )

    def test_ignores_newsletter_and_fighter_headings(self):
        html = """
        <main>
          <section class="newsletter">
            <h2>Newsletter</h2>
            <p>Sign up to receive the latest news.</p>
          </section>
          <section class="events">
            <div class="event-card">
              <p>Dec 12, 2026 19:00 GMT GelreDome</p>
              <h2>Kromah vs Plazibat</h2>
              <h2>Rico Verhoeven</h2>
              <div class="button-wrapper"><a href="/events/collision-10">WATCH</a></div>
            </div>
          </section>
        </main>
        """
        events = scraper.parse_page(BeautifulSoup(html, "html.parser"), scraper.SOURCE_URL)
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["name"], "Kromah vs Plazibat")


if __name__ == "__main__":
    unittest.main()
