# Daily Game Discord Bot

A Discord bot that runs all day, draws five daily puzzle games at 6:00 AM New York time, reads players' share text, and keeps separate standings for each scored channel. It's built from "Word game Discord bot software requirements.md" (release 1).

## What it does

- **Midnight results.** At midnight New York time the day closes. The bot waits 30 seconds, rereads the day's messages, awards wins, and posts the day's results. When a week (Monday to Sunday), month or year also ends, those reports follow in that order.
- **6:00 AM games.** At 6:00 AM New York time the bot draws and announces the day's five games. It then rereads posts made since midnight, so a result for today's puzzle posted before 6:00 AM still counts if its game was drawn. The games post is pinned until that day's results go out, and the bot deletes Discord's "pinned a message" notice.
- **Reading results.** A message counts when its first line starts with a game's name as a whole word and it contains a valid score. Only the day's five games count, and only a player's first result per game, day and channel. Old puzzles are ignored (see [Puzzle numbers](#puzzle-numbers)). Each recorded result gets a ✅.
- **Scoring.** Wordle goes to the fewest guesses. X/6 ranks below every solve but still wins if nobody solved it. LinkedIn games go to the lowest time, with 60 seconds added when the share text doesn't say "no hints". freehand.fun (Classic mode only), Krillion, Noillirk and Jetish go to the highest score. Poople goes to the fewest steps, counting each hint as a step. Kabloom goes to the most questions out of 8, then the lowest time. Everyone tied for first gets a win.
- **Players** are tracked by Discord user ID. Changing your display name keeps your row.
- **Reliability.** A restart never makes a second draw or repeats a post. After an outage the bot scores missed days from channel history, then posts today's games (late, if it's already past 6:00 AM). If scoring fails, the draw still goes out on time and the failure is reported in the Testing channel.

### Commands

| Command | What it shows |
| --- | --- |
| `/today` | Today's five games and who has posted each one |
| `/standings` | Leaderboard for a day, week, month, year or all time, optionally for one game or category |
| `/score` | One player's wins by game (defaults to you) |
| `/games` | Every game, its category, link and whether it's in the draw |
| `/help` | All commands, or details and an example for one |
| `/admin weight` `game` `correct` `rescore` `popularity` `status` | Admin only (`ADMIN_USER_ID`) |
| `/simulate time` `midnight` `reset` `draws` `wipe` | Test copy only |

Replies are visible only to the person asking and have a **Share in channel** button. Commands use the standings of the channel they're run in and refuse to run anywhere else, so private results never show up in general.

## Project layout

```
dailygamebot/
  games/            one module per game, all extending games/base.py:Game
    catalog.py      the list of games: add a new game here
  engine.py         intake, midnight close, 6 AM draw, catch-up, corrections, rescoring
  db.py             SQLite schema and queries
  draw.py           weighted draw of five
  scoring.py        winners, standings, champions
  reports.py        text of every post
  discord_bot.py    Discord client, scheduler, message intake
  commands/         slash commands (player, admin, simulate, help)
  backup.py         nightly database copies
  tools.py          maintenance CLI (summary, check, selftest)
tests/              unit tests plus the release 1 acceptance tests against a fake Discord
```

## Setting up

### 1. Discord

