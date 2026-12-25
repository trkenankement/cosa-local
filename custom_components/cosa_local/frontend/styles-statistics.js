/* The look of the statistics: periods, columns and their table. */
export const STATISTICS = `
.periodRow { display: flex; align-items: flex-end; gap: var(--space-2); }
.periodRow > :first-child { flex: 1; }
.statColumns { display: grid; gap: var(--space-3); min-width: 0; }
.statColumns > * { min-width: 0; }
@container page (min-width: 900px) {
  .statColumns { grid-template-columns: minmax(0, 1.75fr) minmax(0, 1fr); align-items: start; }
}
.statHero { display: grid; gap: var(--space-2); justify-items: start; }
.statHero h2 { margin: 0; }
.verdict { font-size: var(--font-title); font-weight: 500; }

.chart { position: relative; width: 100%; height: 190px; margin: var(--space-3) 0 1.6rem; }
.gridLine { position: absolute; left: 3.2rem; right: 0; border-top: var(--line); }
.gridLine span {
  position: absolute;
  right: calc(100% + var(--space-2));
  transform: translateY(-50%);
  font-size: 0.75rem;
  color: var(--muted);
  white-space: nowrap;
}
.columnsArea { position: absolute; inset: 0 0 0 3.2rem; display: flex; }
.column { position: relative; flex: 1 1 0; min-width: 0; display: flex; align-items: flex-end; justify-content: center; }
.column i { width: calc(100% - 2px); max-width: 24px; min-height: 0; border-radius: 4px 4px 0 0; background: var(--heat); }
.column.running i { opacity: 0.55; }
.column[aria-selected=true] { background: color-mix(in srgb, var(--text) 9%, transparent); }
.columnName {
  position: absolute;
  top: calc(100% + 4px);
  left: 50%;
  transform: translateX(-50%);
  font-size: 0.75rem;
  color: var(--muted);
  white-space: nowrap;
}
.partly { display: block; color: var(--muted); }
.chartTip {
  position: absolute;
  top: 0;
  z-index: 1;
  display: grid;
  padding: var(--space-2) var(--space-3);
  border: var(--line);
  border-radius: var(--space-2);
  background: var(--card);
  box-shadow: 0 2px 10px rgb(0 0 0 / 0.22);
  font-size: var(--font-small);
  pointer-events: none;
}
.chartTip b { font-size: var(--font); }
/* Very large letters on a small phone: the table keeps to the page instead of widening it. */
table { width: 100%; border-collapse: collapse; font-size: min(var(--font), 6cqw); }
th, td { padding: 9px 4px; border-top: var(--line); text-align: right; font-weight: 400; }
thead th { border-top: 0; font-size: min(var(--font-small), 5.4cqw); color: var(--muted); }
tr > :first-child { text-align: left; }

.segments {
  display: grid;
  grid-auto-flow: column;
  grid-auto-columns: 1fr;
  overflow: hidden;
  border: 1px solid var(--edge);
  border-radius: var(--round-small);
}
.segments button { min-width: 0; padding-inline: var(--space-1); border: 0; border-radius: 0; }
.segments button + button { border-left: var(--line); }
.segments button:focus-visible { outline-offset: -3px; }
.comfort .small { margin: var(--space-3) 0 var(--space-2); }
`;
