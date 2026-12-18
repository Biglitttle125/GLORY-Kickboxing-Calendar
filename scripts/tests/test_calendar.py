import importlib.util
import unittest
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[1] / "generate_calendar.py"
SPEC = importlib.util.spec_from_file_location("generate_calendar", MODULE_PATH)
calendar = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(calendar)


class CalendarValidationTests(unittest.TestCase):
    def setUp(self):
        self.event = {
            "id": "glory-test-2027-01-01",
            "event_title": "GLORY COLLISION 10",
            "name": "Fighter A vs Fighter B",
            "date": "2027-01-01",
            "start": "19:00",
            "timezone": "Europe/Amsterdam",
            "venue": "Test Arena",
            "city": "Amsterdam",
            "country": "Netherlands",
            "url": "https://example.com/event"
        }

    def test_valid_timed_event(self):
        calendar.validate_event(self.event, set())

    def test_duplicate_id_rejected(self):
        seen = set()
        calendar.validate_event(self.event, seen)
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            calendar.validate_event(self.event, seen)

    def test_invalid_timezone_rejected(self):
        event = dict(self.event, timezone="Not/A_Timezone")
        with self.assertRaisesRegex(ValueError, "timezone"):
            calendar.validate_event(event, set())

    def test_invalid_url_rejected(self):
        event = dict(self.event, url="javascript:alert(1)")
        with self.assertRaisesRegex(ValueError, "HTTP"):
            calendar.validate_event(event, set())

    def test_unknown_time_is_all_day(self):
        event = dict(self.event, start=None)
        event.pop("timezone")
        calendar.validate_event(event, set())
        lines = calendar.build_event(event)
        self.assertTrue(any(line.startswith("DTSTART;VALUE=DATE:") for line in lines))
        self.assertTrue(any(line.startswith("DTEND;VALUE=DATE:") for line in lines))

    def test_ics_summary_includes_event_title_and_fighters(self):
        lines = calendar.build_event(self.event)
        self.assertIn("SUMMARY:GLORY COLLISION 10 | Fighter A vs Fighter B", lines)


    def test_fight_card_description_is_included_in_ics(self):
        event = dict(self.event, description=(
            "Heavyweight World Title Fight\\n"
            "--------------------\\n"
            "• Kromah vs. Plazibat\\nChampion | #1\\n\\n"
            "Welterweight Final\\n"
            "--------------------\\n"
            "• Ouled-Chaib vs. Kwasi\\nChampion | -"
        ))
        lines = calendar.build_event(event)
        self.assertIn(
            r"DESCRIPTION:Heavyweight World Title Fight\\n"
            r"--------------------\\n"
            r"• Kromah vs. Plazibat\\nChampion | #1\\n\\n"
            r"Welterweight Final\\n"
            r"--------------------\\n"
            r"• Ouled-Chaib vs. Kwasi\\nChampion | -",
            lines,
        )


    def test_ics_lines_are_folded_to_75_utf8_octets(self):
        long_value = "Fight card: " + ("Kromah vs. Plazibat — " * 8)
        logical_line = "DESCRIPTION:" + calendar.escape_ics(long_value)
        folded = calendar.fold_ics_line(logical_line)
        self.assertGreater(len(folded), 1)
        self.assertTrue(all(len(line.encode("utf-8")) <= 75 for line in folded))
        self.assertTrue(all(line.startswith(" ") for line in folded[1:]))
        unfolded = folded[0] + "".join(line[1:] for line in folded[1:])
        self.assertEqual(unfolded, logical_line)

    def test_short_ics_line_is_not_folded(self):
        self.assertEqual(calendar.fold_ics_line("SUMMARY:GLORY 110"), ["SUMMARY:GLORY 110"])

    def test_local_time_converts_to_utc(self):
        lines = calendar.build_event(self.event)
        self.assertIn("DTSTART:20270101T180000Z", lines)

    def test_ics_escaping(self):
        self.assertEqual(calendar.escape_ics("A,B;C\\D"), "A\\,B\\;C\\\\D")


if __name__ == "__main__":
    unittest.main()
