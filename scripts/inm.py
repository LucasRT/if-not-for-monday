#!/usr/bin/env python3
"""If Not for Monday: time engine and save file for the stand-in.

The stand-in never "runs" in the background. Like Tabikaeru, every trip is
fully planned at booking time: legs, arrival times and the moments when a
postcard will be sent are fixed and saved. Whenever the user checks in, this
script compares the saved plan with the real clock and reports what has
happened since.

Standard library only (Python 3.9+). On Windows, `pip install tzdata` if
zoneinfo cannot find time zones. This script never touches the network and
has no payment code of any kind: every booking is simulated.

Save directory: $INM_HOME, else ~/.if-not-for-monday
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import random
import sys
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
import words  # noqa: E402  (sibling module, standard library only)

# Average door-to-door speeds used when no real duration is given.
# (km/h over straight-line distance, fixed overhead in minutes)
MODES = {
    "flight": (830.0, 30),  # cruise plus taxi/climb overhead
    "train": (95.0, 10),
    "bus": (55.0, 10),
    "ferry": (28.0, 20),
    "drive": (60.0, 0),
}
MAX_NONSTOP_KM = 15500  # longest real nonstop routes are about 15,300 km
MIN_BOOKING_LEAD = timedelta(hours=2)


# ---------------------------------------------------------------- utilities

def home_dir() -> Path:
    return Path(os.environ.get("INM_HOME", Path.home() / ".if-not-for-monday"))


def state_path() -> Path:
    return home_dir() / "state.json"


def now_utc(args) -> datetime:
    if getattr(args, "now", None):
        return parse_utc(args.now)
    return datetime.now(timezone.utc)


def parse_utc(s: str) -> datetime:
    dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def local_str(dt: datetime, tz: str) -> str:
    return dt.astimezone(ZoneInfo(tz)).strftime("%a %d %b %Y, %H:%M %Z")


def local_to_utc(s: str, tz: str) -> datetime:
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=ZoneInfo(tz))
    return dt.astimezone(timezone.utc)


def haversine_km(a: dict, b: dict) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, (a["lat"], a["lon"], b["lat"], b["lon"]))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 6371.0 * 2 * math.asin(math.sqrt(h))


def estimate_minutes(mode: str, km: float, frm: dict | None = None, to: dict | None = None) -> int:
    speed, overhead = MODES[mode]
    route_factor = 1.0 if mode == "flight" else 1.25
    if mode == "flight" and frm and to and km > 1500:
        # Jet streams: westbound long-haul is slower than eastbound.
        dlon = (to["lon"] - frm["lon"] + 540) % 360 - 180
        route_factor = 1.15 if dlon < 0 else 0.96
    minutes = overhead + km * route_factor / speed * 60
    return max(15, int(round(minutes / 5.0)) * 5)


def die(msg: str, code: int = 2):
    print(json.dumps({"ok": False, "error": msg}, indent=2))
    sys.exit(code)


def out(obj):
    print(json.dumps(obj, indent=2, ensure_ascii=False))


def load_state() -> dict:
    p = state_path()
    if not p.exists():
        die(f"No save file at {p}. Run `init` first.")
    return json.loads(p.read_text(encoding="utf-8"))


def save_state(state: dict):
    p = state_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(p)


def place(d: dict, what: str) -> dict:
    need = ("city", "country", "lat", "lon", "tz")
    missing = [k for k in need if k not in d]
    if missing:
        die(f"{what} is missing {missing}. Every place needs city, country, lat, lon, tz.")
    try:
        ZoneInfo(d["tz"])
    except Exception:
        die(f"{what}: unknown time zone {d['tz']!r}. Use an IANA name like Europe/Lisbon.")
    keep = {k: d[k] for k in d if k in ("city", "country", "lat", "lon", "tz", "iata", "station", "venue")}
    keep["lat"], keep["lon"] = float(keep["lat"]), float(keep["lon"])
    return keep


def same_place(a: dict, b: dict) -> bool:
    return a["city"].lower() == b["city"].lower() or haversine_km(a, b) < 40


# ---------------------------------------------------------------- language

def check_language(tag: str) -> str:
    if not words.TAG.match(tag):
        die(f"{tag!r} is not a language tag. Use one like en, zh-CN, ja, es or pt-BR.")
    return tag


def words_for(state: dict) -> dict:
    return words.load(home_dir(), state["profile"].get("language"))[0]


def language_info(state: dict) -> dict:
    """The stand-in's language, plus anything the agent still has to do about it."""
    lang = state["profile"].get("language")
    if not lang:
        return {"language": None, "language_todo": "Ask the user which language the stand-in should use, then run "
                                                   "`inm.py profile --set language=<tag>`. Until then, write in English."}
    if not words.load(home_dir(), lang)[1]:
        return {"language": lang, "language_todo": "Run `inm.py words`, translate every value it prints into this language "
                                                   "(keep keys and {placeholders}), then `inm.py words --save <file>`."}
    return {"language": lang}


