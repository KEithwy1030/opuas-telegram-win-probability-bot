#!/usr/bin/env python3
"""Self-tests: python3 -m unittest test_bot -v  (no network, no keys)."""
import unittest

import bot


def raw(home=0.44, draw=0.31, away=0.25, minute=61):
    return {"match_id": "m1", "league": "Premier League",
            "teams": {"home": {"name": "Arsenal", "score": 0},
                      "away": {"name": "Chelsea", "score": 0}},
            "clock": {"minute": minute},
            "win_probability": {"home": home, "draw": draw, "away": away}}


class ParseTest(unittest.TestCase):
    def test_unit_probabilities(self):
        m = bot.normalize(raw())
        self.assertEqual(m["home"], "Arsenal")
        self.assertAlmostEqual(m["probs"]["home"], 0.44)

    def test_percent_probabilities(self):
        m = bot.normalize({"match_id": "m2",
                           "probabilities": {"home_win": 46.7, "draw": 24.4, "away_win": 28.9}})
        self.assertAlmostEqual(m["probs"]["home"], 0.467)

    def test_wrappers_and_junk(self):
        self.assertEqual(len(bot.extract_matches({"data": [raw(), {"junk": 1}]})), 1)
        self.assertEqual(bot.extract_matches([raw()])[0]["id"], "m1")
        self.assertEqual(bot.extract_matches({"nope": []}), [])


class SwingTest(unittest.TestCase):
    def test_first_sighting_never_alerts(self):
        d = bot.SwingDetector(threshold_pp=10, cooldown_seconds=0)
        self.assertIsNone(d.check(bot.normalize(raw())))

    def test_big_swing_alerts_small_does_not(self):
        d = bot.SwingDetector(threshold_pp=10, cooldown_seconds=0)
        d.check(bot.normalize(raw()))
        self.assertIsNone(d.check(bot.normalize(raw(home=0.50, draw=0.28, away=0.22))))
        hit = d.check(bot.normalize(raw(home=0.71, draw=0.19, away=0.10)))
        self.assertEqual(hit[0], "home")
        self.assertAlmostEqual(hit[1], 27.0)

    def test_cooldown_blocks_repeat_alerts(self):
        d = bot.SwingDetector(threshold_pp=10, cooldown_seconds=300)
        d.check(bot.normalize(raw()), now=1000)
        self.assertIsNotNone(d.check(bot.normalize(raw(home=0.71, draw=0.19, away=0.10)), now=1010))
        self.assertIsNone(d.check(bot.normalize(raw(home=0.40, draw=0.30, away=0.30)), now=1020))


class MessageTest(unittest.TestCase):
    def test_alert_carries_utm_link_and_numbers(self):
        d = bot.SwingDetector(threshold_pp=10, cooldown_seconds=0)
        d.check(bot.normalize(raw()))
        match = bot.normalize(raw(home=0.71, draw=0.19, away=0.10, minute=63))
        text = bot.format_alert(match, *d.check(match))
        self.assertIn("utm_source=card_bot", text)
        self.assertIn("Arsenal", text)
        self.assertIn("44% → <b>71%</b>", text)


if __name__ == "__main__":
    unittest.main()
