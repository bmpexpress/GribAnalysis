/* Fixed Point Forecast: one panel per quantity, one line per mapped forecast. */
(function (root, factory) {
  const api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  if (root) root.NightjarPointChart = api;
})(typeof window !== 'undefined' ? window : globalThis, function () {
  'use strict';

  const PANELS = [
    { key: 'wind', title: 'Wind speed', zero: true },
    { key: 'wind', title: 'Wind direction, from', direction: true },
    { key: 'gust', title: 'Gust', zero: true },
    { key: 'currents', title: 'Current speed', zero: true },
    { key: 'currents', title: 'Current direction, towards', direction: true, turn: 180 },
    { key: 'waves', title: 'Wave height', zero: true },
    { key: 'pressure', title: 'Pressure' },
    { key: 'temperature', title: 'Temperature' }];

  /* Axis limits and a step of 1, 2 or 5 times a power of ten, never below 0.1. */
  function niceScale(low, high, count = 4) {
    const rough = Math.max(.1, (high - low) / count), power = 10 ** Math.floor(Math.log10(rough) + 1e-9),
      step = [1, 2, 5, 10].map(value => value * power).find(value => value >= rough * (1 - 1e-9)),
      min = Math.floor(low / step + 1e-9) * step, max = Math.max(min + step, Math.ceil(high / step - 1e-9) * step), ticks = [];
    for (let index = 0; min + index * step <= max + step / 2; index++) ticks.push(Number((min + index * step).toFixed(6)));
    return { min, max: ticks[ticks.length - 1], step, ticks };
  }

  /* A current is stored with the direction it comes from; sailors use where it goes. */
  const direction = (key, value) => (Number(value) + (key === 'currents' ? 180 : 0)) % 360;

  function points(rows, panel, convert) {
    return rows.map(row => {
      const item = row.values[panel.key], raw = panel.direction ? item?.direction_deg : item?.value;
      if (raw == null) return null;
      return { t: +new Date(row.valid_time), v: panel.direction ? direction(panel.key, raw) : convert(raw, item.units).value,
        unit: panel.direction ? '°' : convert(raw, item.units).unit };
    }).filter(Boolean);
  }

  /* Straight pieces between forecast times. A direction takes the short way
     round, so it leaves at 360 and returns at 0. Longer gaps are marked. */
  function pieces(list, circular) {
    const gaps = list.slice(1).map((point, index) => point.t - list[index].t).filter(gap => gap > 0), usual = Math.min(...gaps), found = [];
    for (let index = 1; index < list.length; index++) {
      const a = list[index - 1], b = list[index], wide = b.t - a.t > usual * 1.5;
      const turn = circular ? ((b.v - a.v + 540) % 360) - 180 : b.v - a.v, end = a.v + turn;
      if (circular && (end < 0 || end > 360)) {
        const edge = end < 0 ? 0 : 360, t = a.t + (b.t - a.t) * (edge - a.v) / turn;
        found.push({ t1: a.t, v1: a.v, t2: t, v2: edge, wide }, { t1: t, v1: 360 - edge, t2: b.t, v2: b.v, wide });
      } else found.push({ t1: a.t, v1: a.v, t2: b.t, v2: end, wide });
    }
    return found;
  }

  /* series: [{color, faded, rows}]; options: width, convert, label, timeTicks, timeLabel, marks. */
  function build(series, options) {
    const { width, convert, label, timeTicks, timeLabel, marks = [] } = options, left = 44, right = 14;
    const panels = PANELS.map(panel => ({ ...panel, lines: series.map(item => points(item.rows, panel, convert)) }))
      .filter(panel => panel.lines.some(line => line.length));
    if (!panels.length) return null;
    const times = panels.flatMap(panel => panel.lines.flat().map(point => point.t)), t0 = Math.min(...times), t1 = Math.max(...times),
      X = time => left + (time - t0) / Math.max(1, t1 - t0) * (width - left - right), ticks = timeTicks(t0, t1, width - left - right);
    let top = 0, html = '';
    panels.forEach(panel => {
      const values = panel.lines.flat().map(point => point.v), plot = panel.direction ? 84 : 96, y0 = top + 24, y1 = y0 + plot,
        scale = panel.direction ? { min: 0, max: 360, ticks: [0, 90, 180, 270, 360] }
          : niceScale(panel.zero ? 0 : Math.min(...values), Math.max(...values)),
        Y = value => y1 - (value - scale.min) / (scale.max - scale.min) * plot, unit = panel.lines.flat()[0].unit;
      html += `<text x="${left}" y="${top + 14}" class="paneltitle">${panel.title}${panel.direction ? '' : `, ${unit}`}</text>`;
      scale.ticks.forEach(value => html += `<line x1="${left}" y1="${Y(value)}" x2="${width - right}" y2="${Y(value)}" class="gridline"/><text x="${left - 7}" y="${Y(value) + 3.5}" text-anchor="end" class="axislabel">${label(value)}${panel.direction ? '°' : ''}</text>`);
      ticks.forEach(tick => html += `<line x1="${X(tick)}" y1="${y0}" x2="${X(tick)}" y2="${y1}" class="gridline"/>`);
      marks.filter(mark => mark.t >= t0 && mark.t <= t1).forEach(mark => html += `<line x1="${X(mark.t)}" y1="${y0}" x2="${X(mark.t)}" y2="${y1}" class="${mark.kind}"/>`);
      panel.lines.forEach((line, index) => {
        const { color, faded } = series[index], path = wide => pieces(line, panel.direction).filter(piece => piece.wide === wide)
          .map(piece => `M${X(piece.t1).toFixed(1)} ${Y(piece.v1).toFixed(1)}L${X(piece.t2).toFixed(1)} ${Y(piece.v2).toFixed(1)}`).join('');
        const radius = line.length > (width - left - right) / 7 ? 1.4 : 2.6;
        html += `<g stroke="${color}" fill="${color}" opacity="${faded ? .5 : 1}"><path d="${path(false)}" fill="none" stroke-width="2" stroke-linecap="round"/><path d="${path(true)}" fill="none" stroke-width="1.3" stroke-dasharray="2 5"/>${line.map(point => `<circle cx="${X(point.t).toFixed(1)}" cy="${Y(point.v).toFixed(1)}" r="${radius}" stroke="none"/>`).join('')}</g>`;
      });
      top = y1 + 8;
    });
    const every = Math.ceil(ticks.length / Math.max(2, Math.floor((width - left - right) / 88)));
    ticks.forEach((tick, index) => { if (index % every === 0) html += `<text x="${Math.min(width - 38, Math.max(38, X(tick)))}" y="${top + 8}" text-anchor="middle" class="axislabel">${timeLabel(tick)}</text>`; });
    return { html, height: top + 16, t0, t1, left, right };
  }

  const nearestRow = (rows, time) => rows.reduce((best, row) =>
    !best || Math.abs(new Date(row.valid_time) - time) < Math.abs(new Date(best.valid_time) - time) ? row : best, null);

  return { niceScale, pieces, build, direction, nearestRow };
});
