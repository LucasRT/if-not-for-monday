"""Footprint page: one self-contained HTML file (passport, route map, boarding
passes, postcards) built from the save file. Used by `inm.py page`.

Standard library only. No network: no map tiles, fonts or scripts are loaded,
so the file opens anywhere and can be sent as a single attachment.
"""

from __future__ import annotations

import base64
import hashlib
import html
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

MAX_EMBED_BYTES = 6 * 1024 * 1024
MODE_LABEL = {"flight": "Flight", "train": "Train", "bus": "Bus", "ferry": "Ferry", "drive": "Drive"}


def e(x) -> str:
    return html.escape(str(x if x is not None else ""), quote=True)


def _utc(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(timezone.utc)


def _local(s: str, tz: str, fmt: str) -> str:
    return _utc(s).astimezone(ZoneInfo(tz)).strftime(fmt)


def _data_uri(path: str) -> str:
    try:
        p = Path(path).expanduser()
        if not p.is_file() or p.stat().st_size > MAX_EMBED_BYTES:
            return ""
        mime = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
                ".webp": "image/webp", ".gif": "image/gif"}.get(p.suffix.lower())
        if not mime:
            return ""
        return f"data:{mime};base64," + base64.b64encode(p.read_bytes()).decode()
    except OSError:
        return ""


def _code(p: dict) -> str:
    return (p.get("iata") or "".join(c for c in p["city"].upper() if c.isalpha())[:3]).upper()


def _avatar(prof: dict) -> str:
    d = Path(prof.get("avatar_dir", "")).expanduser()
    if d.is_dir():
        for f in sorted(d.iterdir()):
            uri = _data_uri(str(f))
            if uri:
                return uri
    return ""


def _barcode(seed: str) -> str:
    h = hashlib.sha256(seed.encode()).digest() * 2
    bars, x = [], 0
    for b in h[:46]:
        w = 1 + b % 3
        bars.append(f'<rect x="{x}" y="0" width="{w}" height="40"/>')
        x += w + 1 + (b >> 4) % 2
    return f'<svg class="barcode" viewBox="0 0 {x} 40" preserveAspectRatio="none">{"".join(bars)}</svg>'


# ------------------------------------------------------------------ map

_LAND = None


def _land() -> list:
    """Coastline rings as [(lon, lat), ...], loaded once from world_land.txt."""
    global _LAND
    if _LAND is None:
        _LAND = []
        f = Path(__file__).resolve().parent / "world_land.txt"
        if f.is_file():
            for line in f.read_text(encoding="utf-8").splitlines():
                if line and not line.startswith("#"):
                    ring = []
                    for pair in line.split():
                        a, b = pair.split(",")
                        ring.append((int(a) / 2, int(b) / 2))
                    _LAND.append(ring)
    return _LAND


