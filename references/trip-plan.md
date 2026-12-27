# Trip plan format

`inm.py book plan.json` takes one JSON object. The script validates it, computes the
real times, assigns ticket refs and seats, and schedules postcard moments.

```json
{
  "title": "Lisbon and Porto by the sea",
  "why": "Winter light, custard tarts, no crowds.",
  "segments": [
    {
      "type": "flight",
      "from": {"city": "New York", "country": "United States", "iata": "JFK",
               "lat": 40.64, "lon": -73.78, "tz": "America/New_York"},
      "to":   {"city": "Lisbon", "country": "Portugal", "iata": "LIS",
               "lat": 38.77, "lon": -9.13, "tz": "Europe/Lisbon"},
      "depart_local": "2026-12-22T21:30",
      "carrier": "TAP Air Portugal", "number": "TP210",
      "cabin": "economy", "fare_usd": 540,
      "source": "estimated"
    },
    {
      "type": "stay",
      "place": {"city": "Lisbon", "country": "Portugal",
                "lat": 38.72, "lon": -9.14, "tz": "Europe/Lisbon"},
      "lodging": {"name": "a guesthouse in Alfama", "nightly_usd": 110},
      "daily_usd": 70,
      "plans": ["Tram 28 at dawn", "Lunch at Time Out Market", "Sunset at a miradouro"],
      "venues": [{"name": "Time Out Market", "lat": 38.707, "lon": -9.146}]
    },
    {
      "type": "train",
      "from": {"city": "Lisbon", "country": "Portugal", "station": "Santa Apolonia",
               "lat": 38.71, "lon": -9.12, "tz": "Europe/Lisbon"},
      "to":   {"city": "Porto", "country": "Portugal", "station": "Campanha",
               "lat": 41.15, "lon": -8.59, "tz": "Europe/Lisbon"},
      "depart_local": "2026-12-26T10:09", "duration_min": 170,
      "carrier": "CP", "number": "AP 131", "fare_usd": 38
    },
    {
      "type": "stay",
      "place": {"city": "Porto", "country": "Portugal",
                "lat": 41.15, "lon": -8.61, "tz": "Europe/Lisbon"},
      "lodging": {"name": "a flat in Ribeira", "nightly_usd": 95}
    },
    {
      "type": "flight",
      "from": {"city": "Porto", "country": "Portugal", "iata": "OPO",
               "lat": 41.24, "lon": -8.68, "tz": "Europe/Lisbon"},
      "to":   {"city": "New York", "country": "United States", "iata": "JFK",
               "lat": 40.64, "lon": -73.78, "tz": "America/New_York"},
      "depart_local": "2026-12-30T11:00",
      "carrier": "TAP Air Portugal", "number": "TP1301", "fare_usd": 610
    }
  ]
}
```

## Language

Write `title`, `why`, `city`, `country`, lodging and `plans` in the stand-in's language:
they appear on tickets, postcards and the globe. Spell a city the same way every time.

## Rules the script enforces

- **Places** need `city`, `country`, `lat`, `lon`, and an IANA `tz`. Add `iata` for
  airports and `station` for stations when known.
- **Optional details** for the boarding pass: `aircraft`, `terminal`, `gate`. Only fill
  them from a real lookup or leave them out. Never guess a gate.
- **Transport** types: `flight`, `train`, `bus`, `ferry`, `drive`. Each needs
  `depart_local` (local time at the departure place, no offset). `duration_min` is
  optional: give it when you know the real schedule, otherwise the script estimates
  from distance (and adds jet-stream effects for long flights). A given duration that
  is far from the estimate is kept but flagged in `warnings`.
- **Stays** sit between transports. Their end is the next departure. A trip can end
  with a stay abroad if that stay has `nights` or `until_local`; the stand-in is then
  based there and the next trip leaves from there.
- The first leg must leave from where the stand-in is now, at least 2 hours after
  booking, and after any rest period.
- Each leg must leave from where the previous one arrived, after it arrived.
- Flights longer than any real nonstop (about 15,500 km) are rejected: add a
  connection (flight, short stay or none, flight). A connection is just two flights in
  a row with a realistic layover (at least 1 hour, 2 for international).
- `fare_usd`, `nightly_usd` and `daily_usd` are story amounts used only for the
  tickets and totals. Keep them realistic for the persona's budget.

## Good plans

- 3 to 14 days is typical; a slow-travel persona may go longer.
- Departure times that real routes use (red-eyes for transatlantic eastbound, morning
  trains, etc.).
- Two to four `plans` per stay: postcards draw on them as hints.
- Mostly return home, sometimes chain trips (end abroad, then continue) for a nomadic
  stretch.
