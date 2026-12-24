/* The devices (config entries) offered at the top of the panel; a simulation comes after the real ones. */
export function knownEntries(list) {
  if (!Array.isArray(list)) return [];
  const known = list.filter(entry => typeof entry.entry_id === 'string' && entry.entry_id.length <= 128
    && typeof entry.simulation === 'boolean');
  return [...known.filter(entry => !entry.simulation), ...known.filter(entry => entry.simulation)];
}

/** Names for the list: the entry's name in Home Assistant; equal names get a running number. */
export function entryLabels(entries, { localDevice, simulation }) {
  const names = entries.map(entry => {
    const title = typeof entry?.title === 'string' ? entry.title.trim().slice(0, 80) : '';
    return title || (entry?.simulation ? simulation : localDevice);
  });
  const taken = new Set(names); // also names that already look numbered, like "Salon (1)"
  const next = new Map();
  return names.map(name => {
    if (names.indexOf(name) === names.lastIndexOf(name)) return name;
    let number = next.get(name) ?? 1;
    while (taken.has(`${name} (${number})`)) number++;
    next.set(name, number + 1);
    return `${name} (${number})`;
  });
}