def _route_map(trip: dict | None, home: dict, all_places: list) -> str:
    """Stylised SVG map: graticule, places, and arcs for each leg. No tiles."""
    legs = [s for s in (trip or {}).get("segments", []) if s["type"] != "stay"]
    pts = [home] + [s["to"] for s in legs] + [s["from"] for s in legs]
    if len(pts) < 2:
        pts = [home] + all_places
    lats = [p["lat"] for p in pts]
    # unwrap longitudes around home so a Pacific crossing doesn't span the world
    def ulon(lon):
        return home["lon"] + ((lon - home["lon"] + 180) % 360 - 180)
    lons = [ulon(p["lon"]) for p in pts]
    lat0, lat1, lon0, lon1 = min(lats), max(lats), min(lons), max(lons)
    span = max(lat1 - lat0, (lon1 - lon0) * 0.6, 6.0)
    padlat, padlon = span * 0.35, span * 0.55
    lat0, lat1, lon0, lon1 = lat0 - padlat, lat1 + padlat, lon0 - padlon, lon1 + padlon
    # keep aspect roughly right using a mid-latitude cosine (equirectangular)
    k = math.cos(math.radians((lat0 + lat1) / 2))
    W = 640
    H = int(min(440, max(280, W * (lat1 - lat0) / max((lon1 - lon0) * k, 1e-6))))
    sx = W / max((lon1 - lon0) * k, 1e-6)
    sy = H / max(lat1 - lat0, 1e-6)
    s = min(sx, sy)
    cx, cy = (lon0 + lon1) / 2, (lat0 + lat1) / 2

    def xy(p):
        return (W / 2 + (ulon(p["lon"]) - cx) * k * s, H / 2 - (p["lat"] - cy) * s)

    out = [f'<svg class="map" viewBox="0 0 {W} {H}" role="img" aria-label="Route map">',
           '<defs><linearGradient id="sea" x1="0" y1="0" x2="1" y2="1">'
           '<stop offset="0" stop-color="#bfe3f2"/><stop offset="1" stop-color="#d4ecf3"/></linearGradient></defs>',
           f'<rect width="{W}" height="{H}" fill="url(#sea)"/>']
    vlon0, vlon1 = cx - W / 2 / (k * s), cx + W / 2 / (k * s)
    vlat0, vlat1 = cy - H / 2 / s, cy + H / 2 / s
    for ring in _land():
        lons_r, prev = [], None
        for lon, _ in ring:  # make each ring continuous across the antimeridian
            lon = ulon(lon) if prev is None else prev + ((lon - prev + 180) % 360 - 180)
            lons_r.append(lon)
            prev = lon
        lats_r = [lat for _, lat in ring]
        if max(lats_r) < vlat0 or min(lats_r) > vlat1:
            continue
        for off in (-360, 0, 360):
            if max(lons_r) + off < vlon0 or min(lons_r) + off > vlon1:
                continue
            d = " ".join(f"{W / 2 + (lo + off - cx) * k * s:.1f},{H / 2 - (la - cy) * s:.1f}"
                         for lo, la in zip(lons_r, lats_r))
            out.append(f'<polygon class="land" points="{d}"/>')
    step = next(g for g in (1, 2, 5, 10, 15, 30, 45) if span / g < 8)
    g = math.floor(lon0 / step) * step
    while g <= lon1:
        x = W / 2 + (g - cx) * k * s
        out.append(f'<line class="grat" x1="{x:.1f}" y1="0" x2="{x:.1f}" y2="{H}"/>')
        g += step
    g = math.floor(lat0 / step) * step
    while g <= lat1:
        y = H / 2 - (g - cy) * s
        out.append(f'<line class="grat" x1="0" y1="{y:.1f}" x2="{W}" y2="{y:.1f}"/>')
        g += step
    for p in all_places:
        x, y = xy(p)
        if -20 < x < W + 20 and -20 < y < H + 20:
            out.append(f'<circle class="ghost" cx="{x:.1f}" cy="{y:.1f}" r="3"/>')
    for leg in legs:
        (x1, y1), (x2, y2) = xy(leg["from"]), xy(leg["to"])
        dx, dy = x2 - x1, y2 - y1
        bend = 0.22 if leg["type"] == "flight" else 0.06
        mx, my = (x1 + x2) / 2 - dy * bend, (y1 + y2) / 2 + dx * bend
        if my > (y1 + y2) / 2:  # always bow upwards, like a flight path on a map
            mx, my = (x1 + x2) / 2 + dy * bend, (y1 + y2) / 2 - dx * bend
        cls = "arc flight" if leg["type"] == "flight" else "arc ground"
        out.append(f'<path class="{cls}" d="M{x1:.1f},{y1:.1f} Q{mx:.1f},{my:.1f} {x2:.1f},{y2:.1f}"/>')
    seen, n, boxes = {}, 0, []
    stops = [home] + [s["to"] for s in legs] if legs else [home]
    for p in stops:
        key = p["city"].lower()
        if key in seen:
            continue
        n += 1
        seen[key] = n
        x, y = xy(p)
        home_cls = " home" if n == 1 else ""
        tw = 9 * len(p["city"]) + 4
        tries = [("start", x + 14, y + 5), ("end", x - 14, y + 5), ("middle", x, y + 30), ("middle", x, y - 18)]
        if x > W * 0.72:
            tries[0], tries[1] = tries[1], tries[0]
        for anchor, tx, ty in tries:
            bx = tx if anchor == "start" else tx - tw if anchor == "end" else tx - tw / 2
            box = (bx, ty - 14, bx + tw, ty + 4)
            if not any(box[0] < b[2] and b[0] < box[2] and box[1] < b[3] and b[1] < box[3] for b in boxes):
                break
        boxes += [box, (x - 12, y - 12, x + 12, y + 12)]
        out.append(f'<g class="stop{home_cls}"><circle cx="{x:.1f}" cy="{y:.1f}" r="11"/>'
                   f'<text class="num" x="{x:.1f}" y="{y + 4:.1f}">{n}</text>'
                   f'<text class="lbl" x="{tx:.1f}" y="{ty:.1f}" text-anchor="{anchor}">{e(p["city"])}</text></g>')
    out.append("</svg>")
    return "".join(out)


