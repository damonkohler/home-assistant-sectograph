// Judges the names the sectograph card writes in its wedges by geometry, for
// the offline tests (sectograph_card_names.py runs this file in node) and
// for the browser fixture render, which passes real text widths.
//
// judge(wedge, lines, width) -> { shown, failures }
//
//   wedge   { title, active, polygon, cuts }: the outline as drawn and the
//           outlines a name keeps clear of, px from the dial's center, y down.
//   lines   in reading order: { text, size, pitch, weight, white } and
//           { x, y, angle, width } (its middle, the way it runs in degrees
//           clockwise from rightward) or { radius, from, to, width } (dial
//           degrees in the order it runs).
//   width   (text, size) -> px.
//   shown   "none", "cut" or how the whole name shows ("upright", "along",
//           "curve"), then its size and lines: "upright 12/2".
//
// What is drawn may be off by TOL. The search for a better place tries
// places a grid apart that keep SURE px more than they must (SURE_SLANTED for
// a name along the wedge or its curve), so it names only
// a place that surely has room; it follows no layout of the card's.

const TIERS = [[12, 14], [11, 13], [10, 12], [9, 10.5], [8, 9.5]];
const ALONG_LINES = 6;
const TOL = 0.5;
const [SURE, SURE_SLANTED] = [0.5, 1];
const GRID = 0.5;
const NEAR = 2;
// A mark's light edge reaches this far past its outline.
const EDGE = 0.75;
const DEG = Math.PI / 180;
const WHOLE = Infinity;

const segmenter = new Intl.Segmenter("en", { granularity: "grapheme" });
export const graphemes = (text) => [...segmenter.segment(text)].map((s) => s.segment);
const clearances = (size) => (size > 9 ? [4, 2] : [2.5, 1.5]);
const pitchOf = (size) => (TIERS.find(([s]) => Math.abs(s - size) < 0.05) || [0, size * 1.2])[1];
const dialAngle = (x, y) => (Math.atan2(x, -y) / DEG + 360) % 360;
const polar = (r, deg) => [r * Math.sin(deg * DEG), -r * Math.cos(deg * DEG)];
const turn = (a, b) => Math.abs(((a - b + 540) % 360) - 180);
const edgesOf = (points) => points.map((p, i) => [p, points[(i + 1) % points.length]]);

// The distance from a point to the nearest of `edges`.
function toEdges(x, y, edges) {
  let least = Infinity;
  for (let i = 0; i < edges.length; i++) {
    const [a, b] = edges[i];
    const dx = b[0] - a[0];
    const dy = b[1] - a[1];
    const px = x - a[0];
    const py = y - a[1];
    const t = Math.min(1, Math.max(0, (px * dx + py * dy) / (dx * dx + dy * dy || 1)));
    least = Math.min(least, (px - t * dx) ** 2 + (py - t * dy) ** 2);
  }
  return Math.sqrt(least);
}

function inside(x, y, edges) {
  let hit = false;
  for (const [[ax, ay], [bx, by]] of edges) {
    if (ay > y !== by > y && x < ((bx - ax) * (y - ay)) / (by - ay) + ax) hit = !hit;
  }
  return hit;
}

// Where a name may lie in a wedge.
class Room {
  constructor({ polygon, cuts, active }) {
    this.outline = active ? 1.5 : 0;
    this.edges = edgesOf(polygon).filter(([a, b]) => a[0] !== b[0] || a[1] !== b[1]);
    const radii = polygon.map(([x, y]) => Math.hypot(x, y));
    [this.inner, this.outer] = [Math.min(...radii), Math.max(...radii)];
    this.mid = (this.inner + this.outer) / 2;
    // A straight piece along a circle is part of the inner or outer edge, any
    // other of some length a side; the rest are the round corners.
    const bend = ([a, b]) => Math.abs(Math.hypot(...a) - Math.hypot(...b));
    const long = ([a, b]) => Math.hypot(a[0] - b[0], a[1] - b[1]) > 0.5;
    this.arcs = this.edges.filter((e) => bend(e) < 0.01);
    this.sides = this.edges.filter((e) => bend(e) >= 0.01 && long(e));
    this.cuts = cuts.map(edgesOf);
    this.grids = new Map();
    const angles = polygon.map((p) => dialAngle(...p)).sort((a, b) => a - b);
    let [gap, from] = [-1, 0];
    angles.forEach((a, i) => {
      const step = (angles[(i + 1) % angles.length] - a + 360) % 360;
      if (step > gap && !inside(...polar(this.mid, a + step / 2), this.edges)) [gap, from] = [step, a + step];
    });
    this.middle = polar(this.mid, from + (360 - Math.max(0, gap)) / 2);
  }