1. Create the server and its channels
2. In the [Developer Portal](https://discord.com/developers/applications), create two applications: one for production and one for the test copy. For each:
   - Under **Bot**, turn on **Message Content Intent** and copy the token.
   - Under **OAuth2 → URL Generator**, choose the scopes `bot` and `applications.commands`, and the permissions View Channels, Read Message History, Send Messages, Send Messages in Threads, Add Reactions, Pin Messages and Use Slash Commands. Open the generated URL to invite the bot.
3. Give the test bot access to the Testing channel only.
4. Turn on Developer Mode (User Settings → Advanced) so you can right-click and copy server, channel and user IDs.

### 2. The LXC

Create a Debian/Ubuntu LXC with 1 core, 1 GB RAM and 8 GB disk (HST-2), on the LXC's own storage rather than the mergerfs pool. Install Docker and make sure it starts on boot:

```bash
curl -fsSL https://get.docker.com | sh
systemctl enable --now docker
```

If the LXC is unprivileged, turn on `nesting=1` (and `keyctl=1`) in Proxmox under Options → Features.

### 3. The bot

```bash
git clone <this repo> /opt/dailygamebot && cd /opt/dailygamebot
cp .env.example .env              # fill in the production token and IDs
cp .env.test.example .env.test    # fill in the test token and Testing channel
mkdir -p data/prod data/test && chown -R 1000:1000 data
docker compose up -d --build                              # production
docker compose --profile test up -d --build bot-test      # test copy
docker compose logs -f bot
```

Both services restart after a crash and come back when the LXC boots. Data lives in `data/prod` and `data/test`. Each holds `dailygamebot.sqlite3`, `backups/` (30 nightly copies) and `logs/` (30 days of logs).

Start the production bot before midnight on December 31, 2026. With `FIRST_DAY=2027-01-01` it stays quiet until then, and the first draw goes out at 6:00 AM on January 1.

### Configuration (`.env`)

| Variable | Meaning |
| --- | --- |
| `DISCORD_TOKEN` | Bot token. Kept out of git and scrubbed from logs |
| `GUILD_ID` | The server, where slash commands are registered |
| `ADMIN_USER_ID` | The only user who can run `/admin` and `/simulate` |
| `SCORED_CHANNELS` | `label:channel_id` pairs, comma separated, such as `private:123,general:456` |
| `ALERT_CHANNEL_ID` | Where failures are reported (the Testing channel) |
| `FIRST_DAY` | First scored day. If empty, the day the bot first runs |
| `TEST_MODE` | `true` turns on `/simulate` (set automatically for `bot-test`) |
| `BOT_VERSION` | The image tag compose builds and runs |

## Puzzle numbers

INT-7 compares the puzzle number in the share text with the one expected for the day. This matters most for LinkedIn games, which release at midnight Pacific (3:00 AM New York). A LinkedIn result posted between midnight and 3:00 AM is yesterday's puzzle, and it mustn't use up the player's first result.

- **Wordle** is anchored already (#0 = June 19, 2021).
- **freehand.fun, Krillion, Noillirk, Jetish, Poople and Kabloom** are anchored already, in their modules.
- **Noillirk** releases its next puzzle at 7:00 PM New York time (8:00 PM in summer). A result for that new puzzle is ignored that evening; the player can post it again the next day if Noillirk is drawn.
- **LinkedIn games** are anchored in their modules too, using their Dec 24, 2026 numbers. If LinkedIn ever skips or renumbers a puzzle, the bot will ignore that game's results. To fix it, copy the number from that day's share text after 3:00 AM New York time, update `anchor` in the game's module with that number and date, and rebuild with `docker compose up -d --build bot`.
- If a share text has no puzzle number, or a new game has no anchor yet, the bot uses the release time instead. LinkedIn posts made before 3:00 AM New York time are then ignored.

## The test copy and acceptance tests

The test copy is a separate service with its own Discord application, token and database (`data/test`). It can only see the Testing channel. `/simulate` shifts its clock, and message timestamps shift with it:

| Command | Effect |
| --- | --- |
| `/simulate time when:2027-01-03 23:59:30` | Sets the bot's clock (New York time). Anything due, such as the midnight results or the 6 AM draw, runs right away |
| `/simulate midnight` | Jumps to just after the next midnight and posts the day's results. To see the new games, run `/simulate time when:<that day> 06:00` |
| `/simulate reset` | Back to real time. Run `/simulate wipe confirm:True` **after** it, not before, or the bot stays quiet until real time catches up |
| `/simulate draws count:100` | Runs draws without saving them and shows how often each game came up |
| `/simulate wipe confirm:True` | Deletes all test results, wins, draws and players |

The bot remembers every clock change, so a message keeps the simulated time it was posted at even after later jumps, and the simulated time survives a restart.

For the CMD-3 test, create two threads in Testing and list both in the test copy's `SCORED_CHANNELS`, so it has two sets of standings.

How to run each acceptance test with the test copy:

| Test | How |
| --- | --- |
| Restart right after the draw | `/simulate midnight`, `/simulate time when:<that day> 06:00`, then `docker compose restart bot-test`. The draw shouldn't change or be posted again |
| Games post is pinned, then unpinned | After a draw, check the channel's pins; there should be no "pinned a message" notice. Run `/simulate midnight` and the pin is gone. `/simulate time when:<that day> 06:00` pins the new post |
| Weight 0 → absent from 100 draws | `/admin weight game:Zip value:0`, then `/simulate draws count:100` |
| Wordle 4/6 then 3/6 | Post both. Only the first gets ✅; check `/today` |
| Yesterday's Zip at 1 AM, today's at 9 AM | `/simulate time when:<day> 01:00`, post yesterday's share text (no ✅); `/simulate time when:<day> 09:00`, post today's (✅) |
| Game outside the five | Post it. No ✅, nothing stored |
| 11:59:59 PM vs 12:00:00 AM | `/simulate time when:<day> 23:59:50`, post one, wait about 10 seconds, post another |
| Display name change | Change your server nickname midweek and post. `/standings` shows one row |
| Tie / sole X/6 | Post equal results from two accounts / one X/6, then `/simulate midnight` |
| Rescore twice | `/admin rescore date:<day>` → Save, twice; `/standings` is unchanged |
| Outage 11 PM–8 AM | `/simulate time when:<day> 23:00`, `docker compose stop bot-test`, post a result, start the bot again, `/simulate time when:<next day> 08:00` |
| Sunday that is Dec 31 | `/simulate time when:2028-12-31 23:59:00` and wait about 90 seconds for the four reports, then `/simulate time when:2029-01-01 06:00` for the games |
| `/standings` private from general | Run it in each thread. Each shows only its own standings |
| Non-admin runs `/admin weight` | Refused, nothing changes |
| Restore last night's backup | See below |

The same scenarios also run offline as automated tests:

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
pytest
```

## Backups and restore

Each morning, right after the 6:00 AM draw, the bot copies the database to `data/<prod|test>/backups/dailygamebot-YYYY-MM-DD.sqlite3`, checks the copy's integrity, and deletes copies older than 30 days. A failed backup is reported in Testing. To test a restore (REL-5):

```bash
docker compose exec bot python -m dailygamebot.tools summary > before.txt
scripts/restore_backup.sh data/prod/backups/dailygamebot-2027-01-05.sqlite3 prod
docker compose exec bot python -m dailygamebot.tools summary > after.txt
diff before.txt after.txt     # no output means all standings match
```

## Releases and rollback

Tag each release in git and set the same version in `.env`:

```bash
git tag v1.0.1 && sed -i 's/^BOT_VERSION=.*/BOT_VERSION=1.0.1/' .env
docker compose up -d --build bot
```

Each version builds its own image (`dailygamebot:1.0.1`). To go back, set `BOT_VERSION` to the earlier version and run `docker compose up -d bot` (no `--build`), or `git checkout v1.0.0` and rebuild.

## Adding a game

1. Collect real share text for a good result, a poor result and a failure; what wins and any penalty; when new puzzles release and whether the share text has a puzzle number; and the link.
2. Replace the game's placeholder module in `dailygamebot/games/` with a class that extends `Game` (or `LinkedInTimedGame` or `HighScoreGame`), sets `scoring_ready = True`, and lists its `samples`. Override `determine_winners` if lower isn't better.
3. If it's a new game rather than a placeholder, add it to `CATALOG` in `games/catalog.py`. No database change is needed.
4. Run `pytest` and `python -m dailygamebot.tools selftest`. A game whose samples fail can't be built into the image, drawn or turned on (GAM-5).

## Before launch

- [ ] Replace the best-guess sample share texts with real ones. `python -m dailygamebot.tools selftest` lists how many each game still has. Tango, Queens, Crossclimb, Patches and Wend currently use only guessed formats.
- [ ] Pass the acceptance tests with the test copy.
