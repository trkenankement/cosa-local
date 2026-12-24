/* Line icons, drawn with the text colour. An unknown name shows the information sign. */
import { h } from './dom.js';

const PATHS = Object.freeze({
  wifi: 'M2 8a16 16 0 0 1 20 0M5 12a11 11 0 0 1 14 0M9 16a5 5 0 0 1 6 0M12 20h.01',
  refresh: 'M20 11a8 8 0 1 0-2 6M20 4v7h-7',
  home: 'M3 11l9-8 9 8M5 10v10h5v-6h4v6h5V10',
  sleep: 'M20 15A9 9 0 0 1 9 4a9 9 0 1 0 11 11Z',
  away: 'M10 4H4v16h6M10 12h11m-4-4 4 4-4 4',
  custom: 'M20 21v-2a6 6 0 0 0-6-6h-4a6 6 0 0 0-6 6v2M12 10a4 4 0 1 0 0-8 4 4 0 0 0 0 8Z',
  check: 'm5 12 4 4L19 6',
  calendar: 'M7 2v4m10-4v4M3 9h18M5 4h14a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2Z',
  pen: 'M4 20h4L19 9l-4-4L4 16zM13 7l4 4',
  hand: 'M7 12V6a2 2 0 0 1 4 0v5-7a2 2 0 0 1 4 0v8-5a2 2 0 0 1 4 0v7a6 6 0 0 1-6 7h-2a6 6 0 0 1-5-3l-3-5a2 2 0 0 1 4-1Z',
  wind: 'M3 8h12a3 3 0 1 0-3-3M3 12h17a2 2 0 1 0-2-2M3 16h10a3 3 0 1 1-3 3',
  flame: 'M12 22c-4 0-7-3-7-7 0-3 2-5 5-9 0 4 2 4 3 1 1-2 1-4 1-5 3 5 5 8 5 13 0 4-3 7-7 7Z',
  battery: 'M3 7h16v10H3zM21 10v4M6 10v4',
  lock: 'M5 11h14v10H5zM8 11V7a4 4 0 0 1 8 0v4M12 15v2',
  shield: 'M12 3l8 3v6c0 5-5 8-8 10-3-2-8-5-8-10V6zM8 12l3 3 5-6',
  timer: 'M10 2h4M12 7v6l3 2M12 22a9 9 0 1 0 0-18 9 9 0 0 0 0 18Z',
  signal: 'M3 20v-3m6 3v-7m6 7V9m6 11V4',
  power: 'M12 2v10M7 5a9 9 0 1 0 10 0',
  close: 'M6 6l12 12M18 6 6 18',
  window: 'M3 3h18v18H3zM12 3v18M3 12h18',
  info: 'M12 11v6m0-10h.01M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20Z',
  gear: 'M4 7h9m5 0h2M4 17h2m5 0h9M13 7a2.5 2.5 0 1 0 5 0 2.5 2.5 0 0 0-5 0ZM6 17a2.5 2.5 0 1 0 5 0 2.5 2.5 0 0 0-5 0Z',
});

export function glyph(name, extraClass = '') {
  return h('svg', {
    class: extraClass ? 'glyph ' + extraClass : 'glyph',
    viewBox: '0 0 24 24',
    'aria-hidden': 'true',
    fill: 'none',
    stroke: 'currentColor',
    'stroke-width': '1.65',
    'stroke-linecap': 'round',
    'stroke-linejoin': 'round',
  }, h('path', { d: PATHS[name] || PATHS.info }));
}