def cmd_words(args):
    """Print the words used on tickets and the globe, or save a translation of them."""
    lang = load_state()["profile"].get("language") or "en"
    if not args.save:
        print(json.dumps(words.load(home_dir(), lang)[0], ensure_ascii=False, indent=1))
        return
    if words.builtin(lang):
        die(f"{lang} is built in and needs no translation.")
    try:
        table = json.loads(Path(args.save).expanduser().read_text(encoding="utf-8"))
    except (OSError, ValueError) as err:
        die(f"Can't read {args.save}: {err}")
    bad = words.problems(table)
    if bad:
        die("Fix these and save again: " + "; ".join(bad))
    words.save(home_dir(), lang, table)
    out({"ok": True, "language": lang, "words": len(words.EN)})


# ---------------------------------------------------------------- init

def cmd_init(args):
    p = state_path()
    if p.exists() and not args.force:
        die(f"A save file already exists at {p}. Use --force to start over.")
    if not args.language:
        die("Ask the user which language their stand-in should use, then pass it as --language (en, zh-CN, ja, es...).")
    language = check_language(args.language)
    home = place({"city": args.city, "country": args.country, "lat": args.lat,
                  "lon": args.lon, "tz": args.tz, "iata": args.iata}, "home")
    if not args.iata:
        home.pop("iata", None)
    lo, hi = (int(x) for x in args.moments_per_day.split("-"))
    state = {
        "version": 1,
        "created_at": iso(now_utc(args)),
        "profile": {
            "name": args.name,
            "home": home,
            "language": language,
            "persona": args.persona or "",
            "style": args.style or "",
            "budget": args.budget,
            "moments_per_day": [lo, hi],
            "report_every_days": args.report_every_days,
            "rest_days": [1, 4],
            "quiet_hours": [int(x) for x in args.quiet_hours.split("-")],
            "avatar_dir": str(home_dir() / "avatar"),
        },
        "base": home,
        "trips": [],
        "last_report_at": iso(now_utc(args)),
        "rest_until": iso(now_utc(args)),
    }
    (home_dir() / "avatar").mkdir(parents=True, exist_ok=True)
    (home_dir() / "photos").mkdir(parents=True, exist_ok=True)
    save_state(state)
    out({"ok": True, "save_file": str(p), "profile": state["profile"], **language_info(state)})


# ---------------------------------------------------------------- booking

