// The globe: dots for land, state lines, a night side, and a camera that flies.
import world from "./world.js";
const D = Math.PI / 180, vec = (lon, lat) => [Math.cos(lat * D) * Math.cos(lon * D), Math.cos(lat * D) * Math.sin(lon * D), Math.sin(lat * D)];
const pack = (a, k) => { const o = new Float32Array(a.length / 2 * 3); for (let i = 0, j = 0; i < a.length; i += 2) { const v = vec(a[i] / k, a[i + 1] / k); o[j++] = v[0]; o[j++] = v[1]; o[j++] = v[2]; } return o; };
const DOTS = pack(world.dots, 10), US = pack(world.us, 100), FINE = pack(world.fine, 10), BORDERS = world.borders.map((l) => pack(l, 100)), STATES = world.states.map((l) => pack(l, 100)), COAST = world.coast.map((l) => pack(l, 100));
const DC = [-77.04, 38.9], DC_KEY = DC.join();
// 3:14 in the morning, Central time, on December 22
const SUN = vec(41, -23.4), ease = (t) => t < .5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2;

export class Globe {
  constructor() { this.arcs = []; this.lon = -40; this.lat = 25; this.zoom = 1; this.trip = null; this.cx = this.cy = this.r = 1; }
  resize(w, h) { this.w = w; this.h = h; this.cx = w * .33; this.cy = h * .5; this.base = Math.min(w * .30, h * .42); }
  /** Fly to a place. The camera pulls back on the way when it has far to go. */
  fly(lon, lat, zoom, ms) { let d = lon - this.lon; d -= 360 * Math.round(d / 360); this.trip = { from: [this.lon, this.lat, this.zoom], to: [this.lon + d, lat, zoom], at: performance.now(), ms: Math.max(1, ms), dip: Math.min(.75, Math.hypot(d, lat - this.lat) / 90) }; }
  step(now, drift) {
    const t = this.trip; if (t) { const u = Math.min(1, (now - t.at) / t.ms), e = ease(u); this.lon = t.from[0] + (t.to[0] - t.from[0]) * e; this.lat = t.from[1] + (t.to[1] - t.from[1]) * e; const z = Math.exp(Math.log(t.from[2]) + (Math.log(t.to[2]) - Math.log(t.from[2])) * e); this.zoom = Math.max(.9, z * (1 - t.dip * Math.sin(Math.PI * u))); if (u === 1) this.trip = null; }
    else this.lon += drift;
    this.r = this.base * this.zoom; const a = this.lon * D, b = this.lat * D; this.m = [Math.cos(b) * Math.cos(a), Math.cos(b) * Math.sin(a), Math.sin(b), -Math.sin(a), Math.cos(a), 0, -Math.sin(b) * Math.cos(a), -Math.sin(b) * Math.sin(a), Math.cos(b)];
  }
  put(x, y, z) { const m = this.m; return [this.cx + this.r * (m[3] * x + m[4] * y), this.cy - this.r * (m[6] * x + m[7] * y + m[8] * z), m[0] * x + m[1] * y + m[2] * z]; }
  /** A line over the surface between two places. It stays lit, and fades to a dull red. */
  arc(a, b, now, ms) { const p = vec(...a), q = vec(...b), w = Math.acos(Math.max(-1, Math.min(1, p[0] * q[0] + p[1] * q[1] + p[2] * q[2]))) || 1e-4, n = 48, pts = []; for (let i = 0; i <= n; i++) { const t = i / n, u = Math.sin((1 - t) * w) / Math.sin(w), v = Math.sin(t * w) / Math.sin(w), h = 1 + Math.sin(Math.PI * t) * w * .16; pts.push([(p[0] * u + q[0] * v) * h, (p[1] * u + q[1] * v) * h, (p[2] * u + q[2] * v) * h]); } this.arcs.push({ pts, at: now, ms: Math.max(1, ms), end: b, from: a.join() }); if (this.arcs.length > 60) this.arcs.shift(); }
  drawArcs(g, now) {
    const { cx, cy, r } = this; g.lineCap = "round";
    for (const a of this.arcs) { const k = Math.min(1, (now - a.at) / a.ms), age = Math.max(0, 1 - (now - a.at) / 14000), last = Math.floor(k * (a.pts.length - 1)); g.strokeStyle = `rgba(255,${52 + 10 * age},44,${.28 + .6 * age})`; g.lineWidth = 1 + 1.3 * age; g.beginPath(); let pen = false, tip = null;
      for (let i = 0; i <= last; i++) { const [x, y, z] = this.put(...a.pts[i]); if (z < 0 && Math.hypot(x - cx, y - cy) < r) { pen = false; continue; } pen ? g.lineTo(x, y) : g.moveTo(x, y); pen = true; tip = [x, y]; } g.stroke();
      if (k < 1 && tip) { const gl = g.createRadialGradient(...tip, 0, ...tip, 30); gl.addColorStop(0, "#fff"); gl.addColorStop(.15, "#ff3b30cc"); gl.addColorStop(1, "#ff3b3000"); g.fillStyle = gl; g.fillRect(tip[0] - 30, tip[1] - 30, 60, 60); }
      if (k === 1) { const [x, y, z] = this.at(...a.end); if (z > 0) { g.fillStyle = "#ff3b30"; g.beginPath(); g.arc(x, y, 2.6, 0, 7); g.fill(); } } }
  }
  /** Washington, where every red line starts: a star with its name. Out of view, the name stands where the line leaves the map. edge: how far the map goes to the right */
  capital(g, edge) {
    const name = "Washington, D.C.", [x, y, z] = this.at(...DC), inside = (a, b) => a > 14 && a < edge && b > 14 && b < this.h - 14; g.save(); g.font = '600 17px "Barlow Condensed","Arial Narrow",sans-serif'; g.textBaseline = "middle"; g.shadowColor = "#000"; g.shadowBlur = 6; const w = g.measureText(name).width;
    const write = (text, a, b) => { g.textAlign = "left"; g.lineJoin = "round"; g.lineWidth = 4; g.strokeStyle = "#020404"; g.strokeText(text, a, b); g.fillStyle = "#fff"; g.fillText(text, a, b); };
    if (z > .05 && inside(x, y)) {
      g.beginPath(); for (let i = 0; i < 10; i++) { const r = i % 2 ? 4 : 9.5, t = -Math.PI / 2 + i * Math.PI / 5; g.lineTo(x + r * Math.cos(t), y + r * Math.sin(t)); } g.closePath(); g.lineWidth = 3; g.strokeStyle = "#020404"; g.stroke(); g.fillStyle = "#fff"; g.fill(); x + 14 + w < edge ? write(name, x + 14, y - 13) : write(name, Math.min(x - w / 2, edge - w), y + 23);   // beside it, or below it when there is no room
    } else {
      const arc = this.arcs.at(-1), out = arc?.from === DC_KEY && arc.pts.map((p) => this.put(...p)).find(([a, b, c]) => inside(a, b) && (c > 0 || Math.hypot(a - this.cx, b - this.cy) > this.r)); if (out && performance.now() > arc.at) write(`From ${name}`, Math.max(18, Math.min(out[0] + 6, edge - w - 90)), Math.max(190, out[1] - 16));
    }
    g.restore();
  }
  /** Dashes over the ground from place to place, in order, with a number on each. places: { at, name, note, known } */
  trail(g, places, right) {
    const on = places.map((p) => this.at(...p.at)); g.save(); g.lineWidth = 1.6; g.strokeStyle = "#f1dfb0cc"; g.setLineDash([3, 6]);
    for (let i = 1; i < places.length; i++) { const p = vec(...places[i - 1].at), q = vec(...places[i].at), w = Math.acos(Math.max(-1, Math.min(1, p[0] * q[0] + p[1] * q[1] + p[2] * q[2]))) || 1e-4; let pen = false; g.beginPath(); for (let n = 0; n <= 32; n++) { const u = Math.sin((1 - n / 32) * w) / Math.sin(w), v = Math.sin(n / 32 * w) / Math.sin(w), [x, y, z] = this.put(p[0] * u + q[0] * v, p[1] * u + q[1] * v, p[2] * u + q[2] * v); if (z < 0) { pen = false; continue; } pen ? g.lineTo(x, y) : g.moveTo(x, y); pen = true; } g.stroke(); }
    g.setLineDash([]); g.textBaseline = "middle"; const seen = places.map((p, i) => ({ p, x: on[i][0], y: on[i][1], z: on[i][2] })).filter((q) => q.z > .05 && q.x > 0 && q.x < right);
    const taken = seen.map((q) => q.p.here ? [q.x - 30, q.y - 30, 60, 60] : [q.x - 12, q.y - 12, 24, 24]), hits = (a, own) => taken.reduce((n, b, i) => n + (i !== own && a[0] < b[0] + b[2] && b[0] < a[0] + a[2] && a[1] < b[1] + b[3] && b[1] < a[1] + a[3]), 0);
    for (const { p, x, y } of seen) { g.beginPath(); g.arc(x, y, p.known ? 5 : 10, 0, 7); g.fillStyle = "#0a0a08"; g.fill(); g.strokeStyle = p.known ? "#7fbcc7" : "#f1dfb0"; g.lineWidth = 1.8; g.stroke(); if (!p.known) { g.font = '600 13px "Barlow Condensed","Arial Narrow",sans-serif'; g.textAlign = "center"; g.fillStyle = "#f1dfb0"; g.fillText(String(p.n), x, y + .5); } }
    seen.forEach(({ p, x, y }, i) => {   // the name goes where it covers nothing: right, left, below, or above
      if (p.here) return; g.font = '500 17px "Barlow Condensed","Arial Narrow",sans-serif'; const w = Math.max(g.measureText(p.name).width, 40), spots = [[x + 16, y - 18], [x - 16 - w, y - 18], [x - w / 2, y + 14], [x - w / 2, y - 50], [x + 16, y + 8], [x - 16 - w, y + 8]].map(([a, b]) => [a, b, w, 36]), box = spots.reduce((a, b) => hits(b, i) < hits(a, i) ? b : a); taken.push(box);
      g.textAlign = "left"; g.shadowColor = "#000"; g.shadowBlur = 6; g.fillStyle = p.known ? "#a9ccd3" : "#f1dfb0"; g.fillText(p.name, box[0], box[1] + 10); g.font = "400 13px Barlow,sans-serif"; g.fillStyle = "#b9b39f"; g.fillText(p.note, box[0], box[1] + 27); g.shadowBlur = 0; });
    g.restore();
  }
  at(lon, lat) { return this.put(...vec(lon, lat)); }
  draw(g) {
    const { cx, cy, r, w, h, zoom } = this;
    const sea = g.createRadialGradient(cx - r * .3, cy - r * .35, r * .1, cx, cy, r); sea.addColorStop(0, "#0a1a1e"); sea.addColorStop(1, "#030708"); g.fillStyle = sea; g.beginPath(); g.arc(cx, cy, r, 0, 7); g.fill();
    if (zoom < 2.6) { const halo = g.createRadialGradient(cx, cy, r * .97, cx, cy, r * 1.12); halo.addColorStop(0, "#3d8e9d55"); halo.addColorStop(1, "#3d8e9d00"); g.fillStyle = halo; g.beginPath(); g.arc(cx, cy, r * 1.12, 0, Math.PI * 2); g.closePath(); g.moveTo(cx + r * .97, cy); g.arc(cx, cy, r * .97, 0, Math.PI * 2, true); g.closePath(); g.fill(); }
    const lines = (set, style, width) => { g.strokeStyle = style; g.lineWidth = width; g.beginPath(); for (const l of set) { let pen = false; for (let i = 0; i < l.length; i += 3) { const [x, y, z] = this.put(l[i], l[i + 1], l[i + 2]); if (z < .02 || x < -200 || x > w + 200 || y < -200 || y > h + 200) { pen = false; continue; } pen ? g.lineTo(x, y) : g.moveTo(x, y); pen = true; } } g.stroke(); };
    lines(COAST, "#3a7480aa", 1); if (zoom > 1.25) lines(BORDERS, `rgba(70,132,145,${Math.min(.5, (zoom - 1.25) * .5)})`, .8); if (zoom > 1.6) lines(STATES, `rgba(70,132,145,${Math.min(.55, (zoom - 1.6) * .35)})`, .8);
    const cut = Math.sqrt(Math.max(0, 1 - Math.min(1, Math.hypot(w * .7, h * .55) / r) ** 2)); const dot = (set, size) => { for (const night of [true, false]) { g.fillStyle = night ? "#2b5a64" : "#8fb9bf"; for (let i = 0; i < set.length; i += 3) { const a = set[i], b = set[i + 1], c = set[i + 2]; if (a * this.m[0] + b * this.m[1] + c * this.m[2] < cut) continue; if ((a * SUN[0] + b * SUN[1] + c * SUN[2] < 0) !== night) continue; const [x, y, z] = this.put(a, b, c); if (z < .04 || x < 0 || x > w || y < 0 || y > h) continue; const s = size * (.45 + .55 * z); g.fillRect(x - s / 2, y - s / 2, s, s); } } };
    if (zoom > 1.7) dot(FINE, 1.7); else dot(DOTS, 1.3 + zoom * .35); if (zoom > 1.8) dot(US, 1.5);
  }
}