# ------------------------------------------------------------------ sections

def _status_line(where: dict) -> str:
    st = where.get("state")
    if st == "in_transit":
        return f"On the {where.get('mode', 'way')} to {where.get('to')}"
    if st == "exploring":
        return f"Exploring {where.get('city')}"
    if st == "about_to_leave":
        return f"Packing in {where.get('city')}"
    if st == "resting_at_home":
        return f"Slow days at home in {where.get('city')}"
    if st == "based_abroad":
        return f"Lingering in {where.get('city')}"
    return f"Choosing the next trip, in {where.get('city')}"


def _passport(state: dict, stats: dict) -> str:
    prof = state["profile"]
    created = _utc(state["created_at"])
    doc = hashlib.sha1((prof["name"] + state["created_at"]).encode()).hexdigest()[:4].upper()
    name = prof["name"].upper()
    av = _avatar(prof)
    photo = (f'<img src="{av}" alt="">' if av else
             f'<div class="initials">{e(prof["name"][:1].upper())}</div>')
    tiles = "".join(f'<div class="tile"><b>{e(v)}</b><span>{e(k)}</span></div>' for k, v in stats.items())
    return f"""
<section>
  <h2>{e(prof['name'])}'s passport</h2>
  <p class="sub">Travel document and travel record</p>
  <div class="passport">
    <div class="pp-head"><div class="seal">&#9673;</div><div><div class="pp-title">TRAVEL DOCUMENT</div>
      <div class="pp-kicker">FICTIONAL STAND-IN &middot; IDENTIFICATION PAGE</div></div><div class="chip"></div></div>
    <div class="pp-body">
      <div class="pp-photo">{photo}<small>PHOTOGRAPH</small></div>
      <dl>
        <div><dt>Type</dt><dd>P</dd></div><div><dt>Document no.</dt><dd>{e(name.split()[0][:6])}-{doc}</dd></div>
        <div class="wide"><dt>Name</dt><dd>{e(name)}</dd></div>
        <div class="wide"><dt>Home</dt><dd>{e(prof['home']['city'].upper())}</dd></div>
        <div><dt>Date of issue</dt><dd>{created:%d %b %Y}</dd></div>
        <div><dt>Date of expiry</dt><dd>{created.replace(year=created.year + 10) - timedelta(days=1):%d %b %Y}</dd></div>
        <div class="wide"><dt>Authority</dt><dd>IF NOT FOR MONDAY</dd></div>
      </dl>
    </div>
    <div class="pp-foot">THIS DOCUMENT IS FICTIONAL AND FOR NOVELTY USE ONLY</div>
  </div>
  <div class="tiles">{tiles}</div>
</section>"""