def build_trip(state: dict, plan: dict, booked_at: datetime, allow_past: bool) -> dict:
    segs_in = plan.get("segments") or []
    if not segs_in:
        die("Plan has no segments.")
    trip_id = "T" + hashlib.sha1((booked_at.isoformat() + json.dumps(plan, sort_keys=True)).encode()).hexdigest()[:8].upper()
    rng = random.Random(trip_id)
    here = state["base"]
    cursor = None  # UTC time the stand-in is free at `here`
    segments, warnings = [], []
    pending_stay = None
    t_index = 0

    def close_stay(end: datetime):
        nonlocal pending_stay
        if pending_stay is None:
            return
        if end <= pending_stay["start_dt"]:
            die(f"Stay in {pending_stay['place']['city']} ends before it starts. Check departure times.")
        pending_stay["end"] = iso(end)
        pending_stay["nights"] = max(0, (end.astimezone(ZoneInfo(pending_stay["place"]["tz"])).date()
                                        - pending_stay["start_dt"].astimezone(ZoneInfo(pending_stay["place"]["tz"])).date()).days)
        lodging = pending_stay.get("lodging") or {}
        pending_stay["spend_usd"] = round(lodging.get("nightly_usd", 0) * pending_stay["nights"]
                                          + pending_stay.get("daily_usd", 0) * max(1, pending_stay["nights"]), 2)
        del pending_stay["start_dt"]
        segments.append(pending_stay)
        pending_stay = None

    for i, s in enumerate(segs_in):
        kind = s.get("type")
        if kind in MODES:
            frm = place(s.get("from") or here, f"segment {i} from")
            to = place(s.get("to") or {}, f"segment {i} to")
            if not same_place(frm, here):
                die(f"Segment {i} leaves from {frm['city']} but the stand-in is in {here['city']}. "
                    "Trips must start where the stand-in actually is, with no teleporting.")
            if not s.get("depart_local"):
                die(f"Segment {i} needs depart_local (local time at {frm['city']}).")
            dep = local_to_utc(s["depart_local"], frm["tz"])
            if cursor is None and not allow_past and dep < booked_at + MIN_BOOKING_LEAD:
                die(f"First departure must be at least 2 hours after booking time ({iso(booked_at)}).")
            if cursor is not None and dep < cursor:
                die(f"Segment {i} departs before the stand-in is free in {frm['city']} ({iso(cursor)}).")
            km = haversine_km(frm, to)
            est = estimate_minutes(kind, km, frm, to)
            minutes = int(s.get("duration_min") or est)
            if s.get("duration_min") and abs(minutes - est) > max(90, est * 0.5):
                warnings.append(f"Segment {i}: given duration {minutes} min is far from the estimate {est} min. Kept, please double-check.")
            if kind == "flight" and km > MAX_NONSTOP_KM:
                die(f"Segment {i}: {frm['city']} to {to['city']} is {km:.0f} km, longer than any nonstop flight. Add a connection.")
            arr = dep + timedelta(minutes=minutes)
            close_stay(dep)
            t_index += 1
            seg = {
                "type": kind, "from": frm, "to": to,
                "depart": iso(dep), "arrive": iso(arr),
                "depart_local": local_str(dep, frm["tz"]), "arrive_local": local_str(arr, to["tz"]),
                "duration_min": minutes, "km": round(km),
                "carrier": s.get("carrier", ""), "number": s.get("number", s.get("flight_no", "")),
                "cabin": s.get("cabin", "economy"), "seat": s.get("seat") or f"{rng.randint(8, 44)}{rng.choice('ACDF')}",
                "fare_usd": float(s.get("fare_usd", 0)),
                "ticket": {"ref": f"{trip_id}-{t_index}"},
                "source": s.get("source", "estimated"),
            }
            for extra in ("aircraft", "terminal", "gate"):
                if s.get(extra):
                    seg[extra] = str(s[extra])
            segments.append(seg)
            here, cursor = to, arr
        elif kind == "stay":
            p = place(s.get("place") or here, f"segment {i} place")
            if not same_place(p, here):
                die(f"Stay {i} is in {p['city']} but the stand-in will be in {here['city']}. Add a transport segment.")
            if pending_stay is not None:
                die(f"Two stays in a row at segment {i}. Merge them or add transport between.")
            start = cursor or max(booked_at, parse_utc(state.get("rest_until", iso(booked_at))))
            pending_stay = {"type": "stay", "place": p, "start": iso(start), "start_dt": start,
                            "lodging": s.get("lodging") or {}, "daily_usd": float(s.get("daily_usd", 0)),
                            "plans": s.get("plans") or [], "venues": s.get("venues") or []}
            if s.get("nights") is not None or s.get("until_local"):
                if s.get("until_local"):
                    end = local_to_utc(s["until_local"], p["tz"])
                else:
                    loc = start.astimezone(ZoneInfo(p["tz"]))
                    end_day = loc.date() + timedelta(days=int(s["nights"]))
                    end = datetime.combine(end_day, time(11, 0), ZoneInfo(p["tz"])).astimezone(timezone.utc)
                nxt = segs_in[i + 1] if i + 1 < len(segs_in) else None
                if nxt is None:
                    close_stay(end)
                    cursor = end
                # otherwise the next transport's departure closes it; nights is advisory
        else:
            die(f"Segment {i}: unknown type {kind!r}. Use stay, {', '.join(MODES)}.")

    if pending_stay is not None:
        die("The last stay needs `nights` or `until_local` so the trip has an end.")

    trip = {
        "id": trip_id, "title": plan.get("title", ""), "why": plan.get("why", ""),
        "booked_at": iso(booked_at), "status": "booked",
        "start": segments[0].get("depart", segments[0].get("start")),
        "end": segments[-1].get("arrive", segments[-1].get("end")),
        "ends_at": segments[-1]["to"] if segments[-1]["type"] != "stay" else segments[-1]["place"],
        "segments": segments,
        "warnings": warnings,
    }
    trip["spend_usd"] = round(sum(s.get("fare_usd", 0) + s.get("spend_usd", 0) for s in segments), 2)
    trip["moments"] = plan_moments(state, trip, rng)
    return trip


def plan_moments(state: dict, trip: dict, rng: random.Random) -> list:
    w = words_for(state)
    lo, hi = state["profile"]["moments_per_day"]
    moments = []

    def add(at: datetime, where: dict, kind: str, seg_index: int, hint: str = ""):
        moments.append({"id": "", "at": iso(at), "local": local_str(at, where["tz"]), "city": where["city"],
                        "country": where["country"], "kind": kind, "segment": seg_index, "hint": hint,
                        "revealed": False})

    first_move = True
    for idx, seg in enumerate(trip["segments"]):
        if seg["type"] != "stay" and (first_move or (seg["type"] == "flight" and rng.random() < 0.5)):
            # At the airport or station before leaving: check-in, gate, platform.
            lead = rng.randint(60, 100) if seg["type"] == "flight" else rng.randint(10, 25)
            add(parse_utc(seg["depart"]) - timedelta(minutes=lead), seg["from"], "departure", idx,
                " ".join(x for x in (seg["type"], seg["number"], "to", seg["to"]["city"]) if x))
        if seg["type"] != "stay":
            first_move = False
        if seg["type"] == "stay":
            p = seg["place"]
            tz = ZoneInfo(p["tz"])
            start, end = parse_utc(seg["start"]), parse_utc(seg["end"])
            plans = list(seg.get("plans") or [])
            rng.shuffle(plans)
            first = idx > 0
            if first:
                add(start + timedelta(minutes=rng.randint(45, 150)), p, "arrival", idx)
            day = start.astimezone(tz).date()
            last_day = end.astimezone(tz).date()
            while day <= last_day:
                n = rng.randint(lo, hi)
                lo_t = datetime.combine(day, time(8, 30), tz)
                hi_t = datetime.combine(day, time(22, 30), tz)
                window_lo = max(lo_t, start.astimezone(tz) + timedelta(minutes=160 if first else 30))
                window_hi = min(hi_t, end.astimezone(tz) - timedelta(minutes=60))
                if window_hi > window_lo:
                    span = (window_hi - window_lo).total_seconds()
                    for t in sorted(rng.uniform(0, span) for _ in range(n)):
                        at = window_lo + timedelta(seconds=t)
                        kind = "evening" if at.hour >= 19 else "meal" if at.hour in (12, 13) else "wander"
                        add(at.astimezone(timezone.utc), p, kind, idx, plans.pop() if plans else "")
                day += timedelta(days=1)
        elif seg["duration_min"] >= 300 and rng.random() < 0.6:
            dep = parse_utc(seg["depart"])
            at = dep + timedelta(minutes=int(seg["duration_min"] * rng.uniform(0.3, 0.7)))
            add(at, {**seg["to"], "city": w["between"].format(a=seg["from"]["city"], b=seg["to"]["city"]),
                     "country": "", "tz": seg["from"]["tz"]}, "in_transit", idx)
        elif seg["type"] != "flight" and rng.random() < 0.5:
            dep = parse_utc(seg["depart"])
            at = dep + timedelta(minutes=int(seg["duration_min"] * rng.uniform(0.25, 0.75)))
            add(at, {**seg["to"], "city": w[f"on_{seg['type']}"].format(city=seg["to"]["city"]),
                     "country": seg["to"]["country"], "tz": seg["from"]["tz"]}, "in_transit", idx)

    moments.sort(key=lambda m: m["at"])
    for n, m in enumerate(moments, 1):
        m["id"] = f"{trip['id']}-M{n:02d}"
    return moments


