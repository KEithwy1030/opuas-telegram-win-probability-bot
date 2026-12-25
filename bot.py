#!/usr/bin/env python3
"""OPUAS win-probability swing alerts for your own Telegram group.

You bring two things: your Telegram bot token and your OPUAS API key.
The bot polls live matches; when a win/draw/loss probability moves by
at least THRESHOLD_PP percentage points since the last alert (or first
sighting), it posts one message to your group. Standard library only.

Quick start: see README.md. No keys handy? Run:  python3 bot.py --demo
"""

import argparse
import html
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

OPUAS_BASE = os.environ.get("OPUAS_BASE_URL", "https://opuas.kaimoweb.cloud").rstrip("/")
# Every alert links back with this tag so OPUAS can tell bot traffic apart.
OPUAS_LINK = f"{OPUAS_BASE}/?utm_source=card_bot"


# ---------- parsing OPUAS live-feed payloads (defensive: shapes vary) ----------

def _num(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _probabilities(match):
    """Return {'home': 0..1, 'draw': 0..1, 'away': 0..1} or None."""
    wp = match.get("win_probability") or {}
    raw = {
        "home": _num(wp.get("home", match.get("p_home"))),
        "draw": _num(wp.get("draw", match.get("p_draw"))),
        "away": _num(wp.get("away", match.get("p_away"))),
    }
    if any(v is None for v in raw.values()):
        pct = match.get("probabilities") or {}
        raw = {
            "home": _num(pct.get("home_win")),
            "draw": _num(pct.get("draw")),
            "away": _num(pct.get("away_win")),
        }
    if any(v is None for v in raw.values()):
        return None
    # Values above 1.5 are percentages (46.7), not unit probabilities (0.467).
    if max(raw.values()) > 1.5:
        raw = {k: v / 100.0 for k, v in raw.items()}
    return raw


def _team_name(match, side):
    teams = match.get("teams") or {}
    team = teams.get(side) or {}
    if isinstance(team, str):
        return team
    return (
        team.get("name")
        or match.get(f"{side}_team")
        or match.get(f"{side}_team_name")
        or side.title()
    )


def _score(match):
    score = match.get("score") or {}
    home, away = score.get("home"), score.get("away")
    if home is None:
        teams = match.get("teams") or {}
        home = (teams.get("home") or {}).get("score") if isinstance(teams.get("home"), dict) else None
        away = (teams.get("away") or {}).get("score") if isinstance(teams.get("away"), dict) else None
    return home, away


def normalize(match):
    """One live-feed item -> flat dict, or None if it has no probabilities."""
    probs = _probabilities(match)
    if probs is None:
        return None
    clock = match.get("clock") or {}
    home_score, away_score = _score(match)
    return {
        "id": str(match.get("match_id") or match.get("id") or ""),
        "league": match.get("league") or "",
        "home": _team_name(match, "home"),
        "away": _team_name(match, "away"),
        "home_score": home_score,
        "away_score": away_score,
        "minute": clock.get("minute", match.get("minute")),
        "probs": probs,
    }


def extract_matches(payload):
    """Accept a bare list or the usual {'data'|'matches'|...: [...]} wrappers."""
    if isinstance(payload, list):
        items = payload
    elif isinstance(payload, dict):
        items = []
        for key in ("data", "matches", "results", "items", "live"):
            if isinstance(payload.get(key), list):
                items = payload[key]
                break
    else:
        items = []
    return [m for m in (normalize(i) for i in items if isinstance(i, dict)) if m and m["id"]]


# ---------- swing detection ----------

def biggest_swing(prev_probs, probs):
    """(side, delta_in_percentage_points) with the largest absolute move."""
    side = max(probs, key=lambda s: abs(probs[s] - prev_probs[s]))
    return side, (probs[side] - prev_probs[side]) * 100.0


class SwingDetector:
    """Alerts when a probability moves >= threshold pp from the baseline.

    The baseline is the last alerted snapshot (or first sighting), so a
    slow drift still alerts once it adds up, and one goal doesn't spam
    the group on every poll. A per-match cooldown caps alert frequency.
    """

    def __init__(self, threshold_pp=10.0, cooldown_seconds=300):
        self.threshold_pp = threshold_pp
        self.cooldown_seconds = cooldown_seconds
        self.baseline = {}   # match_id -> probs at last alert / first sighting
        self.last_alert = {}  # match_id -> epoch seconds

    def check(self, match, now=None):
        """Return (side, delta_pp, prev_probs) if this match should alert."""
        now = time.time() if now is None else now
        mid = match["id"]
        if mid not in self.baseline:
            self.baseline[mid] = match["probs"]
            return None
        side, delta = biggest_swing(self.baseline[mid], match["probs"])
        if abs(delta) < self.threshold_pp:
            return None
        if now - self.last_alert.get(mid, 0) < self.cooldown_seconds:
            return None
        prev = self.baseline[mid]
        self.baseline[mid] = match["probs"]
        self.last_alert[mid] = now
        return side, delta, prev


# ---------- message ----------

def format_alert(match, side, delta_pp, prev_probs):
    labels = {"home": match["home"], "draw": "Draw", "away": match["away"]}
    arrow = "▲" if delta_pp > 0 else "▼"
    minute = f"{match['minute']}'" if match.get("minute") is not None else "live"
    score = ""
    if match.get("home_score") is not None and match.get("away_score") is not None:
        score = f" {match['home_score']}-{match['away_score']}"
    pct = lambda p: f"{p * 100:.0f}%"
    card = f"{OPUAS_BASE}/card/{urllib.parse.quote(match['id'])}?utm_source=card_bot"
    lines = [
        f"⚡ <b>Win probability swing</b> {arrow} {abs(delta_pp):.0f} pts",
        f"<b>{html.escape(str(match['home']))} vs {html.escape(str(match['away']))}</b>"
        f"{score} · {minute}" + (f" · {html.escape(str(match['league']))}" if match["league"] else ""),
        f"{html.escape(str(labels[side]))}: {pct(prev_probs[side])} → <b>{pct(match['probs'][side])}</b>",
        f"Home {pct(match['probs']['home'])} · Draw {pct(match['probs']['draw'])} · Away {pct(match['probs']['away'])}",
        f'<a href="{card}">Match card</a> · Data: <a href="{OPUAS_LINK}">OPUAS</a>',
    ]
    return "\n".join(lines)


# ---------- network ----------

def http_json(url, headers=None, data=None, timeout=20):
    req = urllib.request.Request(url, headers=headers or {}, data=data)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_live(api_key):
    url = f"{OPUAS_BASE}/api/v1/matches/live-feed?status=live&limit=50"
    return extract_matches(http_json(url, headers={"X-API-Key": api_key}))


def send_telegram(token, chat_id, text):
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    body = urllib.parse.urlencode(
        {"chat_id": chat_id, "text": text, "parse_mode": "HTML",
         "disable_web_page_preview": "true"}
    ).encode()
    result = http_json(url, data=body)
    if not result.get("ok"):
        raise RuntimeError(f"Telegram rejected the message: {result}")
    return result


# ---------- demo / main ----------

DEMO_BEFORE = {"match_id": "demo1", "league": "Premier League",
               "teams": {"home": {"name": "Arsenal", "score": 0},
                          "away": {"name": "Chelsea", "score": 0}},
               "clock": {"minute": 61},
               "win_probability": {"home": 0.44, "draw": 0.31, "away": 0.25}}
DEMO_AFTER = dict(DEMO_BEFORE, clock={"minute": 63},
                  teams={"home": {"name": "Arsenal", "score": 1},
                         "away": {"name": "Chelsea", "score": 0}},
                  win_probability={"home": 0.71, "draw": 0.19, "away": 0.10})


def run_demo(threshold_pp):
    detector = SwingDetector(threshold_pp=threshold_pp, cooldown_seconds=0)
    for raw in (DEMO_BEFORE, DEMO_AFTER):
        match = normalize(raw)
        hit = detector.check(match)
        if hit:
            print(format_alert(match, *hit))
            return 0
    print("No swing at this threshold — try --threshold 5")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--demo", action="store_true",
                        help="print a sample alert from built-in data, no keys needed")
    parser.add_argument("--once", action="store_true", help="poll once and exit")
    parser.add_argument("--dry-run", action="store_true",
                        help="print alerts instead of sending them to Telegram")
    parser.add_argument("--threshold", type=float,
                        default=float(os.environ.get("THRESHOLD_PP", "10")),
                        help="swing size in percentage points that triggers an alert (default 10)")
    parser.add_argument("--poll-seconds", type=int,
                        default=int(os.environ.get("POLL_SECONDS", "120")),
                        help="seconds between polls (default 120 = 720 calls/day, "
                             "inside the OPUAS Free 1,000/day quota)")
    parser.add_argument("--cooldown-seconds", type=int,
                        default=int(os.environ.get("COOLDOWN_SECONDS", "300")),
                        help="minimum seconds between alerts for the same match (default 300)")
    args = parser.parse_args(argv)

    if args.demo:
        return run_demo(args.threshold)

    api_key = os.environ.get("OPUAS_API_KEY", "").strip()
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    missing = [name for name, val in
               [("OPUAS_API_KEY", api_key), ("TELEGRAM_BOT_TOKEN", token),
                ("TELEGRAM_CHAT_ID", chat_id)] if not val and not (args.dry_run and name != "OPUAS_API_KEY")]
    if missing:
        print(f"Missing environment variable(s): {', '.join(missing)}\n"
              f"Copy .env.example, fill it in, then: set -a; source .env; set +a\n"
              f"Just want to see it work? python3 bot.py --demo", file=sys.stderr)
        return 2

    detector = SwingDetector(args.threshold, args.cooldown_seconds)
    print(f"Watching live matches: alert at ≥{args.threshold:g} pts swing, "
          f"poll every {args.poll_seconds}s. Ctrl+C to stop.")
    while True:
        try:
            matches = fetch_live(api_key)
            for match in matches:
                hit = detector.check(match)
                if hit:
                    text = format_alert(match, *hit)
                    if args.dry_run:
                        print(text, "\n---")
                    else:
                        send_telegram(token, chat_id, text)
                        print(f"Alert sent: {match['home']} vs {match['away']}")
            print(f"[{time.strftime('%H:%M:%S')}] {len(matches)} live match(es) checked")
        except urllib.error.HTTPError as exc:
            hint = {401: "OPUAS key rejected — check OPUAS_API_KEY",
                    429: "rate/quota limit — raise POLL_SECONDS"}.get(exc.code, "")
            print(f"HTTP {exc.code} {hint}".strip(), file=sys.stderr)
        except Exception as exc:  # keep the bot alive through network blips
            print(f"Poll failed ({exc}); retrying next cycle", file=sys.stderr)
        if args.once:
            return 0
        time.sleep(args.poll_seconds)


if __name__ == "__main__":
    sys.exit(main())