def _trip_section(trip: dict | None, state: dict, where: dict, now: datetime) -> str:
    home = state["profile"]["home"]
    places = []
    for t in state["trips"]:
        if t["status"] == "cancelled":
            continue
        places += [s["place"] for s in t["segments"] if s["type"] == "stay"]
    pill = f'<span class="pill"><i></i>{e(_status_line(where))}</span>'
    if not trip:
        return f"""
<section><div class="row"><h2>Route map</h2>{pill}</div>
<p class="sub">No trip booked yet.</p><div class="card mapcard">{_route_map(None, home, places)}</div></section>"""
    stops = [home["city"]] + [s["to"]["city"] for s in trip["segments"] if s["type"] != "stay"]
    start, end = _utc(trip["start"]), _utc(trip["end"])
    tz = home["tz"]
    days_total = max(1, (end.astimezone(ZoneInfo(tz)).date() - start.astimezone(ZoneInfo(tz)).date()).days + 1)
    if now < start:
        day, frac = 0, 0.0
    else:
        day = min(days_total, (min(now, end).astimezone(ZoneInfo(tz)).date() - start.astimezone(ZoneInfo(tz)).date()).days + 1)
        frac = min(1.0, (now - start) / (end - start))
    progress = ("Not started" if day == 0 else f"Day {day} of {days_total}") if now < end else "Trip complete"
    rows = []
    n = 0
    for s in trip["segments"]:
        if s["type"] == "stay":
            p = s["place"]
            rows.append(f'<div class="stop-row"><span class="badge">{n + 1}</span><div><b>{e(p["city"])}</b>'
                        f'<small>{e(_local(s["start"], p["tz"], "%a %d %b"))} &ndash; {e(_local(s["end"], p["tz"], "%a %d %b"))}'
                        f' &middot; {s.get("nights", 0)} night(s) &middot; {e(p["country"])}</small></div></div>')
            n += 1
        else:
            if n == 0:
                f = s["from"]
                rows.append(f'<div class="stop-row"><span class="badge">1</span><div><b>{e(f["city"])}</b>'
                            f'<small>Departs {e(s["depart_local"])}</small></div><span class="code">{e(_code(f))}</span></div>')
                n = 1
            label = " &middot; ".join(x for x in (f'~{s["km"]:,} km', e(s["number"]) or e(MODE_LABEL[s["type"]])) if x)
            rows.append(f'<div class="leg-row {e(s["type"])}">{label}</div>')
            if s is trip["segments"][-1]:
                t = s["to"]
                rows.append(f'<div class="stop-row"><span class="badge">{n + 1}</span><div><b>{e(t["city"])}</b>'
                            f'<small>Arrives {e(s["arrive_local"])}</small></div><span class="code">{e(_code(t))}</span></div>')
    return f"""
<section>
  <div class="row"><h2>{e(trip.get("title") or "Route map")}</h2>{pill}</div>
  <p class="sub">{" &rarr; ".join(e(c) for c in stops)}</p>
  <div class="card mapcard">{_route_map(trip, home, places)}
    <div class="progress"><div class="bar"><div style="width:{frac * 100:.0f}%"></div></div><span>{e(progress)}</span></div>
  </div>
  {f'<p class="why">{e(trip["why"])}</p>' if trip.get("why") else ""}
  <div class="card stops">{"".join(rows)}</div>
</section>"""


def _boarding_passes(trip: dict | None, state: dict) -> str:
    if not trip:
        return ""
    legs = [s for s in trip["segments"] if s["type"] != "stay"]
    if not legs:
        return ""
    name = state["profile"]["name"].upper()
    cards = []
    for i, s in enumerate(legs):
        f, t = s["from"], s["to"]
        dur = f'{s["duration_min"] // 60}h {s["duration_min"] % 60:02d}m'
        tag = "Outbound" if i == 0 else ("Return" if i == len(legs) - 1 and t["city"] == state["profile"]["home"]["city"] else f"Leg {i + 1}")
        extra = "".join(f'<div><dt>{k}</dt><dd>{e(s[key])}</dd></div>'
                        for k, key in (("Gate", "gate"), ("Terminal", "terminal")) if s.get(key))
        cards.append(f"""
<div class="pass">
  <div class="pass-top"><span class="tag">{e(tag)}</span><span>{e(f["city"])} &rarr; {e(t["city"])}</span><b>{e(s["number"])}</b></div>
  <div class="pass-body">
    <p class="meta">{e(" · ".join(x for x in (s["carrier"], MODE_LABEL[s["type"]], s["cabin"].title(), _local(s["depart"], f["tz"], "%a %d %b %Y")) if x))}</p>
    <div class="codes">
      <div><div class="big">{e(_code(f))}</div><small>{e(f["city"])}</small><div class="time">{e(_local(s["depart"], f["tz"], "%H:%M"))}</div></div>
      <div class="arcline"><svg viewBox="0 0 120 30"><path d="M4,24 Q60,-6 116,24"/><circle cx="4" cy="24" r="3"/><circle class="end" cx="116" cy="24" r="3"/></svg><small>{dur}</small></div>
      <div class="r"><div class="big">{e(_code(t))}</div><small>{e(t["city"])}</small><div class="time">{e(_local(s["arrive"], t["tz"], "%H:%M"))}</div></div>
    </div>
    <dl class="facts"><div><dt>Passenger</dt><dd>{e(name)}</dd></div><div><dt>Seat</dt><dd>{e(s["seat"])}</dd></div>{extra}</dl>
    <dl class="facts plain">
      {f'<div><dt>Aircraft</dt><dd>{e(s["aircraft"])}</dd></div>' if s.get("aircraft") else ""}
      <div><dt>Imaginary fare</dt><dd>~${s["fare_usd"]:,.0f}</dd></div>
      <div><dt>Arrives</dt><dd>{e(_local(s["arrive"], t["tz"], "%a %d %b"))}</dd></div>
    </dl>
  </div>
  <div class="stub">{_barcode(s["ticket"]["ref"])}<div><small>STUB &middot; {e(s["ticket"]["ref"])}</small><b>{e(_code(f))}&ndash;{e(_code(t))} &middot; {e(s["seat"])}</b></div></div>
  <div class="sim">SIMULATED &middot; NOT A REAL TICKET &middot; NO MONEY WAS SPENT{" · schedule: " + e(s["source"]) if s.get("source") else ""}</div>
</div>""")
    return f'<section><h2>Boarding passes</h2><p class="sub">{e(trip.get("title") or "")}</p>{"".join(cards)}</section>'


