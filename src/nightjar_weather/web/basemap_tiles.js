/* Chooses which parts of the calibrated charts to load, and at what size. */
(function (root, factory) {
  const api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  if (root) root.NightjarTiles = api;
})(typeof window !== 'undefined' ? window : globalThis, function () {
  'use strict';

  const SIZE = 512;
  const mercator = lat => Math.log(Math.tan(Math.PI / 4 + Math.max(-85, Math.min(85, lat)) * Math.PI / 360));
  const unmercator = y => (Math.atan(Math.exp(y)) * 360 / Math.PI) - 90;
  const levels = chart => 1 + Math.max(0, Math.ceil(Math.log2(Math.max(chart.width, chart.height) / SIZE)));
  const key = (chart, level, x, y) => `${chart.name}|${level}|${x}|${y}`;

  /* Full-size chart pixels to degrees, and back. */
  function lonAt(chart, px) { const [w, , e] = chart.bounds; return w + px / chart.width * (e - w); }
  function latAt(chart, py) {
    const [, s, , n] = chart.bounds, part = py / chart.height;
    return chart.projection === 'mercator' ? unmercator(mercator(n) - part * (mercator(n) - mercator(s))) : n - part * (n - s);
  }
  function pixelY(chart, lat) {
    const [, s, , n] = chart.bounds;
    return chart.height * (chart.projection === 'mercator'
      ? (mercator(n) - mercator(lat)) / (mercator(n) - mercator(s)) : (n - lat) / (n - s));
  }

  /* The tile, its size in image pixels and its place in full-size chart pixels. */
  function tile(chart, level, x, y) {
    const unit = 2 ** level, width = Math.min(SIZE, Math.ceil(chart.width / unit) - x * SIZE),
      height = Math.min(SIZE, Math.ceil(chart.height / unit) - y * SIZE);
    return { chart, level, x, y, width, height, key: key(chart, level, x, y),
      left: x * SIZE * unit, top: y * SIZE * unit, right: (x * SIZE + width) * unit, bottom: (y * SIZE + height) * unit };
  }

  function chartTiles(chart, view, covering, bias) {
    const [w, s, e, n] = chart.bounds, west = Math.max(w, view.west), east = Math.min(e, view.east),
      south = Math.max(s, view.south), north = Math.min(n, view.north);
    if (!(west < east && south < north)) return [];
    const ratio = chart.width / (e - w) / view.pxPerLon,
      level = Math.min(levels(chart) - 1, Math.max(0, Math.floor(Math.log2(ratio) + .1)) + bias),
      span = SIZE * 2 ** level, last = (value, size) => Math.min(Math.ceil(value / span), Math.ceil(size / span)) - 1,
      x1 = last((east - w) / (e - w) * chart.width, chart.width), y1 = last(pixelY(chart, south), chart.height), found = [];
    for (let y = Math.max(0, Math.floor(pixelY(chart, north) / span)); y <= y1; y++)
      for (let x = Math.floor((west - w) / (e - w) * chart.width / span); x <= x1; x++) {
        const item = tile(chart, level, x, y), box = [Math.max(west, lonAt(chart, item.left)), Math.max(south, latAt(chart, item.bottom)),
          Math.min(east, lonAt(chart, item.right)), Math.min(north, latAt(chart, item.top))];
        if (!covering.some(([cw, cs, ce, cn]) => cw <= box[0] && cs <= box[1] && ce >= box[2] && cn >= box[3])) found.push(item);
      }
    return found;
  }

  /* Tiles to show, broad charts first. Parts hidden under a more detailed chart
     are left out. If the total would pass the budget, size is reduced for the
     broadest charts first, so the most detailed ones stay sharp. */
  function plan(charts, view, budgetPixels) {
    for (let step = 0; ; step++) {
      const covering = [], groups = [];
      for (let index = charts.length - 1; index >= 0; index--) {
        groups.unshift(chartTiles(charts[index], view, covering,
          Math.floor(step / charts.length) + (index < step % charts.length ? 1 : 0)));
        covering.push(charts[index].bounds);
      }
      const tiles = groups.flat();
      if (!charts.length || step >= 7 * charts.length || tiles.reduce((sum, item) => sum + item.width * item.height, 0) <= budgetPixels) return tiles;
    }
  }

  /* The nearest loaded coarser tile, with the part of it that covers the tile. */
  function standIn(item, loaded) {
    for (let level = item.level + 1; level < levels(item.chart); level++) {
      const shift = 2 ** (level - item.level), parent = tile(item.chart, level, Math.floor(item.x / shift), Math.floor(item.y / shift));
      if (loaded.has(parent.key)) return { tile: parent, sx: item.x * SIZE / shift - parent.x * SIZE, sy: item.y * SIZE / shift - parent.y * SIZE,
        sw: item.width / shift, sh: item.height / shift };
    }
    return null;
  }

  /* Loading order: nearest the centre of the view first, then the smallest tile
     of each chart, which stands in while others load after a move. */
  function order(tiles, view) {
    const lon = (view.west + view.east) / 2, lat = (view.south + view.north) / 2, narrow = Math.cos(lat * Math.PI / 180),
      far = item => Math.hypot(((lonAt(item.chart, item.left) + lonAt(item.chart, item.right)) / 2 - lon) * narrow,
        (latAt(item.chart, item.top) + latAt(item.chart, item.bottom)) / 2 - lat);
    const near = tiles.map(item => [far(item), item]).sort((a, b) => a[0] - b[0]).map(pair => pair[1]);
    return [...new Map(near.concat([...new Set(near.map(item => item.chart))].map(smallest)).map(item => [item.key, item])).values()];
  }

  const smallest = chart => tile(chart, levels(chart) - 1, 0, 0);
  return { plan, order, tile, standIn, smallest, lonAt, latAt, levels };
});