def cmd_book(args):
    state = load_state()
    now = now_utc(args)
    refresh(state, now)
    active = [t for t in state["trips"] if t["status"] in ("booked", "underway")]
    if active:
        die(f"Trip {active[0]['id']} is still {active[0]['status']}. Finish or cancel it before booking another.")
    rest_until = parse_utc(state.get("rest_until", iso(now)))
    plan = json.loads(Path(args.file).read_text(encoding="utf-8")) if args.file != "-" else json.load(sys.stdin)
    trip = build_trip(state, plan, now, args.allow_past)
    first_move = next((s for s in trip["segments"] if s["type"] != "stay"), None)
    if first_move and parse_utc(first_move["depart"]) < rest_until and not args.allow_past:
        die(f"The stand-in is resting until {local_str(rest_until, state['base']['tz'])}. Depart after that.")
    if args.dry_run:
        out({"ok": True, "dry_run": True, "trip": trip})
        return
    state["trips"].append(trip)
    save_state(state)
    out({"ok": True, "trip": summarize_trip(trip, state)})


def cmd_cancel(args):
    state = load_state()
    now = now_utc(args)
    refresh(state, now)
    for t in state["trips"]:
        if t["status"] == "booked":
            t["status"] = "cancelled"
            save_state(state)
            out({"ok": True, "cancelled": t["id"], "note": "The booking is voided."})
            return
    die("Only a trip that has not started can be cancelled. A trip underway plays out (or use `end-early`).")


def cmd_end_early(args):
    """Cut the current trip short at the next stay; useful when the user wants the stand-in home."""
    state = load_state()
    now = now_utc(args)
    refresh(state, now)
    t = next((t for t in state["trips"] if t["status"] == "underway"), None)
    if not t:
        die("No trip underway.")
    pos = position(t, now)
    if pos["state"] != "stay":
        die("The stand-in is in transit. Try again once they have arrived somewhere.")
    idx = pos["segment"]
    seg = t["segments"][idx]
    seg["end"] = iso(now)
    t["segments"] = t["segments"][: idx + 1]
    t["moments"] = [m for m in t["moments"] if m["revealed"] or parse_utc(m["at"]) <= now]
    t["end"], t["ends_at"] = seg["end"], seg["place"]
    refresh(state, now)
    save_state(state)
    out({"ok": True, "ended": t["id"], "stand_in_is_in": seg["place"]["city"],
         "note": "Book the way home (or onward) from here."})


# ---------------------------------------------------------------- the clock

def position(trip: dict, now: datetime) -> dict:
    for i, s in enumerate(trip["segments"]):
        start = parse_utc(s.get("depart", s.get("start")))
        end = parse_utc(s.get("arrive", s.get("end")))
        if now < start:
            return {"state": "before", "segment": i, "until": iso(start)}
        if start <= now < end:
            return {"state": "stay" if s["type"] == "stay" else "transit", "segment": i, "until": iso(end)}
    return {"state": "done", "segment": len(trip["segments"]) - 1}


def refresh(state: dict, now: datetime):
    """Advance trip statuses to match the real clock. Idempotent."""
    prof = state["profile"]
    for t in state["trips"]:
        if t["status"] in ("cancelled", "completed"):
            continue
        if now >= parse_utc(t["end"]):
            t["status"] = "completed"
            state["base"] = t["ends_at"]
            if same_place(t["ends_at"], prof["home"]):
                rng = random.Random(t["id"] + "rest")
                days = rng.uniform(*prof.get("rest_days", [1, 4]))
                state["rest_until"] = iso(parse_utc(t["end"]) + timedelta(days=days))
            else:
                state["rest_until"] = t["end"]
        elif now >= parse_utc(t["start"]):
            t["status"] = "underway"


