/* Kept in this browser. An unsaved program draft lives as long as the browser tab: Home Assistant replaces the panel
   element when the user leaves the page or HA restarts, and everything in it would be gone. The last place (device
   and tab) and the preferences stay for the next visit. */
const PREFIX = 'cosa-local:';
const LASTING = ['place', 'prefs'];
const memory = new Map(); // used when the browser blocks its storage

function open(kind) {
  try { return window[kind]; } catch { return null; }
}

const storageOf = name => open(LASTING.includes(name) ? 'localStorage' : 'sessionStorage');

export function remember(name, value) {
  const text = JSON.stringify(value);
  memory.set(name, text);
  try { storageOf(name)?.setItem(PREFIX + name, text); } catch { /* full or blocked: memory has it */ }
}

export function recall(name) {
  try { return JSON.parse(storageOf(name)?.getItem(PREFIX + name) ?? memory.get(name) ?? 'null'); } catch { return null; }
}

export function forget(name) {
  memory.delete(name);
  storageOf(name)?.removeItem(PREFIX + name);
}

export function rememberedNames() {
  const stored = ['localStorage', 'sessionStorage'].flatMap(kind => Object.keys(open(kind) ?? {}))
    .filter(key => key.startsWith(PREFIX)).map(key => key.slice(PREFIX.length));
  return [...new Set([...memory.keys(), ...stored])];
}
