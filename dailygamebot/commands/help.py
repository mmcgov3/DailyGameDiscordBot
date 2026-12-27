"""Help text for /help."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class HelpEntry:
    summary: str
    details: str
    example: str
    admin: bool = False
    simulate: bool = False

    def render(self, key: str) -> str:
        return f"**/{key}** — {self.summary}\n\n{self.details}\n\nExample: `{self.example}`"


HELP: dict[str, HelpEntry] = {
    "today": HelpEntry(
        "Today's five games and who has posted each one.",
        "Shows the games drawn at 6:00 AM, their links, and which players have a recorded result "
        "in this channel so far. Scores stay hidden until the results go out just after midnight.",
        "/today",
    ),
    "standings": HelpEntry(
        "The leaderboard for a period.",
        "Options: `period` (day, week, month, year, all time; default month), `game` or `category` to "
        "narrow it down, and `date` (YYYY-MM-DD) to look at an earlier period. Weeks run Monday to "
        "Sunday. Standings belong to the channel you run it in.",
        "/standings period:week category:LinkedIn",
    ),
    "score": HelpEntry(
        "One player's wins by game.",
        "Options: `player` (default you), `period` (default month), and `date` (YYYY-MM-DD) for an "
        "earlier period.",
        "/score player:@Brianna period:year",
    ),
    "games": HelpEntry(
        "Every supported game.",
        "Lists each game's category and link, and whether it can be drawn. Games marked "
        "coming soon don't have scoring rules yet.",
        "/games",
    ),
    "help": HelpEntry(
        "This help.",
        "Run it alone for the list of commands, or pick a command for details and an example.",
        "/help command:/standings",
    ),
    "admin weight": HelpEntry(
        "View or change a game's draw weight (0–10).",
        "Leave out `value` to see the current weight. A weight of 0 keeps the game out of the draw. "
        "Changes apply from the next draw.",
        "/admin weight game:Queens value:2",
        admin=True,
    ),
    "admin game": HelpEntry(
        "Turn a game on or off for future draws.",
        "A game can only be turned on once its scoring is ready and its sample share texts pass.",
        "/admin game game:Wend state:off",
        admin=True,
    ),
    "admin correct": HelpEntry(
        "Fix or void one recorded result in this channel, then rescore that day.",
        "Give `score` as players see it (`3/6`, `5694`, `8/8 1:08`, or a time like `1:23` that already "
        "includes any hint penalty), or set `void:True`. `date` defaults to yesterday.",
        "/admin correct game:Wordle player:@Brianna score:3/6 date:2027-01-05",
        admin=True,
    ),
    "admin rescore": HelpEntry(
        "Reread and rescore a past day in this channel.",
        "Shows what would change and asks you to confirm before saving.",
        "/admin rescore date:2027-01-05",
        admin=True,
    ),
    "admin popularity": HelpEntry(
        "Average players per day drawn for each game in this channel.",
        "Use it to guide weights.",
        "/admin popularity",
        admin=True,
    ),
    "admin status": HelpEntry(
        "Uptime, last scored day, next draw and last backup.",
        "Also shows the simulated time in the test copy.",
        "/admin status",
        admin=True,
    ),
    "simulate time": HelpEntry(
        "Test copy only: set the bot's clock (New York time).",
        "Message timestamps shift with the clock. Anything due, like the midnight results or the 6 AM draw, runs right away.",
        "/simulate time when:2027-01-03 23:59:30",
        simulate=True,
    ),
    "simulate midnight": HelpEntry(
        "Test copy only: jump to just after the next midnight and post the day's results.",
        "The new day's games are drawn at 6:00 AM. Use `/simulate time` to jump there.", "/simulate midnight", simulate=True,
    ),
    "simulate reset": HelpEntry("Test copy only: go back to real time.", "", "/simulate reset", simulate=True),
    "simulate draws": HelpEntry(
        "Test copy only: run many draws without saving them and show how often each game came up.",
        "", "/simulate draws count:100", simulate=True,
    ),
    "simulate wipe": HelpEntry(
        "Test copy only: delete all results, wins, draws and players. Game settings are kept.",
        "", "/simulate wipe confirm:True", simulate=True,
    ),
}


def help_overview(include_admin: bool, include_simulate: bool) -> str:
    lines = ["❓ **Commands**", "", "Post your share text in this channel. Your first result for each of "
             "today's games counts, and a ✅ means it was recorded.", ""]
    for key, entry in HELP.items():
        if entry.admin and not include_admin or entry.simulate and not include_simulate:
            continue
        lines.append(f"`/{key}` — {entry.summary}")
    lines += ["", "Use `/help command:` for details and an example."]
    return "\n".join(lines)