def describe(state: dict, now: datetime) -> dict:
    prof = state["profile"]
    active = next((t for t in state["trips"] if t["status"] in ("booked", "underway")), None)
    where = {}
    if active:
        pos = position(active, now)
        seg = active["segments"][pos["segment"]]
        if pos["state"] == "before":
            first = active["segments"][0]
            origin = first.get("from", first.get("place"))
            where = {"state": "about_to_leave", "city": origin["city"], "country": origin["country"],
                     "tz": origin["tz"], "local_time": local_str(now, origin["tz"]),
                     "next": f"{first['type']} departs {first.get('depart_local', '')}".strip()}
        elif pos["state"] == "transit":
            frac = (now - parse_utc(seg["depart"])) / (parse_utc(seg["arrive"]) - parse_utc(seg["depart"]))
            where = {"state": "in_transit", "mode": seg["type"], "from": seg["from"]["city"], "to": seg["to"]["city"],
                     "progress": round(frac, 2), "carrier": seg["carrier"], "number": seg["number"], "seat": seg["seat"],
                     "arrives_local": seg["arrive_local"],
                     "local_time_at_origin": local_str(now, seg["from"]["tz"]),
                     "local_time_at_destination": local_str(now, seg["to"]["tz"])}
        elif pos["state"] == "stay":
            p = seg["place"]
            where = {"state": "exploring", "city": p["city"], "country": p["country"], "tz": p["tz"],
                     "local_time": local_str(now, p["tz"]), "lodging": seg.get("lodging", {}).get("name", ""),
                     "leaves": local_str(parse_utc(seg["end"]), p["tz"])}
    if not where:
        b = state["base"]
        at_home = same_place(b, prof["home"])
        rest_until = parse_utc(state.get("rest_until", iso(now)))
        where = {"state": ("resting_at_home" if at_home else "based_abroad") if now < rest_until else "ready_to_plan",
                 "city": b["city"], "country": b["country"], "tz": b["tz"], "local_time": local_str(now, b["tz"]),
                 "at_home": at_home, "earliest_departure": iso(max(rest_until, now + MIN_BOOKING_LEAD))}
    return {"where": where, "active_trip": active["id"] if active else None}


def due_moments(state: dict, now: datetime) -> list:
    res = []
    for t in state["trips"]:
        if t["status"] == "cancelled":
            continue
        for m in t["moments"]:
            if not m["revealed"] and parse_utc(m["at"]) <= now:
                seg = t["segments"][m["segment"]]
                ctx = {"trip": t["id"], **m}
                if seg["type"] == "stay":
                    ctx["lodging"] = seg.get("lodging", {}).get("name", "")
                    ctx["venues"] = seg.get("venues", [])
                else:
                    ctx["transport"] = {k: seg[k] for k in ("type", "carrier", "number", "seat", "cabin")}
                res.append(ctx)
    return sorted(res, key=lambda m: m["at"])


def cmd_status(args):
    state = load_state()
    now = now_utc(args)
    refresh(state, now)
    save_state(state)
    d = describe(state, now)
    due = due_moments(state, now)
    prof = state["profile"]
    report_due = now - parse_utc(state["last_report_at"]) >= timedelta(days=prof["report_every_days"])
    out({
        "ok": True,
        "now_utc": iso(now),
        "user_home_time": local_str(now, prof["home"]["tz"]),
        **language_info(state),
        **d,
        "due_moments": due,
        "due_count": len(due),
        "report_due": report_due,
        "needs_new_trip": d["where"]["state"] == "ready_to_plan",
        "next_wake": next_wake(state, now),
    })


def next_wake(state: dict, now: datetime):
    """Earliest future time something happens. For optional schedulers."""
    cands = []
    for t in state["trips"]:
        if t["status"] == "cancelled":
            continue
        cands += [parse_utc(m["at"]) for m in t["moments"] if not m["revealed"] and parse_utc(m["at"]) > now]
        if t["status"] != "completed":
            cands.append(parse_utc(t["end"]))
    ru = parse_utc(state.get("rest_until", iso(now)))
    if ru > now:
        cands.append(ru)
    return iso(min(cands)) if cands else None


def cmd_next(args):
    state = load_state()
    now = now_utc(args)
    refresh(state, now)
    save_state(state)
    due = len(due_moments(state, now))
    ready = describe(state, now)["where"]["state"] == "ready_to_plan"
    report = now - parse_utc(state["last_report_at"]) >= timedelta(days=state["profile"]["report_every_days"])
    out({"ok": True, "act_now": bool(due or ready or report), "due_now": due, "ready_to_plan": ready,
         "report_due": report, "next_wake": next_wake(state, now)})


