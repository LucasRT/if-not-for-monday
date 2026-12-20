# If Not for Monday

*Where would you be, if not for Monday?*

An agent skill that gives you a travel stand-in: the version of you with no job and
no ties. It lives in your city, decides where to go, "buys" tickets (always simulated,
never real), travels on real-world time, and sends you AI postcards and footprint
reports.

## Install

Copy this folder into your agent's skills directory, for example:

- Claude Code: `~/.claude/skills/if-not-for-monday/`
- Other agents that read `SKILL.md` skills: their skills folder.
- Agents without skill support: paste `SKILL.md` into the system prompt and give the
  agent shell access to run `scripts/inm.py`.

Needs Python 3.9+ (standard library only). On Windows, run `pip install tzdata` once.

Then say: **"Set up my stand-in."** Later: **"Where are you now?"**

## What's inside

| File | What it does |
|---|---|
| `SKILL.md` | Instructions the agent follows |
| `references/bible.md` | Rules that override everything (zero real transactions, real time, faces) |
| `references/trip-plan.md` | The trip format the time engine accepts |
| `references/postcards.md` | Writing postcards and making photos |
| `references/adapters.md` | Optional: wake on a schedule and push to Telegram, etc. |
| `references/phase2.md` | Plan for the shared world where stand-ins meet |
| `scripts/inm.py` | Time engine and save file |
| `tests/` | `python3 -m unittest discover tests` |

Your save file, avatar photos and postcards stay in `~/.if-not-for-monday/`.
