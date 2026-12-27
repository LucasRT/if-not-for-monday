"""Footprint page: one self-contained HTML file with an interactive globe, built
from the save file. Used by `inm.py page`.

The globe (globe.js) shows a mark for every place the stand-in has been, with its
postcards attached. The passport and boarding passes sit behind one button. Where
scripts can't run (some file previews), the page falls back to a flat route map and
the postcards.

Standard library only. No network: no map tiles, fonts or scripts are loaded,
so the file opens anywhere and can be sent as a single attachment.
"""

from __future__ import annotations

import base64
import hashlib
import html
import io
import json
import math
import shutil
import subprocess
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import words as words_  # noqa: E402  (sibling module)

MAX_EMBED_BYTES = 6 * 1024 * 1024
MAX_PHOTO_BYTES = 12 * 1024 * 1024  # all postcards together, so the file stays easy to send
PHOTO_PX = 1200
HERE = Path(__file__).resolve().parent
RTL = {"ar", "he", "fa", "ur"}


def e(x) -> str:
    return html.escape(str(x if x is not None else ""), quote=True)


def _utc(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(timezone.utc)


def _local(s: str, tz: str) -> datetime:
    return _utc(s).astimezone(ZoneInfo(tz))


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


def _small_photo(path: str) -> str:
    """The photo as a data URI, shrunk when Pillow or macOS `sips` is there to do it."""
    p = Path(path).expanduser()
    if not p.is_file():
        return ""
    try:
        from PIL import Image, ImageOps
        with Image.open(p) as im:
            im = ImageOps.exif_transpose(im).convert("RGB")
            im.thumbnail((PHOTO_PX, PHOTO_PX))
            buf = io.BytesIO()
            im.save(buf, "JPEG", quality=82)
        return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
    except Exception:  # no Pillow, or a file it can't read
        pass
    if shutil.which("sips"):
        with tempfile.TemporaryDirectory() as tmp:
            small = Path(tmp) / "small.jpg"
            subprocess.run(["sips", "-Z", str(PHOTO_PX), "-s", "format", "jpeg", str(p), "--out", str(small)],
                           capture_output=True)
            if small.is_file():
                return _data_uri(str(small))
    return _data_uri(str(p))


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
        f = HERE / "world_land.txt"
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

def _passport(state: dict, stats: list, w: dict) -> str:
    prof = state["profile"]
    created = _utc(state["created_at"])
    doc = hashlib.sha1((prof["name"] + state["created_at"]).encode()).hexdigest()[:4].upper()
    name = prof["name"].upper()
    av = _avatar(prof)
    photo = (f'<img src="{av}" alt="">' if av else
             f'<div class="initials">{e(prof["name"][:1].upper())}</div>')
    tiles = "".join(f'<div class="tile"><b>{e(v)}</b><span>{e(k)}</span></div>' for k, v in stats)
    return f"""
<section>
  <div class="passport">
    <div class="pp-head"><div class="seal">&#9673;</div><div><div class="pp-title">{e(w["passport"])}</div>
      <div class="pp-kicker">{e(w["passport_sub"])}</div></div><div class="chip"></div></div>
    <div class="pp-body">
      <div class="pp-photo">{photo}<small>{e(w["photograph"])}</small></div>
      <dl>
        <div><dt>{e(w["type"])}</dt><dd>P</dd></div><div><dt>{e(w["document_no"])}</dt><dd>{e(name.split()[0][:6])}-{doc}</dd></div>
        <div class="wide"><dt>{e(w["name"])}</dt><dd>{e(name)}</dd></div>
        <div class="wide"><dt>{e(w["home"])}</dt><dd>{e(prof['home']['city'].upper())}</dd></div>
        <div><dt>{e(w["issued"])}</dt><dd>{e(words_.when(w, created, "date_plain"))}</dd></div>
        <div><dt>{e(w["expires"])}</dt><dd>{e(words_.when(w, created + timedelta(days=3652), "date_plain"))}</dd></div>
        <div class="wide"><dt>{e(w["authority"])}</dt><dd>IF NOT FOR MONDAY</dd></div>
      </dl>
    </div>
  </div>
  <div class="tiles">{tiles}</div>
</section>"""


def _same_place(a: dict, b: dict) -> bool:
    x = math.sin(math.radians(b["lat"] - a["lat"]) / 2) ** 2 + math.cos(math.radians(a["lat"])) * \
        math.cos(math.radians(b["lat"])) * math.sin(math.radians(b["lon"] - a["lon"]) / 2) ** 2
    km = 12742 * math.asin(math.sqrt(min(1.0, x)))
    same_name = (a["city"].lower(), a["country"].lower()) == (b["city"].lower(), b["country"].lower())
    return km < 40 or (same_name and km < 200)


def _between(a: dict, b: dict, t: float) -> tuple:
    """Point a fraction t of the way along the great circle from a to b."""
    def vec(p):
        la, lo = math.radians(p["lat"]), math.radians(p["lon"])
        return (math.cos(la) * math.cos(lo), math.cos(la) * math.sin(lo), math.sin(la))
    u, v = vec(a), vec(b)
    w = math.acos(max(-1.0, min(1.0, sum(i * j for i, j in zip(u, v)))))
    if math.sin(w) < 1e-6:
        return a["lat"], a["lon"]
    p, q = math.sin((1 - t) * w) / math.sin(w), math.sin(t * w) / math.sin(w)
    x, y, z = (i * p + j * q for i, j in zip(u, v))
    return math.degrees(math.asin(max(-1.0, min(1.0, z)))), math.degrees(math.atan2(y, x))


def _globe(state: dict, now: datetime) -> tuple:
    """What the globe shows: (data for globe.js, postcards as [(place index, moment, local time)], newest first).

    Only the past and the leg under way. A booked trip stays a surprise until it happens.
    """
    home = state["profile"]["home"]
    trips = [t for t in state["trips"] if t["status"] != "cancelled"]
    places = []

    def mark(p: dict, kind: str) -> int:
        for i, q in enumerate(places):
            if q["kind"] != "transit" and _same_place(p, q["at"]):
                if kind == "stay" and q["kind"] == "stop":
                    q["kind"] = "stay"
                return i
        places.append({"at": p, "kind": kind})
        return len(places) - 1

    here = mark(home, "home")
    segments = [s for t in trips for s in t["segments"]]
    for s in segments:  # stays first: a city's own coordinates beat its airport's
        if s["type"] == "stay" and _utc(s["start"]) <= now:
            mark(s["place"], "stay")
    legs, moving = {}, None
    for s in segments:
        if s["type"] == "stay" or _utc(s["depart"]) > now:
            continue
        a, b = mark(s["from"], "stop"), None
        done = min(1.0, (now - _utc(s["depart"])) / (_utc(s["arrive"]) - _utc(s["depart"])))
        if done == 1.0:
            b = here = mark(s["to"], "stop")
            key = (min(a, b), max(a, b), s["type"])
        else:
            key = moving = "moving"
        end = places[b]["at"] if b is not None else s["to"]
        start = places[a]["at"]
        if a != b:
            legs[key] = {"mode": s["type"], "done": round(done, 4),
                         "from": [start["lat"], start["lon"]], "to": [end["lat"], end["lon"]]}

    cards = []
    for t in trips:
        for m in t["moments"]:
            if not m.get("revealed") or m.get("folded"):
                continue
            s = t["segments"][m["segment"]]
            if s["type"] == "stay":
                i = mark(s["place"], "stay")
            elif m["kind"] == "in_transit":
                frac = (_utc(m["at"]) - _utc(s["depart"])) / (_utc(s["arrive"]) - _utc(s["depart"]))
                lat, lon = _between(s["from"], s["to"], frac)
                places.append({"at": {"city": m["city"], "country": m["country"], "lat": lat, "lon": lon}, "kind": "transit"})
                i = len(places) - 1
            else:
                i = mark(s["from"], "stop")
            tz = (s.get("place") or s["from"])["tz"]
            cards.append((i, m, _local(m["at"], tz)))
    cards.sort(key=lambda c: c[1]["at"], reverse=True)

    start = places[here]["at"]["lat"], places[here]["at"]["lon"]
    if moving:
        leg = legs["moving"]
        start = _between(*({"lat": p[0], "lon": p[1]} for p in (leg["from"], leg["to"])), leg["done"])
    data = {
        "start": [round(x, 3) for x in start],
        "places": [{"name": p["at"]["city"], "lat": round(p["at"]["lat"], 3), "lon": round(p["at"]["lon"], 3),
                    "kind": p["kind"], "now": i == here and not moving} for i, p in enumerate(places)],
        "legs": list(legs.values()),
    }
    return data, cards


def _boarding_passes(trip: dict | None, state: dict, w: dict) -> str:
    if not trip:
        return ""
    legs = [s for s in trip["segments"] if s["type"] != "stay"]
    if not legs:
        return ""
    name = state["profile"]["name"].upper()
    cards = []
    for i, s in enumerate(legs):
        f, t = s["from"], s["to"]
        dur = e(w["duration"].format(h=s["duration_min"] // 60, m=f'{s["duration_min"] % 60:02d}'))
        tag = w["outbound"] if i == 0 else (w["return"] if i == len(legs) - 1 and t["city"] == state["profile"]["home"]["city"] else w["leg"].format(n=i + 1))
        extra = "".join(f'<div><dt>{e(w[key])}</dt><dd>{e(s[key])}</dd></div>'
                        for key in ("gate", "terminal") if s.get(key))
        cards.append(f"""
<div class="pass">
  <div class="pass-top"><span class="tag">{e(tag)}</span><span>{e(f["city"])} &rarr; {e(t["city"])}</span><b>{e(s["number"])}</b></div>
  <div class="pass-body">
    <p class="meta">{e(" · ".join(x for x in (s["carrier"], w[s["type"]], words_.cabin(w, s["cabin"]), words_.when(w, _local(s["depart"], f["tz"]), "date")) if x))}</p>
    <div class="codes">
      <div><div class="big">{e(_code(f))}</div><small>{e(f["city"])}</small><div class="time">{_local(s["depart"], f["tz"]):%H:%M}</div></div>
      <div class="arcline"><svg viewBox="0 0 120 30"><path d="M4,24 Q60,-6 116,24"/><circle cx="4" cy="24" r="3"/><circle class="end" cx="116" cy="24" r="3"/></svg><small>{dur}</small></div>
      <div class="r"><div class="big">{e(_code(t))}</div><small>{e(t["city"])}</small><div class="time">{_local(s["arrive"], t["tz"]):%H:%M}</div></div>
    </div>
    <dl class="facts"><div><dt>{e(w["passenger"])}</dt><dd>{e(name)}</dd></div><div><dt>{e(w["seat"])}</dt><dd>{e(s["seat"])}</dd></div>{extra}</dl>
    <dl class="facts plain">
      {f'<div><dt>{e(w["aircraft"])}</dt><dd>{e(s["aircraft"])}</dd></div>' if s.get("aircraft") else ""}
      <div><dt>{e(w["fare"])}</dt><dd>${s["fare_usd"]:,.0f}</dd></div>
      <div><dt>{e(w["arrives"])}</dt><dd>{e(words_.when(w, _local(s["arrive"], t["tz"]), "date_short"))}</dd></div>
    </dl>
  </div>
  <div class="stub">{_barcode(s["ticket"]["ref"])}<div><small>{e(w["stub"])} &middot; {e(s["ticket"]["ref"])}</small><b>{e(_code(f))}&ndash;{e(_code(t))} &middot; {e(s["seat"])}</b></div></div>
</div>""")
    return f'<section>{"".join(cards)}</section>'


def _postcards(cards: list, w: dict) -> str:
    """The postcards as figures. globe.js pins them to the marks and opens them full size."""
    # When there are too many photos for one file, each place keeps its newest first.
    seen, first, rest = set(), [], []
    for i, m, _ in cards:
        (rest if i in seen else first).append(m)
        seen.add(i)
    photos, room = {}, MAX_PHOTO_BYTES
    for m in first + rest:
        uri = _small_photo(m["photo"]) if m.get("photo") and room > 0 else ""
        if uri and len(uri) <= room:
            photos[m["id"]] = uri
            room -= len(uri)
    out = []
    for i, m, local in cards:
        hue = int(hashlib.md5(m["id"].encode()).hexdigest()[:6], 16) % 360
        img = photos.get(m["id"])
        pic = (f'<img src="{img}" alt="">' if img else
               f'<div class="ph" style="background:linear-gradient(135deg,hsl({hue} 45% 78%),hsl({(hue + 50) % 360} 50% 62%))"></div>')
        out.append(f'<figure class="postcard" data-place="{i}"><div class="pic">{pic}</div>'
                   f'<figcaption><p>{e(m.get("caption", ""))}</p>'
                   f'<small>{e(m["city"][:1].upper() + m["city"][1:])} &middot; {e(words_.when(w, local))}</small></figcaption></figure>')
    return "".join(out)


CSS = """
:root{--bg:#eef2f0;--ink:#13304a;--mute:#6b7c86;--card:#fff;--green:#2f7d57;--coral:#e0644a;--line:#e3e9e6}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);
font:15px/1.45 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif}
main{max-width:560px;margin:0 auto;padding:18px}
.passport{border-radius:20px;padding:16px 18px 10px;border:1.5px solid #8a9bbd;background:
repeating-radial-gradient(circle at 80% 90%,#f6f3ec 0 6px,#efece4 6px 7px),#f6f3ec;font-family:Georgia,"Times New Roman",serif}
.pp-head{display:flex;align-items:center;gap:12px}.seal{font-size:30px;color:#4c6a9a}
.pp-title{letter-spacing:3px;font-size:18px;color:#2c4a7a}.pp-kicker{font:10px/1.4 system-ui,sans-serif;letter-spacing:1.5px;color:#5a6b85}
.chip{margin-left:auto;width:40px;height:30px;border-radius:6px;background:linear-gradient(135deg,#e7cf8e,#c9a45a)}
.pp-body{display:grid;grid-template-columns:120px 1fr;gap:16px;margin-top:14px}
.pp-photo{display:flex;flex-direction:column;align-items:center;gap:4px}
.pp-photo img,.pp-photo .initials{width:120px;height:150px;object-fit:cover;border:1px solid #8a9bbd;border-radius:3px}
.pp-photo .initials{display:grid;place-items:center;font-size:54px;background:#dfe7e1;color:#4c6a9a}
dl{margin:0;display:grid;grid-template-columns:1fr 1fr;gap:6px 12px}dl .wide{grid-column:1/-1}
dt{font:9px system-ui,sans-serif;letter-spacing:1.4px;color:#6a7890;text-transform:uppercase}
dd{margin:0;font-size:16px;letter-spacing:1px;color:#1f3557;border-bottom:1px solid #d3d0c6;padding-bottom:3px}
.tiles{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin-top:14px}
.tile{background:#fff;border-radius:20px;padding:14px 6px;text-align:center}.tile b{display:block;font-size:24px}
.tile span{color:var(--mute);font-size:12px}
.map{display:block;width:100%;height:auto}.land{fill:#f4efe3;stroke:#d9d2bf;stroke-width:.8;stroke-linejoin:round}.grat{stroke:#b9cfcf;stroke-width:.6;stroke-dasharray:2 4}
.ghost{fill:#9fb3b0}.arc{fill:none;stroke-width:2.4;stroke-linecap:round}
.arc.flight{stroke:var(--coral);stroke-dasharray:7 6}.arc.ground{stroke:var(--green);stroke-dasharray:3 4}
.stop circle{fill:var(--ink);stroke:#fff;stroke-width:3}.stop.home circle{fill:var(--green)}
.stop .num{fill:#fff;font:700 11px system-ui,sans-serif;text-anchor:middle}
.stop .lbl{fill:var(--ink);font:700 15px system-ui,sans-serif;paint-order:stroke;stroke:#ffffffcc;stroke-width:4px}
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
.pp-photo small{font:9px system-ui,sans-serif;letter-spacing:1.5px;color:#6a7890}
.passport{padding-bottom:16px}
.postcard{margin:0 0 16px;background:#fff;color:var(--ink);border-radius:24px;padding:10px;box-shadow:0 2px 10px #13304a10}
.postcard img,.postcard .ph{display:block;width:100%;aspect-ratio:4/3;object-fit:cover;border-radius:16px}
figcaption{padding:12px 8px 6px}figcaption p{margin:0 0 8px;font-size:16px}figcaption small{color:var(--mute);font-size:13px}
#flat .map{border-radius:24px;margin:14px 0}#flat h1{font-size:20px;margin:0}
#stage,.live #flat{display:none}#stage,#reel{direction:ltr}
.live,.live body{height:100%;overflow:hidden;overscroll-behavior:none}
.live body{background:radial-gradient(circle at 50% 45%,#1c4560,#0d2436 70%)}
.live #stage{display:block;position:fixed;inset:0;overflow:hidden;touch-action:none;cursor:grab;user-select:none;-webkit-user-select:none}
#stage.grabbing,#stage.grabbing *{cursor:grabbing}
#globe{position:absolute;inset:0;width:100%;height:100%}
[hidden]{display:none!important}
button{font:inherit;color:inherit;border:0;background:none;padding:0;cursor:pointer;-webkit-tap-highlight-color:transparent}
button:focus-visible{outline:3px solid #ffd45e;outline-offset:2px}
#marks{isolation:isolate}#marks>*{position:absolute;left:0;top:0}
.pin{width:40px;height:40px;margin:-20px 0 0 -20px;display:grid;place-items:center;border-radius:50%}
.pin{z-index:1}.pin:before{content:"";width:14px;height:14px;border-radius:50%;background:var(--coral);border:3px solid #fff;box-shadow:0 1px 5px #0d243680}
.pin.home:before{background:var(--green)}.pin.stop:before{width:9px;height:9px;border-width:2px}
.pin.transit:before{width:10px;height:10px;border-width:2px;background:var(--ink)}
.pin.now:after{content:"";position:absolute;width:20px;height:20px;border-radius:50%;border:2px solid #fff;animation:ping 2s ease-out infinite}
@keyframes ping{from{transform:scale(.8);opacity:1}to{transform:scale(2.4);opacity:0}}
.label{font-size:13px;font-weight:700;line-height:20px;white-space:nowrap;pointer-events:none;color:var(--ink);
text-shadow:0 0 3px #fff,0 0 3px #fff,0 0 3px #fff,0 0 5px #fff}
.stem{width:34px;height:2px;margin-top:-1px;background:#fff;transform-origin:0 50%;pointer-events:none}
.card{width:132px;height:112px;padding:5px;background:#fff;border-radius:12px;box-shadow:0 6px 18px #0d243659;animation:pop .22s ease-out}
.card>img,.card>.ph{display:block;width:100%;height:100%;object-fit:cover;border-radius:8px;position:relative}
.card.stack:before{content:"";position:absolute;inset:0;border-radius:12px;background:#fff;transform:rotate(5deg);box-shadow:0 2px 8px #0d243640;z-index:-1}
.card.stack:after{content:"";position:absolute;inset:0;border-radius:12px;background:#fff;z-index:-1}
.card b{position:absolute;right:10px;top:10px;min-width:24px;padding:0 7px;line-height:24px;border-radius:12px;background:var(--ink);color:#fff;font-size:13px}
@keyframes pop{from{opacity:0}to{opacity:1}}
.top,.foot{position:absolute;left:0;right:0;display:flex;align-items:center;gap:10px;pointer-events:none;color:#fff;font-weight:600}
.top{top:0;padding:max(16px,env(safe-area-inset-top)) 16px 0}.foot{bottom:0;padding:0 16px max(18px,env(safe-area-inset-bottom))}
.now-chip,.totals{background:#0d2436d9;border-radius:24px;padding:5px 16px 5px 5px;display:flex;align-items:center;gap:10px;min-height:44px;font-size:15px}
.totals{padding-left:16px;font-size:14px}@media (max-width:340px){.totals{font-size:12px}}
.av{flex:none;width:34px;height:34px;border-radius:50%;overflow:hidden;background:#cfe0d6;color:var(--ink);display:grid;place-items:center;font-weight:700}
.av img{width:100%;height:100%;object-fit:cover}
.tools{position:absolute;right:16px;top:50%;transform:translateY(-50%);display:grid;border-radius:24px;overflow:hidden;background:#fff;box-shadow:0 4px 14px #0d243659}
.round{width:44px;height:44px;display:grid;place-items:center;background:#fff;color:var(--ink)}.tools .round+.round{border-top:1px solid var(--line)}
.round svg{width:20px;height:20px;fill:none;stroke:currentColor;stroke-width:2;stroke-linecap:round;stroke-linejoin:round}
.foot .round,dialog .round{border-radius:50%;box-shadow:0 4px 14px #0d243659}.foot .round{margin-left:auto;pointer-events:auto}
.round:disabled{opacity:0}
dialog{border:0;padding:0;background:none;color:var(--ink);max-width:none;max-height:none;margin:auto}
dialog::backdrop{background:#0d2436d9}
#viewer{width:min(480px,100vw);overflow:visible}
#reel{display:flex;overflow-x:auto;scroll-snap-type:x mandatory;scrollbar-width:none;align-items:center}
#reel::-webkit-scrollbar{display:none}
#reel .postcard{flex:0 0 calc(100% - 32px);min-width:0;margin:0 16px;scroll-snap-align:center;max-height:80dvh;overflow-y:auto}
.nav{display:flex;justify-content:center;gap:14px;padding-top:16px}.single #prev,.single #next{display:none}
#papers{width:min(560px,100vw);height:100dvh;overflow-y:auto;background:var(--bg)}
#papers .close{position:sticky;top:12px;margin:12px 12px 0 auto;z-index:1}#papers main{padding-top:12px}#papers section{margin-bottom:18px}
@media (max-width:420px){.big{font-size:36px}.tiles{grid-template-columns:repeat(2,1fr)}.pp-body{grid-template-columns:90px 1fr}
.pp-photo img,.pp-photo .initials{width:90px;height:115px}}
@media (prefers-reduced-motion:reduce){.pin.now:after,.card{animation:none}}
"""


def _icon(path: str) -> str:
    return f'<svg viewBox="0 0 24 24" aria-hidden="true"><path d="{path}"/></svg>'


def render(state: dict, now: datetime, where: dict, w: dict) -> str:
    prof = state["profile"]
    trips = [t for t in state["trips"] if t["status"] != "cancelled"]
    trip = next((t for t in trips if t["status"] in ("booked", "underway")), None) or (trips[-1] if trips else None)
    data, cards = _globe(state, now)
    stays = [s["place"] for t in trips for s in t["segments"] if s["type"] == "stay" and _utc(s["start"]) <= now]
    cities = {(p["city"].lower(), p["country"].lower()) for p in stays}
    km = sum(s["km"] for t in trips for s in t["segments"] if s["type"] != "stay" and _utc(s["arrive"]) <= now)
    spend = sum(s.get("fare_usd", 0) if s["type"] != "stay" else s.get("spend_usd", 0)
                for t in trips for s in t["segments"]
                if _utc(s.get("depart", s.get("start"))) <= now)
    started = sum(1 for t in trips if _utc(t["start"]) <= now)
    stats = [(w["tile_trips"], started), (w["tile_places"], len(cities)), (w["tile_postcards"], len(cards)),
             (w["tile_spent"], f"${spend:,.0f}")]
    totals = e(" · ".join((words_.count(w, started, "trip", "trips"), words_.count(w, len(cities), "place", "places"),
                           w["km"].format(n=f"{km:,}"))))
    av = _avatar(prof)
    head_av = f'<img src="{av}" alt="">' if av else e(prof["name"][:1].upper())
    status = e(words_.status(w, where))
    data["words"] = {"one": w["postcard"], "many": w["postcards"]}
    lang = prof.get("language") or "en"
    direction = "rtl" if lang.split("-")[0].lower() in RTL else "ltr"
    globe_json = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    land = (HERE / "globe_land.txt").read_text(encoding="utf-8")
    script = (HERE / "globe.js").read_text(encoding="utf-8")
    return f"""<!DOCTYPE html>
<html lang="{e(lang)}" dir="{direction}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>{e(w["page_title"].format(name=prof["name"]))}</title><style>{CSS}</style></head>
<body>
<main id="flat"><h1>{status}</h1>{_route_map(trip, prof["home"], stays)}{_postcards(cards, w)}</main>
<div id="stage">
  <canvas id="globe" role="img" aria-label="{e(w["globe"])}"></canvas>
  <div id="marks"></div>
  <div class="top"><div class="now-chip"><span class="av">{head_av}</span>{status}</div></div>
  <div class="tools">
    <button class="round" id="in" aria-label="{e(w["zoom_in"])}">{_icon("M12 5v14M5 12h14")}</button>
    <button class="round" id="out" aria-label="{e(w["zoom_out"])}">{_icon("M5 12h14")}</button>
    <button class="round" id="all" aria-label="{e(w["whole_globe"])}">{_icon("M12 3a9 9 0 1 0 0 18a9 9 0 1 0 0-18M3 12h18M12 3c5 5 5 13 0 18M12 3c-5 5-5 13 0 18")}</button>
  </div>
  <div class="foot"><div class="totals">{totals}</div>
    <button class="round" id="papers-open" aria-label="{e(w["papers"])}">{_icon("M5 3h14v18H5zM12 7a3 3 0 1 0 0 6a3 3 0 1 0 0-6M9 17h6")}</button></div>
</div>
<dialog id="viewer" aria-label="{e(words_.count(w, len(cards), "postcard", "postcards"))}"><div id="reel"></div><div class="nav">
  <button class="round" id="prev" aria-label="{e(w["previous"])}">{_icon("M15 5l-7 7l7 7")}</button>
  <button class="round close" aria-label="{e(w["close"])}">{_icon("M6 6l12 12M18 6L6 18")}</button>
  <button class="round" id="next" aria-label="{e(w["next"])}">{_icon("M9 5l7 7l-7 7")}</button></div></dialog>
<dialog id="papers" aria-label="{e(w["papers"])}"><button class="round close" aria-label="{e(w["close"])}">{_icon("M6 6l12 12M18 6L6 18")}</button>
<main>{_passport(state, stats, w)}{_boarding_passes(trip, state, w)}</main></dialog>
<script type="application/json" id="globe-data">{globe_json}</script>
<script type="text/plain" id="globe-land">{land}</script>
<script>{script}</script>
</body></html>
"""
