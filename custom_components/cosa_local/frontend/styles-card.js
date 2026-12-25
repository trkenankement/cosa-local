/* The look of the dashboard card. Sizes and colours come from the panel. */
export const CARD = `
:host { min-height: 0; background: none; }
ha-card { display: block; height: 100%; container: card / inline-size; }
.cardBody { display: grid; gap: var(--space-3); padding: var(--space-4); }
header, .main, footer { display: flex; align-items: center; justify-content: space-between; gap: var(--space-2); min-width: 0; }
header b { overflow: hidden; font-size: var(--font-title); text-overflow: ellipsis; white-space: nowrap; }
.heatState { display: flex; flex: none; align-items: center; gap: var(--space-1); color: var(--muted); }
.active { color: var(--heat); }
.room, .plan { min-width: 0; padding: 0; border: 0; font-weight: 400; text-align: left; }
.room { display: grid; justify-items: start; gap: 0; }
.roomValue { font-size: min(2.75rem, 15cqw); font-weight: 300; line-height: 1.15; }
.degree { margin-left: 3px; font-size: 1.125rem; color: var(--muted); }
.steps { display: flex; align-items: center; gap: min(var(--space-3), 2.5cqw); }
.step { width: 46px; height: 46px; padding: 0; border-radius: 50%; font-size: 1.5rem; line-height: 1; }
.targetNow { display: grid; justify-items: center; min-width: 4rem; }
.targetNow b { font-size: 1.625rem; line-height: 1.2; color: color-mix(in srgb, var(--fill, var(--text)) 72%, var(--text)); }
.targetNow.waiting b { opacity: 0.55; }
.plan { display: grid; grid-template-columns: minmax(0, 1fr); width: 100%; gap: 6px; padding-top: 5px; }
.dayBar { position: relative; display: flex; gap: 2px; width: 100%; height: 20px; }
.dayBar i { min-width: 1px; border-radius: 4px; background: var(--fill); }
.nowMark { position: absolute; top: -5px; bottom: -5px; width: 3px; margin-left: -1px; border-radius: 2px; background: var(--text); box-shadow: 0 0 0 2px var(--card); }
.dayAxis { display: flex; justify-content: space-between; width: 100%; font-size: 0.6875rem; color: var(--muted); }
.planText { display: flex; align-items: center; gap: var(--space-2); }
.presets { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: var(--space-2); }
.presets button { display: grid; align-content: center; justify-items: center; gap: 2px; min-height: 76px; padding: var(--space-2) 2px; font-size: min(var(--font-small), 3.8cqw); font-weight: 400; }
.presets .glyph { color: color-mix(in srgb, var(--fill, var(--main)) 80%, var(--text)); }
.presets button[aria-pressed=true] { background: var(--tint); border-color: var(--main); box-shadow: inset 0 0 0 1px var(--main); }
footer { flex-wrap: wrap; padding-top: var(--space-3); border-top: var(--line); }
footer button { padding-inline: var(--space-3); font-size: var(--font-small); }
.oneLine { display: flex; align-items: center; justify-content: space-between; padding: var(--space-2) var(--space-3); }
.oneLine .room { display: flex; flex: 1; align-items: center; justify-content: flex-start; gap: var(--space-3); }
.roundIcon { display: grid; place-items: center; width: 38px; height: 38px; flex: none; border-radius: 50%; background: color-mix(in srgb, var(--muted) 20%, transparent); color: var(--muted); }
.roundIcon.active { background: color-mix(in srgb, var(--heat) 20%, transparent); color: var(--heat); }
.lineText { display: grid; min-width: 0; }
.lineText > * { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.oneLine .targetNow { min-width: 3.2rem; }
.oneLine .targetNow b { font-size: 1.125rem; }
.oneLine .step { width: 44px; height: 44px; }
/* The window that opens on a tap on the thermostat. */
.window { max-width: 480px; margin: 0 auto; padding: 0 0 var(--space-4); }
.window .target.waiting { opacity: 0.55; }
.window .presets { grid-template-columns: repeat(2, minmax(0, 1fr)); }
.window .presets button { display: flex; justify-content: flex-start; gap: var(--space-3); min-height: 56px; padding: var(--space-2) var(--space-3); font-size: var(--font-text, 1rem); }
.window .presets .schedule { grid-column: 1 / -1; }
.window .presets .small { margin-left: auto; }
.window footer button { flex: 1 1 11rem; min-height: 48px; }
@container card (max-width: 330px) { .oneLine .roundIcon { display: none; } }
`;
