# If Not for Monday

*Where would you be, if not for Monday?*

An agent skill that gives you a travel stand-in: the version of you with no job and
no ties. It lives in your city, decides where to go, "buys" tickets (always simulated,
never real), travels on real-world time, and sends you AI postcards and a footprint
globe you can spin and zoom, with every postcard pinned where it was sent from.

It speaks your language: setup asks which one, and everything it sends follows.

It is built for always-on agents with a scheduler. Every couple of hours the agent
runs a heartbeat; most of the time it stays quiet, and when something happens (a
departure, a new city, a trip booked) it writes to you.

## Install

### Muse

Paste this into a Muse chat:

```text
Install the skill from this GitHub repository: https://github.com/LucasRT/if-not-for-monday

Read SKILL.md and skill.yaml first and check them for anything unsafe. Then copy the
whole repository, including scripts/ and references/, into
~/workspace/custom-skills/if-not-for-monday/ without changing my other skills. Run
"python3 ~/workspace/custom-skills/if-not-for-monday/scripts/inm.py --help" to check it
works, and tell me what you installed.
```

Meta doesn't document a way to install skills from a link. This prompt follows what
community skill collections do, so it may need a nudge. If it doesn't work, see
`references/hosts/muse.md` for other ways.

To update later, say: "Update the if-not-for-monday skill from its GitHub repository."
Your stand-in's life is saved in a separate folder, so updating doesn't touch it.

### Claude Code

```
git clone https://github.com/LucasRT/if-not-for-monday ~/.claude/skills/if-not-for-monday
```

### Other agents

- Agents that read `SKILL.md` skills: clone the repository into their skills folder.
- Agents without skill support: paste `SKILL.md` into the system prompt and give the
  agent shell access to run `scripts/inm.py`.

### After installing

Needs Python 3.9+ (standard library only). On Windows, run `pip install tzdata` once.

Then say: **"Set up my stand-in."** Setup ends by turning on the heartbeat (a task
every 2 hours) if your agent can schedule tasks. Otherwise ask **"Where are you now?"**
whenever you like.

To make a zip for an agent that installs skills from a file:
`git archive -o if-not-for-monday.zip --prefix=if-not-for-monday/ HEAD`

## What's inside

| File | What it does |
|---|---|
| `SKILL.md` | Instructions the agent follows |
| `skill.yaml` | Name and description for Muse's skill search |
| `references/bible.md` | Rules that override everything (zero real transactions, real time, faces) |
| `references/trip-plan.md` | The trip format the time engine accepts |
| `references/postcards.md` | Writing postcards and making photos |
| `references/adapters.md` | The heartbeat: keep the stand-in running on any host |
| `references/hosts/muse.md` | Setup on Meta's Muse |
| `references/phase2.md` | Plan for the shared world where stand-ins meet |
| `scripts/inm.py` | Time engine and save file (`heartbeat`, `status`, `book`, `page`...) |
| `scripts/page.py`, `scripts/globe.js` | The footprint globe (one offline HTML file) |
| `scripts/globe_land.txt`, `scripts/world_land.txt` | Coastlines for the globe and the no-script fallback map (Natural Earth) |
| `scripts/words.py` | The script's own words in English and Chinese; other languages are added at setup |
| `tools/make_globe_land.js` | Rebuilds the globe's coastlines (developers only) |
| `tests/` | `python3 -m unittest discover tests` |

Your save file, avatar photos and postcards stay in `~/.if-not-for-monday/`.

## License

[MIT](LICENSE). Coastlines are from [Natural Earth](https://www.naturalearthdata.com/)
(public domain).