  // Whether a name of `size` px may cover a point, up to TOL.
  holds(x, y, size) {
    const [ends, sides] = clearances(size);
    const o = this.outline - TOL;
    const reach = toEdges(x, y, this.edges);
    if (!inside(x, y, this.edges) && reach > TOL) return false;
    if (reach < o || toEdges(x, y, this.arcs) < ends + o || toEdges(x, y, this.sides) < sides + o) return false;
    return !this.cuts.some((cut) => inside(x, y, cut) && toEdges(x, y, cut) > TOL);
  }

  // The grid points a name of `size` px surely may cover, as rows of flags
  // from the wedge's top left on. The sides run on past the round corners.
  grid(size, sure = SURE) {
    const [ends, sides] = clearances(size);
    const key = `${ends} ${sure}`;
    if (this.grids.has(key)) return this.grids.get(key);
    const o = this.outline + sure;
    const lines = this.sides.map(([a, b]) => [this.runOn(b, a), this.runOn(a, b)]);
    const corners = this.edges.filter((e) => !this.arcs.includes(e) && !this.sides.includes(e));
    const [x0, x1, y0, y1] = [0, 1].flatMap((k) => {
      const values = this.edges.map(([a]) => a[k] / GRID);
      return [Math.floor(Math.min(...values)), Math.ceil(Math.max(...values))];
    });
    const [across, down] = [x1 - x0 + 1, y1 - y0 + 1];
    const flags = new Uint8Array(across * down);
    for (let j = 0; j < down; j++) {
      const y = (j + y0) * GRID;
      const row = this.edges.filter(([a, b]) => a[1] > y !== b[1] > y);
      for (let i = 0; i < across; i++) {
        const x = (i + x0) * GRID;
        const r = Math.hypot(x, y);
        if (r > this.outer - ends - o || r < this.inner + ends + o || !inside(x, y, row)) continue;
        const side = toEdges(x, y, lines);
        if (side < sides + o || (side < 12 && toEdges(x, y, corners) < o)) continue;
        if (this.cuts.some((cut) => inside(x, y, cut) || toEdges(x, y, cut) < sure + EDGE)) continue;
        flags[j * across + i] = 1;
      }
    }
    const grid = { flags, x0, y0, across, down };
    this.grids.set(key, grid);
    return grid;
  }

  // The last point in the ring on the line from `a` through `b`.
  runOn(a, b) {
    const length = Math.hypot(b[0] - a[0], b[1] - a[1]);
    const point = (d) => a.map((v, k) => b[k] + ((b[k] - v) * d) / length);
    let d = 0;
    while (Math.hypot(...point(d)) < this.outer && Math.hypot(...point(d)) > this.inner) d += GRID;
    return point(d);
  }
}

const at = ({ flags, x0, y0, across, down }, x, y) => {
  const [i, j] = [Math.round(x / GRID) - x0, Math.round(y / GRID) - y0];
  return i >= 0 && j >= 0 && i < across && j < down && flags[j * across + i] === 1;
};

// A title and what of it fits in lines of given room.
class Title {
  constructor(title, width) {
    this.words = title.split(" ");
    this.known = new Map();
    this.measure = width;
    // Per word, the title's rest from it on and the characters before it.
    let before = 0;
    this.rests = this.words.map((word, i) => {
      const rest = { chars: graphemes(this.words.slice(i).join(" ")), before };
      before += graphemes(word).length + 1;
      return rest;
    });
  }

  // The width of words i to j - 1, or with `cut` of the first j characters
  // from word i on, a last space not among them, and "…".
  width(i, j, size, cut = 0) {
    const key = ((i * 1000 + j) * 100 + size) * 2 + cut;
    let w = this.known.get(key);
    if (w === undefined) {
      const text = cut
        ? `${this.rests[i].chars.slice(0, j).join("").trimEnd()}…`
        : this.words.slice(i, j).join(" ");
      this.known.set(key, (w = this.measure(text, size)));
    }
    return w;
  }

  // How many words from the i-th on fit in `room`.
  fit(i, room, size) {
    let j = i;
    while (j < this.words.length && this.width(i, j + 1, size) <= room) j++;
    return j - i;
  }

