// Rebuilds scripts/globe_land.txt from Natural Earth 1:50m (public domain).
// Only needed to change the map data; the skill itself never runs this.
//   npm i --no-save world-atlas@2 topojson-client@3 && node tools/make_globe_land.js
const fs = require("fs"), path = require("path");
const { feature, mesh } = require("topojson-client");
const world = JSON.parse(fs.readFileSync(require.resolve("world-atlas/countries-50m.json"), "utf8"));
const ABC = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
const vlq = n => {
  let v = n < 0 ? (-n << 1) | 1 : n << 1, s = "";
  do { const d = v & 31; v >>>= 5; s += ABC[v ? d | 32 : d]; } while (v);
  return s;
};
// One line of points: 0.01 degree steps, each stored as the difference from the last.
const encode = pts => {
  let x = 0, y = 0, n = 0, s = "";
  for (const [lon, lat] of pts) {
    const a = Math.round(lon * 100), b = Math.round(lat * 100);
    if (n && a === x && b === y) continue;
    s += vlq(a - x) + vlq(b - y);
    x = a; y = b; n++;
  }
  return n > 1 ? s : "";
};
const land = feature(world, world.objects.land);
const polys = (land.features || [land]).flatMap(f => f.geometry.type === "Polygon" ? [f.geometry.coordinates] : f.geometry.coordinates);
const rings = polys.flat().filter(r => r.length > 3).map(encode).filter(Boolean);
const borders = mesh(world, world.objects.countries, (a, b) => a !== b).coordinates.map(encode).filter(Boolean);
const out = [
  "# Natural Earth 1:50m coastlines and borders (public domain, naturalearthdata.com).",
  "# Made by tools/make_globe_land.js. One line per coastline; lines starting with - are borders.",
  ...rings, ...borders.map(b => "-" + b)].join("\n") + "\n";
fs.writeFileSync(path.join(__dirname, "../scripts/globe_land.txt"), out);
console.log(rings.length, "coastlines,", borders.length, "borders,", out.length, "bytes");
