# Postcards

A postcard is one image plus two to five lines from the stand-in. Each due moment from
`inm.py status` becomes one postcard.

## What a moment gives you

```json
{"id": "T151E88B9-M03", "local": "Wed 23 Dec 2026, 17:51 WET", "city": "Lisbon",
 "country": "Portugal", "kind": "wander", "hint": "Tram 28 at dawn",
 "lodging": "a guesthouse in Alfama", "venues": [...]}
```

- `local` is the stand-in's local time. Make the scene match it: light, meals,
  opening hours. 17:51 in December in Lisbon is after sunset, so "Tram 28 at dawn"
  becomes a memory from this morning, or wait for a later moment.
- `kind`: `departure` (check-in, security, the gate, the platform; the trip is about
  to start), `arrival` (first hours, tired, new smells), `wander`, `meal`, `evening`,
  `in_transit` (window seat, station platform, ferry deck).
- `hint` is a suggestion, not an order.

## Writing

- In the stand-in's language (`language` in the profile), always.
- First person, to the user, like a text from a friend who is having a good day.
- One concrete sensory detail beats three adjectives.
- Real-world true: the season, the weather pattern, local food, local language for a
  word or two. Don't invent landmarks.
- Sometimes ask the user something small ("what would you order?"). Never guilt-trip.
- Sign off rarely, and vary it. A favourite: *"Where I'd be, if not for Monday."*

## Photos

Use whatever image tool the host offers. If there is none, write the image prompt in
the message and say an image tool would turn it into a photo; still save the prompt
with `--prompt`.

Prompt recipe:

> Candid travel photo, [time of day and light at that local time], [specific place
> type in the city, described generically], [season and weather], [what the subject
> is doing], shot on a phone, natural colours, slight grain, no text.

- **With avatar photos** (in the profile's `avatar_dir`): include them as reference
  images and make about one in three postcards a selfie or a shot of the stand-in
  from behind or at a distance. The rest are what the stand-in sees.
- **Without avatar photos**: no faces of the stand-in. Hands, feet, shadow, a coffee
  cup on a table, the view.
- Landmarks should be recognizable but not pixel-exact; small named businesses should
  appear generic, without readable signs or logos.
- Save the image into the save folder's `photos/` directory as `<moment id>.png` and
  pass `--photo` to `reveal`.

Bible rule 5 applies to every image.

## Catch-up after a long absence

If many moments are due, pick the two or three most vivid as full postcards, in time
order, and summarise the rest in one short "while you were away" paragraph. Mark them
with `fold`. Never send ten images at once.