  // The characters shown when the last line, from the i-th word on, has
  // `room`: WHOLE when it holds the rest.
  last(i, room, size) {
    if (this.width(i, this.words.length, size) <= room) return WHOLE;
    const { chars, before } = this.rests[i];
    let [ok, no] = [0, chars.length];
    while (no - ok > 1) {
      const k = (ok + no) >> 1;
      if (this.width(i, k, size, 1) <= room) ok = k;
      else no = k;
    }
    return ok ? before + ok - (chars[ok - 1] === " ") : 0;
  }

  // The characters shown on exactly these lines.
  fill(rooms, size) {
    let i = 0;
    for (let k = 0; k < rooms.length - 1; k++) {
      const n = this.fit(i, rooms[k], size);
      if (n === 0 || i + n === this.words.length) return 0;
      i += n;
    }
    return this.last(i, rooms.at(-1), size);
  }
}

// Calls `each(x, y, rooms)` for each grid point a block of `n` level lines
// can be centered on, with each line's room.
function levelBlocks(room, size, pitch, n, each) {
  const { flags, x0, y0, across, down } = room.grid(size);
  const half = Math.ceil(pitch / 2 / GRID);
  const wide = new Float32Array(across * down);
  for (let j = half; j < down - half; j++) {
    const clear = (i) => {
      for (let k = -half; k <= half; k++) if (!flags[(j + k) * across + i]) return false;
      return true;
    };
    const run = new Int32Array(across);
    for (let i = 1; i < across; i++) run[i] = flags[j * across + i] && clear(i) ? run[i - 1] + 1 : 0;
    let right = 0;
    for (let i = across - 1; i >= 0; i--) {
      right = run[i] ? right + 1 : 0;
      wide[j * across + i] = 2 * GRID * Math.max(0, Math.min(run[i], right) - 1);
    }
  }
  const rows = Array.from({ length: n }, (_, k) => Math.round(((k - (n - 1) / 2) * pitch) / GRID));
  for (let j = half - rows[0]; j < down - half - rows.at(-1); j++) {
    for (let i = 0; i < across; i++) {
      if (!rows.every((row) => wide[(j + row) * across + i])) continue;
      each((i + x0) * GRID, (j + y0) * GRID, rows.map((row) => wide[(j + row) * across + i]));
    }
  }
}

// The fewest lines the whole title surely fits on upright, or 0.
function upright(room, title, size, pitch, most = 3) {
  for (let n = 1; n <= Math.min(most, title.words.length); n++) {
    let fits = false;
    levelBlocks(room, size, pitch, n, (x, y, rooms) => {
      fits ||= title.fill(rooms, size) === WHOLE;
    });
    if (fits) return n;
  }
  return 0;
}

// The most characters that surely fit along the radius.
function along(room, title, size, pitch) {
  const grid = room.grid(size, SURE_SLANTED);
  let most = 0;
  for (let phi = 0; phi < 360 && most < WHOLE; phi += 0.5) {
    const [ux, uy] = polar(1, phi);
    const known = new Map();
    const lineRoom = (t) => {
      if (!known.has(t)) {
        const clear = (s) => {
          for (let v = t - pitch / 2; v <= t + pitch / 2 + 0.01; v += GRID) {
            if (!at(grid, (room.mid + s) * ux - v * uy, (room.mid + s) * uy + v * ux)) return false;
          }
          return true;
        };
        let s = -GRID;
        while (clear(s + GRID) && clear(-s - GRID)) s += GRID;
        known.set(t, Math.max(0, 2 * s));
      }
      return known.get(t);
    };
    // The first line lies on the side the tops point to.
    const first = phi < 180 ? -1 : 1;
    for (let n = 1; n <= Math.min(ALONG_LINES, title.words.length); n++) {
      const rooms = Array.from({ length: n }, (_, k) => lineRoom(first * ((n - 1) / 2 - k) * pitch));
      if (rooms.every((w) => w > 0)) most = Math.max(most, title.fill(rooms, size));
    }
  }
  return most;
}

