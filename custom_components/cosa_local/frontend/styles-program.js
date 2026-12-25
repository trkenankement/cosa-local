/* The look of the weekly program: timetable, day editor, templates and save bar. */
export const PROGRAM = `
.programColumns { display: grid; gap: var(--space-3); min-width: 0; }
.programColumns > * { min-width: 0; }
@container page (min-width: 900px) {
  .programColumns { grid-template-columns: minmax(0, 1.75fr) minmax(0, 1fr); align-items: start; }
  .dayEditor { grid-column: 2; grid-row: 1 / span 2; }
}
.programCard { display: grid; gap: var(--space-3); min-width: 0; }
.programCard h2 { margin-bottom: calc(-1 * var(--space-2)); }

/* ---- timetable */
.timeline { display: grid; grid-template-columns: auto 1fr; gap: var(--space-1) var(--space-2); align-items: center; user-select: none; }
.timeline .day { width: 100%; padding: 0 var(--space-2); border-color: transparent; }
.timeline .day.current { background: var(--tint); }
.axis { display: flex; justify-content: space-between; font-size: 0.75rem; color: var(--muted); }
.dayLine { position: relative; }
.bar { display: flex; height: 38px; touch-action: pan-y; }
.cell {
  position: relative;
  flex: 1 1 0;
  min-width: 0;
  min-height: 0;
  height: 100%;
  padding: 0;
  border: 0;
  border-radius: 0;
  background: var(--fill);
}
.cell:disabled { opacity: 1; }
.cell:focus-visible { z-index: 2; outline: 3px solid var(--text); outline-offset: 1px; }
.cell:nth-child(4n+1)::before { content: ""; position: absolute; inset: 0 auto 0 0; width: 1px; background: rgb(255 255 255 / 0.28); }
.blockNames { position: absolute; inset: 0; display: flex; pointer-events: none; }
.blockNames span {
  flex: 1 1 0;
  min-width: 0;
  overflow: hidden;
  border-left: 2px solid var(--card);
  color: var(--on-fill);
  font-size: var(--font-small);
  font-weight: 500;
  line-height: 38px;
  text-align: center;
  white-space: nowrap;
}
.blockNames span:first-child { border-left: 0; }
.cell.selected { box-shadow: inset 0 4px var(--text), inset 0 -4px var(--text); }
.cell.selected::after { content: ""; position: absolute; inset: 0; background: rgb(255 255 255 / 0.4); }
.cell:not(.selected) + .cell.selected, .cell.selected:first-child { box-shadow: inset 4px 0 var(--text), inset 0 4px var(--text), inset 0 -4px var(--text); }
.cell.changed { border-bottom: 5px solid var(--text); }
.cell.conflict { background: repeating-linear-gradient(45deg, var(--fill) 0 4px, var(--theirs) 4px 8px); }
.selection { display: grid; gap: var(--space-2); padding: var(--space-3); border-radius: var(--round); background: var(--tint); }

/* ---- the week on a phone */
.weekBars { display: grid; }
.weekDay {
  display: grid;
  grid-template-columns: 2.9rem 1fr;
  gap: 0;
  padding: 0 var(--space-2) 0 var(--space-2);
  border: 0;
  border-radius: var(--space-2);
  text-align: left;
}
.weekDay:disabled { opacity: 1; }
.weekDay[aria-pressed=true] { background: var(--tint); box-shadow: inset 3px 0 var(--main); }
.weekAxis { display: flex; justify-content: space-between; padding: 0 var(--space-2) 0 calc(2.9rem + var(--space-2)); font-size: 0.75rem; color: var(--muted); }
.profileBar { position: relative; display: flex; gap: 2px; height: 24px; min-width: 0; }
.profileBar .part { flex: 1 1 0; min-width: 1px; border-radius: 3px; background: var(--fill); }
.changedParts { position: absolute; inset: auto 0 -5px; display: flex; height: 3px; }
.changedParts span { flex: 1 1 0; min-width: 0; }
.changedParts .changed { background: var(--text); }

.legendChip b { font-weight: 400; }
.legendEditor { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: var(--space-2) var(--space-4); padding: var(--space-3); border-radius: var(--round-small); background: var(--tint); }
.legendEditor .small { flex-basis: 100%; }

/* ---- one day */
.dayBlocks { display: grid; }
.blockRow {
  display: grid;
  grid-template-columns: 6px 1fr auto 22px;
  gap: var(--space-3);
  width: 100%;
  min-height: 56px;
  padding: var(--space-1) 0;
  border: 0;
  border-top: var(--line);
  border-radius: 0;
  font-weight: 400;
  text-align: left;
}
.blockRow:first-child { border-top: 0; }
.blockRow .strip { height: 34px; border-radius: 3px; background: var(--fill); }
.blockRow .glyph { color: var(--muted); }
.blockTime b, .blockTime .muted { display: block; }
.blockEditor { display: grid; gap: var(--space-3); padding: var(--space-3) 0 var(--space-4); border-top: var(--line); }
.blockEditor .danger { justify-self: start; }
.dayEditor > details { border-top: var(--line); }
.chips .dot { margin-left: -2px; }

/* ---- templates */
.template { display: grid; gap: 6px; padding: var(--space-3) 0; border-top: var(--line); }
.templateHead { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-2); }
.templateName { flex: 1 1 9rem; min-width: 0; overflow-wrap: anywhere; }
.miniBar { display: grid; grid-template-columns: 5.4rem 1fr; align-items: center; gap: var(--space-2); }
.miniBar .profileBar { height: 14px; }
.ownForm { padding: var(--space-3); border-radius: var(--round-small); background: color-mix(in srgb, var(--text) 5%, var(--card)); }

/* ---- save bar */
.saveBar {
  position: sticky;
  bottom: env(safe-area-inset-bottom);
  z-index: 2;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: flex-end;
  gap: var(--space-2);
  padding: var(--space-3) var(--space-4);
  border: var(--line);
  border-radius: var(--round);
  background: var(--card);
  box-shadow: 0 -2px 10px rgb(0 0 0 / 0.14);
}
.programColumns .status { scroll-margin-bottom: 140px; }
.changes { flex: 1 1 12rem; min-width: 0; font-size: var(--font-small); }
@media (max-height: 500px) { .saveBar { position: static; } }
`;
