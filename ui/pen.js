// Atticus's own circle, ported from TalkPen in Atticus.swift (adapted from Plip's Pen, MIT).
// White ink on a soft dark edge. The trail tapers and fades behind the hand; a closed loop springs into a clean ellipse.
const INK = .95, EDGE = .3, GROW = .9, HEAD = 3, TAIL = .9, SMOOTH = .1, CLOSE = 36, AREA = 1600, ROUND = .55, TAU = Math.PI * 2;
const dist = (a, b) => Math.hypot(b[0] - a[0], b[1] - a[1]), clamp = x => Math.max(0, Math.min(1, x)), mix = (a, b, t) => a + (b - a) * t;
const area = p => p.reduce((s, a, i) => { const b = p[(i + 1) % p.length]; return s + a[0] * b[1] - b[0] * a[1]; }, 0) / 2;
const length = (p, shut) => p.reduce((s, a, i) => s + (i + 1 < p.length ? dist(a, p[i + 1]) : shut ? dist(a, p[0]) : 0), 0);

// samples are [x, y, seconds]; the average narrows to nothing at the newest one and is applied twice, so the head never lags
function smooth(s) {
  const avg = s => { const end = s.at(-1)[2]; let lo = 0; return s.map(([, , t]) => { const h = Math.min(.025, end - t); while (s[lo][2] < t - h) lo++; let x = 0, y = 0, n = 0;
    for (let j = lo; j < s.length && s[j][2] <= t + h; j++, n++) { x += s[j][0]; y += s[j][1]; } return [x / n, y / n, t]; }); };
  const a = avg(s), b = avg(a); return a.map((p, i) => [2 * p[0] - b[i][0], 2 * p[1] - b[i][1], p[2]]);
}
// centripetal Catmull-Rom: a fast circle stays round
function curve(p) {
  if (p.length < 3) return p;
  const out = [p[0]], lerp = (a, b, ta, tb, t) => { const u = (t - ta) / (tb - ta); return [mix(a[0], b[0], u), mix(a[1], b[1], u)]; }, knot = (a, b) => Math.max(Math.sqrt(dist(a, b)), 1e-3);
  for (let i = 0; i < p.length - 1; i++) {
    const b = p[i], c = p[i + 1], a = p[i - 1] ?? [2 * b[0] - c[0], 2 * b[1] - c[1]], d = p[i + 2] ?? [2 * c[0] - b[0], 2 * c[1] - b[1]];
    const t1 = knot(a, b), t2 = t1 + knot(b, c), t3 = t2 + knot(c, d), n = Math.min(8, Math.max(1, Math.floor(dist(b, c) / 3)));
    for (let k = 1; k <= n; k++) { const t = mix(t1, t2, k / n), x = lerp(a, b, 0, t1, t), y = lerp(b, c, t1, t2, t), z = lerp(c, d, t2, t3, t); out.push(k === n ? c : lerp(lerp(x, y, 0, t2, t), lerp(y, z, t1, t3, t), t1, t2, t)); }
  }
  return out;
}
function even(line, n) {
  const total = length(line), out = []; let i = 0, at = 0;
  for (let k = 0; k <= n; k++) { const want = total * k / n; while (i < line.length - 2 && at + dist(line[i], line[i + 1]) < want) at += dist(line[i], line[++i]);
    const l = dist(line[i], line[i + 1]), u = l ? clamp((want - at) / l) : 0; out.push([mix(line[i][0], line[i + 1][0], u), mix(line[i][1], line[i + 1][1], u)]); }
  return out;
}
// the loop the newest steady point closes, if the app would call it a circle
function closed(samples, now, from) {
  const p = samples.filter(s => s[2] >= Math.max(from, now - 4) && s[2] <= now - SMOOTH / 2), end = p.at(-1); if (p.length < 8) return null;
  for (let i = 0; i < p.length - 7; i++) if (dist(p[i], end) <= CLOSE) {
    const l = p.slice(i), a = Math.abs(area(l)), around = length(l, true);
    if (a > AREA && length(l) > 3 * CLOSE && 4 * Math.PI * a / around ** 2 >= ROUND) return l;
  }
  return null;
}
// the ellipse a loop marks, as points matched to the drawn ones so each travels the least way
function ellipse(loop, from) {
  const n = 72, r = even([...loop, loop[0]], n).slice(0, n), cx = r.reduce((s, p) => s + p[0], 0) / n, cy = r.reduce((s, p) => s + p[1], 0) / n;
  let xx = 0, yy = 0, xy = 0; for (const p of r) { const x = p[0] - cx, y = p[1] - cy; xx += x * x / n; yy += y * y / n; xy += x * y / n; }
  const tilt = .5 * Math.atan2(2 * xy, xx - yy), mid = (xx + yy) / 2, spread = Math.sqrt((xx - yy) ** 2 / 4 + xy * xy);
  let a = Math.sqrt(2 * (mid + spread)), b = Math.sqrt(2 * Math.max(mid - spread, 1e-6)); const fit = Math.sqrt(Math.abs(area(loop)) / (Math.PI * a * b)); a *= fit; b *= fit;
  const ring = even(Array.from({ length: 361 }, (_, k) => { const t = TAU * k / 360, x = a * Math.cos(t), y = b * Math.sin(t); return [cx + x * Math.cos(tilt) - y * Math.sin(tilt), cy + x * Math.sin(tilt) + y * Math.cos(tilt)]; }), 288).slice(0, 288);
  let best = [Infinity];
  for (const turn of [1, -1]) for (let s = 0; s < 288; s += 4) { let c = 0; for (let k = 0; k <= n; k++) { const q = ring[((s + turn * 4 * k) % 288 + 288) % 288]; c += (from[k][0] - q[0]) ** 2 + (from[k][1] - q[1]) ** 2; } if (c < best[0]) best = [c, turn, s]; }
  return from.map((_, k) => ring[((best[2] + best[1] * 4 * k) % 288 + 288) % 288]);
}
const sprung = t => { const w = TAU / .36, z = .82, d = w * Math.sqrt(1 - z * z); return t >= .6 ? 1 : 1 - Math.exp(-z * w * t) * (Math.cos(d * t) + z * w / d * Math.sin(d * t)); };