// The most characters that surely fit on circles about the dial's center: the
// first and last line as far from the ring's middle, those between anywhere.
function curve(room, title, size, pitch) {
  const grid = room.grid(size, SURE_SLANTED);
  const [step, turns] = [0.25, 1440];
  const half = Math.floor((room.outer - room.inner) / 2);
  const thick = Math.ceil(pitch / 2 / GRID);
  const own = [];
  for (let e = -2 * half - thick; e <= 2 * half + thick; e++) {
    own.push(Uint8Array.from({ length: turns }, (_, a) => at(grid, ...polar(room.mid + e * GRID, a * step))));
  }
  // By px from the ring's middle, each angle's free half length in steps.
  const free = [];
  for (let e = 0; e <= 2 * half; e++) {
    const rows = own.slice(2 * e, 2 * e + 2 * thick + 1);
    const clear = Uint8Array.from({ length: turns }, (_, a) => rows.every((row) => row[a]));
    const run = [new Int32Array(turns), new Int32Array(turns)];
    for (const [k, way] of [[0, 1], [1, -1]]) {
      for (let t = 1; t < 2 * turns; t++) {
        const a = (way * t + 2 * turns) % turns;
        run[k][a] = clear[a] ? Math.min(turns, run[k][(a - way + turns) % turns] + 1) : 0;
      }
    }
    free.push(run[0].map((v, a) => Math.min(v, run[1][a])));
  }
  let most = 0;
  for (let a = 0; a < turns && most < WHOLE; a += 2) {
    const phi = a * step;
    const lower = phi >= 90 && phi < 270 ? 1 : -1;
    const lineRoom = (e) => {
      const f = free[e + half] ? free[e + half][a] : 0;
      return f ? 2 * Math.min(90, (f - 1) * step) * DEG * (room.mid + e) : 0;
    };
    most = Math.max(most, lineRoom(0) && title.last(0, lineRoom(0), size));
    for (let e = Math.ceil(pitch / 2); e <= half && most < WHOLE; e++) {
      const rooms = Array.from({ length: 2 * e + 1 }, (_, d) => lineRoom(lower * (d - e)));
      if (!rooms[0] || !rooms[2 * e]) continue;
      // The words set by the time a line lies `d` px on from the first.
      let set = rooms.map((w, d) => (d === 0 ? title.fit(0, w, size) : 0));
      for (let n = 2; n <= Math.min(ALONG_LINES, title.words.length); n++) {
        const before = [];
        set.forEach((v, d) => before.push(Math.max(v, d ? before[d - 1] : 0)));
        const gap = Math.ceil(pitch);
        const done = 2 * e >= gap ? before[2 * e - gap] : 0;
        if (done && done < title.words.length) most = Math.max(most, title.last(done, rooms[2 * e], size));
        set = rooms.map((w, d) => {
          const i = d >= gap ? before[d - gap] : 0;
          return i && i < title.words.length ? i + title.fit(i, w, size) : 0;
        });
      }
    }
  }
  return most;
}

