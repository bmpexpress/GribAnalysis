(function (root, factory) {
  const api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  if (root) root.NightjarChartAxis = api;
})(typeof window !== 'undefined' ? window : globalThis, function () {
  'use strict';

  const STEPS = [
    5 * 60e3, 10 * 60e3, 15 * 60e3, 30 * 60e3,
    60 * 60e3, 2 * 60 * 60e3, 3 * 60 * 60e3, 4 * 60 * 60e3,
    6 * 60 * 60e3, 12 * 60 * 60e3, 24 * 60 * 60e3
  ];

  function chooseTickStep(startMs, endMs, widthPx) {
    const span = Math.max(1, endMs - startMs);
    const targetCount = Math.max(2, Math.floor(Math.max(180, widthPx) / 88));
    const targetStep = span / targetCount;
    return STEPS.find(step => step >= targetStep) || STEPS[STEPS.length - 1];
  }

  function buildTicks(startMs, endMs, widthPx) {
    const step = chooseTickStep(startMs, endMs, widthPx);
    const first = Math.ceil(startMs / step) * step;
    const ticks = [];
    for (let value = first; value <= endMs; value += step) ticks.push(value);
    if (!ticks.length) ticks.push(startMs, endMs);
    return { step, ticks };
  }

  function formatTick(timestampMs, spanMs, previousTimestampMs) {
    const date = new Date(timestampMs);
    const previous = previousTimestampMs == null ? null : new Date(previousTimestampMs);
    const changedDay = !previous || date.getUTCFullYear() !== previous.getUTCFullYear()
      || date.getUTCMonth() !== previous.getUTCMonth() || date.getUTCDate() !== previous.getUTCDate();
    const showDate = spanMs > 24 * 60 * 60e3 || changedDay;
    const datePart = new Intl.DateTimeFormat('en-GB', {
      timeZone: 'UTC', day: '2-digit', month: '2-digit'
    }).format(date);
    const timePart = new Intl.DateTimeFormat('en-GB', {
      timeZone: 'UTC', hour: '2-digit', minute: '2-digit', hour12: false
    }).format(date);
    return showDate ? `${datePart} ${timePart}` : timePart;
  }

  return { chooseTickStep, buildTicks, formatTick };
});
