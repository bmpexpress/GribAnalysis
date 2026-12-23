/* Map-field and axis helpers with no page access, so they can be tested in Node.
   A layer carries a regular grid of native forecast nodes; row 0 is the northern
   edge, column 0 the western edge, and null marks missing data. */
(function (root, factory) {
  const api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  if (root) root.NightjarField = api;
})(typeof window !== 'undefined' ? window : globalThis, function () {
  'use strict';
  const KNOTS = 1.9438444924406;
  const CONTOUR_BANDS = 7;

  /* Bilinear value at a position. Vectors are interpolated as U and V components,
     never as an angle. Returns null outside the grid or where data is missing. */
  function sample(layer, lon, lat) {
    const g = layer.grid;
    if (!g || !g.rows || !g.cols) return null;
    let x = (lon - g.west) / g.dlon;
    const y = (g.north - lat) / g.dlat;
    if (x < -0.5 && g.cols * g.dlon > 180) x += 360 / g.dlon;
    if (x < -0.5 || y < -0.5 || x > g.cols - 0.5 || y > g.rows - 0.5) return null;
    const cx = Math.max(0, Math.min(g.cols - 1, x)), cy = Math.max(0, Math.min(g.rows - 1, y));
    const names = g.u ? ['u', 'v'] : ['values'];
    if (g[names[0]][Math.round(cy) * g.cols + Math.round(cx)] == null) return null;
    const x0 = Math.floor(cx), y0 = Math.floor(cy), fx = cx - x0, fy = cy - y0;
    let weights = 0;
    const totals = [0, 0];
    for (const [dx, dy, weight] of [[0, 0, (1 - fx) * (1 - fy)], [1, 0, fx * (1 - fy)],
      [0, 1, (1 - fx) * fy], [1, 1, fx * fy]]) {
      if (!weight) continue;
      const index = (y0 + dy) * g.cols + x0 + dx;
      if (names.some(name => g[name][index] == null)) continue;
      weights += weight;
      names.forEach((name, position) => { totals[position] += g[name][index] * weight; });
    }
    if (!g.u) return { value: totals[0] / weights };
    const u = totals[0] / weights, v = totals[1] / weights;
    return { u, v, value: Math.hypot(u, v) * KNOTS, direction: (180 + Math.atan2(u, v) * 180 / Math.PI) % 360 };
  }

  function magnitudes(layer) {
    const g = layer.grid;
    return g.u ? g.u.map((u, index) => u == null || g.v[index] == null ? null : Math.hypot(u, g.v[index]) * KNOTS)
      : g.values;
  }

  /* The map colour scale: blue (low) through green to red (high). */
  function colour(ratio) {
    const hue = 220 - Math.max(0, Math.min(1, ratio)) * 220, amplitude = 0.85 * 0.45;
    return [0, 8, 4].map(n => {
      const k = (n + hue / 30) % 12;
      return Math.round(255 * (0.55 - amplitude * Math.max(-1, Math.min(k - 3, 9 - k, 1))));
    });
  }

  function ratio(value, layer) {
    return layer.maximum === layer.minimum ? 0.5 : (value - layer.minimum) / (layer.maximum - layer.minimum);
  }

  /* One pixel per node; the caller stretches the image over the grid's area. */
  function pixels(layer, banded) {
    const values = magnitudes(layer), output = new Uint8ClampedArray(values.length * 4), cache = new Map();
    values.forEach((value, index) => {
      if (value == null) return;
      let level = Math.round(Math.max(0, Math.min(1, ratio(value, layer))) * 255);
      if (banded) level = Math.floor(Math.min(0.9999, level / 255) * CONTOUR_BANDS) / (CONTOUR_BANDS - 1) * 255;
      let rgb = cache.get(level);
      if (!rgb) cache.set(level, rgb = colour(level / 255));
      output.set([rgb[0], rgb[1], rgb[2], banded ? 41 : 122], index * 4);
    });
    return output;
  }

  /* Marching squares: line pieces as [lon1, lat1, lon2, lat2] for each level. */
  function contours(layer) {
    const g = layer.grid, values = magnitudes(layer), result = [];
    if (layer.maximum === layer.minimum) return result;
    for (let band = 1; band < CONTOUR_BANDS; band++) {
      const level = layer.minimum + (layer.maximum - layer.minimum) * band / CONTOUR_BANDS, lines = [];
      for (let row = 0; row + 1 < g.rows; row++) for (let col = 0; col + 1 < g.cols; col++) {
        const at = row * g.cols + col, a = values[at], b = values[at + 1],
          c = values[at + g.cols + 1], d = values[at + g.cols];
        if (a == null || b == null || c == null || d == null) continue;
        const crossing = [], cut = (p, q) => (level - p) / (q - p);
        if (a < level !== b < level) crossing.push([col + cut(a, b), row]);
        if (b < level !== c < level) crossing.push([col + 1, row + cut(b, c)]);
        if (d < level !== c < level) crossing.push([col + cut(d, c), row + 1]);
        if (a < level !== d < level) crossing.push([col, row + cut(a, d)]);
        for (let index = 0; index + 1 < crossing.length; index += 2) {
          const [p, q] = [crossing[index], crossing[index + 1]];
          lines.push([g.west + p[0] * g.dlon, g.north - p[1] * g.dlat,
            g.west + q[0] * g.dlon, g.north - q[1] * g.dlat]);
        }
      }
      result.push({ level, ratio: band / CONTOUR_BANDS, lines });
    }
    return result;
  }

  /* Smallest 1-2-5 step in degrees that keeps symbols at least this far apart. */
  function latticeStep(degrees) {
    const base = 10 ** Math.floor(Math.log10(degrees));
    return [1, 2, 5, 10].map(factor => factor * base).find(step => step >= degrees * 0.999999);
  }

  /* Symbols at fixed geographic positions: panning never moves them and zooming
     out thins them. */
  function lattice(layer, bounds, stepLon, stepLat) {
    const points = [], [west, south, east, north] = bounds;
    for (let i = Math.ceil(west / stepLon); i * stepLon <= east; i++)
      for (let j = Math.ceil(south / stepLat); j * stepLat <= north; j++) {
        const lon = i * stepLon, lat = j * stepLat, found = sample(layer, lon, lat);
        if (found) points.push({ lon, lat, u_ms: found.u, v_ms: found.v,
          speed_kn: found.value, direction_deg: found.direction });
      }
    return points;
  }

  /* At most one decimal place, without a trailing zero. */
  function axisLabel(value) {
    const text = Number(value).toFixed(1).replace(/\.0$/, '');
    return text === '-0' ? '0' : text;
  }

  function nearestTimeIndex(times, when) {
    return times.reduce((best, time, index) =>
      Math.abs(new Date(time) - when) < Math.abs(new Date(times[best]) - when) ? index : best, 0);
  }

  return { sample, magnitudes, colour, pixels, contours, latticeStep, lattice, axisLabel, nearestTimeIndex };
});
