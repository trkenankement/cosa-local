/* The look of the heat report and the gas use. */
export const REPORT = `
.reportTiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 13rem), 1fr)); gap: var(--space-2); }
.reportTiles .fact { display: grid; align-content: start; gap: var(--space-1); }
.forecast { margin-top: var(--space-3); padding: var(--space-3); border-radius: var(--round-small); background: var(--tint); }
.gasCard { display: grid; gap: var(--space-2); }
.gasCard h2 { margin: 0; }
.gasHint { display: grid; gap: var(--space-3); justify-items: start; }
`;
