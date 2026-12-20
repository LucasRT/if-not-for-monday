# Optional adapters: scheduling and push

The core skill works with nothing but a local agent and the user asking
"where are you?". These adapters are only for hosts that can wake an agent on a
schedule or push a message to the user's phone. Use one only if the user wants it.

## The contract

1. A scheduler runs `inm.py next`. It returns
   `{"act_now": true|false, "due_now": <n>, "ready_to_plan": ..., "report_due": ...,
   "next_wake": "<UTC ISO time or null>"}`.
2. When `act_now` is true (check again at `next_wake`), the host starts the agent with a prompt like:

   > Use the if-not-for-monday skill. Run a check-in. Deliver due postcards and any
   > due report as a message to the user. If the stand-in is ready to plan, plan and
   > book the next trip and tell the user.

3. The agent's reply is sent to the user through the host's channel.
4. The scheduler runs `inm.py next` again and sleeps until the new time.

Because every moment is pre-planned, a late or missed wake loses nothing: the next
check-in catches up. Wake at most every 30 minutes and at most a few times a day
during the user's night (or batch until morning, user's choice).

## Examples

**cron (any Unix machine)** — check hourly; start the agent only when something is due:

```
0 * * * * python3 ~/skills/if-not-for-monday/scripts/inm.py next | grep -q '"act_now": true' && your-agent-cli run "Use the if-not-for-monday skill. Run a check-in and message me."
```

Replace `your-agent-cli run` with the command your agent uses for a one-shot prompt.

**Agent hosts with built-in scheduled tasks** (for example OpenClaw cron jobs,
Claude Code scheduled tasks, or similar): create a recurring task every 1 to 3 hours
with the prompt above, and point its output at the channel the user reads (Telegram,
WhatsApp, Slack, email, desktop notification).

**Phone notifications without a server:** after each booking, a host that can create
local reminders (calendar, Reminders app, ntfy, etc.) can register one per moment from
the saved trip: "Postcard from Lisbon waiting". Opening it starts a check-in.

## Notes

- Keep the save directory on the machine where the scheduler runs, or on a synced
  folder. Two machines writing the same save file at once can clash.
- Adapters must obey the bible too: no adapter may connect a payment method or a
  booking account.
