/* The look of the Device tab. */
export const DEVICE = `
h3 { margin: 0; font-size: var(--font-small); font-weight: 500; color: var(--muted); }
.settingValue { display: flex; align-items: center; gap: var(--space-2); }
.toggle { position: relative; width: 52px; padding: 0; border: 0; }
.toggle::before {
  content: "";
  position: absolute;
  inset: 8px 0;
  border-radius: 99px;
  background: color-mix(in srgb, var(--text) 45%, var(--card));
}
.toggle::after {
  content: "";
  position: absolute;
  top: 12px;
  left: 5px;
  width: 20px;
  height: 20px;
  border-radius: 50%;
  background: #fff;
  transition: transform 0.15s;
}
.toggle[aria-checked=true]::before { background: var(--strong); }
.toggle[aria-checked=true]::after { transform: translateX(22px); }
/* While sending, the ring of a busy button would sit on the knob. */
.toggle[aria-busy=true]::before { width: auto; height: auto; border: 0; border-radius: 99px; animation: none; }
.pidEditor { padding: var(--space-3) 0; border-top: var(--line); }
.panelPrefs { border-top: var(--line); }
.deviceSettings .deviceRows:empty { display: none; }
.deviceRows:empty + .panelPrefs { border-top: 0; }
.stepper .stepValue { font-size: min(var(--font-large), 9cqw); }
.fact .stepper { justify-content: space-between; }
.fact .stepValue { flex: 1; min-width: 0; text-align: center; white-space: nowrap; }
.flowAdvice h2 { margin: 0; }
`;