def _postcards(state: dict) -> str:
    cards = []
    for t in state["trips"]:
        for m in t["moments"]:
            if not m.get("revealed") or m.get("folded"):
                continue
            img = _data_uri(m.get("photo", "")) if m.get("photo") else ""
            seed = int(hashlib.md5(m["id"].encode()).hexdigest()[:6], 16)
            hue = seed % 360
            pic = (f'<img src="{img}" alt="">' if img else
                   f'<div class="ph" style="background:linear-gradient(135deg,hsl({hue} 45% 78%),hsl({(hue + 50) % 360} 50% 62%))">'
                   f'<span>{e(m["city"])}</span></div>')
            cards.append(f'<figure class="postcard"><div class="pic">{pic}<span class="when">{e(m["local"])}</span></div>'
                         f'<figcaption><p>{e(m.get("caption", ""))}</p><span class="chip-loc">{e(m["city"])}'
                         f'{", " + e(m["country"]) if m.get("country") else ""}</span></figcaption></figure>')
    if not cards:
        return ('<section><h2>Postcards</h2><p class="sub">None yet. '
                'The first one comes from the airport.</p></section>')
    cards.reverse()  # newest first
    return (f'<section><div class="row"><h2>Postcards</h2><span class="count">{len(cards)}</span></div>'
            f'<p class="sub">AI-generated images. Newest first, swipe for more.</p><div class="postcards">{"".join(cards)}</div></section>')


