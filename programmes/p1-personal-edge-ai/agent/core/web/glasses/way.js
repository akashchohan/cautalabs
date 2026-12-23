// Following a way on this phone alone: where you are on it, what comes next, and a small map in perspective.
const RAD = Math.PI / 180;
const flat = (from, [lat, lon]) => [(lon - from[1]) * RAD * Math.cos(from[0] * RAD) * 6371000, (lat - from[0]) * RAD * 6371000]; // metres east and north
const far = (a, b) => Math.hypot(...flat(a, b));
const bearing = (a, b) => { const [east, north] = flat(a, b); return Math.atan2(east, north) / RAD; };
const turnBy = (from, to) => ((to - from + 540) % 360) - 180;

export class Way {
  constructor(route) {
    this.route = route;
    this.along = [0]; // metres from the start to each point
    route.line.forEach((point, i) => { if (i) this.along.push(this.along[i - 1] + far(route.line[i - 1], point)); });
    this.metres = 0; this.at = 0; this.lost = 0; this.heading = null; this.here = route.line[0];
  }

  // A new position. Returns true if it is time to look for a new way.
  move({ latitude, longitude, accuracy = 10, speed = 0, heading = null }) {
    const me = [latitude, longitude], { line } = this.route;
    if (heading !== null && heading >= 0 && speed > .6) this.heading = heading;
    else if (far(this.here, me) > 6) this.heading = bearing(this.here, me);
    if (far(this.here, me) > 3) this.here = me;
    let best = { off: Infinity };
    for (let i = 0; i < line.length - 1; i++) { // the nearest place on the line; a place far from the last one must be clearly nearer
      const to = flat(line[i], line[i + 1]), [x, y] = flat(line[i], me), long = to[0] ** 2 + to[1] ** 2;
      const share = long ? Math.max(0, Math.min(1, (x * to[0] + y * to[1]) / long)) : 0;
      const off = Math.hypot(x - to[0] * share, y - to[1] * share), metres = this.along[i] + share * Math.sqrt(long);
      const cost = off + Math.min(60, Math.abs(metres - this.metres) * .08);
      if (cost < (best.cost ?? Infinity)) best = { off, cost, i, metres };
    }
    this.me = me;
    if (best.off < Math.max(35, accuracy * 1.5)) { this.lost = 0; this.metres = best.metres; this.at = best.i; } else this.lost++;
    return this.lost >= 4;
  }

  get left() { return Math.max(0, this.along.at(-1) - this.metres); }
  get seconds() { return this.route.seconds * this.left / Math.max(1, this.along.at(-1)); }
  get arrived() { return this.left < 15; }
  get next() { // what to do next, and in how many metres
    const step = this.route.steps.find(({ at }, i) => i && this.along[at] > this.metres + 4) ?? this.route.steps.at(-1);
    return { ...step, metres: Math.max(0, this.along[step.at] - this.metres) };
  }
  point(metres) { // the point of the way that many metres from its start
    const { line } = this.route, i = Math.max(1, this.along.findIndex(far => far >= metres)), at = this.along[i] === undefined || metres >= this.along.at(-1) ? line.length - 1 : i;
    const share = Math.min(1, Math.max(0, (metres - this.along[at - 1]) / Math.max(.1, this.along[at] - this.along[at - 1])));
    return [0, 1].map(axis => line[at - 1][axis] + (line[at][axis] - line[at - 1][axis]) * share);
  }
  get facing() { return this.heading ?? bearing(this.point(this.metres), this.point(this.metres + 12)); }
  get arrow() { return turnBy(this.facing, bearing(this.me ?? this.here, this.point(Math.min(this.along.at(-1), this.metres + 15)))); } // where the way goes, seen from you

  // The way ahead as you would see it from a little above and behind: [across, up] in a box of that size.
  ahead(wide, high, reach = 260) {
    const me = this.point(this.metres), face = this.facing * RAD, seen = [];
    for (let metres = Math.max(0, this.metres - 30); metres <= Math.min(this.along.at(-1), this.metres + reach); metres += 4) {
      const [east, north] = flat(me, this.point(metres));
      const front = east * Math.sin(face) + north * Math.cos(face) + 45, side = east * Math.cos(face) - north * Math.sin(face);
      if (front < 8) { seen.push(null); continue; }
      const near = 45 / front;
      seen.push({ x: wide / 2 + side * near * 2.2, y: high * .16 + high * .66 * near, near, done: metres < this.metres });
    }
    return seen;
  }
}
export const metresIn = metres => metres >= 1000 ? `${(metres / 1000).toFixed(1)} km` : `${Math.round(metres / (metres > 100 ? 10 : 5)) * (metres > 100 ? 10 : 5)} m`;
export { far };