def in_quiet_hours(prof: dict, now: datetime):
    """Return (quiet?, UTC time quiet hours end) for the user's home time zone."""
    start, end = prof.get("quiet_hours", [23, 8])
    if start == end:
        return False, None
    tz = ZoneInfo(prof["home"]["tz"])
    loc = now.astimezone(tz)
    quiet = (start <= loc.hour or loc.hour < end) if start > end else (start <= loc.hour < end)
    if not quiet:
        return False, None
    day = loc.date() if loc.hour < end else loc.date() + timedelta(days=1)
    return True, datetime.combine(day, time(end, 0), tz).astimezone(timezone.utc)


HEARTBEAT_EVERY = timedelta(hours=2)


def cmd_heartbeat(args):
    """One call per scheduled wake. Says whether to message the user, and what to do."""
    state = load_state()
    now = now_utc(args)
    refresh(state, now)
    prof = state["profile"]
    d = describe(state, now)
    due = due_moments(state, now)
    ready = d["where"]["state"] == "ready_to_plan"
    report = now - parse_utc(state["last_report_at"]) >= timedelta(days=prof["report_every_days"])
    quiet, quiet_ends = in_quiet_hours(prof, now)
    state["last_heartbeat_at"] = iso(now)
    save_state(state)

    todo = []
    if due:
        todo.append("postcards")
    if ready:
        todo.append("plan_trip")
    if report:
        todo.append("report")

    if quiet and todo:
        action, todo_now = "wait", []
        say = (f"It is the user's night (quiet hours). Do not message the user. "
               f"Wake again at {iso(quiet_ends)}; everything due will still be due.")
        wake = quiet_ends
    elif todo:
        action, todo_now = "act", todo
        steps = []
        if due:
            steps.append(f"write {len(due)} due postcard(s) (SKILL.md step 2; more than 3 means pick the best and `fold` the rest)")
        if ready:
            steps.append("plan and book the next trip yourself, no need to ask (SKILL.md step 3), then announce it")
        if report:
            steps.append("attach the footprint globe from `inm.py page` with one short line, not a written report (SKILL.md step 5)")
        say = "Send the user ONE message: " + "; then ".join(steps) + "."
        wake = None
    else:
        action, todo_now = "silent", []
        say = "Nothing is due. Do not message the user. End this run quietly."
        wake = None
    nxt = next_wake(state, now)
    if wake is None:
        cands = [now + HEARTBEAT_EVERY] + ([parse_utc(nxt)] if nxt else [])
        wake = min(cands)
    out({
        "ok": True,
        "action": action,  # act | silent | wait
        "todo": todo_now,
        "instructions": say,
        "now_utc": iso(now),
        "user_home_time": local_str(now, prof["home"]["tz"]),
        **language_info(state),
        "quiet_hours": quiet,
        **d,
        "due_moments": due if action == "act" else [],
        "due_count": len(due),
        "report_due": report,
        "needs_new_trip": ready,
        "next_heartbeat": iso(wake),
    })


def cmd_reveal(args):
    state = load_state()
    found = False
    for t in state["trips"]:
        for m in t["moments"]:
            if m["id"] == args.id:
                if m["revealed"] and not args.force:
                    die(f"{args.id} was already sent. Re-show its saved caption instead of inventing a new one.")
                m["revealed"] = True
                m["caption"] = args.caption
                if args.photo:
                    m["photo"] = args.photo
                if args.prompt:
                    m["image_prompt"] = args.prompt
                found = True
    if not found:
        die(f"No moment {args.id}.")
    save_state(state)
    out({"ok": True, "revealed": args.id})


def cmd_fold(args):
    """Mark several due moments as covered by one catch-up message."""
    state = load_state()
    now = now_utc(args)
    ids = set(args.ids)
    done = []
    for t in state["trips"]:
        for m in t["moments"]:
            if m["id"] in ids and not m["revealed"] and parse_utc(m["at"]) <= now:
                m["revealed"], m["folded"], m["caption"] = True, True, args.caption
                done.append(m["id"])
    save_state(state)
    out({"ok": True, "folded": done, "skipped": sorted(ids - set(done))})


def cmd_journal(args):
    state = load_state()
    rows = []
    for t in state["trips"]:
        for m in t["moments"]:
            if m["revealed"] and not m.get("folded"):
                rows.append({"id": m["id"], "local": m["local"], "city": m["city"], "caption": m.get("caption", ""),
                             "photo": m.get("photo", "")})
    out({"ok": True, "postcards": rows[-args.last:]})


def cmd_ticket(args):
    state = load_state()
    for t in state["trips"]:
        for s in t["segments"]:
            if s["type"] != "stay" and (s["ticket"]["ref"] == args.ref or not args.ref and t["status"] != "cancelled"):
                print(render_ticket(state, s))
                if args.ref:
                    return
    if args.ref:
        die(f"No ticket {args.ref}.")