CSS = """
:root{--bg:#eef2f0;--ink:#13304a;--mute:#6b7c86;--card:#fff;--green:#2f7d57;--coral:#e0644a;--line:#e3e9e6}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);
font:15px/1.45 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif}
main{max-width:560px;margin:0 auto;padding:28px 18px 60px}
header{display:flex;align-items:center;gap:14px;margin-bottom:8px}
header .av{width:52px;height:52px;border-radius:50%;overflow:hidden;background:#cfe0d6;display:grid;place-items:center;font-weight:700;font-size:22px}
header .av img{width:100%;height:100%;object-fit:cover}
header h1{font-size:22px;margin:0}header p{margin:0;color:var(--mute);font-size:13px}
h2{font-size:26px;margin:34px 0 2px;letter-spacing:-.3px}.sub{color:var(--mute);margin:0 0 14px}
.row{display:flex;align-items:center;justify-content:space-between;gap:10px}.row h2{margin-top:34px}
.pill{background:#fff;border-radius:999px;padding:7px 14px;font-size:13px;font-weight:600;white-space:nowrap;margin-top:30px;box-shadow:0 1px 3px #0001}
.pill i{display:inline-block;width:8px;height:8px;border-radius:50%;background:var(--coral);margin-right:8px}
.count{color:var(--mute);margin-top:34px}
.card{background:var(--card);border-radius:24px;box-shadow:0 2px 10px #13304a10;overflow:hidden}
.passport{border-radius:20px;padding:16px 18px 10px;border:1.5px solid #8a9bbd;background:
repeating-radial-gradient(circle at 80% 90%,#f6f3ec 0 6px,#efece4 6px 7px),#f6f3ec;font-family:Georgia,"Times New Roman",serif}
.pp-head{display:flex;align-items:center;gap:12px}.seal{font-size:30px;color:#4c6a9a}
.pp-title{letter-spacing:3px;font-size:18px;color:#2c4a7a}.pp-kicker{font:10px/1.4 system-ui,sans-serif;letter-spacing:1.5px;color:#5a6b85}
.chip{margin-left:auto;width:40px;height:30px;border-radius:6px;background:linear-gradient(135deg,#e7cf8e,#c9a45a)}
.pp-body{display:grid;grid-template-columns:120px 1fr;gap:16px;margin-top:14px}
.pp-photo{display:flex;flex-direction:column;align-items:center;gap:4px}
.pp-photo img,.pp-photo .initials{width:120px;height:150px;object-fit:cover;border:1px solid #8a9bbd;border-radius:3px}
.pp-photo .initials{display:grid;place-items:center;font-size:54px;background:#dfe7e1;color:#4c6a9a}
.pp-photo small,.pp-foot{font:9px system-ui,sans-serif;letter-spacing:1.5px;color:#6a7890}
dl{margin:0;display:grid;grid-template-columns:1fr 1fr;gap:6px 12px}dl .wide{grid-column:1/-1}
dt{font:9px system-ui,sans-serif;letter-spacing:1.4px;color:#6a7890;text-transform:uppercase}
dd{margin:0;font-size:16px;letter-spacing:1px;color:#1f3557;border-bottom:1px solid #d3d0c6;padding-bottom:3px}
.pp-foot{text-align:right;margin-top:10px}
.tiles{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin-top:14px}
.tile{background:#fff;border-radius:20px;padding:14px 6px;text-align:center}.tile b{display:block;font-size:24px}
.tile span{color:var(--mute);font-size:12px}
.map{display:block;width:100%;height:auto}.land{fill:#f4efe3;stroke:#d9d2bf;stroke-width:.8;stroke-linejoin:round}.grat{stroke:#b9cfcf;stroke-width:.6;stroke-dasharray:2 4}
.ghost{fill:#9fb3b0}.arc{fill:none;stroke-width:2.4;stroke-linecap:round}
.arc.flight{stroke:var(--coral);stroke-dasharray:7 6}.arc.ground{stroke:var(--green);stroke-dasharray:3 4}
.stop circle{fill:var(--ink);stroke:#fff;stroke-width:3}.stop.home circle{fill:var(--green)}
.stop .num{fill:#fff;font:700 11px system-ui,sans-serif;text-anchor:middle}
.stop .lbl{fill:var(--ink);font:700 15px system-ui,sans-serif;paint-order:stroke;stroke:#ffffffcc;stroke-width:4px}
.progress{display:flex;align-items:center;gap:12px;padding:14px 18px}
.bar{flex:1;height:8px;border-radius:9px;background:#eef2ef}.bar div{height:100%;border-radius:9px;background:var(--green);min-width:8px}
.progress span{background:var(--ink);color:#fff;border-radius:999px;padding:6px 14px;font-size:13px;font-weight:600;white-space:nowrap}
.why{color:var(--mute);font-style:italic;margin:12px 4px}
.stops{margin-top:12px;padding:8px 14px}
.stop-row{display:flex;align-items:center;gap:12px;padding:10px 4px}.stop-row b{display:block;font-size:17px}
.stop-row small{color:var(--mute)}.stop-row .code{margin-left:auto;font-weight:800;font-size:18px}
.badge{flex:none;width:30px;height:30px;border-radius:50%;background:#e4efe8;color:var(--green);display:grid;place-items:center;font-weight:700}
.leg-row{color:var(--coral);font-size:13px;padding:0 0 0 46px;font-weight:600}.leg-row.train,.leg-row.bus,.leg-row.ferry,.leg-row.drive{color:var(--green)}
.leg-row:before{content:"\\2708\\FE0E  "}.leg-row.train:before{content:"\\1F686\\FE0E  "}
.pass{background:#fff;border-radius:24px;overflow:hidden;margin-bottom:16px;box-shadow:0 2px 10px #13304a10}
.pass-top{background:var(--ink);color:#fff;display:flex;align-items:center;justify-content:space-between;gap:8px;padding:14px 18px;font-weight:600}
.pass-top .tag{background:#ffffff1f;border-radius:999px;padding:4px 12px;font-size:13px}
.pass-body{padding:14px 18px 6px}.meta{color:var(--mute);margin:0 0 6px;font-size:13px}
.codes{display:grid;grid-template-columns:1fr 110px 1fr;align-items:center}.codes .r{text-align:right}
.big{font-size:46px;font-weight:800;letter-spacing:-1px;line-height:1}.codes small{display:block;font-weight:700}
.time{color:var(--green);font-size:26px;font-weight:800}
.arcline{text-align:center;color:var(--mute)}.arcline path{fill:none;stroke:var(--coral);stroke-width:2;stroke-dasharray:4 4}
.arcline circle{fill:var(--coral)}.arcline circle.end{fill:var(--green)}
.facts{background:#f2f5f3;border-radius:16px;padding:12px 14px;margin:12px 0 4px;grid-template-columns:repeat(auto-fit,minmax(90px,1fr))}
.facts dd{border:0;font:700 15px system-ui,sans-serif;letter-spacing:.5px;color:var(--ink)}
.facts.plain{background:none;padding:6px 0}
.stub{display:flex;align-items:center;gap:14px;border-top:2px dashed var(--line);padding:12px 18px}
.barcode{width:55%;height:40px;fill:var(--ink)}.stub div{margin-left:auto;text-align:right}.stub small{display:block;color:var(--mute);font-size:11px}
.sim{background:#fbeae5;color:#a2412c;font:700 10px system-ui,sans-serif;letter-spacing:1.2px;text-align:center;padding:7px}
.postcards{display:grid;grid-auto-flow:column;grid-auto-columns:86%;gap:14px;overflow-x:auto;scroll-snap-type:x mandatory;padding:4px 2px 14px;margin:0 -2px}
.postcard{scroll-snap-align:center;margin:0;background:#fff;border-radius:24px;padding:10px;box-shadow:0 2px 10px #13304a10;position:relative}
.postcard img,.postcard .ph{display:block;width:100%;aspect-ratio:4/3;object-fit:cover;border-radius:18px}
.postcard .ph{display:grid;place-items:center;color:#ffffffd9;font-size:28px;font-weight:800}
.pic{position:relative}.when{position:absolute;left:12px;bottom:12px;background:#ffffffe6;border-radius:999px;padding:4px 12px;font-size:12px;font-weight:600}
figcaption{padding:12px 8px 6px}figcaption p{margin:0 0 10px;color:#3e5260}
.chip-loc{background:#eef3f0;border-radius:999px;padding:5px 12px;font-size:12px;font-weight:600}
footer{margin-top:40px;color:var(--mute);font-size:12px;text-align:center}
@media (max-width:420px){.big{font-size:36px}.tiles{grid-template-columns:repeat(2,1fr)}.pp-body{grid-template-columns:90px 1fr}
.pp-photo img,.pp-photo .initials{width:90px;height:115px}}
"""


