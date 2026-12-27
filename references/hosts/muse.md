# Running the stand-in on Muse

Muse (Meta's personal agent) is a good home for the stand-in: it keeps working after
the user closes the app, has its own computer to run scripts and keep files, can run
recurring scheduled tasks, generates images, and messages the user on its own. That is
exactly what the heartbeat needs.

Muse changes quickly. If a step below doesn't match what Muse shows, follow Muse's own
help pages ("How Muse works with skills", "How to manage reminders and scheduled tasks
with Muse") and keep the same idea.

## 1. Install the skill

Meta doesn't document an install path for custom skills. Community collections put each
skill in `~/workspace/custom-skills/<name>/` with `SKILL.md` and `skill.yaml` side by
side, and this repository is already in that shape. Try these in order:

1. **From the repository link.** Paste this into a Muse chat:

   ```text
   Install the skill from this GitHub repository: https://github.com/LucasRT/if-not-for-monday

   Read SKILL.md and skill.yaml first and check them for anything unsafe. Then copy the
   whole repository, including scripts/ and references/, into
   ~/workspace/custom-skills/if-not-for-monday/ without changing my other skills. Run
   "python3 ~/workspace/custom-skills/if-not-for-monday/scripts/inm.py --help" to check it
   works, and tell me what you installed.
   ```

2. **From a zip.** Send Muse the zip of this folder and say: "Install this as a skill
   called if-not-for-monday in ~/workspace/custom-skills/. Keep all the folders."
3. **By pasting.** Paste `SKILL.md`, then send the other files and ask Muse to save them
   in a folder on its computer and use that folder as `<skill-dir>`.

Check it worked: ask Muse to run
`python3 <skill-dir>/scripts/inm.py --help`. It should list `heartbeat` and `page`.
Then start a new chat and say "Where is my stand-in?" to see that Muse still finds the
skill. If it doesn't, name the folder: "Use the skill in
~/workspace/custom-skills/if-not-for-monday/."

To update, ask Muse to fetch the repository again and replace that folder. The save
folder below is separate, so the stand-in's life is kept.

Where the stand-in lives: the save folder `~/.if-not-for-monday` is created on the
computer that runs the script (Muse's own computer, or the user's Mac if Muse runs it
there). Keep it in one place; moving between them means copying that folder.

## 2. Set up the stand-in

Say: **"Set up my stand-in."** Muse follows workflow 1 in `SKILL.md`. Face photos, if
the user wants selfies, go into the `avatar_dir` the script reports.

## 3. Turn on the heartbeat

Ask Muse to create a recurring scheduled task:

> Every 2 hours, run this: "If Not for Monday heartbeat. Use the if-not-for-monday
> skill: run inm.py heartbeat and follow its instructions. If it says silent or wait,
> finish without messaging me. If it says act, do everything in todo and send me one
> message with the postcard images or the footprint globe."

The task appears in Muse's Upcoming tab, where it can be paused or deleted. Every two
hours is enough: postcards are planned 1 to 2 a day, plus departures and arrivals.

If Muse sends a notification for every run even when the heartbeat is silent, tell it:
"For this task, only notify me when the heartbeat says act." If that isn't possible,
switch to every 3 hours.

## 4. Postcards and the footprint globe on Muse

- **Images:** use Muse's own image generation with the prompt recipe in
  `references/postcards.md`. Save each image into the save folder's `photos/` and pass
  it to `inm.py reveal --photo`, so the globe can show it later.
- **Footprint globe:** `inm.py page` writes `footprints.html`. Send that file with one short
  line, never a written report in its place, or ask Muse to show it, or turn it into a Muse Space if the user wants a page they can come
  back to.

## 5. Muse-specific rules (on top of the bible)

- Muse has built-in shopping, trip planning and food ordering. **Never use any of
  them for the stand-in.** Read-only lookups of schedules and prices are fine; anything
  that books, holds, orders, pays or asks to approve a purchase is not. If Muse ever
  shows a purchase approval for this skill, decline it.
- Don't use Muse's email address, browser sign-ins or connected accounts to contact
  airlines, hotels or anyone else on the stand-in's behalf.
- Muse's memory may store the user's preferences. The stand-in's travel state lives
  only in the save file; don't let remembered chat details override what
  `inm.py status` says.