def render_ticket(state: dict, s: dict) -> str:
    w = words_for(state)
    f, t = s["from"], s["to"]

    def when(at: str, tz: str) -> str:
        return words.when(w, parse_utc(at).astimezone(ZoneInfo(tz)))

    def stop(p: dict) -> str:
        return f"{p['city']} {p.get('iata') or p.get('station') or ''}"

    rows = [(w["passenger"], state["profile"]["name"]), (w[s["type"]], f"{s['carrier']} {s['number']}"),
            (w["from"], stop(f)), (w["departs"], when(s["depart"], f["tz"])),
            (w["to"], stop(t)), (w["arrives"], when(s["arrive"], t["tz"])),
            (w["seat"], s["seat"]), (w["cabin"], words.cabin(w, s["cabin"])),
            (w["fare"], f"${s['fare_usd']:.0f}"), (w["ref"], s["ticket"]["ref"])]
    bar = "=" * 40
    lines = [bar, *(f"  {k}: {v.strip()}" for k, v in rows if v.strip()), bar]
    return "\n".join(lines)


def summarize_trip(t: dict, state: dict) -> dict:
    legs = []
    for s in t["segments"]:
        if s["type"] == "stay":
            legs.append(f"Stay in {s['place']['city']}, {s['nights']} night(s)"
                        + (f" at {s['lodging']['name']}" if s.get("lodging", {}).get("name") else ""))
        else:
            legs.append(f"{' '.join(x for x in (s['type'].title(), s['carrier'], s['number']) if x)} {s['from']['city']} -> {s['to']['city']}: "
                        f"{s['depart_local']} -> {s['arrive_local']} ({s['duration_min'] // 60}h{s['duration_min'] % 60:02d})")
    return {"id": t["id"], "title": t["title"], "status": t["status"], "legs": legs,
            "spend_usd": t["spend_usd"], "postcards_planned": len(t["moments"]),
            "warnings": t["warnings"], "tickets": [s["ticket"]["ref"] for s in t["segments"] if s["type"] != "stay"]}


def cmd_trips(args):
    state = load_state()
    refresh(state, now_utc(args))
    out({"ok": True, "trips": [summarize_trip(t, state) for t in state["trips"][-args.last:]]})


# ---------------------------------------------------------------- report

def cmd_report(args):
    state = load_state()
    now = now_utc(args)
    refresh(state, now)
    since = parse_utc(args.since) if args.since else parse_utc(state["last_report_at"])
    if args.all:
        since = parse_utc(state["created_at"])
    stats = {"flights": 0, "other_transport": 0, "km": 0, "hours_moving": 0.0, "nights_away": 0,
             "spend_usd": 0.0, "postcards": 0}
    cities, countries, route = [], [], []
    for t in state["trips"]:
        if t["status"] == "cancelled":
            continue
        for s in t["segments"]:
            start = parse_utc(s.get("depart", s.get("start")))
            end = parse_utc(s.get("arrive", s.get("end")))
            if end <= since or start > now:
                continue
            if s["type"] == "stay":
                p = s["place"]
                if p["city"] not in cities:
                    cities.append(p["city"])
                if p["country"] not in countries:
                    countries.append(p["country"])
                clip_end = min(end, now)
                tz = ZoneInfo(p["tz"])
                stats["nights_away"] += max(0, (clip_end.astimezone(tz).date() - max(start, since).astimezone(tz).date()).days)
                stats["spend_usd"] += s.get("spend_usd", 0) if end <= now else 0
            elif end <= now:
                stats["flights" if s["type"] == "flight" else "other_transport"] += 1
                stats["km"] += s["km"]
                stats["hours_moving"] += s["duration_min"] / 60
                stats["spend_usd"] += s["fare_usd"]
                route.append({"mode": s["type"], "from": s["from"]["city"], "to": s["to"]["city"],
                              "number": s["number"], "date": s["depart_local"]})
        stats["postcards"] += sum(1 for m in t["moments"] if m["revealed"] and since < parse_utc(m["at"]) <= now)
    stats["hours_moving"] = round(stats["hours_moving"], 1)
    stats["spend_usd"] = round(stats["spend_usd"], 2)
    lifetime_countries = sorted({s["place"]["country"] for t in state["trips"] if t["status"] != "cancelled"
                                 for s in t["segments"] if s["type"] == "stay" and parse_utc(s["start"]) <= now})
    res = {"ok": True, "period": {"from": iso(since), "to": iso(now)}, "stats": stats,
           "cities": cities, "countries": countries, "route": route,
           "lifetime_countries": lifetime_countries,
           "equator_laps_lifetime": round(sum(s["km"] for t in state["trips"] if t["status"] != "cancelled"
                                               for s in t["segments"] if s["type"] != "stay"
                                               and parse_utc(s["arrive"]) <= now) / 40075, 3),
           "where_now": describe(state, now)["where"]}
    if args.mark:
        state["last_report_at"] = iso(now)
    save_state(state)
    out(res)


def cmd_page(args):
    """Write the footprint globe: one self-contained HTML file."""
    import page  # noqa: E402  (sibling module, standard library only)
    state = load_state()
    now = now_utc(args)
    refresh(state, now)
    save_state(state)
    dest = Path(args.out).expanduser() if args.out else home_dir() / "footprints.html"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(page.render(state, now, describe(state, now)["where"], words_for(state)), encoding="utf-8")
    out({"ok": True, "page": str(dest), "bytes": dest.stat().st_size, **language_info(state)})