def render(state: dict, now: datetime, where: dict) -> str:
    prof = state["profile"]
    trips = [t for t in state["trips"] if t["status"] != "cancelled"]
    trip = next((t for t in trips if t["status"] in ("booked", "underway")), None) or (trips[-1] if trips else None)
    past = [s for t in trips for s in t["segments"] if s["type"] == "stay" and _utc(s["start"]) <= now]
    cities = {s["place"]["city"] for s in past}
    postcards = sum(1 for t in trips for m in t["moments"] if m.get("revealed") and not m.get("folded"))
    spend = sum(s.get("fare_usd", 0) if s["type"] != "stay" else s.get("spend_usd", 0)
                for t in trips for s in t["segments"]
                if _utc(s.get("depart", s.get("start"))) <= now)
    started = [t for t in trips if _utc(t["start"]) <= now]
    stats = {"trips": len(started), "places": len(cities), "postcards": postcards,
             "imaginary $": f"{spend:,.0f}"}
    av = _avatar(prof)
    head_av = f'<img src="{av}" alt="">' if av else e(prof["name"][:1].upper())
    home_now = now.astimezone(ZoneInfo(prof["home"]["tz"]))
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(prof['name'])}'s footprints &middot; If Not for Monday</title><style>{CSS}</style></head>
<body><main>
<header><div class="av">{head_av}</div><div><h1>{e(prof['name'])}'s travels</h1>
<p>{home_now:%a %d %b %Y, %H:%M} in {e(prof['home']['city'])} &middot; {e(_status_line(where))}</p></div></header>
{_trip_section(trip, state, where, now)}
{_boarding_passes(trip, state)}
{_postcards(state)}
{_passport(state, stats)}
<footer>If Not for Monday &middot; Where would I be, if nothing held me?<br>
Every ticket and booking here is SIMULATED. No money was spent. Photos are AI-generated.</footer>
</main></body></html>
"""