// What is wrong with the way the lines are drawn, and how they show.
function drawn(room, title, wedge, lines) {
  const out = [];
  const check = (ok, text) => ok || out.push(text);
  const { size } = lines[0];
  // A curved line has no line height to read.
  const pitch = lines[0].pitch ?? pitchOf(size);
  const text = lines.map((l) => l.text).join(" ");
  const whole = text === wedge.title;
  const head = text.replace(/…$/, "");
  check(
    whole || (text.endsWith("…") && head === head.trimEnd() && wedge.title.startsWith(head) && graphemes(head).length >= 3),
    `reads ${JSON.stringify(text)}`
  );
  check(TIERS.some(([s, l]) => Math.abs(s - size) < 0.05 && Math.abs(l - pitch) < 0.05), `is ${size} px on lines of ${pitch} px`);
  check(lines.every((l) => l.size === size && (l.pitch ?? pitch) === pitch), "mixes sizes");
  check(lines.every((l) => l.white), "is not white");
  check(lines.every((l) => l.weight === (wedge.active ? 700 : 500)), `has weight ${lines[0].weight}`);

  const n = lines.length;
  const gaps = (values) => values.slice(1).map((v, i) => v - values[i]);
  const mean = (values) => values.reduce((a, b) => a + b, 0) / n;
  let mode = "curve";
  let place = null;
  const points = [];
  const spread = (from, to) => Array.from({ length: Math.ceil(Math.abs(to - from)) + 1 }, (_, i, k = Math.ceil(Math.abs(to - from)) || 1) => from + ((to - from) * i) / k);
  if (lines.every((l) => l.radius === undefined)) {
    const angle = lines[0].angle;
    check(lines.every((l) => turn(l.angle, angle) < 0.5), "has lines that run different ways");
    place = [mean(lines.map((l) => l.x)), mean(lines.map((l) => l.y))];
    const [ux, uy] = [Math.cos(angle * DEG), Math.sin(angle * DEG)];
    const on = lines.map((l) => l.x * ux + l.y * uy);
    const down = lines.map((l) => l.y * ux - l.x * uy);
    check(gaps(down).every((g) => Math.abs(g - pitch) <= TOL), `has lines ${gaps(down).map((g) => g.toFixed(1))} px apart`);
    check(on.every((s) => Math.abs(s - on[0]) <= TOL), "is not centered line under line");
    for (const l of lines) {
      for (const s of spread(-l.width / 2, l.width / 2)) {
        for (const t of spread(-pitch / 2, pitch / 2)) points.push([l.x + s * ux - t * uy, l.y + s * uy + t * ux]);
      }
    }
    mode = whole && turn(angle, 0) < 0.5 && n <= 3 ? "upright" : "along";
    if (mode === "along") {
      const phi = dialAngle(...place);
      const want = phi < 179.99 ? phi - 90 : phi + 90;
      check(turn(angle, want) <= 1, `runs at ${angle.toFixed(1)} degrees at ${phi.toFixed(1)} on the dial`);
      check(Math.abs(Math.hypot(...place) - room.mid) <= NEAR, "is not centered in its ring");
    }
  } else {
    const middles = lines.map((l) => (l.from + l.to) / 2);
    const phi = ((middles[0] % 360) + 360) % 360;
    const lower = phi >= 89.99 && phi < 269.99;
    const radii = lines.map((l) => l.radius);
    check(middles.every((m) => turn(m, phi) < 0.5), "has lines centered at different angles");
    check(lines.every((l) => l.to > l.from !== lower), `runs the wrong way at ${phi.toFixed(1)}`);
    check(gaps(radii).every((g) => (lower ? g : -g) >= pitch - TOL), `has circles of ${radii.map((r) => r.toFixed(1))} px at ${phi.toFixed(1)}`);
    check(lines.every((l) => Math.abs(l.to - l.from) <= 180.5), "runs over half the dial");
    check(Math.abs((radii[0] + radii.at(-1)) / 2 - room.mid) <= NEAR, "is not centered in its ring");
    for (const l of lines) {
      const reach = (l.width / l.radius / DEG) / 2;
      for (const t of spread(-pitch / 2, pitch / 2)) {
        for (const a of spread(-reach, reach)) points.push(polar(l.radius + t, (l.from + l.to) / 2 + a));
      }
    }
  }
  check(points.every(([x, y]) => room.holds(x, y, size)), "lies too near an edge, a side or a mark");
  const shown = whole ? mode : "cut";
  if (shown === "upright") {
    const from = (p) => Math.hypot(p[0] - room.middle[0], p[1] - room.middle[1]);
    let nearest = Infinity;
    levelBlocks(room, size, pitch, n, (x, y, rooms) => {
      if (rooms.every((w, k) => w >= lines[k].width)) nearest = Math.min(nearest, from([x, y]));
    });
    check(from(place) <= nearest + NEAR + TOL, `lies ${from(place).toFixed(1)} px off the wedge's middle, not ${nearest.toFixed(1)}`);
  }
  return { out, shown, count: whole ? WHOLE : graphemes(head).length };
}

export function judge(wedge, lines, width) {
  if (!wedge.title) return { shown: lines.length ? "a name" : "none", failures: lines.length ? ["has no title but a name"] : [] };
  const room = new Room(wedge);
  const title = new Title(wedge.title, width);
  const none = { out: [], shown: "none", count: 2 };
  const { out, shown, count } = lines.length ? drawn(room, title, wedge, lines) : none;
  const own = lines.length ? lines[0].size : 0;
  const name = lines.length ? `${shown} ${own}/${lines.length}` : shown;
  const better = (text) => out.push(`shows ${name}, but fits ${text}`);
  for (const [size, pitch] of TIERS) {
    if (shown === "upright" && size < own) break;
    const most = shown === "upright" && size === own ? lines.length - 1 : 3;
    const n = upright(room, title, size, pitch, most);
    if (n) {
      better(`upright ${size}/${n}`);
      return { shown: name, failures: out };
    }
  }
  if (shown === "upright") return { shown: name, failures: out };
  for (const [size, pitch] of TIERS) {
    if (count === WHOLE && (size < own || (size === own && shown === "along"))) break;
    const ways = count === WHOLE && size === own ? { along } : { along, curve };
    for (const [way, search] of Object.entries(ways)) {
      const most = search(room, title, size, pitch);
      if (most === WHOLE || most > count || (count < WHOLE && most === count && size > own && own)) {
        better(`${most === WHOLE ? "whole" : `${most} characters`} ${way} ${size}`);
        return { shown: name, failures: out };
      }
    }
  }
  return { shown: name, failures: out };
}
