// The footprint globe. page.py puts this file inside footprints.html.
// Plain canvas and DOM: no libraries, no network, works from a local file.
{
  const $ = id => document.getElementById(id);
  const root = document.documentElement;
  const RAD = Math.PI / 180;
  const MAX_PX_PER_DEG = 160; // deepest zoom: finer than this the coastline data runs out
  const CARD_ZOOM = 2.2; // postcards appear on their marks from this zoom on
  const LABEL_ZOOM = 1.5;
  const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));

  const data = JSON.parse($("globe-data").textContent);
  const stage = $("stage"), canvas = $("globe"), marksEl = $("marks"), viewer = $("viewer"), reel = $("reel");
  const ctx = canvas.getContext("2d");

  // ---------------------------------------------------------------- geometry

  const vec = (lon, lat) => {
    const c = Math.cos(lat * RAD);
    return [c * Math.cos(lon * RAD), c * Math.sin(lon * RAD), Math.sin(lat * RAD)];
  };
  const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  const lonLat = v => [Math.atan2(v[1], v[0]) / RAD, Math.asin(clamp(v[2], -1, 1)) / RAD];
  const slerp = (a, b, t) => {
    const w = Math.acos(clamp(dot(a, b), -1, 1)), s = Math.sin(w);
    if (s < 1e-6) return a;
    const p = Math.sin((1 - t) * w) / s, q = Math.sin(t * w) / s;
    return [a[0] * p + b[0] * q, a[1] * p + b[1] * q, a[2] * p + b[2] * q];
  };

  // globe_land.txt: base64 VLQ, 0.01 degree steps, each point relative to the last.
  const decode = line => {
    const pts = [];
    let val = 0, shift = 0, x = 0, y = 0, isX = true;
    for (let i = 0; i < line.length; i++) {
      const c = line.charCodeAt(i);
      const d = c > 96 ? c - 71 : c > 64 ? c - 65 : c > 47 ? c + 4 : c === 43 ? 62 : 63;
      val |= (d & 31) << shift;
      if (d & 32) { shift += 5; continue; }
      const n = val & 1 ? -(val >> 1) : val >> 1;
      if (isX) x += n; else { y += n; pts.push([x / 100, y / 100]); }
      isX = !isX; val = shift = 0;
    }
    return pts;
  };

  // A shape keeps three levels of detail and a bounding cap to skip it when out of view.
  const shape = (pts, closed) => {
    const level = tol => {
      const kept = [];
      let last = null;
      pts.forEach((p, i) => {
        const squeeze = Math.cos(p[1] * RAD);
        if (!last || i === pts.length - 1 || Math.hypot((p[0] - last[0]) * squeeze, p[1] - last[1]) >= tol) kept.push(last = p);
      });
      const xyz = new Float32Array(kept.length * 3), ll = new Float32Array(kept.length * 2);
      kept.forEach((p, i) => { xyz.set(vec(p[0], p[1]), i * 3); ll.set(p, i * 2); });
      return { n: kept.length, xyz, ll };
    };
    const full = level(0);
    const mid = [0, 0, 0];
    for (let i = 0; i < full.xyz.length; i++) mid[i % 3] += full.xyz[i];
    const len = Math.hypot(...mid) || 1;
    const axis = mid.map(v => v / len);
    let cos = 1;
    for (let i = 0; i < full.n; i++) cos = Math.min(cos, dot(axis, full.xyz.subarray(i * 3, i * 3 + 3)));
    return { closed, axis, reach: Math.acos(clamp(cos, -1, 1)), levels: [level(0.5), level(0.12), full] };
  };

  const lands = [], borders = [];
  for (const line of $("globe-land").textContent.split("\n")) {
    if (!line || line[0] === "#") continue;
    if (line[0] === "-") borders.push(shape(decode(line.slice(1)), false));
    else lands.push(shape(decode(line), true));
  }

  // ---------------------------------------------------------------- view

  const view = { lon: 0, lat: 0, zoom: 1 };
  let W = 0, H = 0, cx = 0, cy = 0, base = 1, R = 1, maxZoom = 1;
  let ex = 0, ey = 0, nx = 0, ny = 0, nz = 0, dx = 0, dy = 0, dz = 0; // east, north, depth axes

  const aim = () => {
    view.lat = clamp(view.lat, -85, 85);
    view.lon = ((view.lon + 540) % 360) - 180;
    view.zoom = clamp(view.zoom, 0.75, maxZoom);
    R = base * view.zoom;
    const sl = Math.sin(view.lon * RAD), cl = Math.cos(view.lon * RAD);
    const sp = Math.sin(view.lat * RAD), cp = Math.cos(view.lat * RAD);
    ex = -sl; ey = cl;
    nx = -sp * cl; ny = -sp * sl; nz = cp;
    dx = cp * cl; dy = cp * sl; dz = sp;
  };
  const project = (v, lift = 1) => ({
    x: cx + R * lift * (ex * v[0] + ey * v[1]),
    y: cy - R * lift * (nx * v[0] + ny * v[1] + nz * v[2]),
    z: dx * v[0] + dy * v[1] + dz * v[2],
  });
  // Turn the globe by a drag of (px, py) screen pixels.
  const turn = (px, py) => {
    view.lon -= px / R / RAD / Math.max(0.2, Math.cos(view.lat * RAD));
    view.lat += py / R / RAD;
    aim();
  };
  // Zoom while keeping the point under (px, py) in place.
  const zoomAt = (factor, px, py) => {
    const before = R;
    view.zoom *= factor;
    aim();
    const k = R / before - 1;
    const reach = Math.hypot(px - cx, py - cy);
    if (reach < before) turn(-(px - cx) * k, -(py - cy) * k);
  };

  // ---------------------------------------------------------------- drawing

  // Is the centre of the view inside this ring? Counts crossings on the way to the North Pole.
  const holdsCentre = (ll, n) => {
    let inside = false;
    for (let i = 0, j = n - 1; i < n; j = i++) {
      let a = ll[j * 2] - view.lon, b = ll[i * 2] - view.lon;
      a -= 360 * Math.round(a / 360);
      b -= 360 * Math.round(b / 360);
      if (a > 0 === b > 0 || Math.abs(a - b) > 180) continue;
      const lat = ll[j * 2 + 1] + (ll[i * 2 + 1] - ll[j * 2 + 1]) * (a / (a - b));
      if (lat > view.lat) inside = !inside;
    }
    return inside;
  };

  // Adds a coastline to the path. Points behind the globe slide along its edge.
  const traceRing = ({ xyz, ll, n }) => {
    let any = false;
    for (let i = 2; i < n * 3 && !any; i += 3) any = dx * xyz[i - 2] + dy * xyz[i - 1] + dz * xyz[i] > 0;
    if (!any) return;
    let wasHidden = false, px = 0, py = 0, pz = 0, ax = 0, ay = 0, odd = false, hiddenAny = false, started = false;
    const to = (x, y) => {
      if (started) ctx.lineTo(cx + x * R, cy - y * R);
      else ctx.moveTo(cx + x * R, cy - y * R);
      started = true;
    };
    const slide = (x, y) => { // along the edge from (ax, ay) to (x, y)
      const from = Math.atan2(ay, ax);
      let d = Math.atan2(y, x) - from;
      d -= 2 * Math.PI * Math.round(d / (2 * Math.PI));
      const steps = Math.ceil(Math.abs(d) / 0.04);
      for (let s = 1; s <= steps; s++) to(Math.cos(from + (d * s) / steps), Math.sin(from + (d * s) / steps));
      ax = x; ay = y;
    };
    for (let k = 0; k <= n; k++) {
      const i = (k % n) * 3, X = xyz[i], Y = xyz[i + 1], Z = xyz[i + 2];
      const x = ex * X + ey * Y, y = nx * X + ny * Y + nz * Z, z = dx * X + dy * Y + dz * Z;
      if (k && py > 0 !== y > 0 && px + (x - px) * (py / (py - y)) > 0) odd = !odd;
      const hidden = z <= 0;
      if (k && hidden !== wasHidden) { // crosses the edge of the globe
        const t = pz / (pz - z), hx = px + (x - px) * t, hy = py + (y - py) * t, h = Math.hypot(hx, hy) || 1;
        if (hidden) { ax = hx / h; ay = hy / h; to(ax, ay); } else slide(hx / h, hy / h);
      }
      if (hidden) {
        const h = Math.hypot(x, y) || 1;
        if (k) slide(x / h, y / h); else { ax = x / h; ay = y / h; to(ax, ay); }
        hiddenAny = true;
      } else to(x, y);
      wasHidden = hidden; px = x; py = y; pz = z;
    }
    ctx.closePath();
    // Land that wraps round the back can come out inside out. Adding the full disc flips it back.
    if (hiddenAny && odd !== holdsCentre(ll, n)) { ctx.moveTo(cx + R, cy); ctx.arc(cx, cy, R, 0, 7); }
  };

  const traceLine = ({ xyz, n }) => {
    let on = false;
    for (let i = 0; i < n * 3; i += 3) {
      const X = xyz[i], Y = xyz[i + 1], Z = xyz[i + 2];
      if (dx * X + dy * Y + dz * Z <= 0) { on = false; continue; }
      const x = cx + R * (ex * X + ey * Y), y = cy - R * (nx * X + ny * Y + nz * Z);
      if (on) ctx.lineTo(x, y); else ctx.moveTo(x, y);
      on = true;
    }
  };

  const graticule = [];
  for (let lon = -180; lon < 180; lon += 30) graticule.push(shape(Array.from({ length: 81 }, (_, i) => [lon, -80 + i * 2]), false));
  for (let lat = -60; lat <= 60; lat += 30) graticule.push(shape(Array.from({ length: 181 }, (_, i) => [-180 + i * 2, lat]), false));

  const legs = data.legs.map(l => {
    const a = vec(l.from[1], l.from[0]), b = vec(l.to[1], l.to[0]);
    const angle = Math.acos(clamp(dot(a, b), -1, 1));
    const steps = Math.max(12, Math.ceil(angle / RAD / 1.5));
    return { ...l, angle, steps, pts: Array.from({ length: steps + 1 }, (_, i) => slerp(a, b, i / steps)) };
  });
  const lifted = (leg, t) => // flights arch above the surface, flatter as you zoom in
    leg.mode === "flight" ? 1 + (Math.min(0.22, leg.angle * 0.16) * 4 * t * (1 - t)) / Math.max(1, view.zoom) : 1;
  const legPoint = (leg, t) => {
    const i = Math.min(leg.steps - 1, Math.floor(t * leg.steps)), f = t * leg.steps - i;
    return project(slerp(leg.pts[i], leg.pts[i + 1], f), lifted(leg, t));
  };

  const drawLeg = leg => {
    ctx.beginPath();
    let on = false;
    const last = leg.done * leg.steps;
    for (let i = 0; i <= Math.ceil(last); i++) {
      const p = legPoint(leg, Math.min(i, last) / leg.steps);
      if (p.z < 0 && Math.hypot(p.x - cx, p.y - cy) < R) { on = false; continue; }
      if (on) ctx.lineTo(p.x, p.y); else ctx.moveTo(p.x, p.y);
      on = true;
    }
    ctx.strokeStyle = leg.mode === "flight" ? "#e0644a" : "#2f7d57";
    ctx.setLineDash(leg.mode === "flight" ? [] : [2, 6]);
    ctx.lineWidth = leg.mode === "flight" ? 2 : 3;
    ctx.stroke();
  };

  const drawPlane = leg => {
    const p = legPoint(leg, leg.done);
    if (p.z < 0) return;
    const q = legPoint(leg, Math.max(0, leg.done - 0.01)), r = legPoint(leg, Math.min(1, leg.done + 0.01));
    ctx.save();
    ctx.translate(p.x, p.y);
    ctx.beginPath(); ctx.arc(0, 0, 14, 0, 7); ctx.fillStyle = "#fff"; ctx.fill();
    ctx.rotate(Math.atan2(r.y - q.y, r.x - q.x));
    ctx.fillStyle = "#e0644a";
    ctx.beginPath();
    if (leg.mode === "flight") ctx.moveTo(9, 0), [[7, -1.5], [2, -1.5], [-2, -8], [-4, -8], [-2, -1.5], [-6, -1.5], [-8, -4], [-9, -4], [-8, 0],
      [-9, 4], [-8, 4], [-6, 1.5], [-2, 1.5], [-4, 8], [-2, 8], [2, 1.5], [7, 1.5]].forEach(c => ctx.lineTo(...c));
    else ctx.moveTo(7, 0), ctx.lineTo(-5, -6), ctx.lineTo(-5, 6);
    ctx.fill();
    ctx.restore();
  };

  const strokeAll = (list, detail, inView, style, width) => {
    ctx.beginPath();
    list.filter(inView).forEach(s => traceLine(s.levels[detail]));
    ctx.strokeStyle = style; ctx.lineWidth = width;
    ctx.stroke();
  };

  const draw = () => {
    const dpr = Math.min(2, devicePixelRatio || 1);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, W, H);
    ctx.setLineDash([]);
    ctx.lineJoin = ctx.lineCap = "round";
    const small = R < Math.hypot(W, H);
    if (small) { // glow of the atmosphere
      const g = ctx.createRadialGradient(cx, cy, R * 0.98, cx, cy, R * 1.16);
      g.addColorStop(0, "#9fdcf5aa"); g.addColorStop(0.25, "#6fb9dc44"); g.addColorStop(1, "#6fb9dc00");
      ctx.fillStyle = g; ctx.fillRect(0, 0, W, H);
    }
    ctx.save();
    ctx.beginPath(); ctx.arc(cx, cy, R, 0, 7); ctx.clip();
    ctx.fillStyle = "#8fd0ea"; ctx.fillRect(0, 0, W, H);

    const perDeg = R * RAD, detail = perDeg < 6 ? 0 : perDeg < 22 ? 1 : 2;
    const half = Math.hypot(W, H) / 2 + 20;
    const seen = Math.min(Math.PI / 2, half < R ? Math.asin(half / R) : Math.PI / 2);
    const depth = [dx, dy, dz];
    const inView = s => Math.acos(clamp(dot(s.axis, depth), -1, 1)) < s.reach + seen;
    strokeAll(graticule, 2, inView, "#ffffff40", 1);
    ctx.fillStyle = "#f6efdd";
    const shown = lands.filter(inView);
    for (const s of shown) { ctx.beginPath(); traceRing(s.levels[detail]); ctx.fill("evenodd"); }
    strokeAll(shown, detail, inView, "#cdbf9c", 0.8);
    strokeAll(borders, detail, inView, "#dccfb0", perDeg < 6 ? 0.6 : 1);
    if (small) { // light from the upper left
      const g = ctx.createRadialGradient(cx - R * 0.35, cy - R * 0.4, R * 0.2, cx, cy, R);
      g.addColorStop(0, "#ffffff30"); g.addColorStop(0.55, "#0d243600"); g.addColorStop(1, "#0d243666");
      ctx.fillStyle = g; ctx.fillRect(0, 0, W, H);
    }
    ctx.restore();
    legs.forEach(drawLeg);
    ctx.setLineDash([]);
    legs.filter(l => l.done < 1).forEach(drawPlane);
    layout();
  };

  // ---------------------------------------------------------------- marks and postcards

  // The postcards are plain HTML figures (they also serve readers without scripts).
  const figures = [...document.querySelectorAll("#flat figure")];
  const el = (tag, cls, parent) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    parent.append(n);
    return n;
  };
  const places = data.places.map((p, i) => {
    const cards = figures.filter(f => +f.dataset.place === i);
    const place = { ...p, v: vec(p.lon, p.lat), cards, side: 0 };
    const count = cards.length ? `, ${data.words[cards.length > 1 ? "many" : "one"].replace("{n}", cards.length)}` : "";
    place.pin = el("button", `pin ${p.kind}${p.now ? " now" : ""}`, marksEl);
    place.pin.title = p.name;
    place.pin.setAttribute("aria-label", p.name + count);
    place.pin.onclick = () => (view.zoom >= CARD_ZOOM && cards.length && focus === place ? open(place) : visit(place));
    place.label = el("span", "label", marksEl);
    place.label.textContent = p.kind === "transit" ? "" : p.name;
    if (cards.length) {
      place.stem = el("i", "stem", marksEl);
      place.card = el("button", `card${cards.length > 1 ? " stack" : ""}`, marksEl);
      place.card.setAttribute("aria-label", p.name + count);
      place.card.append(cards[0].querySelector(".pic").firstElementChild.cloneNode(true));
      if (cards.length > 1) el("b", "", place.card).textContent = cards.length;
      place.card.onclick = () => open(place);
    }
    return place;
  });
  let focus = null;

  const hits = (a, b) => a[0] < b[2] && b[0] < a[2] && a[1] < b[3] && b[1] < a[3];
  const show = (node, on) => { if (node.hidden === on) node.hidden = !on; };
  const CARD_W = 132, CARD_H = 112, GAP = 30;
  const SIDES = [[0, -1], [1, 0], [-1, 0], [0, 1]]; // above, right, left, below

  const layout = () => {
    const taken = [], pins = [];
    for (const p of places) {
      const s = p.at = project(p.v);
      p.seen = s.z > 0.05 && s.x > -20 && s.x < W + 20 && s.y > -20 && s.y < H + 20;
      show(p.pin, p.seen);
      if (!p.seen) continue;
      p.pin.style.transform = `translate(${s.x}px,${s.y}px)`;
      pins.push(p);
    }
    const order = focus ? [focus, ...places.filter(p => p !== focus)] : places;
    const scale = clamp(0.62 + (view.zoom - CARD_ZOOM) * 0.12, 0.62, W > 700 ? 1.25 : 1);
    const w = CARD_W * scale, h = CARD_H * scale;
    for (const p of order) {
      if (!p.card) continue;
      let spot = null;
      if (p.seen && view.zoom >= CARD_ZOOM) {
        // Keep the side it already has if that still works, so cards don't jump while you drag.
        for (const side of [p.side, 0, 1, 2, 3]) {
          const [sx, sy] = SIDES[side];
          const x = p.at.x + sx * (w / 2 + GAP), y = p.at.y + sy * (h / 2 + GAP);
          const box = [x - w / 2 - 5, y - h / 2 - 5, x + w / 2 + 5, y + h / 2 + 5];
          if (taken.some(b => hits(box, b))) continue;
          if (pins.some(q => q !== p && hits(box, [q.at.x - 8, q.at.y - 8, q.at.x + 8, q.at.y + 8]))) continue;
          spot = { side, x, y, sx, sy }; taken.push(box);
          break;
        }
      }
      show(p.card, !!spot); show(p.stem, !!spot);
      if (!spot) continue;
      p.side = spot.side;
      p.card.style.transform = `translate(${spot.x - CARD_W / 2}px,${spot.y - CARD_H / 2}px) scale(${scale})`;
      p.stem.style.transform = `translate(${p.at.x}px,${p.at.y}px) rotate(${Math.atan2(spot.sy, spot.sx)}rad)`;
    }
    for (const p of order) {
      const text = p.label.textContent;
      let on = !!text && p.seen && view.zoom >= LABEL_ZOOM;
      if (on) {
        const half = text.length * 4.2 + 4;
        const y = p.card && !p.card.hidden && p.side === 3 ? p.at.y - 34 : p.at.y + 12;
        const box = [p.at.x - half, y, p.at.x + half, y + 20];
        on = !taken.some(b => hits(box, b));
        if (on) { taken.push(box); p.label.style.transform = `translate(${p.at.x}px,${y}px) translateX(-50%)`; }
      }
      show(p.label, on);
    }
  };

  // ---------------------------------------------------------------- motion

  let frame = 0, flight = null, spin = null;
  const tick = now => {
    frame = 0;
    if (flight) {
      const t = clamp((now - flight.start) / flight.ms, 0, 1), s = t * t * (3 - 2 * t);
      [view.lon, view.lat] = lonLat(slerp(flight.a, flight.b, s));
      view.zoom = Math.exp(flight.z0 + (flight.z1 - flight.z0) * s - flight.dip * 4 * s * (1 - s));
      aim();
      if (t === 1) flight = null;
    } else if (spin) {
      const dt = Math.min(40, now - spin.t);
      spin.t = now;
      turn(spin.x * dt, spin.y * dt);
      const slow = Math.exp(-dt / 320);
      spin.x *= slow; spin.y *= slow;
      if (Math.hypot(spin.x, spin.y) < 0.02) spin = null;
    }
    draw();
    if (flight || spin) redraw();
  };
  const redraw = () => { frame ||= requestAnimationFrame(tick); };
  const halt = () => { flight = spin = null; };

  const flyTo = (lon, lat, zoom, ms) => {
    halt();
    const a = vec(view.lon, view.lat), b = vec(lon, clamp(lat, -85, 85));
    zoom = clamp(zoom, 0.75, maxZoom);
    if (calm) { Object.assign(view, { lon, lat, zoom }); aim(); redraw(); return; }
    const far = Math.acos(clamp(dot(a, b), -1, 1));
    const closest = Math.min(view.zoom, zoom);
    flight = {
      a, b, z0: Math.log(view.zoom), z1: Math.log(zoom), ms: ms || 700 + Math.min(900, far * 900), start: performance.now(),
      dip: clamp(Math.log(closest * far), 0, Math.log(Math.max(1, closest))), // pull back on long hops between close-ups
    };
    redraw();
  };

  // Go close enough that the nearest other place is well clear of this one.
  const visit = p => {
    focus = p;
    const near = Math.min(...places.filter(q => q !== p).map(q => Math.acos(clamp(dot(p.v, q.v), -1, 1))), 1);
    const zoom = clamp(150 / near / base, 4.5, Math.min(maxZoom, 1500 / base * 2));
    flyTo(p.lon, p.lat + (p.cards.length ? 50 / (base * zoom) / RAD : 0), Math.max(zoom, Math.min(view.zoom, maxZoom)));
  };
  const wide = () => { focus = null; flyTo(data.start[1], data.start[0], 1); };

  // ---------------------------------------------------------------- hands

  const fingers = new Map();
  let moved = 0, trail = [];
  const middle = () => {
    const f = [...fingers.values()];
    const x = f.reduce((s, p) => s + p.x, 0) / f.length, y = f.reduce((s, p) => s + p.y, 0) / f.length;
    return { x, y, gap: f.length > 1 ? Math.hypot(f[0].x - f[1].x, f[0].y - f[1].y) : 0 };
  };
  stage.addEventListener("pointerdown", ev => {
    if (ev.button) return;
    if (!fingers.size) { moved = 0; trail = []; }
    halt();
    fingers.set(ev.pointerId, { x: ev.clientX, y: ev.clientY });
  });
  addEventListener("pointermove", ev => {
    if (!fingers.has(ev.pointerId)) return;
    const was = middle();
    fingers.set(ev.pointerId, { x: ev.clientX, y: ev.clientY });
    const is = middle();
    moved += Math.hypot(is.x - was.x, is.y - was.y) + Math.abs(is.gap - was.gap);
    if (moved < 6) return;
    stage.classList.add("grabbing");
    turn(is.x - was.x, is.y - was.y);
    if (was.gap && is.gap) zoomAt(is.gap / was.gap, is.x, is.y);
    trail.push({ t: ev.timeStamp, x: is.x, y: is.y, n: fingers.size });
    if (trail.length > 6) trail.shift();
    redraw();
  });
  const lift = ev => {
    if (!fingers.delete(ev.pointerId) || fingers.size) return;
    stage.classList.remove("grabbing");
    const a = trail[0], b = trail[trail.length - 1];
    if (calm || !a || a.n > 1 || b.n > 1 || b.t - a.t < 8 || ev.timeStamp - b.t > 60) return;
    spin = { x: (b.x - a.x) / (b.t - a.t), y: (b.y - a.y) / (b.t - a.t), t: performance.now() };
    redraw();
  };
  addEventListener("pointerup", lift);
  addEventListener("pointercancel", lift);
  stage.addEventListener("click", ev => { if (moved >= 6) { ev.stopPropagation(); ev.preventDefault(); } }, true);
  stage.addEventListener("wheel", ev => {
    ev.preventDefault();
    halt();
    const step = ev.deltaY * (ev.deltaMode ? 16 : 1);
    zoomAt(Math.exp(-clamp(step, -120, 120) * (ev.ctrlKey ? 0.01 : 0.0025)), ev.clientX, ev.clientY);
    redraw();
  }, { passive: false });
  stage.addEventListener("gesturestart", ev => ev.preventDefault());
  canvas.addEventListener("dblclick", ev => {
    halt(); zoomAt(2, ev.clientX, ev.clientY); redraw();
  });
  const zoomBy = f => flyTo(view.lon, view.lat, (flight ? Math.exp(flight.z1) : view.zoom) * f, 260);
  $("in").onclick = () => zoomBy(1.8);
  $("out").onclick = () => zoomBy(1 / 1.8);
  $("all").onclick = wide;
  addEventListener("keydown", ev => {
    if (document.querySelector("dialog[open]") || ev.metaKey || ev.ctrlKey || ev.altKey) return;
    const step = { ArrowLeft: [60, 0], ArrowRight: [-60, 0], ArrowUp: [0, 60], ArrowDown: [0, -60] }[ev.key];
    if (step) { halt(); turn(...step); redraw(); }
    else if (ev.key === "+" || ev.key === "=") zoomBy(1.8);
    else if (ev.key === "-") zoomBy(1 / 1.8);
    else if (ev.key === "0" || ev.key === "Escape") wide();
    else return;
    ev.preventDefault();
  });

  // ---------------------------------------------------------------- postcard viewer

  const step = by => {
    const width = reel.clientWidth;
    reel.scrollTo({ left: (Math.round(reel.scrollLeft / width) + by) * width, behavior: calm ? "auto" : "smooth" });
  };
  const open = p => {
    reel.replaceChildren(...p.cards.map(f => f.cloneNode(true)));
    viewer.classList.toggle("single", p.cards.length < 2);
    viewer.showModal();
    reel.scrollLeft = 0;
    turned();
  };
  const turned = () => {
    const i = Math.round(reel.scrollLeft / (reel.clientWidth || 1));
    $("prev").disabled = i <= 0;
    $("next").disabled = i >= reel.children.length - 1;
  };
  reel.addEventListener("scroll", turned, { passive: true });
  $("prev").onclick = () => step(-1);
  $("next").onclick = () => step(1);
  viewer.addEventListener("keydown", ev => {
    if (ev.key === "ArrowLeft" || ev.key === "ArrowRight") { ev.preventDefault(); step(ev.key === "ArrowLeft" ? -1 : 1); }
  });
  $("papers-open").onclick = () => $("papers").showModal();
  for (const d of document.querySelectorAll("dialog")) {
    d.addEventListener("click", ev => { if (ev.target === d || ev.target.closest(".close")) d.close(); });
  }

  // ---------------------------------------------------------------- start

  const resize = () => {
    W = stage.clientWidth; H = stage.clientHeight;
    const dpr = Math.min(2, devicePixelRatio || 1);
    canvas.width = Math.round(W * dpr); canvas.height = Math.round(H * dpr);
    cx = W / 2; cy = H / 2;
    base = Math.max(60, Math.min(W * 0.46, (H - 170) * 0.5));
    maxZoom = MAX_PX_PER_DEG / RAD / base;
    aim();
    redraw();
  };
  root.classList.add("live"); // from here on the globe replaces the flat page
  view.lat = data.start[0]; view.lon = data.start[1];
  resize();
  new ResizeObserver(resize).observe(stage);
  if (!calm) { // arrive with a half turn
    view.lon -= 110; view.zoom = 0.8;
    aim();
    flyTo(data.start[1], data.start[0], 1, 1900);
  }
}
