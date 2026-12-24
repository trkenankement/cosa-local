/* Kept for this browser tab only: an unsaved program draft and the last place. Home Assistant replaces the panel
   element when the user leaves the page or HA restarts, and everything in it would be gone. */
const PREFIX = 'cosa-local:';
const memory = new Map(); // used when the browser blocks sessionStorage

function storage() {
  try { return window.sessionStorage; } catch { return null; }
}

export function remember(name, value) {
  const text = JSON.stringify(value);
  memory.set(name, text);
  try { storage()?.setItem(PREFIX + name, text); } catch { /* full or blocked: memory has it */ }
}

export function recall(name) {
  try { return JSON.parse(storage()?.getItem(PREFIX + name) ?? memory.get(name) ?? 'null'); } catch { return null; }
}

export function forget(name) {
  memory.delete(name);
  storage()?.removeItem(PREFIX + name);
}

export function rememberedNames() {
  const stored = Object.keys(storage() ?? {}).filter(key => key.startsWith(PREFIX)).map(key => key.slice(PREFIX.length));
  return [...new Set([...memory.keys(), ...stored])];
}