def cmd_profile(args):
    state = load_state()
    prof = state["profile"]
    if args.set:
        for kv in args.set:
            k, _, v = kv.partition("=")
            if k in ("persona", "style", "name"):
                prof[k] = v
            elif k == "budget":
                prof[k] = v
            elif k == "language":
                prof[k] = check_language(v)
            elif k == "report_every_days":
                prof[k] = int(v)
            elif k in ("moments_per_day", "rest_days", "quiet_hours"):
                prof[k] = [int(x) for x in v.split("-")]
            else:
                die(f"Cannot set {k}. Home changes need `init --force`.")
        save_state(state)
    out({"ok": True, "profile": prof})


# ---------------------------------------------------------------- cli

def main(argv=None):
    ap = argparse.ArgumentParser(prog="inm", description="If Not for Monday: time engine for the stand-in.")
    ap.add_argument("--now", help="Pretend the current time is this ISO time (testing only).")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("init", help="Create the stand-in's save file.")
    p.add_argument("--name", required=True)
    p.add_argument("--city", required=True)
    p.add_argument("--country", required=True)
    p.add_argument("--lat", type=float, required=True)
    p.add_argument("--lon", type=float, required=True)
    p.add_argument("--tz", required=True, help="IANA zone, e.g. America/New_York")
    p.add_argument("--iata", default="", help="Home airport code, e.g. JFK")
    p.add_argument("--persona", default="")
    p.add_argument("--style", default="", help="Travel style: slow, food-first, mountains...")
    p.add_argument("--language", help="Language of everything the user receives, as a tag: en, zh-CN, ja, es...")
    p.add_argument("--budget", default="comfortable", help="shoestring | comfortable | lavish")
    p.add_argument("--moments-per-day", default="1-2")
    p.add_argument("--report-every-days", type=int, default=7)
    p.add_argument("--quiet-hours", default="23-8", help="No proactive messages between these hours, user's home time.")
    p.add_argument("--force", action="store_true")
    p.set_defaults(fn=cmd_init)

    p = sub.add_parser("status", help="Catch up to the real clock: where is the stand-in, what is due.")
    p.set_defaults(fn=cmd_status)

    p = sub.add_parser("book", help="Validate and save a planned trip.")
    p.add_argument("file", help="Trip plan JSON file, or - for stdin")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--allow-past", action="store_true", help="Testing only.")
    p.set_defaults(fn=cmd_book)

    sub.add_parser("cancel", help="Void a booked trip that has not started.").set_defaults(fn=cmd_cancel)
    sub.add_parser("end-early", help="Cut the current trip short where the stand-in is now.").set_defaults(fn=cmd_end_early)
    sub.add_parser("next", help="When will the next thing happen (for schedulers).").set_defaults(fn=cmd_next)
    sub.add_parser("heartbeat", help="Run on every scheduled wake: act, stay silent, or wait out quiet hours.").set_defaults(fn=cmd_heartbeat)

    p = sub.add_parser("reveal", help="Mark a due moment as sent, saving its caption and photo.")
    p.add_argument("id")
    p.add_argument("--caption", required=True)
    p.add_argument("--photo", default="")
    p.add_argument("--prompt", default="")
    p.add_argument("--force", action="store_true")
    p.set_defaults(fn=cmd_reveal)

    p = sub.add_parser("fold", help="Cover several due moments with one catch-up summary.")
    p.add_argument("ids", nargs="+")
    p.add_argument("--caption", required=True, help="The summary line that stands for them.")
    p.set_defaults(fn=cmd_fold)

    p = sub.add_parser("journal", help="Postcards already sent.")
    p.add_argument("--last", type=int, default=20)
    p.set_defaults(fn=cmd_journal)

    p = sub.add_parser("words", help="Print the words used on tickets and the globe, or save a translation of them.")
    p.add_argument("--save", metavar="FILE", help="JSON file with every value translated.")
    p.set_defaults(fn=cmd_words)

    p = sub.add_parser("ticket", help="Print tickets.")
    p.add_argument("ref", nargs="?", default="")
    p.set_defaults(fn=cmd_ticket)

    p = sub.add_parser("trips", help="List trips.")
    p.add_argument("--last", type=int, default=5)
    p.set_defaults(fn=cmd_trips)

    p = sub.add_parser("report", help="Totals behind the footprint report, for planning and for marking it as sent.")
    p.add_argument("--since")
    p.add_argument("--all", action="store_true")
    p.add_argument("--mark", action="store_true", help="Record that a report was sent now.")
    p.set_defaults(fn=cmd_report)

    p = sub.add_parser("page", help="Write the footprint report: an interactive globe with postcards, as one HTML file.")
    p.add_argument("--out", help="Where to write it. Default: <save dir>/footprints.html")
    p.set_defaults(fn=cmd_page)

    p = sub.add_parser("profile", help="Show or change the profile.")
    p.add_argument("--set", nargs="*", metavar="KEY=VALUE")
    p.set_defaults(fn=cmd_profile)

    args = ap.parse_args(argv)
    args.fn(args)


if __name__ == "__main__":
    main()
