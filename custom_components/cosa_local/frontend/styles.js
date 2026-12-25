/* The look of the whole panel: sizes, colours, the frame, cards, buttons and messages. What only one tab has stands in
   its own styles-*.js. Colours come from the Home Assistant theme; type sizes are rem, so a larger font setting works. */
import { DEVICE } from './styles-device.js';
import { GENERAL } from './styles-general.js';
import { REPORT } from './styles-report.js';
import { PROGRAM } from './styles-program.js';
import { STATISTICS } from './styles-statistics.js';

export const BASE = `
:host {
  --space-1: 4px;
  --space-2: 8px;
  --space-3: 12px;
  --space-4: 16px;
  --space-5: 24px;
  --round: 12px;
  --round-small: 10px;
  --touch: 44px;
  --font-small: 0.8125rem;
  --font: 0.9375rem;
  --font-title: 1.0625rem;
  --font-large: 1.75rem;
  --font-huge: 2.125rem;

  --back: var(--primary-background-color, #fafafa);
  --card: var(--card-background-color, #fff);
  --text: var(--primary-text-color, #212121);
  --muted: color-mix(in srgb, var(--secondary-text-color, #5f5f5f) 80%, var(--text));
  --main: var(--primary-color, #009ac7);
  --good: var(--success-color, #43a047);
  --warn: var(--warning-color, #ffa600);
  --bad: var(--error-color, #db4437);
  --line: 1px solid var(--divider-color, rgb(0 0 0 / 0.12));
  --edge: color-mix(in srgb, var(--text) 28%, transparent);
  --tint: color-mix(in srgb, var(--main) 14%, var(--card));
  --strong: color-mix(in srgb, var(--main) 62%, black);
  --link: var(--strong);
  --bad-text: color-mix(in srgb, var(--bad) 72%, var(--text));

  --home: #e58a00;
  --sleep: #2f6fd0;
  --away: #00b894;
  --custom: #c2277f;
  --unknown: #868b93;
  --heat: #c8590a;

  display: block;
  min-height: 100%;
  background: var(--back);
  color: var(--text);
  font: 400 var(--font) / 1.45 var(--ha-font-family-body, Roboto, "Noto Sans", sans-serif);
  font-variant-numeric: tabular-nums;
}
:host(.dark) {
  --link: color-mix(in srgb, var(--main) 65%, white);
  --bad-text: color-mix(in srgb, var(--bad) 60%, white);
  --home: #d98200;
  --away: #2bb39a;
  --custom: #d0438f;
  --heat: #e5782f;
}
/* Readable with any theme colour, also a pale one. */
@supports (color: oklch(from red l c h)) {
  :host {
    --strong: oklch(from var(--main) min(l, 0.5) c h);
  }
  :host(.dark) {
    --link: oklch(from var(--main) max(l, 0.76) c h);
  }
}
.home { --fill: var(--home); --on-fill: #111; }
.sleep { --fill: var(--sleep); --on-fill: #fff; }
.away { --fill: var(--away); --on-fill: #111; }
.custom { --fill: var(--custom); --on-fill: #fff; }
.unknown { --fill: var(--unknown); --on-fill: #111; }

* { box-sizing: border-box; }
h1, h2, p { margin: 0; }
h1, h2, b { font-weight: 500; }
h2 { font-size: var(--font-title); line-height: 1.35; margin-bottom: var(--space-3); }
.small { font-size: var(--font-small); }
.small, .muted { color: var(--muted); }
.big { font-size: var(--font-huge); line-height: 1.2; }
.glyph { width: 22px; height: 22px; flex: none; }
.sr-only {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip-path: inset(50%);
  white-space: nowrap;
}

/* ---- controls: a normal, a main and a quiet button */
button, select, input { font: inherit; color: inherit; }
button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: var(--space-2);
  min-height: var(--touch);
  min-width: var(--touch);
  padding: var(--space-1) var(--space-4);
  border: 1px solid var(--edge);
  border-radius: var(--round-small);
  background: none;
  font-weight: 500;
  cursor: pointer;
}
button.primary { background: var(--strong); border-color: transparent; color: #fff; }
button.quiet { border-color: transparent; color: var(--link); padding-inline: var(--space-3); }
button.danger { color: var(--bad-text); }
button.round { padding: 0; border-color: transparent; border-radius: 50%; flex: none; }
button:disabled, select:disabled, input:disabled { cursor: default; opacity: 0.45; }
button[aria-busy=true]:disabled { opacity: 0.8; }
button[aria-busy=true]::before {
  content: "";
  width: 16px;
  height: 16px;
  flex: none;
  border: 2.5px solid color-mix(in srgb, currentColor 35%, transparent);
  border-top-color: currentColor;
  border-radius: 50%;
  animation: turn 1s linear infinite;
}
@keyframes turn { to { transform: rotate(1turn); } }
select, input {
  min-height: var(--touch);
  max-width: 100%;
  padding: var(--space-1) var(--space-2);
  border: 1px solid color-mix(in srgb, var(--text) 45%, transparent);
  border-radius: var(--round-small);
  background: var(--card);
}
option { background: var(--card); color: var(--text); }
input { color-scheme: light; }
:host(.dark) input { color-scheme: dark; }
:is(button, select, input, summary, a, [tabindex]):focus-visible { outline: 3px solid var(--link); outline-offset: 2px; }
a { color: var(--link); }
a.button {
  display: inline-flex;
  align-items: center;
  min-height: var(--touch);
  padding: 0 var(--space-4);
  border: 1px solid var(--edge);
  border-radius: var(--round-small);
  color: inherit;
  font-weight: 500;
  text-decoration: none;
}
.actions { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-2); }
label.field { display: grid; gap: var(--space-1); min-width: 0; font-size: var(--font-small); color: var(--muted); }
label.field :is(select, input) { width: 100%; font-size: var(--font); color: var(--text); }
.pair { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 8rem), 1fr)); gap: var(--space-2); }
.chips { display: flex; flex-wrap: wrap; gap: var(--space-2); }
.chips button { border-radius: 99px; padding-inline: 14px; }
.days { display: grid; grid-template-columns: repeat(auto-fit, minmax(2.6rem, 1fr)); gap: var(--space-1); }
.days button { padding-inline: 0; min-width: 0; font-size: 0.875rem; }
:is(.chips, .days, .segments) button:is([aria-pressed=true], [aria-expanded=true], [aria-checked=true]) {
  background: var(--tint);
  border-color: var(--main);
  box-shadow: inset 0 0 0 1px var(--main);
}
.dot { width: 13px; height: 13px; flex: none; border-radius: 4px; background: var(--fill); }
.stepper { display: flex; align-items: center; gap: var(--space-2); }
.stepper button { padding: 0; border-radius: 50%; font-size: 1.375rem; line-height: 1; }
.stepper > span { min-width: 4.2em; text-align: center; }

/* ---- frame */
.top {
  position: sticky;
  top: 0;
  z-index: 3;
  background: var(--card);
  border-bottom: var(--line);
  padding-top: env(safe-area-inset-top);
}
.bar1, .tabs, main { max-width: 1080px; margin-inline: auto; }
.bar1 { display: flex; align-items: center; gap: var(--space-2); min-height: 56px; padding: var(--space-1) var(--space-3); }
.name { flex: 1 1 0; min-width: 0; }
h1 { overflow: hidden; font-size: 1.1875rem; text-overflow: ellipsis; white-space: nowrap; }
.entrySelector select {
  width: auto;
  max-width: 100%;
  overflow: hidden;
  border-color: transparent;
  font-size: 1.1875rem;
  font-weight: 500;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.localStatus { display: flex; align-items: center; gap: 7px; max-width: 45%; font-size: var(--font-small); line-height: 1.25; }
.localStatus::before { content: ""; width: 9px; height: 9px; flex: none; border-radius: 50%; background: var(--good); }
.localStatus.waiting::before { background: var(--warn); }
.localStatus.offline::before { background: var(--bad); }
.localStatus.sim::before { background: var(--main); }
/* The tabs share a row as long as their names fit. */
.tabs { display: flex; flex-wrap: wrap; }
.tabs button {
  flex: 1 1 22%;
  min-height: 48px;
  min-width: min-content;
  padding-inline: var(--space-1);
  border: 0;
  border-bottom: 3px solid transparent;
  border-radius: 0;
  color: var(--muted);
}
.tabs button[aria-selected=true] { border-color: var(--main); color: var(--link); }
.tabs button:focus-visible { outline-offset: -3px; }
main { container: page / inline-size; padding: var(--space-4); }
main, .tabPanel, .stack, .columns { display: grid; gap: var(--space-3); min-width: 0; align-content: start; }
main > *, .stack > *, .columns > *, .tabPanel > * { min-width: 0; }
@media (max-width: 600px) { main { padding: var(--space-3); } }
@media (max-height: 500px) { .top { position: static; } }
@container page (min-width: 700px) {
  .columns { grid-template-columns: 1fr 1fr; align-items: start; }
}
.footer { padding: var(--space-2); text-align: center; font-size: var(--font-small); color: var(--muted); }

/* ---- cards */
.surface {
  padding: var(--space-4);
  border: var(--line);
  border-radius: var(--round);
  background: var(--card);
}
.deviceRow { display: flex; align-items: center; gap: var(--space-3); min-height: 52px; padding: var(--space-1) 0; }
.deviceRow + .deviceRow { border-top: var(--line); }
.deviceRow > .glyph { color: var(--muted); }
.deviceLabel { flex: 1 1 9rem; min-width: 0; }
.deviceValue { margin-left: auto; text-align: right; }
/* Very large letters on a small phone: the value goes below its name. */
@container page (max-width: 14rem) {
  .deviceRow { flex-wrap: wrap; }
  .deviceRow > * { min-width: 0; overflow-wrap: anywhere; }
}
details.compactDetails > summary {
  display: flex;
  align-items: center;
  min-height: 48px;
  gap: var(--space-2);
  font-weight: 500;
  cursor: pointer;
  list-style: none;
}
summary::-webkit-details-marker { display: none; }
details.compactDetails > summary::after {
  content: "";
  width: 9px;
  height: 9px;
  margin: 0 6px 4px auto;
  flex: none;
  border: solid;
  border-width: 0 2px 2px 0;
  transform: rotate(45deg);
}
details.compactDetails[open] > summary::after { margin-bottom: -4px; transform: rotate(225deg); }
details.compactDetails > .body { display: grid; gap: var(--space-3); padding-bottom: var(--space-3); }
.surface.folded { padding-block: 0; }

/* ---- messages */
.notice, .status {
  --tone: var(--main);
  display: flex;
  align-items: flex-start;
  gap: var(--space-3);
  padding: var(--space-3) var(--space-4);
  border: 1px solid color-mix(in srgb, var(--tone) 45%, transparent);
  border-radius: var(--round);
  background: color-mix(in srgb, var(--tone) 12%, var(--card));
  scroll-margin: 130px 0 16px;
}
.notice > .glyph, .status > .glyph { color: color-mix(in srgb, var(--tone) 65%, var(--text)); }
.messageBody { display: grid; flex: 1; gap: var(--space-2); min-width: 0; justify-items: start; overflow-wrap: anywhere; }
.notice.warn { --tone: var(--warn); }
.notice.error, .status.error { --tone: var(--bad); }
.status:is(.ok, .busy) { align-items: center; padding: var(--space-1) 0; border: 0; background: none; font-size: var(--font-small); }
.status.ok { --tone: var(--good); }
.statusClose { margin: calc(-1 * var(--space-2)) calc(-1 * var(--space-3)) 0 0; }
.skeleton { height: 58px; margin-bottom: var(--space-2); border-radius: var(--round); background: color-mix(in srgb, var(--text) 9%, var(--card)); }

/* ---- questions */
.dialog {
  width: min(440px, calc(100vw - 40px));
  max-height: calc(100dvh - 40px);
  overflow: auto;
  padding: var(--space-5);
  border: 0;
  border-radius: 20px;
  background: var(--card);
  color: var(--text);
}
.dialog::backdrop { background: rgb(0 0 0 / 0.5); }
.dialog h2 { font-size: 1.3125rem; }
.dialog p + p { margin-top: var(--space-2); }
.dialog .actions { justify-content: flex-end; margin-top: var(--space-5); }

@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after { animation: none !important; transition: none !important; scroll-behavior: auto !important; }
}
`;

export const CSS = [BASE, GENERAL, PROGRAM, STATISTICS, REPORT, DEVICE].join('\n');
