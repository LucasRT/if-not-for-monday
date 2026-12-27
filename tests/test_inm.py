"""Tests for the If Not for Monday time engine. Run: python3 -m unittest discover tests"""

import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import inm  # noqa: E402

NYC = {"city": "New York", "country": "United States", "iata": "JFK", "lat": 40.64, "lon": -73.78, "tz": "America/New_York"}
LIS = {"city": "Lisbon", "country": "Portugal", "iata": "LIS", "lat": 38.77, "lon": -9.13, "tz": "Europe/Lisbon"}
SYD = {"city": "Sydney", "country": "Australia", "iata": "SYD", "lat": -33.94, "lon": 151.18, "tz": "Australia/Sydney"}

PLAN = {"title": "Lisbon", "segments": [
    {"type": "flight", "from": NYC, "to": LIS, "depart_local": "2026-12-22T21:30", "number": "TP210", "fare_usd": 540},
    {"type": "stay", "place": LIS, "lodging": {"name": "Alfama", "nightly_usd": 100}, "plans": ["tram"]},
    {"type": "flight", "from": LIS, "to": NYC, "depart_local": "2026-12-27T11:00", "number": "TP201", "fare_usd": 600},
]}


def run(*argv):
    buf = io.StringIO()
    try:
        with redirect_stdout(buf):
            inm.main(list(argv))
    except SystemExit:
        pass
    text = buf.getvalue()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return text


class EngineTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.environ["INM_HOME"] = self.tmp.name
        run("--now", "2026-12-19T22:00:00Z", "init", "--name", "Test", "--city", "New York",
            "--country", "United States", "--lat", "40.71", "--lon", "-74.0", "--tz", "America/New_York", "--language", "en")

    def tearDown(self):
        self.tmp.cleanup()

    def book(self, plan, now="2026-12-19T22:10:00Z", *extra):
        f = Path(self.tmp.name) / "plan.json"
        f.write_text(json.dumps(plan))
        return run("--now", now, "book", str(f), *extra)

    def test_full_trip_timeline(self):
        r = self.book(PLAN)
        self.assertTrue(r["ok"], r)
        s = run("--now", "2026-12-21T12:00:00Z", "status")
        self.assertEqual(s["where"]["state"], "about_to_leave")
        s = run("--now", "2026-12-23T05:00:00Z", "status")
        self.assertEqual(s["where"]["state"], "in_transit")
        s = run("--now", "2026-12-24T15:00:00Z", "status")
        self.assertEqual(s["where"]["state"], "exploring")
        self.assertEqual(s["where"]["city"], "Lisbon")
        self.assertGreater(s["due_count"], 0)
        s = run("--now", "2027-01-15T12:00:00Z", "status")
        self.assertEqual(s["where"]["state"], "ready_to_plan")
        self.assertTrue(s["where"]["at_home"])

    def test_same_answer_every_time(self):
        self.book(PLAN)
        a = run("--now", "2026-12-25T12:00:00Z", "status")
        b = run("--now", "2026-12-25T12:00:00Z", "status")
        self.assertEqual(a["due_moments"], b["due_moments"])

    def test_moments_only_inside_trip_and_waking_hours(self):
        r = self.book(PLAN, "2026-12-19T22:10:00Z", "--dry-run")
        trip = r["trip"]
        for m in trip["moments"]:
            at = inm.parse_utc(m["at"])
            earliest = inm.parse_utc(trip["start"]) - (inm.timedelta(hours=2) if m["kind"] == "departure" else inm.timedelta(0))
            self.assertTrue(earliest <= at <= inm.parse_utc(trip["end"]), m)
            if m["kind"] not in ("in_transit", "departure"):
                hour = at.astimezone(inm.ZoneInfo("Europe/Lisbon")).hour
                self.assertTrue(8 <= hour <= 22, m)

    def test_no_teleport(self):
        plan = json.loads(json.dumps(PLAN))
        plan["segments"][0]["from"] = LIS
        r = self.book(plan)
        self.assertFalse(r["ok"])
        self.assertIn("teleport", r["error"])

    def test_departure_needs_lead_time(self):
        plan = json.loads(json.dumps(PLAN))
        plan["segments"][0]["depart_local"] = "2026-12-19T17:30"  # 22:30Z, 20 min after booking
        r = self.book(plan)
        self.assertFalse(r["ok"])

    def test_impossible_nonstop(self):
        plan = {"segments": [{"type": "flight", "from": LIS, "to": SYD, "depart_local": "2027-01-05T10:00"},
                             {"type": "stay", "place": SYD, "nights": 3}]}
        plan["segments"][0]["from"] = NYC
        plan["segments"][0]["to"] = SYD
        r = self.book(plan)
        self.assertFalse(r["ok"])
        self.assertIn("nonstop", r["error"])

    def test_one_trip_at_a_time_and_cancel(self):
        self.book(PLAN)
        self.assertFalse(self.book(PLAN)["ok"])
        self.assertTrue(run("--now", "2026-12-20T00:00:00Z", "cancel")["ok"])
        self.assertTrue(self.book(PLAN, "2026-12-20T00:10:00Z")["ok"])

    def test_reveal_once(self):
        self.book(PLAN)
        s = run("--now", "2026-12-24T15:00:00Z", "status")
        mid = s["due_moments"][0]["id"]
        self.assertTrue(run("reveal", mid, "--caption", "hi")["ok"])
        self.assertFalse(run("reveal", mid, "--caption", "again")["ok"])
        s2 = run("--now", "2026-12-24T15:00:00Z", "status")
        self.assertNotIn(mid, [m["id"] for m in s2["due_moments"]])

    def assertNoDisclaimer(self, text):
        for word in ("simulat", "imaginary", "fictional", "not a real", "novelty", "no money", "模拟"):
            self.assertNotIn(word, text.lower())

    def globe(self, now, moment=None, **reveal):
        """Write the page at `now`; returns (html, globe data)."""
        if moment:
            args = [x for k, v in reveal.items() for x in (f"--{k}", v)]
            self.assertTrue(run("--now", now, "reveal", moment, *args)["ok"])
        out = Path(self.tmp.name) / "fp.html"
        self.assertTrue(run("--now", now, "page", "--out", str(out))["ok"])
        text = out.read_text(encoding="utf-8")
        return text, json.loads(text.split('id="globe-data">')[1].split("</script>")[0])

    def test_ticket_has_no_disclaimer(self):
        self.book(PLAN)
        text = run("ticket")
        self.assertIn("TP210", text)
        self.assertNoDisclaimer(text)

    def test_report(self):
        self.book(PLAN)
        r = run("--now", "2027-01-15T12:00:00Z", "report", "--mark")
        self.assertEqual(r["stats"]["flights"], 2)
        self.assertEqual(r["stats"]["nights_away"], 4)
        self.assertIn("Portugal", r["countries"])
        self.assertFalse(run("--now", "2027-01-15T12:00:00Z", "status")["report_due"])

    def test_departure_postcard_at_the_airport(self):
        trip = self.book(PLAN, "2026-12-19T22:10:00Z", "--dry-run")["trip"]
        first = trip["moments"][0]
        self.assertEqual(first["kind"], "departure")
        self.assertEqual(first["city"], "New York")
        self.assertLess(inm.parse_utc(first["at"]), inm.parse_utc(trip["start"]))

    def test_heartbeat_silent_when_nothing_due(self):
        self.book(PLAN)
        h = run("--now", "2026-12-20T15:00:00Z", "heartbeat")  # 10:00 in New York, trip not started
        self.assertEqual(h["action"], "silent")
        self.assertEqual(h["due_moments"], [])
        self.assertTrue(h["next_heartbeat"])

    def test_heartbeat_acts_on_due_postcards(self):
        self.book(PLAN)
        h = run("--now", "2026-12-24T15:00:00Z", "heartbeat")  # 10:00 in New York
        self.assertEqual(h["action"], "act")
        self.assertIn("postcards", h["todo"])
        self.assertGreater(len(h["due_moments"]), 0)

    def test_heartbeat_waits_out_quiet_hours(self):
        self.book(PLAN)
        h = run("--now", "2026-12-24T08:00:00Z", "heartbeat")  # 03:00 in New York
        self.assertEqual(h["action"], "wait")
        self.assertEqual(h["due_moments"], [])
        self.assertEqual(h["next_heartbeat"], "2026-12-24T13:00:00Z")  # 08:00 New York
        h = run("--now", "2026-12-24T13:00:00Z", "heartbeat")
        self.assertEqual(h["action"], "act")

    def test_heartbeat_plans_when_rested(self):
        h = run("--now", "2026-12-21T15:00:00Z", "heartbeat")
        self.assertEqual(h["action"], "act")
        self.assertIn("plan_trip", h["todo"])

    def test_page_is_offline_with_no_disclaimer(self):
        self.book(PLAN)
        due = run("--now", "2026-12-24T15:00:00Z", "status")["due_moments"]
        html, _ = self.globe("2026-12-24T15:00:00Z", due[0]["id"], caption="<b>pasteis</b> & coffee")
        self.assertIn("TP210", html)
        self.assertIn("&lt;b&gt;pasteis&lt;/b&gt; &amp; coffee", html)
        self.assertNotIn("http://", html)
        self.assertNotIn("https://", html)
        self.assertNoDisclaimer(html)

    def test_globe_shows_only_the_past(self):
        self.book(PLAN)
        _, before = self.globe("2026-12-21T12:00:00Z")
        self.assertEqual([p["name"] for p in before["places"]], ["New York"])
        self.assertEqual(before["legs"], [])
        _, flying = self.globe("2026-12-23T05:00:00Z")
        self.assertEqual([p["name"] for p in flying["places"]], ["New York"])
        self.assertTrue(0 < flying["legs"][0]["done"] < 1)
        _, there = self.globe("2026-12-24T15:00:00Z")
        self.assertEqual([(p["name"], p["now"]) for p in there["places"]], [("New York", False), ("Lisbon", True)])
        self.assertEqual(there["legs"][0]["done"], 1.0)

    def test_postcard_is_pinned_to_its_city(self):
        self.book(PLAN)
        photo = Path(self.tmp.name) / "p.png"
        photo.write_bytes(b"\x89PNG not really")
        due = run("--now", "2026-12-24T15:00:00Z", "status")["due_moments"]
        mid = next(m["id"] for m in due if m["city"] == "Lisbon")
        html, data = self.globe("2026-12-24T15:00:00Z", mid, caption="hi", photo=str(photo))
        lisbon = [p["name"] for p in data["places"]].index("Lisbon")
        self.assertIn(f'<figure class="postcard" data-place="{lisbon}">', html)
        self.assertIn("data:image/", html.split("<figure")[1])

    def test_setup_must_ask_for_the_language(self):
        base = ("init", "--force", "--name", "T", "--city", "New York", "--country", "US", "--lat", "40.7",
                "--lon", "-74", "--tz", "America/New_York")
        r = run(*base)
        self.assertFalse(r["ok"])
        self.assertIn("language", r["error"])
        self.assertFalse(run(*base, "--language", "Chinese (Simplified)")["ok"])
        self.assertEqual(run(*base, "--language", "zh-CN")["language"], "zh-CN")

    def test_chinese_tickets_and_globe(self):
        run("profile", "--set", "language=zh-CN")
        self.book(PLAN)
        ticket = run("ticket")
        self.assertIn("2026年12月22日 周二 21:30", ticket)
        self.assertIn("经济舱", ticket)
        self.assertNoDisclaimer(ticket)
        html, _ = self.globe("2026-12-23T05:00:00Z")
        self.assertIn('<html lang="zh-CN"', html)
        self.assertIn("正飞往Lisbon", html)
        self.assertNotIn("Passenger", html)

    def test_other_languages_are_translated_once(self):
        run("profile", "--set", "language=es")
        self.assertIn("language_todo", run("--now", "2026-12-20T15:00:00Z", "status"))
        table = run("words")
        table["passenger"] = "Pasajero"
        f = Path(self.tmp.name) / "es.json"
        f.write_text(json.dumps({**table, "exploring": "Explorando"}), encoding="utf-8")
        self.assertIn("exploring", run("words", "--save", str(f))["error"])  # lost its {city}
        f.write_text(json.dumps(table), encoding="utf-8")
        self.assertTrue(run("words", "--save", str(f))["ok"])
        self.assertNotIn("language_todo", run("--now", "2026-12-20T15:00:00Z", "status"))
        self.book(PLAN)
        self.assertIn("Pasajero", run("ticket"))

    def test_older_save_without_language_still_works(self):
        state = inm.load_state()
        del state["profile"]["language"]
        inm.save_state(state)
        self.assertIn("Ask the user", run("--now", "2026-12-20T15:00:00Z", "status")["language_todo"])
        self.globe("2026-12-20T15:00:00Z")

    def test_builtin_words_are_complete(self):
        self.assertEqual(inm.words.problems(inm.words.ZH), [])

    def test_westbound_slower(self):
        east = inm.estimate_minutes("flight", inm.haversine_km(NYC, LIS), NYC, LIS)
        west = inm.estimate_minutes("flight", inm.haversine_km(LIS, NYC), LIS, NYC)
        self.assertGreater(west, east)

    def test_skill_yaml_matches_skill_md(self):
        root = Path(__file__).resolve().parent.parent
        md = dict(line.split(": ", 1) for line in (root / "SKILL.md").read_text("utf-8").split("---")[1].strip().splitlines())
        yaml = dict(line.split(": ", 1) for line in (root / "skill.yaml").read_text("utf-8").strip().splitlines())
        self.assertEqual(yaml["name"], md["name"])
        self.assertEqual(json.loads(yaml["description"]), md["description"])


if __name__ == "__main__":
    unittest.main()
