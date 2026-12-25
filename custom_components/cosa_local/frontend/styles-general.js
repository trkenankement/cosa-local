/* The look of the overview, also while there is no device. */
export const GENERAL = `
.hero { display: grid; grid-template-columns: minmax(0, 1fr); justify-items: center; gap: var(--space-2); text-align: center; }
.dial { position: relative; width: min(264px, 100%); aspect-ratio: 264 / 232; }
.dialRing { position: relative; width: 100%; aspect-ratio: 1; border-radius: 50%; }
.dialRing svg { display: block; width: 100%; height: 100%; }
.dialRing path { fill: none; stroke-width: 16; stroke-linecap: round; }
.track { stroke: color-mix(in srgb, var(--text) 13%, var(--card)); }
.filled { stroke: var(--fill); }
.dialRing .roomMark { stroke: var(--text); stroke-width: 3; }
/* Large enough for a finger; the visible ring is drawn inside. Only here a finger does not scroll the page. */
.dialHandle {
  position: absolute;
  width: 48px;
  height: 48px;
  margin: -24px 0 0 -24px;
  border: 10px solid transparent;
  border-radius: 50%;
  background: var(--fill) padding-box;
  cursor: grab;
  touch-action: none;
}
.dialHandle::after { content: ""; position: absolute; inset: 4px; border-radius: 50%; background: #fff; }
.dialHandle.held { cursor: grabbing; border-width: 7px; }
.dialText { position: absolute; inset: 24% 0 auto; display: grid; justify-items: center; pointer-events: none; }
.target { font-size: min(3.5rem, 74px); line-height: 1.05; letter-spacing: -1px; }
/* Between the ends of the ring there is room for this much, however large the letters are elsewhere. */
.roomNow { font-size: min(1rem, 21px); }
.dialSteps { display: flex; align-items: center; gap: var(--space-2); margin-top: -44px; z-index: 1; }
.dialSteps button { width: 52px; height: 52px; padding: 0; border-radius: 50%; background: var(--card); font-size: 1.625rem; line-height: 1; }
.dialSteps .sending { min-width: 5.5em; }
.heatingLine { display: flex; align-items: center; justify-content: center; gap: var(--space-2); font-weight: 500; }
.heatingLine.active .glyph { color: var(--heat); }
.targetEffect { max-width: 34em; }

.modeGroup, .profileButtons { display: grid; gap: var(--space-2); }
.profileButtons { grid-template-columns: repeat(auto-fit, minmax(min(100%, max(9.5rem, 34%)), 1fr)); }
.option {
  justify-content: flex-start;
  gap: var(--space-3);
  width: 100%;
  min-height: 64px;
  padding: var(--space-2) var(--space-3);
  font-weight: 400;
  text-align: left;
}
.option[aria-checked=true] { background: var(--tint); border-color: var(--main); box-shadow: inset 0 0 0 1px var(--main); }
.option:is(.home, .sleep, .away, .custom) > .glyph:first-of-type { color: color-mix(in srgb, var(--fill) 80%, var(--text)); }
.optionText { min-width: 0; flex: 1; }
.optionText b, .optionText .muted { display: block; }
.selectedMark { color: var(--link); }
.modeNote { margin: var(--space-1) 0; }
.ventCard { padding-block: var(--space-2); }

.noDevice { display: grid; grid-template-columns: minmax(0, 1fr); justify-items: center; gap: var(--space-3); padding: var(--space-5) var(--space-4); text-align: center; }
.noDevice h2 { margin: 0; }
.noDevice p { max-width: 34em; color: var(--muted); }
.noDevice > .glyph { width: 32px; height: 32px; color: var(--muted); }
.facts { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 12.5rem), 1fr)); gap: var(--space-2); width: 100%; }
.fact { padding: var(--space-3); border-radius: var(--round-small); background: color-mix(in srgb, var(--text) 5%, var(--card)); }
.fact > b { display: block; font-size: var(--font-large); font-weight: 400; line-height: 1.3; }
.modeCard .status { margin-top: var(--space-3); }
`;