// pen(canvas): down(), move(x, y), up(); box() is the marked rectangle in canvas pixels, or null
export function pen(cv, still) {
  const g = cv.getContext('2d'), layers = [EDGE, INK].map(alpha => ({ alpha, c: document.createElement('canvas') }));
  let s = [], ring = null, from = 0, held = false, raf = 0, w = 0, h = 0, k = 1, moved = 0, tick = 0;
  const size = () => { k = Math.min(devicePixelRatio, 2); w = cv.clientWidth; h = cv.clientHeight; for (const c of [cv, layers[0].c, layers[1].c]) if (c.width !== Math.round(w * k) || c.height !== Math.round(h * k)) { c.width = Math.round(w * k); c.height = Math.round(h * k); } };
  // each piece replaces what is under it, so a stroke that crosses itself never doubles up
  const ribbon = (p, radius, ink) => { for (const [j, l] of layers.entries()) { const x = l.c.getContext('2d'); x.lineCap = 'round';
    for (let i = 1; i < p.length; i++) { const r = (radius(i) + radius(i - 1)) / 2, a = (ink(i) + ink(i - 1)) / 2; if (r <= .05) continue;
      x.lineWidth = 2 * (r + (j ? 0 : GROW * Math.min(1, r / HEAD * 1.5)));
      for (const [op, v] of [['destination-out', 1], ['source-over', a]]) { x.globalCompositeOperation = op; x.globalAlpha = v; x.strokeStyle = j ? '#fff' : '#000'; x.beginPath(); x.moveTo(...p[i - 1]); x.lineTo(...p[i]); x.stroke(); } } } };
  const line = (p, r, ink) => { g.beginPath(); p.forEach((q, i) => i ? g.lineTo(q[0], q[1]) : g.moveTo(q[0], q[1])); g.closePath(); g.lineJoin = 'round';
    for (const [c, a, v] of [['#000', EDGE, r + GROW], ['#fff', INK, r]]) { g.strokeStyle = c; g.globalAlpha = a * ink; g.lineWidth = 2 * v; g.stroke(); } g.globalAlpha = 1; };
  const frame = () => {
    const now = performance.now() / 1000, dt = Math.min(1 / 30, now - tick); tick = now; raf = 0;
    g.setTransform(1, 0, 0, 1, 0, 0); g.clearRect(0, 0, cv.width, cv.height); g.setTransform(k, 0, 0, k, 0, 0);
    for (const l of layers) { const x = l.c.getContext('2d'); x.setTransform(1, 0, 0, 1, 0, 0); x.globalCompositeOperation = 'source-over'; x.clearRect(0, 0, cv.width, cv.height); x.setTransform(k, 0, 0, k, 0, 0); }
    const loop = s.length > 8 && closed(s, now, from);
    if (loop && !ring) { const start = even(smooth(loop), 72); ring = { at: now, from: start, to: ellipse(loop, start), lit: 0, v: 0 }; from = now - SMOOTH / 2; }
    let live = false;
    const settled = clamp((now - moved - .08) / .28), recent = s.filter(q => q[2] >= Math.max(now - TAIL * (1 - settled * settled * (3 - 2 * settled)), from));
    if (ring) {
      // dim and thin while the hand still circles, full ink once it stops
      const want = !held || now - moved > .12 ? 1 : 0, o = TAU / .36, c = ring.v + o * (ring.lit - want), e = Math.exp(-o * dt), x = ring.lit - want; ring.lit = want + (x + c * dt) * e; ring.v = (ring.v - o * c * dt) * e;
      const p = still ? 1 : sprung(now - ring.at), level = .4 + .6 * ring.lit, r = 1.5 + .5 * ring.lit, pts = ring.from.map((q, i) => [mix(q[0], ring.to[i][0], p), mix(q[1], ring.to[i][1], p)]);
      if (p < 1) { ribbon(pts, i => mix(HEAD * (i / 72) ** .6, r, clamp(p)), i => mix(Math.min(1, i / 72 / .65) ** 1.4, level, clamp(p))); live = true; } else line(pts, r, level);
      live ||= Math.abs(want - ring.lit) > .004 || held;
    }
    if (recent.length > 1) {
      const p = curve(smooth(recent)), at = [0]; for (let i = 1; i < p.length; i++) at.push(at[i - 1] + dist(p[i - 1], p[i])); const total = at.at(-1) || 1;
      ribbon(p, i => HEAD * (at[i] / total) ** .6, i => Math.min(1, at[i] / total / .65) ** 1.4); live = true;
    }
    g.setTransform(1, 0, 0, 1, 0, 0); for (const l of layers) { g.globalAlpha = l.alpha; g.drawImage(l.c, 0, 0); } g.globalAlpha = 1;
    if (live || held) run();
  };
  const run = () => { raf ||= requestAnimationFrame(frame); };
  return {
    down() { size(); s = []; ring = null; from = 0; held = true; moved = tick = performance.now() / 1000; run(); },
    move(x, y) { const t = performance.now() / 1000; if (s.length && t - s.at(-1)[2] < .003) return; if (!s.length || dist(s.at(-1), [x, y]) > .5) moved = t; s.push([x, y, t]); run(); },
    up() { held = false; run(); },
    clear() { s = []; ring = null; held = false; run(); },
    box() { const p = ring ? ring.to : s; if (p.length < 2) return null; const xs = p.map(q => q[0]), ys = p.map(q => q[1]), x = Math.min(...xs), y = Math.min(...ys); return { x, y, w: Math.max(...xs) - x, h: Math.max(...ys) - y, ring: !!ring }; },
  };
}
