# Word game Discord bot: software requirements

Dec 23, 2026 · @Matthew

## Purpose and scope

The new bot runs all day on the Proxmox mini PC, draws five games every morning at 6:00 AM, and scores only those five. It lives in a new Discord server and is based on the GitHub Actions job in [WordGameAsyncDiscordBot](https://github.com/mmcgov3/WordGameAsyncDiscordBot), which wakes once a day, scores seven games and exits. The old bot keeps running in its own server until Matthew stops it. The target first scored day for the new bot is January 1, 2027.

These decisions are settled and the requirements below follow from them.

| Topic | Decision |
| --- | --- |
| Scoring day | Midnight to midnight, New York time |
| Daily games | Five, drawn at random with adjustable weights, the same in both scored channels |
| Daily posts | Yesterday’s winners just after midnight; today’s five games at 6:00 AM |
| Results for other games | Ignored and not stored |
| Repeat posts | The first result counts |
| Private and general channels | Separate standings; a result counts only where it is posted |
| Easy wins | A sole player wins; a failed Wordle wins if nobody solved it |
| Week | Monday through Sunday |
| 2026 totals | Archived and viewable; new standings start at zero |
| Technology | Python, SQLite, and Docker in its own LXC |

The first release covers the daily draw, scoring, standings, lookup commands and help. Pinned lists, polls, announcements, bug reports and scoring for new games come later.

## Channels and roles

Two channels are scored for real, one is for testing, and the rest carry information.

| Channel | Purpose | What the bot does | Release |
| --- | --- | --- | --- |
| Private | Matthew and Brianna, 1v1 | Scores, reports, answers commands | 1 |
| General | Anyone who wants to play | Scores, reports, answers commands | 1 |
| Testing | Matthew tries changes before production | Runs the test copy of the bot; receives failure alerts | 1 |
| Current games | Pinned list of games with links | Keeps the pinned message current | 2 |
| Commands | Pinned list of commands | Keeps the pinned message current | 2 |
| Announcements | News and new games of interest | Posts messages Matthew writes | 3 |
| Polling | Votes on adding, keeping or removing games | Opens polls and reports results | 3 |
| Bug reports | Members report problems | Collects reports through a command | 3 |

There are two roles. Players post results and look up scores. The admin, Matthew only, also changes weights, turns games on or off, and corrects results.

## The daily cycle

The day’s results go out just after midnight and the new games go out at 6:00 AM, both New York time. Steps 1 to 4 happen at midnight, and steps 5 and 6 at 6:00 AM.

1. The day closes. A post counts if Discord stamped it before 12:00:00 AM.
2. The bot waits 30 seconds, then rereads the day’s messages in each scored channel to catch anything it missed.
3. It awards wins for the five games and saves them.
4. It posts the day’s results. If a week, month or year also ended, those winners follow.
5. At 6:00 AM, it draws and saves the new day’s five games, then posts them in both channels.
6. It checks messages posted since midnight, so a result shared before the announcement still counts if its game was drawn.

A scoring failure must not hold up the new games. The bot posts the draw on time, alerts the admin and retries the scoring.

### LinkedIn puzzles change at 3:00 AM

LinkedIn releases new puzzles at [midnight Pacific Time](https://www.linkedin.com/help/linkedin/answer/a6863543), which is 3:00 AM in New York. A LinkedIn result posted between midnight and 3:00 AM is therefore usually yesterday’s puzzle. Because the first result counts, that old puzzle would otherwise block the player’s real result later in the day.

The bot avoids this by checking the puzzle number in the share text (requirement INT-7).

## Functional requirements

All requirements in this section belong to release 1.

### Choosing the daily games

| ID | Requirement |
| --- | --- |
| SEL-1 | At 6:00 AM New York time, draw five different games and use the same five in the private and general channels. |
| SEL-2 | Draw only from games that are turned on, have finished scoring, and have a weight above 0. |
| SEL-3 | Give each game a whole-number weight from 0 to 10, starting at 1. Draw one game at a time, with each remaining game’s chance proportional to its weight. |
| SEL-4 | Let the admin change a weight by command. The change applies from the next draw, without a restart. |
| SEL-5 | Save the draw before announcing it. A restart must never produce a second draw for the same day. |
| SEL-6 | If fewer than five games are eligible, use all of them and alert the admin. |
| SEL-7 | Announce the five games, each with its link. |

Weights will have a moderate effect at launch, with five of 14 games drawn daily. At equal weights each game appears on about 36% of days. Doubling one game’s weight raises it to about 57%. The effect grows as more games join.

### Reading results

| ID | Requirement |
| --- | --- |
| INT-1 | Read messages in the scored channels as they are posted, and skip posts from bots. |
| INT-2 | Treat a message as a result only when its first line starts with the game’s name as a whole word and the rest contains a valid score. The current bot would accept “Zipped through that in 0:30” as a Zip result. |
| INT-3 | Identify players by Discord user ID and show their current display name. A name change must not start a new row, as it does today. |
| INT-4 | Count a result only in the channel where it was posted. |
| INT-5 | Keep the first valid result per player, game, day and channel. Ignore later ones. |
| INT-6 | Ignore results for games outside the day’s five, and do not store them. |
| INT-7 | Compare the puzzle number with the one expected for that date. Ignore a result for an older puzzle, and do not let it use up the player’s first result. For games without a number, use the game’s release time. |
| INT-8 | Add a check mark reaction to each result that is recorded. |
| INT-9 | Keep a recorded result unchanged if its message is later edited or deleted. Only the admin can correct or void it. |
| INT-10 | On startup and before scoring, reread channel history for anything posted while the bot was offline. |

### Scoring

| ID | Requirement |
| --- | --- |
| SCR-1 | Wordle: the fewest guesses wins. A failed puzzle (X/6) ranks below every solve but still wins if nobody solved it. |
| SCR-2 | LinkedIn games: the lowest time wins. Add 60 seconds when the share text does not say “no hints”. |
| SCR-3 | Give every player tied for first a full win. |
| SCR-4 | Give the win to a sole player. Award nothing when nobody played. |
| SCR-5 | Score each channel and day once. Rescoring a day replaces its wins and never adds to them. |
| SCR-6 | Calculate day, week, month, year and all-time totals from the stored wins, for all games, one game or one category. |
| SCR-7 | Run weeks Monday through Sunday. Months and years follow the calendar, so a week can span two months. |
| SCR-8 | Name the player with the most wins as champion of each week, month and year. Tied players share it. |

The first week may be short. A January 1, 2027 launch falls on a Friday, so that week would run three days, through January 3.

### Reports

| ID | Requirement |
| --- | --- |
| RPT-1 | Daily: show each game’s winners and best result, wins per player, and the current week and month standings. |
| RPT-2 | Weekly: after Sunday closes, post the champion and final standings, broken down by game. |
| RPT-3 | Monthly and yearly: do the same after the last day closes. |
| RPT-4 | When several periods end together, post day, week, month and year in that order just after midnight. The new games follow at 6:00 AM. |
| RPT-5 | Split long reports across messages. The current bot cuts reports off at 1,900 characters. |
| RPT-6 | Show names without sending mention notifications. |
| RPT-7 | Pin each day’s games post when it goes out, and unpin it once that day’s results are posted. If results are late, it stays pinned until they go out, even after the next games are pinned. Delete Discord’s “pinned a message” notice. A pinning failure alerts the admin and never delays games or results. |

### Commands

Players use Discord slash commands, which show their options as people type.

| Command | What it shows |
| --- | --- |
| /today | Today’s five games and who has posted each one |
| /standings | The leaderboard for a chosen period, optionally for one game or category |
| /score | One player’s wins by game for a chosen period; defaults to the person asking |
| /games | Every supported game, its category, its link and whether it is in the draw |
| /archive | 2026 standings by month or for the full year |
| /help | All commands, or details and an example for one command |

| ID | Requirement |
| --- | --- |
| CMD-1 | Show replies only to the person asking, with an option to share them in the channel. |
| CMD-2 | Use the standings of the channel where the command is run. |
| CMD-3 | Never show private channel results, or its 2026 archive, anywhere else. |
| CMD-4 | Explain what went wrong when a command is misused, with a correct example. |

### Admin commands

| Command | What it does |
| --- | --- |
| /admin weight | Views or changes a game’s weight |
| /admin game | Turns a game on or off for future draws |
| /admin correct | Fixes or voids one recorded result, then rescores that day |
| /admin rescore | Rereads and rescores a past day, showing the changes before saving them |
| /admin popularity | Shows average players per day drawn for each game, to guide weights |
| /admin status | Shows uptime, last scored day, next draw and last backup |

| ID | Requirement |
| --- | --- |
| ADM-1 | Accept admin commands only from Matthew’s Discord user ID. |
| ADM-2 | Log every admin change with the time, old value and new value. |
| ADM-3 | Post a short correction in the channel when a fix changes a winner already announced. |

## Game catalog

Fourteen games are ready to score at launch. A game added later starts as a placeholder and stays out of the draw until its rules are agreed.

| Ready at launch | Category | Winning result |
| --- | --- | --- |
| Wordle | Other daily | Fewest guesses |
| Zip | LinkedIn | Lowest time |
| Tango | LinkedIn | Lowest time |
| Queens | LinkedIn | Lowest time |
| Crossclimb | LinkedIn | Lowest time |
| Patches | LinkedIn | Lowest time |
| Wend | LinkedIn | Lowest time |
| Sumbreak | LinkedIn | Lowest time |
| [freehand.fun](https://freehand.fun/) | Other daily | Highest score out of 150; Classic mode only |
| [Krillion](https://krillion.io/) | Other daily | Highest score |
| [Noillirk](https://playdaily.org/noillirk) | Other daily | Highest metres |
| [Jetish](https://jetish.com/) | Other daily | Highest metres (its share text says “Plain”) |
| [Poople](https://poople.io/) | Other daily | Fewest steps, plus 1 per hint |
| [Kabloom](https://kabloom.io/) | Other daily | Most out of 8, then lowest time; still tied, both win |

Noillirk releases its next puzzle at midnight UTC, which is 7:00 PM in New York (8:00 PM in summer). A Noillirk result for that new puzzle does not count until the next day.

To finish a placeholder, collect the following:

- Real share text for a good result, a poor result and a failure
- What wins, whether higher or lower is better, and any penalty
- When a new puzzle releases, and whether the share text has a puzzle number
- The game’s link

### Game module requirements

| ID | Requirement |
| --- | --- |
| GAM-1 | Every game extends one abstract base class. In Python this fills the role of a class with pure virtual methods. |
| GAM-2 | The base class picks winners by comparing results, and a game can override that step. |
| GAM-3 | Adding a game takes one new module and one catalog entry, with no database change. |
| GAM-4 | A placeholder loads without errors, appears in /games as “coming soon”, and cannot be drawn. |
| GAM-5 | A game needs passing tests against real share text before it can be turned on. |

```python
class Game(ABC):
    key: str
    name: str
    category: str
    url: str
    scoring_ready: bool = False

    @abstractmethod
    def parse(self, text: str) -> Result | None:
        """Return the result in a share text, or None if there isn't one."""

    @abstractmethod
    def expected_puzzle(self, day: date) -> int | None:
        """Return the puzzle number for a date, or None if unnumbered."""

    @abstractmethod
    def format(self, result: Result) -> str:
        """Return the result as players expect to see it, such as 3/6."""

    def determine_winners(self, results: list[Result]) -> list[Result]:
        """Return every result tied for best. Lower is better by default."""
        best = min((r.value for r in results), default=None)
        return [r for r in results if r.value == best]
```

## Design, data and hosting

*Diagram: The bot runs in one LXC and keeps all its data in one SQLite file (Main parts of the bot and what passes between them)*

+ Dedicated LXC on the mini PC
  + Message intake · reads posts, fills gaps
  + Commands · answers score lookups
  + Daily jobs · close, score and post at midnight; draw at 6:00 AM
  + Game modules · one per game, shared base
  + Scoring · awards and totals wins
  + Daily draw · weighted pick of five
  + SQLite file · results, wins, draws, weights, 2026 archive; copied nightly
+ Discord · private and general channels
+ Discord → Message intake: posts
+ Discord ↔ Commands: lookups
+ Daily jobs → Discord: reports
+ Message intake → Game modules
+ Commands → Scoring
+ Daily jobs → Scoring
+ Daily jobs → Daily draw
+ Game modules → Scoring
+ Daily jobs ↔ SQLite file
+ Daily draw ↔ SQLite file

The bot makes outbound connections to Discord only. It needs no open port, proxy host or certificate.

### Data

Storing each result, instead of only running totals, lets any standing be recalculated after a correction.

| Table | Holds | Rule |
| --- | --- | --- |
| channels | Discord channel ID, name, scored or not | One set of standings per scored channel |
| players | Discord user ID, latest display name | One row per person |
| games | Category, link, on or off, weight | Edited through admin commands |
| daily\_draws | Date and its games | One draw per date |
| results | Channel, date, game, player, score, puzzle number, message ID, original text | One counted result per player, game, date and channel |
| wins | Channel, date, game, player | Replaced when a day is rescored |
| archive\_2026 | Imported totals under the old display names | Read only |
| change\_log | Admin changes | Never edited |

### Hosting

| ID | Requirement |
| --- | --- |
| HST-1 | Run with Docker Compose in a dedicated LXC. Start on boot and restart after a crash. |
| HST-2 | Start with 1 CPU core, 1 GB of memory and 8 GB of disk, then adjust to actual use. |
| HST-3 | Keep the database on the LXC’s own disk, not the mergerfs media pool. |
| HST-4 | Keep the bot token and channel IDs in a .env file outside git. |
| HST-5 | Run the test copy as a separate service with its own Discord application, token and database. It can access only the Testing channel. |
| HST-6 | Let the test copy simulate a date and time, so midnight, week-end and year-end behavior can be checked on demand. |
| HST-7 | Tag each release so the previous version can be restored. |

### Reliability

| ID | Requirement |
| --- | --- |
| REL-1 | Post results within two minutes of midnight and new games within two minutes of 6:00 AM when Discord is available. |
| REL-2 | After an outage over midnight, score the missed day from channel history, then draw and announce today’s games at 6:00 AM, or right away if it is already later. |
| REL-3 | If the bot was offline for a whole day and no draw was made, record that day as having no games. |
| REL-4 | Use the America/New\_York time zone, including the 23-hour and 25-hour days when clocks change. |
| REL-5 | Copy the database file once a day, after the draw, to a backup folder on the same disk, keep 30 days of copies, and test a restore before launch. |
| REL-6 | Report scoring, draw and backup failures in the Testing channel. |
| REL-7 | Reply to commands within Discord’s three-second limit. |
| REL-8 | Keep logs for 30 days, with no tokens in them. |

## Setting up the new server

The new bot launches in its own Discord server, so the two bots can run side by side and neither depends on the other.

1. Create the Discord server and its channels. Limit the private channel to Matthew, Brianna and the bot, and the Testing channel to Matthew and the bots.
2. Create new Discord applications for the production and test bots. Turn on the Message Content intent and allow them to view channels, read history, send messages, add reactions and use slash commands.
3. Pass the acceptance tests in the Testing channel.
4. Invite the players, then start the production bot before midnight on the day before the first scored day.
5. After the old bot has scored December 31, 2026, import the 2026 monthly and yearly totals from the private WordGameBotData repo into the archive.
6. Stop the old bot whenever Matthew is ready, by disabling its daily workflow.

Wins the old bot records in 2027 stay in the old server and are not imported. The old bot posts its 2026 yearly recap on January 2, 2027, so it needs to run through that day for the recap to appear.

The archive keeps the old display names because the old files have no user IDs. Two rows, “Jeet Heslin” and “Jeet Heslin - Georgetown”, look like one person and can be merged during import if Matthew confirms it.

## Releases and acceptance tests

| Release | Contents |
| --- | --- |
| 1 | Daily draw, scoring for 14 games, reports, player and admin commands, 2026 archive, backups, test copy |
| 2 | Pinned games and commands lists; new game scoring, added one game at a time |
| 3 | Announcements, polls and bug report handling |

Release 1 is ready when the test copy passes every check below.

| Test | Expected result | Covers |
| --- | --- | --- |
| Restart the bot right after the draw | The same five games remain and no second announcement appears | SEL-5 |
| Set a game’s weight to 0 | It is absent from the next 100 simulated draws | SEL-2, SEL-4 |
| Post Wordle twice, 4/6 then 3/6 | 4/6 is kept | INT-5 |
| Post yesterday’s Zip at 1:00 AM, then today’s at 9:00 AM | Only the 9:00 AM result counts | INT-7 |
| Post a result for a game outside the five | No reaction, nothing stored | INT-6 |
| Post at 11:59:59 PM and at 12:00:00 AM | The posts land on different days | Daily cycle, step 1 |
| Change a display name midweek | The player keeps one row and all wins | INT-3 |
| Two players tie | Both receive a win | SCR-3 |
| Only one X/6 is posted for Wordle | That player wins | SCR-1, SCR-4 |
| Rescore a finished day twice | Totals stay the same | SCR-5 |
| Stop the bot from 11:00 PM to 8:00 AM | The missed day is scored, then today’s games are posted late | REL-2 |
| Simulate a Sunday that is also December 31 | Day, week, month and year reports appear in order after midnight, then the new games at 6:00 AM | RPT-4 |
| Run /standings for the private channel from general | Private standings are not shown | CMD-3 |
| A non-admin runs /admin weight | The command is refused and nothing changes | ADM-1 |
| Restore last night’s backup | All standings match | REL-5 |

## Assumptions and open questions

These choices fill gaps in the original plan. Each is easy to change before coding starts.

- LinkedIn results for the previous day’s puzzle do not count after midnight.
- The bot confirms each recorded result with a check mark reaction.
- Editing or deleting a post does not change a recorded result.
- Slash commands replace the ! commands mentioned in the outline.
- An all-time total stays available through /standings, starting from the new bot’s first scored day.
- Each message holds one game result, as it does today.

Still to decide:

- None at the moment.
