/* The style of the panel. Colours come from the Home Assistant theme. */
export const CSS = `
:host {
  display: block;
  min-height: 100%;
  font-family: var(--primary-font-family, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif);
  --cl-bg: var(--primary-background-color, #101112);
  --cl-shell: var(--card-background-color, #16181a);
  --cl-text: var(--primary-text-color, #f2f3f4);
  --cl-muted: var(--secondary-text-color, #aeb2b8);
  --cl-line: var(--divider-color, #393d42);
  --cl-card: color-mix(in srgb, var(--cl-shell) 95%, var(--cl-text) 5%);
  --cl-accent: var(--state-climate-heat-color, #e2a14f);
  --cl-green: var(--success-color, #83bda1);
  --cl-error: var(--error-color, #db4437);
  --cl-success: var(--success-color, #43a047);
  --c-home: #dfa04e;
  --c-sleep: #91a4d3;
  --c-away: #a0b6ad;
  --c-custom: #b69bca;
  --c-unknown: #868b93;
  color: var(--cl-text);
  background: var(--cl-bg);
  font-size: 14px;
  font-variant-numeric: tabular-nums;
}
* {
  box-sizing: border-box;
}
button,
select {
  font: inherit;
  color: inherit;
}
button {
  cursor: pointer;
}
button:disabled,
select:disabled {
  cursor: not-allowed;
  opacity: 0.7;
}
.skeletonBox {
  display: grid;
  gap: 10px;
  margin: 12px 0;
}
.skeleton {
  height: 58px;
  border-radius: 12px;
  background: linear-gradient(90deg, var(--cl-card) 25%, var(--cl-line) 50%, var(--cl-card) 75%);
  background-size: 200% 100%;
  animation: clShimmer 1.4s linear infinite;
}
@keyframes clShimmer {
  to {
    background-position: -200% 0;
  }
}
@media (prefers-reduced-motion: reduce) {
  .skeleton {
    animation: none;
  }
}
button:focus-visible,
select:focus-visible,
summary:focus-visible {
  outline: 2px solid var(--primary-color, var(--cl-accent));
  outline-offset: 3px;
}
button {
  border: 0;
  background: none;
}
select {
  max-width: 100%;
  min-height: 38px;
  padding: 7px 10px;
  background: var(--cl-shell);
  border: 1px solid var(--cl-line);
  border-radius: 9px;
}
option {
  background: var(--cl-shell);
  color: var(--cl-text);
}
main {
  max-width: 640px;
  margin: 16px auto 24px;
  padding: 14px;
  background: var(--cl-shell);
  border: 1px solid var(--cl-line);
  border-radius: 14px;
}
h1,
h2,
p {
  margin: 0;
}
h1 {
  font-size: 20px;
  line-height: 1.22;
  font-weight: 650;
  letter-spacing: -0.025em;
}
h2 {
  font-size: 15px;
  font-weight: 650;
  line-height: 1.35;
  margin-bottom: 10px;
}
p,
.small,
.label {
  font-size: 12px;
  line-height: 1.5;
  color: var(--cl-muted);
}
.top {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
}
.masthead {
  align-items: flex-start;
  margin: 1px 0 10px;
}
.mastRight {
  display: flex;
  align-items: center;
  gap: 4px;
}
.localStatus {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  color: var(--cl-green);
  font-size: 12px;
  white-space: nowrap;
}
.localStatus.offline {
  color: var(--cl-muted);
}
.refresh {
  min-height: 36px;
  width: 36px;
  padding: 7px;
  border-radius: 50%;
  color: var(--cl-muted);
}
.refresh:hover,
.tabs button:hover {
  background: var(--cl-card);
}
.glyph {
  display: inline-block;
  flex: 0 0 auto;
  width: 16px;
  height: 16px;
  vertical-align: middle;
}
.tabs {
  display: flex;
  align-items: center;
  gap: 4px;
  margin: 0 0 12px;
}
.tabs button {
  font-size: 13px;
  border-radius: 999px;
  padding: 8px 14px;
  color: var(--cl-muted);
  min-height: 36px;
}
.tabs button[aria-selected="true"] {
  background: var(--cl-card);
  color: var(--cl-text);
  font-weight: 550;
}
.surface {
  background: var(--cl-card);
  border-radius: 14px;
  padding: 14px;
  margin: 0 0 9px;
}
.status {
  font-size: 12px;
  line-height: 1.45;
  color: var(--cl-muted);
  overflow-wrap: anywhere;
  margin: 0 0 8px;
}
.status:empty {
  margin: 0;
  min-height: 0;
}
.footer {
  font-size: 11px;
  text-align: center;
  color: var(--cl-muted);
  padding: 5px 4px 0;
  line-height: 1.5;
}
.entrySelector {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 9px;
}
.entrySelector select {
  flex: 1;
  min-width: 0;
}
.header {
  display: flex;
  align-items: center;
  gap: 8px;
}
.header ha-menu-button {
  flex: 0 0 auto;
}
.hero {
  padding: 14px 14px 12px;
  overflow: hidden;
}
.room {
  font-size: 21px;
  font-weight: 650;
  margin-top: 3px;
  line-height: 1.2;
  letter-spacing: -0.02em;
}
.dial {
  max-width: 380px;
  width: 100%;
  margin: 0 auto;
  position: relative;
}
.dial svg {
  display: block;
  width: 100%;
  height: auto;
  overflow: visible;
}
.dial .tick {
  stroke: color-mix(in srgb, var(--cl-muted) 44%, var(--cl-card));
  stroke-linecap: round;
}
.dial .tick.lit {
  stroke: var(--cl-accent);
}
.dial .dialLabel {
  fill: var(--cl-muted);
  font-size: 18px;
}
.dial .target {
  fill: var(--cl-text);
  font-size: 61px;
  font-weight: 550;
  letter-spacing: -2.5px;
}
.dial .dialProfile {
  fill: var(--cl-accent);
  font-size: 17px;
  font-weight: 500;
}
.dialSteps {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 15px;
  margin: -2px 0 4px;
}
.dialSteps button,
.stepper button {
  border: 1px solid var(--cl-line);
  border-radius: 50%;
  width: 39px;
  height: 39px;
  font-size: 21px;
  display: inline-grid;
  place-items: center;
  padding: 0;
  line-height: 1;
  background: transparent;
  color: var(--cl-text);
}
.dialSteps button:hover:not(:disabled),
.stepper button:hover:not(:disabled) {
  background: var(--cl-shell);
}
.dialSteps .small {
  min-width: 54px;
  text-align: center;
  font-size: 12px;
}
.heatingLine {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 5px;
  font-size: 11px;
  color: var(--cl-muted);
  margin: 7px 0 0;
}
.heatingLine.active {
  color: var(--cl-accent);
}
.home {
  --fill: var(--c-home);
}
.sleep {
  --fill: var(--c-sleep);
}
.away {
  --fill: var(--c-away);
}
.custom {
  --fill: var(--c-custom);
}
.unknown {
  --fill: var(--c-unknown);
}
.dot {
  width: 8px;
  height: 8px;
  display: inline-block;
  border-radius: 50%;
  background: var(--fill);
  margin-right: 4px;
  flex-shrink: 0;
}
.profileButtons {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 7px;
  margin: 0 0 9px;
}
.profileButtons button {
  background: var(--cl-card);
  border-radius: 12px;
  text-align: left;
  min-height: 83px;
  padding: 11px;
  position: relative;
  min-width: 0;
}
.profileButtons button[aria-pressed="true"] {
  background: color-mix(in srgb, var(--cl-card) 87%, var(--cl-accent));
  opacity: 1;
}
.profileButtons button .glyph {
  color: var(--fill);
  width: 17px;
  height: 17px;
}
.profileButtons .presetTitle {
  display: block;
  color: var(--cl-muted);
  font-size: 12px;
  margin: 5px 0 3px;
}
.profileButtons b {
  display: block;
  font-size: 20px;
  font-weight: 650;
  letter-spacing: -0.025em;
}
.selectedMark {
  position: absolute;
  right: 10px;
  top: 11px;
  color: var(--cl-muted);
}
.profileButtons button:hover:not(:disabled) {
  outline: 1px solid color-mix(in srgb, var(--cl-accent) 60%, var(--cl-line));
}
.modeCard {
  padding: 10px 14px;
}
.modeCard h2 {
  font-size: 12px;
  font-weight: 500;
  color: var(--cl-muted);
  margin: 0 0 2px;
}
.modeRow {
  display: flex;
  align-items: center;
  gap: 9px;
  min-height: 44px;
  width: 100%;
  text-align: left;
  padding: 7px 0;
  font-size: 14px;
}
.modeRow .glyph {
  color: var(--cl-muted);
}
.modeRow + .modeRow {
  border-top: 1px solid var(--cl-line);
}
.modeRow .radio {
  margin-left: auto;
  width: 15px;
  height: 15px;
  border-radius: 50%;
  border: 1.5px solid var(--cl-muted);
  display: inline-block;
  flex-shrink: 0;
}
.modeRow[aria-checked="true"] {
  opacity: 1;
}
.modeRow[aria-checked="true"] .radio {
  border-color: var(--cl-accent);
  box-shadow: inset 0 0 0 3px var(--cl-card);
  background: var(--cl-accent);
}
.modeNote {
  margin: 5px 0 2px;
}
.ventCard {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}
.ventTitle {
  display: flex;
  align-items: center;
  gap: 9px;
  font-weight: 600;
}
.ventTitle .glyph {
  color: var(--cl-muted);
  width: 19px;
  height: 19px;
}
.ventCard p {
  margin-top: 4px;
}
.pillAction,
button.primary,
.actions button {
  border: 1px solid var(--cl-line);
  border-radius: 999px;
  padding: 9px 13px;
  min-height: 38px;
  font-size: 12px;
  font-weight: 550;
  background: var(--cl-shell);
}
button.primary,
.pillAction.active {
  background: color-mix(in srgb, var(--cl-accent) 22%, var(--cl-card));
  border-color: color-mix(in srgb, var(--cl-accent) 55%, var(--cl-line));
  color: var(--cl-text);
}
.pillAction {
  white-space: normal;
  max-width: 48%;
}
.notice {
  font-size: 12px;
  line-height: 1.45;
  color: var(--cl-muted);
  border-left: 2px solid var(--cl-accent);
  padding: 7px 9px;
  margin-top: 9px;
  background: color-mix(in srgb, var(--cl-card) 94%, var(--cl-accent));
  border-radius: 4px;
}
.privateState {
  font-weight: 550;
  overflow-wrap: anywhere;
}
.stepper {
  display: flex;
  align-items: center;
  gap: 7px;
}
.stepper button {
  width: 34px;
  height: 34px;
  font-size: 18px;
}
.stepper .privateState {
  font-size: 15px;
  white-space: nowrap;
}
.profileTemps {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px;
  margin-top: 10px;
}
.tile {
  background: var(--cl-shell);
  border-radius: 10px;
  padding: 10px;
  min-width: 0;
}
.tile .label {
  margin-bottom: 7px;
}
.tile .stepper {
  justify-content: space-between;
}
.deviceRows {
  margin-top: 0;
}
.deviceRow {
  display: flex;
  align-items: center;
  justify-content: space-between;
  min-height: 52px;
  gap: 12px;
  font-size: 13px;
  padding: 9px 0;
}
.deviceRow + .deviceRow {
  border-top: 1px solid var(--cl-line);
}
.deviceRow .deviceLabel {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
  color: var(--cl-muted);
}
.deviceRow .deviceValue {
  text-align: right;
  flex-shrink: 0;
  max-width: 54%;
  font-weight: 500;
}
.deviceRow .glyph {
  color: var(--cl-muted);
}
.deviceRow select {
  font-size: 12px;
  min-height: 34px;
  width: auto;
  padding: 5px 7px;
}
.toggle {
  position: relative;
  display: inline-flex;
  align-items: center;
  width: 39px;
  height: 23px;
  border-radius: 999px;
  padding: 3px;
  background: color-mix(in srgb, var(--cl-muted) 35%, var(--cl-card));
  flex-shrink: 0;
}
.toggle::after {
  content: "";
  display: block;
  border-radius: 50%;
  background: var(--switch-unchecked-button-color, #f4f4f4);
  width: 17px;
  height: 17px;
}
.toggle[aria-checked="true"] {
  background: var(--switch-checked-color, var(--primary-color, #478866));
  justify-content: flex-end;
}
.toggle[aria-checked="true"]::after {
  background: var(--switch-checked-button-color, #fff);
}
.toggle[aria-checked="false"] {
  justify-content: flex-start;
}
.settingValue {
  display: flex;
  align-items: center;
  gap: 7px;
  font-size: 12px;
}
.lockValue {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 2px;
}
.lockHint {
  font-size: 11px;
  font-weight: 400;
  color: var(--cl-muted);
}
.statsRefresh {
  margin-left: auto;
}
.statRowVal {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  line-height: 1.25;
}
.statRowVal small {
  color: var(--cl-muted);
  font-size: 10px;
}
.statHero .statVal {
  font-size: 30px;
}
.profileLegend {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin: 4px 0 10px;
}
.legendChip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-height: 34px;
  padding: 4px 10px;
  border-radius: 999px;
  font-size: 13px;
}
.legendChip b {
  font-weight: 650;
}
.legendChip[aria-expanded="true"] {
  outline: 2px solid var(--cl-accent, currentColor);
  outline-offset: 1px;
}
.legendEditor {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 14px;
  padding: 8px 10px;
  margin: -4px 0 10px;
  border-radius: 12px;
  background: var(--cl-card);
}
.legendEditor p {
  flex-basis: 100%;
  margin: 0;
}
.compactDetails {
  background: var(--cl-card);
  padding: 12px 14px;
  border-radius: 14px;
  margin-bottom: 9px;
}
.compactDetails summary {
  cursor: pointer;
  font-size: 13px;
  font-weight: 600;
  line-height: 1.5;
  color: var(--cl-text);
}
.compactDetails[open] summary {
  margin-bottom: 12px;
}
.compactDetails .surface {
  padding: 0;
  margin: 0;
}
.compactDetails .notice {
  margin-top: 0;
}
.compactDetails h2 {
  font-size: 14px;
}
.form {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 10px;
}
.form label {
  display: flex;
  flex-direction: column;
  gap: 5px;
  color: var(--cl-muted);
  font-size: 12px;
}
.form select {
  width: 100%;
  min-width: 0;
}
.actions {
  display: flex;
  justify-content: flex-end;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  margin-top: 12px;
}
.actions .small {
  margin-right: auto;
}
.programCard {
  padding: 15px 12px 12px;
}
.programCard h2 {
  margin-bottom: 9px;
}
.timeline {
  display: grid;
  grid-template-columns: 48px minmax(0, 1fr);
  gap: 11px 7px;
  align-items: center;
  margin: 15px 3px 14px 0;
}
.axis {
  display: flex;
  justify-content: space-between;
  font-size: 11px;
  color: var(--cl-muted);
  white-space: nowrap;
}
.day {
  color: var(--cl-muted);
  font-size: 13px;
  text-align: center;
}
.bar {
  height: 27px;
  display: flex;
  overflow: hidden;
  min-width: 0;
  background: var(--cl-line);
  border-radius: 2px;
}
.segment {
  display: block;
  min-width: 0;
  padding: 0;
  min-height: 0;
  background-color: var(--fill);
  background-image: linear-gradient(to right, transparent calc(100% - 0.7px), rgba(0, 0, 0, 0.22) calc(100% - 0.7px));
  background-size: calc(100% / var(--slots, 1)) 100%;
  border: 0;
  border-radius: 0;
  flex-basis: 0;
}
.segment:focus-visible {
  outline: 2px solid var(--cl-text);
  outline-offset: -2px;
}
.segment:hover:not(span) {
  filter: brightness(1.13);
}
.legend {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 12px;
  margin: 10px 0 14px;
}
.legend span {
  font-size: 11px;
  color: var(--cl-muted);
  display: inline-flex;
  align-items: center;
}
.programFoot {
  border-top: 1px solid var(--cl-line);
  padding-top: 12px;
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: var(--cl-muted);
}
.programMeta {
  font-size: 11px;
  color: var(--cl-muted);
  padding: 0 2px 8px;
}
.sr-only {
  position: absolute;
  width: 1px;
  height: 1px;
  padding: 0;
  margin: -1px;
  overflow: hidden;
  clip: rect(0, 0, 0, 0);
  white-space: nowrap;
  border: 0;
}
@media (max-width: 650px) {
  main {
    margin: 10px 8px 16px;
    padding: 11px;
  }
  .header {
    padding: 4px 9px 0;
  }
  .dial {
    max-width: 342px;
  }
  .surface {
    padding: 12px;
  }
  .hero {
    padding: 12px 12px 10px;
  }
  .timeline {
    grid-template-columns: 34px minmax(0, 1fr);
    gap: 10px 5px;
    margin-right: 0;
  }
  .day {
    font-size: 12px;
  }
  .axis {
    font-size: 10px;
  }
  .bar {
    height: 24px;
  }
  .profileButtons button {
    min-height: 77px;
  }
  .deviceRow {
    min-height: 50px;
  }
  .stepper {
    gap: 3px;
  }
  .stepper button {
    width: 32px;
    height: 32px;
  }
  .tile {
    padding: 8px;
  }
  .tile .privateState {
    font-size: 13px;
  }
  .compactDetails {
    padding: 11px;
  }
  .ventCard {
    gap: 6px;
  }
  .pillAction {
    font-size: 11px;
    padding: 8px 10px;
  }
}
@media (max-width: 360px) {
  main {
    margin: 6px 4px;
    padding: 9px;
  }
  .timeline {
    grid-template-columns: 28px minmax(0, 1fr);
  }
  .axis {
    font-size: 9px;
  }
  .profileTemps {
    grid-template-columns: 1fr;
  }
  .deviceRow {
    font-size: 12px;
  }
  .mastRight {
    gap: 0;
  }
  .tabs button {
    padding: 8px 12px;
  }
}

/* Live program editor and statistics */
.tabs {
  flex-wrap: wrap;
}
.tabs button {
  flex: 1;
  padding-inline: 9px;
}
.draftGrid {
  user-select: none;
}
.draftGrid .bar {
  touch-action: pan-y;
  height: 28px;
}
.draftGrid .day {
  border: 0;
  background: transparent;
  min-height: 28px;
}
.draftGrid .cell {
  flex: 1 1 0;
  min-width: 0;
  min-height: 0;
  padding: 0;
  border: 0;
  border-radius: 0;
  background: var(--fill);
  box-shadow: inset -1px 0 rgb(0 0 0/0.1);
}
.draftGrid .cell.selected {
  background: color-mix(in srgb, var(--fill) 65%, white);
  box-shadow:
    inset 0 2px #fff,
    inset 0 -2px #fff;
}
.draftGrid .cell:focus-visible {
  outline: 2px solid var(--cl-text);
  outline-offset: -2px;
  z-index: 1;
}
.draftGrid .cell.changed {
  border-bottom: 3px solid var(--cl-text);
}
.draftGrid .cell.conflict {
  background: repeating-linear-gradient(45deg, var(--fill) 0 3px, var(--error-color, #db4437) 3px 6px);
}
.draftActions,
.draftChips {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 10px;
  align-items: center;
}
.draftActions button,
.draftChips button {
  border: 1px solid var(--cl-line);
  border-radius: 9px;
  padding: 8px 10px;
  min-height: 34px;
}
.draftChips button[aria-pressed="true"] {
  background: color-mix(in srgb, var(--cl-accent) 26%, var(--cl-card));
  border-color: var(--cl-accent);
}
.draftActions .primary {
  margin-left: auto;
}
.draftPaint button {
  display: flex;
  align-items: center;
  gap: 3px;
  flex: 1;
  justify-content: center;
}
.draftMeta {
  padding: 7px 0;
  font-size: 12px;
  color: var(--cl-muted);
}
.verdict {
  margin: 5px 0;
  font-size: 18px;
  font-weight: 650;
}
.statVal {
  font-size: 22px;
  font-weight: 650;
  margin: 5px 0;
}
.statBar {
  height: 9px;
  border-radius: 8px;
  background: var(--cl-line);
  overflow: hidden;
}
.statBar i {
  display: block;
  height: 100%;
  background: var(--cl-accent);
}
.statRows {
  max-height: 420px;
  overflow: auto;
}
.statRow {
  display: grid;
  grid-template-columns: 84px minmax(0, 1fr) 92px;
  gap: 6px;
  align-items: center;
  padding: 6px 0;
  font-size: 11px;
}
.statRow + .statRow {
  border-top: 1px solid var(--cl-line);
}
@media (max-width: 400px) {
  .draftGrid .bar {
    height: 30px;
  }
  .draftGrid {
    grid-template-columns: 30px minmax(0, 1fr);
    gap: 7px 4px;
  }
  .draftActions button,
  .draftChips button {
    padding: 6px 7px;
  }
  .statVal {
    font-size: 18px;
  }
}

/* Restore the approved template cards; previews remain legible in read-only mode. */
.templateGrid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
}
.template {
  display: block;
  border: 1px solid var(--cl-line);
  border-radius: 11px;
  padding: 12px;
  background: var(--cl-shell);
  text-align: left;
  min-width: 0;
  overflow: hidden;
}
.template:not(:disabled):hover {
  border-color: var(--cl-accent);
}
.template:disabled {
  opacity: 1;
  cursor: default;
}
.template .glyph {
  color: var(--cl-accent);
  width: 18px;
  height: 18px;
}
.template b {
  display: block;
  margin: 5px 0;
  font-size: 14px;
}
.template p {
  font-size: 11px;
  min-height: 34px;
}
.template .miniLabel {
  display: block;
  font-size: 10px;
  color: var(--cl-muted);
  margin-top: 9px;
}
.miniBar {
  display: flex;
  overflow: hidden;
  height: 8px;
  border-radius: 4px;
  margin-top: 3px;
}
.miniBar span {
  background: var(--fill);
  flex-basis: 0;
  min-width: 0;
}
.miniAxis {
  display: flex;
  justify-content: space-between;
  color: var(--cl-muted);
  font-size: 9px;
  margin-top: 3px;
}
.templateLegend {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 10px;
  font-size: 11px;
}
.templateHelp {
  margin-top: 8px;
}
@media (max-width: 520px) {
  .templateGrid {
    grid-template-columns: 1fr;
  }
  .template p {
    min-height: 0;
  }
}

/* Keep a stable, compact overview even when controls are unavailable. */
main {
  max-width: 740px;
  padding: 18px;
  border-radius: 24px;
}
.masthead {
  align-items: center;
  margin: 0 0 14px;
}
h1 {
  font-size: 26px;
  letter-spacing: -0.035em;
}
.localStatus {
  background: color-mix(in srgb, var(--cl-green) 14%, var(--cl-shell));
  border-radius: 999px;
  padding: 6px 9px;
}
.localStatus.offline {
  background: var(--cl-card);
}
.localStatus.waiting {
  color: var(--cl-text);
  background: color-mix(in srgb, var(--cl-accent) 20%, var(--cl-shell));
}
.localStatus.sim {
  color: var(--cl-text);
  background: color-mix(in srgb, var(--warning-color, #ffa600) 24%, var(--cl-shell));
  box-shadow: inset 0 0 0 1px color-mix(in srgb, var(--warning-color, #ffa600) 60%, transparent);
}
.sending {
  font-size: 12px;
  color: var(--cl-muted);
  white-space: nowrap;
}
.dialSteps .sending {
  min-width: 54px;
  text-align: center;
}
.status.error,
.status.ok {
  color: var(--cl-text);
  border-left: 4px solid var(--cl-error);
  background: color-mix(in srgb, var(--cl-error) 13%, var(--cl-card));
  padding: 8px 11px;
  border-radius: 6px;
  margin: 8px 0;
}
.status.ok {
  border-left-color: var(--cl-success);
  background: color-mix(in srgb, var(--cl-success) 13%, var(--cl-card));
}
.touchHint {
  display: none;
}
@media (max-width: 650px) {
  .touchHint {
    display: block;
    margin: 2px 0 8px;
  }
}
.simNotice {
  margin: 0 0 12px;
  border-left-color: var(--warning-color, #ffa600);
  background: color-mix(in srgb, var(--cl-card) 88%, var(--warning-color, #ffa600));
  color: var(--cl-text);
}
.tabs {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  padding: 4px;
  background: var(--cl-card);
  border-radius: 14px;
}
.tabs button {
  padding: 6px 3px;
  min-height: 40px;
  border-radius: 10px;
}
.tabs button[aria-selected="true"] {
  background: var(--cl-shell);
  box-shadow: 0 1px 3px #0002;
}
.surface {
  border-radius: 18px;
}
.dial {
  max-width: 320px;
}
.roomGrid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
  margin-bottom: 10px;
}
.roomGrid .tile {
  margin: 0;
  padding: 14px;
  background: var(--cl-card);
  border-radius: 16px;
}
.roomGrid .value {
  font-size: 24px;
  line-height: 1.2;
  margin-top: 4px;
  font-weight: 650;
}
.controlEmpty h2 {
  margin-bottom: 4px;
}
@media (max-width: 420px) {
  main {
    padding: 11px;
    border-radius: 18px;
  }
  h1 {
    font-size: 21px;
  }
  .localStatus {
    font-size: 11px;
    padding: 6px;
  }
  .tabs button {
    font-size: 12px;
  }
  .roomGrid .value {
    font-size: 21px;
  }
}
/* 0.13.3 review: theme-aware accent text, touch targets, readable sizes, wider desktop. */
:host {
  --cl-accent-text: color-mix(in srgb, var(--cl-accent) 62%, var(--cl-text));
}
.dialProfile {
  fill: var(--cl-accent-text);
}
.heatingLine.active {
  color: var(--cl-accent-text);
}
.flowAdvice .modeSwitch {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 0;
  border: 1px solid var(--cl-line);
  border-radius: 999px;
  padding: 3px;
  margin: 4px 0 8px;
}
.flowAdvice .modeSwitch button {
  border: 0;
  border-radius: 999px;
  min-height: 44px;
  font-size: 13px;
  font-weight: 550;
  background: transparent;
  color: var(--cl-muted);
  padding: 6px 8px;
}
.flowAdvice .modeSwitch button[aria-pressed="true"] {
  background: color-mix(in srgb, var(--cl-accent) 24%, var(--cl-card));
  color: var(--cl-text);
  opacity: 1;
}
.flowAdvice .stepper {
  display: inline-flex;
  align-items: center;
  gap: 10px;
}
.flowAdvice .stepValue {
  min-width: 48px;
  text-align: center;
  font-weight: 650;
}
.flowAdvice > button {
  margin-top: 10px;
  width: 100%;
  min-height: 44px;
  border: 1px solid var(--cl-line);
  border-radius: 10px;
  background: var(--cl-card);
}
.toggle[aria-checked="true"] {
  background: var(--switch-checked-color, var(--primary-color, #478866));
}
.axis,
.footer,
.miniAxis,
.template .miniLabel,
.template p,
.templateLegend,
.statRow {
  font-size: 12px;
}
.tabs button[aria-selected="true"],
.tabs button.active {
  box-shadow: inset 0 -2px 0 var(--primary-color, var(--cl-accent));
}
@media (pointer: coarse) {
  .dialSteps button,
  .stepper button {
    width: 44px;
    height: 44px;
  }
  .draftChips button,
  .draftActions button,
  .tabs button,
  .deviceRow select,
  .draftGrid .day,
  .legendChip {
    min-height: 44px;
  }
  .draftChips button,
  .draftGrid .day {
    min-width: 44px;
  }
  .toggle {
    width: 48px;
    height: 28px;
  }
}
@media (max-width: 650px) {
  main {
    margin: 0;
    border: 0;
    border-radius: 0;
    background: transparent;
    padding: 8px;
  }
  .draftGrid .cell {
    pointer-events: none;
  }
}
@media (min-width: 1100px) {
  main {
    max-width: 1080px;
  }
  .split {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 0 12px;
    align-items: start;
  }
}
/* Device tab: state banner, compact rows, heating band editor. */
.deviceBanner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  border-left-width: 3px;
  margin: 0 0 9px;
  padding: 10px 12px;
}
.bannerTitle {
  font-size: 13px;
  font-weight: 700;
  line-height: 1.4;
  color: var(--cl-text);
}
.deviceBanner p {
  margin-top: 2px;
}
.deviceBanner .pillAction {
  flex-shrink: 0;
  max-width: none;
}
.settingValue {
  white-space: nowrap;
}
.compactAction {
  min-height: 32px;
  padding: 5px 11px;
}
.pidEditor {
  padding: 4px 0 12px;
}
.pidGrid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 10px;
}
.pidGrid label {
  display: flex;
  flex-direction: column;
  gap: 5px;
  font-size: 12px;
  color: var(--cl-muted);
  min-width: 0;
}
.pidGrid select {
  width: 100%;
}
.pidEditor .small {
  margin-top: 8px;
}
.pidEditor .actions {
  margin-top: 10px;
}
.flowAdvice .compactDetails {
  padding: 0;
  margin: 10px 0 0;
  background: transparent;
}
.flowAdvice .compactDetails > .small {
  margin-bottom: 4px;
}
.panelPrefs {
  margin-top: 8px;
  border-top: 1px solid var(--cl-line);
}
.panelPrefs .deviceRow {
  min-height: 44px;
  padding: 4px 0;
}
@media (max-width: 650px) {
  .deviceRow {
    min-height: 44px;
    padding: 6px 0;
  }
  .deviceRow .deviceValue {
    max-width: 62%;
  }
}
@media (min-width: 1100px) {
  .deviceGrid > .deviceSettings {
    grid-column: 1;
    grid-row: 1;
  }
  .deviceGrid > .deviceInformation {
    grid-column: 2;
    grid-row: 1;
  }
  .deviceGrid > .deviceInformation:first-child {
    grid-column: 1;
  }
  .deviceGrid > .flowAdvice {
    grid-column: 1/-1;
  }
}
@media (pointer: coarse) {
  .pillAction,
  .refresh {
    min-height: 44px;
    min-width: 44px;
  }
  .refresh {
    width: 44px;
  }
}
/* Narrow program footer: the change count gets its own line, buttons sit right. */
.status {
  scroll-margin: 12px;
}
.status.error {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px 8px;
}
.statusText {
  flex: 1 1 200px;
  min-width: 0;
}
.status.busy {
  border-left: 4px solid var(--cl-line);
  background: var(--cl-card);
  padding: 8px 11px;
  border-radius: 6px;
  margin: 8px 0;
}
.statusClose {
  order: 1;
  display: inline-grid;
  place-items: center;
  flex: 0 0 auto;
  width: 32px;
  height: 32px;
  padding: 0;
  border-radius: 50%;
  color: var(--cl-text);
}
.status .pillAction {
  order: 2;
  max-width: none;
}
.statusClose:hover {
  background: color-mix(in srgb, var(--cl-text) 10%, transparent);
}
@media (pointer: coarse) {
  .statusClose {
    width: 44px;
    height: 44px;
  }
}
.pendingNotice {
  flex-wrap: wrap;
  color: var(--cl-text);
}
.pendingNotice .bannerText {
  flex: 1 1 220px;
}
[aria-busy="true"]:not(.skeletonBox) {
  animation: clBusy 0.8s ease-in-out infinite alternate;
}
@keyframes clBusy {
  from {
    opacity: 0.95;
  }
  to {
    opacity: 0.55;
  }
}
@media (prefers-reduced-motion: reduce) {
  [aria-busy="true"] {
    animation: none;
  }
}
@media (max-width: 650px) {
  .saveBar {
    justify-content: flex-end;
  }
  .saveBar .small {
    flex-basis: 100%;
  }
  .saveBar .primary {
    margin-left: 0;
  }
}
`;
