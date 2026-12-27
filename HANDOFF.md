# Handoff: Daily Game Discord Bot

Last updated Dec 27, 2026. This note lets the next agent pick up the work without the original conversation.

## What this project is

A Discord bot that runs all day in its own server. Just after midnight New York time it scores the day's five games and posts the results. At 6:00 AM it draws and posts the new day's five. It replaces an older once-a-day GitHub Actions bot ([WordGameAsyncDiscordBot](https://github.com/mmcgov3/WordGameAsyncDiscordBot)), which keeps running separately until Matthew turns it off.

- **Source of truth:** `Word game Discord bot software requirements.md` in this folder. Requirement IDs (SEL-, INT-, SCR-, RPT-, CMD-, ADM-, GAM-, HST-, REL-) are cited in code comments and tests.
- **Usage docs:** `README.md` covers setup, deployment, the test copy, acceptance tests, backups, releases and adding a game.
- **Target:** first scored day is **January 1, 2027**. The production bot must be running before midnight on Dec 31, 2026.

## Decisions Matthew made (don't re-ask)

| Question | Answer |
| --- | --- |
| Share text for Tango, Queens, Crossclimb, Patches and Wend | **Best guesses for now**, marked `real=False`; Matthew will supply real ones. Two real ones are now in hand (see "Real LinkedIn share texts") |
| How the test copy simulates time | **Clock offset + `/simulate` commands** (time, midnight, reset, draws, wipe) |
| 2026 archive import | **None.** Starting from scratch, with players tracked by Discord user ID. `/archive` and the `archive_2026` table were **dropped** (this departs from the requirements doc) |
| When posts go out (Dec 24) | **Results, plus any week/month/year reports, just after midnight** (about 12:00:30 AM, so the full day counts). **The five games at 6:00 AM** the day they're played |
| Results posted between midnight and 6:00 AM | **They count** if they're for today's puzzle and that game is drawn. The bot picks them up when it rereads after the draw |
| Poured and Halved (Dec 24) | **Dropped**, along with the "Freehand fun" category. Replaced by **freehand.fun** (Other daily) |
| Other daily scoring (Dec 24) | freehand.fun: highest /150, **Classic mode only**. Krillion, Noillirk, Jetish: highest. Poople: fewest steps, **+1 per hint**. Kabloom: most /8, then lowest time on the ⏱️ line whatever its wording (no time loses to any time), then shared. All on at weight 1. Samples: `OtherDailyScores.md` |
| Pinning the games post (Dec 24) | **Pinned at the draw, unpinned once that day's results are posted.** The bot deletes Discord's "pinned a message" notice. If results are late past 6 AM, **yesterday's post stays pinned until they go out**, so two can be pinned for a while |
| Post wording | Matthew edits `reports.py` himself (he reworded the games and results posts on Dec 24, dropping the date and categories from the games post). **Keep his wording.** If he changes it again, update the tests; `GAMES_POST` in `tests/conftest.py` holds the phrase that marks a games post |
| Git | **Leave it alone.** The folder is not a git repo. Don't init, commit or tag unless Matthew asks |

## Choices made without asking (all changeable)

- `/standings` and `/score` default to the current **month**. The "day" period with no date means **yesterday**, because today isn't scored yet.
- Names appear as **plain bold text**, not `<@id>` mentions (RPT-6).
- `/today` shows who has posted, never their scores.
- **First result counts (INT-5):** if a reread finds an *earlier* post than the one already stored, the earlier one replaces it, unless the admin has corrected or voided that result.
- **Closed days:** after a day is scored, new results for it are only picked up through `/admin rescore`.
- **INT-7:** if the game has a puzzle anchor and the share text has a number, the numbers must match. Otherwise the post must come after the game's release time (LinkedIn: midnight Pacific, which is 3 AM New York). Without anchors, LinkedIn posts made before 3 AM New York are ignored.
- `/admin` commands are visible to everyone in Discord but refuse anyone other than `ADMIN_USER_ID`. Only Matthew can use `/simulate` either.
- No privileged Members intent. Display names update whenever a player posts in a scored channel or is picked in a command.
- The test copy can only see the Testing channel. For the CMD-3 test, list two **threads** in Testing as scored channels.
- **GAM-5 enforcement:** a game's `samples` must pass at startup, or it can't be drawn or turned on, and the Docker build fails (`tools selftest`). Best-guess samples currently count as passing.

## Code map

```
dailygamebot/
  __main__.py       entry point: python -m dailygamebot (reads env, logging, DB, clock)
  config.py         env vars → Config (DISCORD_TOKEN, GUILD_ID, ADMIN_USER_ID, SCORED_CHANNELS, ...)
  engine.py         core logic, Discord-free (talks to a Gateway protocol):
                      evaluate()/handle_message()/reread()  intake rules
                      tick() → close_day() → sync_pins() → ensure_draw() → sync_pins()
                        → reread today → backup
                      correct(), preview_rescore()/apply_rescore()
  discord_bot.py    discord.py client, DiscordGateway, 5-second scheduler loop, on_message
  db.py             SQLite schema + queries (results, wins, daily_draws, posts, pins, change_log, meta, ...)
  games/            base.py (Game ABC, Result, Sample, PuzzleAnchor), linkedin.py (timed base),
                    highscore.py (highest-score base), one module per game, catalog.py (CATALOG list)
  draw.py           weighted draw without replacement
  scoring.py        winners per game, standings, champions
  reports.py        all post text, split_message (1900-char chunks)
  timeutil.py       NY days/DST, periods (Mon–Sun weeks), Clock with offset segments
  commands/         player.py, admin.py, simulate.py, help.py, common.py (reply + Share button, errors)
  backup.py         nightly SQLite backup API copy, 30-day prune
  tools.py          CLI: summary | check | selftest
OtherDailyScores.md          Matthew's real share texts for the six other-daily games (Dec 24, 2026)
tests/              conftest.py (FakeGateway + Harness), test_acceptance.py, test_games.py, test_units.py
Dockerfile, docker-compose.yml (services bot and bot-test [profile "test"]), scripts/restore_backup.sh
```

### How the daily cycle works

- `tick()` runs every 5 seconds and is idempotent:
  1. It closes every day from `meta.last_closed_day + 1` up to yesterday. Yesterday waits until 30 seconds after midnight.
  2. From 6:00 AM (`DRAW_AT` in `timeutil.py`), it ensures today's draw exists and is announced.
  3. After the draw, once per day and after every reconnect, it rereads today's history.
  4. It makes the daily backup. This stays after the draw so that restoring the copy can't cause a second draw.
- **Never posts twice:** the `posts` table records `(day, channel, kind)` for draw, day, week, month and year posts. `scored_days` records which days are scored, and `daily_draws` holds one row per date.
- **Scoring failure:** the draw still goes out, an alert goes to `ALERT_CHANNEL_ID` (deduplicated for 30 minutes), and the close retries after 5 minutes.
- **Pins (RPT-7):** `ensure_draw()` saves each games post's message ID in the `pins` table. `sync_pins()` then pins it, or unpins it and drops the row once that day's `day` report is in `posts`. Failures alert once per post and retry every 5 minutes; they never block anything else. `on_message` in `discord_bot.py` deletes the bot's own pin notices. `/simulate wipe` unpins before it clears the table.
- **A missed day with no draw** is recorded as `[]` with the note `offline` (REL-3).
- **Simulated clock:** `Clock` keeps a list of `(real_start, offset)` segments, persisted in `meta.clock_segments` (test mode only). A message's simulated time is fixed by the segment it was posted in, and history rereads query every matching real-time range. This keeps the outage test working across clock jumps.

## Current status

Release 1 code is complete, except for the dropped archive. Two live runs in Discord worked, both before pinning was added. No code change is half-finished.

**Done on Dec 24:**
- Split the daily posts: results just after midnight, games at 6:00 AM.
- Added scoring for Sumbreak (standard LinkedIn rules; backtracks don't matter) and the six other-daily games. All **14 games** are scored and in the draw at weight 1, with no placeholders left.
- Added pinning of the daily games post.
- Updated the requirements doc and README to match.

**Automated tests:** 113 passing, and `tools selftest` passes for all 14 games. The tests include offline versions of all 15 acceptance tests.

**Confirmed in real Discord** (from the test bot's log and database, Dec 24):
- It connected and synced 7 slash commands, then drew and announced five games.
- It recorded real posts for Krillion, Poople, Crossclimb, Queens, Wordle and Jetish with the right scores, including two players posting in the same channel.
- After a jump to simulated midnight, it closed and scored the day and posted the results.

**Not yet verified:**
- **Pinning, in real Discord.** The bot's role needs the **Pin Messages** permission, which the original invite didn't include (Server Settings → Roles → the bot's role). It's separate from Manage Messages. A missing permission shows up as an alert in Testing
- The simulated 6:00 AM draw that follows a midnight close, in real Discord
- Ties, and separate standings in two channels, in real Discord
- The rest of the README's acceptance tests on the test copy
- The Docker image build (Docker isn't installed on Matthew's laptop)
- Real share texts for: a LinkedIn result **with hints used**, Kabloom below 8/8, Poople with hints, and Wordle X/6. The Kabloom and Poople formats were read from the sites' own code

### Real LinkedIn share texts, not yet in the code

These were posted in Testing on Dec 24, 2026, all after 3 AM New York time, and all parsed correctly. The full texts are in `results.text` in `data/test/dailygamebot.sqlite3`, but `/simulate wipe` deletes them, so they're copied here:

```
Crossclimb #968 | 0:45 with no mistakes & no hints
Fill order: 1️⃣ 2️⃣ 3️⃣ 4️⃣ 5️⃣ ⬆️ ⬇️ 🪜
🏅 I achieved Star status today!
lnkd.in/crossclimb.
```

```
Queens #968 | 0:33 with no hints
First 👑s: 🟥 🟨 ⬜ 
🏅 I’m on a 144-day win streak!
lnkd.in/queens.
```

```
Queens #968 | 0:19 with no mistakes & no hints
First 👑s: 🟥 🟨 ⬜ 
🏅 I achieved Champion status today!
lnkd.in/queens.
```

```
Crossclimb #968 | 0:30 🪜 with no hints
🏅 I'm smarter than 99% of Briannas today!
#AreYouSmarterThanBrianna
lnkd.in/crossclimb
```

**Anchors (Dec 27):** all seven LinkedIn games are now anchored in their modules, and `config/puzzle_anchors.toml` and its loader are gone. Numbers for Dec 24, 2026: Zip 647, Tango 808, Queens and Crossclimb 968, Patches 282, Wend 199, Sumbreak 37. Queens and Crossclimb come from the texts above; the others were worked out from numbers that answer sites published for nearby dates.

### Notes on the other-daily games

- **Anchors** are in each module and were checked against the site's own numbering or a published puzzle date.
- **Kabloom** packs its score and time into the single stored `value` (questions missed × 10,000 + seconds), so there was no database change.
- **Noillirk** resets at 7 PM New York time (8 PM in summer). Evening results for the new puzzle are ignored, and the player must post again the next day if it's drawn.
- **Jetish** share texts start with "Plain". The site says that name may change, so check the format if results stop being recorded.
- **Unused rows:** the test database's `games` table still has `halved`, `poured`, `krilliion` and `jettish`. The bot ignores them.

### Matthew's setup

- A test Discord application and server exist. `.env.test` is filled in and works: one scored channel (Testing), alerts to the same channel, `TEST_MODE=true`, `FIRST_DAY` empty.
- `./venv` (Python 3.14) has the runtime packages but **not pytest**. Install `requirements-dev.txt` first.
- **The test bot's clock is still simulated**, just after midnight on Dec 25 (it was still running the pre-pinning code when this was written, and needs a restart). Use "return to real time" under the `/simulate` gotchas before testing with real share texts.
- **Security:** the test bot token appeared in an earlier conversation. Recommend that he reset it (Developer Portal → Bot → Reset Token) if he hasn't. Never print `.env*` contents.

### Running locally

```bash
cd ~/Projects/DailyGameDiscordBot
source venv/bin/activate
set -a; . ./.env.test; set +a
DATA_DIR=./data/test python -m dailygamebot      # Ctrl+C to stop
pip install -r requirements-dev.txt && pytest    # tests
python -m dailygamebot.tools selftest            # game sample status
```

Pass `DATA_DIR` on the command line only. Putting it in `.env.test` would break the Docker service, which uses `/data`.

## Next steps (in order)

1. **Check pinning in Discord.** Matthew grants Pin Messages and restarts the bot, then follows the pin row in the README's acceptance table. The production bot's invite needs the permission too.
2. **Add the four real LinkedIn texts above.** Put the texts in the `samples` of `games/queens.py` and `games/crossclimb.py` with `real=True`.
3. **Ask Matthew for the rest:** one real share text each for Tango, Patches and Wend. Also ask for the unseen formats listed under "Not yet verified".
   - Replace the guessed samples. If a real format differs, fix the parser in `games/linkedin.py` and add tests.
4. **Finish the acceptance tests on the test copy.** The README has steps for each. For CMD-3, create two threads in Testing and set `SCORED_CHANNELS=test-private:<id>,test-general:<id>`. Fix anything that behaves differently from the offline tests.
   - **If the bot won't start:** `PrivilegedIntentsRequired` means Message Content Intent is off; error `50001` means it can't see the channel.
5. **Deploy to the Proxmox LXC** (README "Setting up"):
   - Install Docker, then run `mkdir -p data/prod data/test && chown -R 1000:1000 data`.
   - Create `.env` from `.env.example` with the **production** app's token, the private and general channel IDs, `ALERT_CHANNEL_ID` set to Testing, `FIRST_DAY=2027-01-01` and `BOT_VERSION=1.0.0`.
   - Run `docker compose up -d --build`. Confirm the image builds, since the `selftest` step runs during the build.
6. **Test a backup restore** on the LXC (REL-5): compare `tools summary` output before and after `scripts/restore_backup.sh`.
7. **Start production before midnight Dec 31, 2026.** Invite the players. The old bot must keep running through Jan 2, 2027 for its yearly recap.
8. **Releases (HST-7):** suggest `git init` plus tags when Matthew is ready, but only with his go-ahead.

### Later releases (from the requirements doc)

- **Release 2:** pinned games list and pinned commands list kept current in their channels; scoring for any new games. Each needs real share text, rules, release time, puzzle-number info and a link. See README "Adding a game".
- **Release 3:** announcements, polls on adding, keeping or removing games, and bug reports through a command.

## Gotchas when testing with `/simulate`

- `/simulate midnight` leaves the clock at 12:00:31 AM and posts results only. Run `/simulate time when:<date> 06:00` to get the new games. **LinkedIn results posted before simulated 3 AM are ignored.**
- Wordle was 2,014 on Dec 24, 2026. `Wordle 3/6` with no number skips that check.
- Jumping several days ahead turns the skipped days into "no games drawn (offline)" days. Step through each day with `/simulate midnight`, then `/simulate time when:<date> 06:00`.
- **To return to real time, run `/simulate reset`, then `/simulate wipe confirm:True`.** The order matters: a wipe sets the first day to the bot's current date, so wiping while the clock is ahead leaves the bot quiet until real time catches up. (An earlier version of this note had it backwards.)
- `/simulate wipe` also redraws today's games. To test a particular game, set its weight to 10, wipe, then set it back to 1. Wipe keeps weights.
- Every numbered share text must match the **simulated** date, for all games with anchors.
- The weekly report posts after a Sunday closes. Dec 31, 2026 closes the month and year (it's a Thursday). The tests use Sunday Dec 31, 2028 for the case where all four reports post together.

## Known limitations and ideas

- **Display names** go stale for players who never post again (no Members intent).
- **`/score player:`** needs the player to still be a server member.
- **`/admin correct` and `/admin rescore`** act on the channel they're run in.
- **Backups** run right after the 6:00 AM draw, named by the (simulated) date.
- **Local Python is 3.14; the Docker image uses 3.13-slim.** The code needs 3.12 or newer.
- **Harmless startup warnings:** discord.py prints that PyNaCl and davey are missing (they're only needed for voice).
