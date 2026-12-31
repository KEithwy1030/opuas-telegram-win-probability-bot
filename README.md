# OPUAS Telegram Win-Probability Bot

**Your group, your bot, live football win-probability swing alerts.**
When a live match's home/draw/away probability moves by 10+ percentage
points (a goal, a red card, a momentum flip), this bot posts one message
to your Telegram group:

> ⚡ **Win probability swing** ▲ 27 pts
> **Arsenal vs Chelsea** 1-0 · 63' · Premier League
> Arsenal: 44% → **71%**
> Home 71% · Draw 19% · Away 10%
> Match card · Data: OPUAS

Data comes from the [OPUAS live win probability API](https://opuas.kaimoweb.cloud/live-win-probability-api?utm_source=github_opuas-telegram-win-probability-bot)
(live win probability, xG, event timelines across the top-5 European
leagues, UEFA cups, Eliteserien and Superliga). The bot is a single
Python file, standard library only — no `pip install`, nothing to build.

## Setup (5 minutes)

You need two free things: a Telegram bot token and an OPUAS API key.

**1. Create your Telegram bot**

- Message [@BotFather](https://t.me/BotFather) → `/newbot` → pick a name
  and username. BotFather replies with your **bot token**.
- Add the bot to your group (group settings → Add members → your bot).
  It only needs permission to post messages.

**2. Get your group chat id**

- Send any message in the group, then open
  `https://api.telegram.org/bot<YOUR_TOKEN>/getUpdates` in a browser.
- Find `"chat":{"id":-1001234567890,...}` — that negative number is your
  **chat id**. (If `getUpdates` is empty, remove and re-add the bot, then
  send another message.)

**3. Get a free OPUAS API key**

- Go to the [free live win probability API page](https://opuas.kaimoweb.cloud/free-live-win-probability-api?utm_source=github_opuas-telegram-win-probability-bot)
  and claim the Free key with any email — no card. Free = 1,000 API
  calls/day, all endpoints; paid plans from $29/mo. No odds data. API docs: [opuas.kaimoweb.cloud/api-docs](https://opuas.kaimoweb.cloud/api-docs).

**4. Run it**

```bash
git clone https://github.com/KEithwy1030/opuas-telegram-win-probability-bot.git
cd opuas-telegram-win-probability-bot
cp .env.example .env        # fill in token, chat id, OPUAS key
set -a; source .env; set +a
python3 bot.py
```

That's it. The bot polls live matches every 120 seconds (720 calls/day,
inside the Free quota) and posts to your group on big swings. Keep it
running on any always-on box: a VPS, a Raspberry Pi, or a spare laptop.
For a permanent service, wrap it in systemd / tmux / `nohup python3 bot.py &`.

No keys yet? See a sample alert first — no network, no signup:

```bash
python3 bot.py --demo
```

## Data guides

- [Football Data API overview](https://opuas.kaimoweb.cloud/football-data-api?utm_source=github_opuas-telegram-win-probability-bot) — coverage, pricing (Free 1,000/day, no card; paid from $29/mo), endpoints
- [Live Win Probability API](https://opuas.kaimoweb.cloud/live-win-probability-api?utm_source=github_opuas-telegram-win-probability-bot) — minute-by-minute home/draw/away curve this bot polls
- [Free Live Win Probability API](https://opuas.kaimoweb.cloud/free-live-win-probability-api?utm_source=github_opuas-telegram-win-probability-bot) — free tier details, no credit card
- [xG API](https://opuas.kaimoweb.cloud/xg-api?utm_source=github_opuas-telegram-win-probability-bot) — every shot with xG, xGOT and coordinates
- [Pass Network API](https://opuas.kaimoweb.cloud/pass-network-api?utm_source=github_opuas-telegram-win-probability-bot) — player nodes + weighted pass edges per match
- [实时胜率 API（中文）](https://opuas.kaimoweb.cloud/zh/live-win-probability-api?utm_source=github_opuas-telegram-win-probability-bot) — 逐分钟主胜 / 平 / 客胜曲线
- [免费足球数据 API（中文）](https://opuas.kaimoweb.cloud/zh/free-football-data-api?utm_source=github_opuas-telegram-win-probability-bot) — 免费额度与接入说明

## Tuning

All optional, set in `.env` or as flags (`python3 bot.py --help`):

| Variable | Default | Meaning |
|---|---|---|
| `THRESHOLD_PP` | `10` | Swing size (percentage points) that triggers an alert. Lower = chattier. |
| `POLL_SECONDS` | `120` | Seconds between polls. 60s = 1,440 calls/day (needs a paid tier); 120s fits Free. |
| `COOLDOWN_SECONDS` | `300` | Minimum gap between two alerts for the same match. |

Other flags: `--once` (poll once and exit, handy for cron),
`--dry-run` (print alerts instead of sending — only needs the OPUAS key).

## How it works

- Polls `GET /api/v1/matches/live-feed?status=live` with your
  `X-API-Key` header.
- Keeps a baseline snapshot per match (first sighting, then each alert).
  A slow drift still alerts once it adds up past the threshold; one goal
  doesn't re-alert every poll.
- Sends via Telegram's `sendMessage` Bot API. Your token and key never
  leave your machine — there is no middleman server.

## Tests

```bash
python3 -m unittest test_bot -v
```

## Notes

- Win probability is a model estimate, not a prediction guarantee, and
  this bot posts data only — no betting advice.
- Alerts link to the OPUAS match card with `utm_source=card_bot` so the
  OPUAS team can see the template is being used. Fork it and change
  anything you like (MIT).

---

## 中文说明

群主自备 Telegram bot token + OPUAS Key，比赛胜率异动（默认 ≥10 个百分点）
自动发到你的群。单文件 Python、零依赖。

1. 找 [@BotFather](https://t.me/BotFather) 发 `/newbot` 拿到 token，把 bot 拉进群；
2. 群里发一条消息，浏览器打开 `https://api.telegram.org/bot<token>/getUpdates`，
   找到 `"chat":{"id":-100...}` 即群 chat id；
3. 到 [opuas.kaimoweb.cloud](https://opuas.kaimoweb.cloud/?utm_source=github_card_bot)
   免费领 API Key（任意邮箱、免绑卡，Free 1,000 次/天）；
4. `cp .env.example .env` 填三项，`set -a; source .env; set +a`，然后 `python3 bot.py`。

先看效果不用任何 key：`python3 bot.py --demo`。
