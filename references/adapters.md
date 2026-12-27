# Keeping the stand-in alive: the heartbeat

The stand-in is meant to live on its own. A host that can wake the agent on a schedule
and message the user turns it from a one-off task into a companion that writes home.
Without one, the skill still works when the user checks in.

Host-specific guides: `references/hosts/muse.md` (Meta Muse). Everything below works
on any host.

## The contract

1. Every 1 to 3 hours (2 is a good default), the host starts the agent with this prompt:

   > If Not for Monday heartbeat. Use the if-not-for-monday skill: run
   > `inm.py heartbeat` and follow its `instructions`. If it says silent or wait, end
   > without messaging me. If it says act, do everything in `todo` and send me one
   > message.

2. `inm.py heartbeat` returns:

   ```json
   {"action": "act | silent | wait",
    "todo": ["postcards", "plan_trip", "report"],
    "instructions": "Send the user ONE message: ...",
    "due_moments": [...], "where": {...},
    "next_heartbeat": "<UTC ISO time>"}
   ```

   - `silent`: nothing is due. The agent sends nothing.
   - `wait`: something is due, but it's the user's night (`quiet_hours` in their home
     time zone, default 23 to 8). Nothing is lost; the next heartbeat after
     `next_heartbeat` will act.
   - `act`: the agent writes postcards, books the next trip on its own, and/or makes
     the footprint globe, then sends one message.

3. The agent's message goes to the user through the host's normal channel (app
   notification, Telegram, email...).

Because every moment is planned at booking time, a late, missed or doubled heartbeat
changes nothing: the next one catches up, and a moment can only be revealed once.

## Silence matters

A heartbeat that finds nothing must produce **no message**. Some hosts post the output
of every scheduled run; on those, tell the task to end with an empty reply, or turn
off "notify on every run" and let the agent message the user only on `act`.

## Other hosts

**cron (any Mac or Linux machine).** Cheapest: check every 30 minutes with the script
alone, and only start the agent when there is something to do.

```
*/30 * * * * python3 ~/skills/if-not-for-monday/scripts/inm.py heartbeat | grep -q '"action": "act"' && your-agent-cli run "If Not for Monday heartbeat. Use the if-not-for-monday skill and message me."
```

Replace `your-agent-cli run` with your agent's one-shot command. `inm.py next` (older)
returns just `act_now` and `next_wake` without quiet hours.

**Agents with built-in scheduled tasks** (OpenClaw cron jobs, Claude Code scheduled
tasks and similar): a recurring task every 2 hours with the prompt above, delivered to
the channel the user reads.

**Phone reminders without a server.** After each booking, a host that can create
local reminders can add one per moment from the saved trip ("Postcard from Lisbon
waiting"). Opening it starts a check-in.

## Notes

- Keep the save folder (`~/.if-not-for-monday`, or `INM_HOME`) on the machine where the
  heartbeat runs. Two machines writing the same save file at once can clash.
- Adapters obey the bible too: no adapter may connect a payment method or a booking
  account.
