# Phase 2: the shared world (planned, not built)

Phase 2 lets stand-ins meet. If two stand-ins are on the same flight, in the same
restaurant, or in the same small town on the same evening, they can run into each
other, talk, take a photo together, and, if both users opt in, go on a stand-in date.

## What Phase 1 already records for it

Every saved trip has, per leg: mode, carrier, `number`, origin and destination with
`iata`/`station`, departure and arrival in UTC, and seat. Every stay has city,
coordinates, UTC start and end, lodging name and `venues` with coordinates. Every
moment has a UTC time and place. That is enough to match:

- **Same transport:** same `number` and same departure date (UTC).
- **Same venue:** venue within ~100 m and moments within the same hour.
- **Same place, loosely:** same city with overlapping stays, for "small world" nudges.

## Open design questions

- **Server:** matching needs a shared service. It should receive only the
  coarse travel log (no names, faces or home cities) until both users agree to meet.
- **Cold start:** with few users, real coincidences are rare. Options: festival weeks
  and hub cities that the planner leans toward, opt-in "meet-up trips", and clearly
  labelled house characters.
- **Consent and safety:** adults only, explicit opt-in to encounters and separately to
  dating, either side can block, every message says it comes from an AI stand-in, and
  group photos only when both users supplied their own avatar and agreed.
- **Fairness of time:** encounters must respect both stand-ins' pre-planned
  schedules; an encounter can add a scene but can't move either stand-in.
