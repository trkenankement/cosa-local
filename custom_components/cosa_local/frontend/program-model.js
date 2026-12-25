/* The weekly program: 7 rows (Monday first) of 96 quarter hours, one digit per slot. Pure functions, no drawing. */
export const CODES = Object.freeze({ home: '2', sleep: '3', away: '4', custom: '5' });
export const PROFILES = Object.keys(CODES);
export const SLOTS = 96;
export const WEEK = 7 * SLOTS;
const NAMES = Object.fromEntries(Object.entries(CODES).map(([name, code]) => [code, name]));
const WEEKDAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];

export const profileOf = code => NAMES[code] ?? 'unknown';
export const range = (from, to) => Array.from({ length: to - from }, (_, i) => from + i);
export const splitWeek = codes => range(0, 7).map(day => [...codes].slice(day * SLOTS, (day + 1) * SLOTS).join(''));

/** True for a program that consists only of known profiles, so it may be edited. */
export function isProgram(rows) {
  return Array.isArray(rows) && rows.length === 7 && rows.every(row => typeof row === 'string' && /^[2345]{96}$/.test(row));
}

export function timeLabel(slot) {
  if (!Number.isInteger(slot) || slot < 0 || slot > SLOTS) throw new Error('invalid slot');
  return `${String(Math.floor(slot / 4)).padStart(2, '0')}:${String((slot % 4) * 15).padStart(2, '0')}`;
}

/** One day as blocks of the same profile: [{ start, end, profile }]. ``apart`` is a { start, end } that is not joined
    with its neighbours. */
export function blocks(row, apart) {
  const found = [];
  for (let start = 0; start < SLOTS;) {
    let end = start + 1;
    while (end < SLOTS && row[end] === row[start] && end !== apart?.start && end !== apart?.end) end++;
    found.push({ start, end, profile: profileOf(row[start]) });
    start = end;
  }
  return found;
}

/** One block of a day gets other times or another profile. Time it gives up goes to its neighbour, time it takes is
    overwritten. ``block`` is { start, end } as it is in ``row``. */
export function changeBlock(row, block, { start, end, profile }) {
  const before = row[block.start - 1] ?? row[block.end];
  const after = row[block.end] ?? row[block.start - 1];
  return [...row].map((code, slot) => {
    if (slot >= start && slot < end) return CODES[profile];
    if (slot < block.start || slot >= block.end) return code;
    return slot < start ? before : after;
  }).join('');
}

/** The block's time goes to the one before it, or after it at the start of the day. */
export function removeBlock(row, { start, end }) {
  const code = row[start - 1] ?? row[end];
  return row.slice(0, start) + code.repeat(end - start) + row.slice(end);
}

/** What differs between two programs: [{ days, start, end, from, to }]; days with the same change stand together. */
export function changes(before, after) {
  const found = new Map();
  range(0, 7).forEach(day => {
    for (let start = 0; start < SLOTS; start++) {
      const [from, to] = [before[day][start], after[day][start]];
      if (from === to) continue;
      let end = start + 1;
      while (end < SLOTS && before[day][end] === from && after[day][end] === to) end++;
      const key = [start, end, from, to].join();
      if (!found.has(key)) found.set(key, { days: [], start, end, from: profileOf(from), to: profileOf(to) });
      found.get(key).days.push(day);
      start = end - 1;
    }
  });
  return [...found.values()];
}

/** What the program plans for this moment in Home Assistant's time zone: { day, profile }. */
export function plannedNow(rows, zone, now = new Date()) {
  const slot = isProgram(rows) && zone ? currentSlot(zone, now) : null;
  return slot === null ? null : { day: Math.floor(slot / SLOTS), profile: profileOf(rows.join('')[slot]) };
}

/** The next planned change of the profile in Home Assistant's time zone; says nothing about the active mode. */
export function nextTransition(rows, zone, now = new Date()) {
  if (!isProgram(rows) || typeof zone !== 'string' || !zone) return null;
  const current = currentSlot(zone, now);
  if (current === null) return null;
  const week = rows.join('');
  for (let ahead = 1; ahead < WEEK; ahead++) {
    const slot = (current + ahead) % WEEK;
    if (week[slot] !== week[current]) {
      return { day: Math.floor(slot / SLOTS), slot: slot % SLOTS, profile: profileOf(week[slot]) };
    }
  }
  return null;
}

function currentSlot(zone, now) {
  let format;
  try {
    format = new Intl.DateTimeFormat('en-US', {
      timeZone: zone, weekday: 'short', hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
    });
  } catch {
    return null; // a time zone that this browser does not know
  }
  const parts = Object.fromEntries(format.formatToParts(now).map(part => [part.type, part.value]));
  return WEEKDAYS.indexOf(parts.weekday) * SLOTS + Number(parts.hour) * 4 + Math.floor(Number(parts.minute) / 15);
}

/** The slots that ``draft`` and ``current`` changed to different profiles since ``base``. */
export function conflicts(base, draft, current) {
  if (![base, draft, current].every(isProgram)) return [];
  const [before, mine, theirs] = [base, draft, current].map(rows => rows.join(''));
  return range(0, WEEK).filter(i => mine[i] !== before[i] && theirs[i] !== before[i] && theirs[i] !== mine[i]);
}

/** The edits of ``draft`` (made on ``base``) on top of ``current``. Where both changed a slot, ``draft`` wins unless
    ``deviceWins``. */
export function rebase(base, draft, current, deviceWins = false) {
  const [before, mine, theirs] = [base, draft, current].map(rows => rows.join(''));
  const lost = new Set(deviceWins ? conflicts(base, draft, current) : []);
  return splitWeek(range(0, WEEK).map(i => (mine[i] !== before[i] && !lost.has(i) ? mine[i] : theirs[i])));
}

/** Slots as [{ day, start, end }], neighbours of one day joined. */
export function joinSlots(slots) {
  const found = [];
  for (const slot of slots) {
    const [day, start] = [Math.floor(slot / SLOTS), slot % SLOTS];
    const last = found.at(-1);
    if (last?.day === day && last.end === start) last.end++;
    else found.push({ day, start, end: start + 1 });
  }
  return found;
}

/** Hours of one day type: sleep until ``wake`` and from ``bed`` on, away between ``leave`` and ``back``. */
const TEMPLATES = {
  office: { weekday: { wake: 6.5, bed: 23, leave: 8, back: 17.5 }, weekend: { wake: 8, bed: 23 } },
  remote: { weekday: { wake: 6.5, bed: 23 }, weekend: { wake: 8, bed: 23 } },
  early: { weekday: { wake: 5.5, bed: 22, leave: 6.5, back: 15.5 }, weekend: { wake: 8, bed: 22 } },
  evening: { weekday: { wake: 8, bed: 24, leave: 13, back: 22 }, weekend: { wake: 9, bed: 24 } },
};
export const TEMPLATE_NAMES = Object.keys(TEMPLATES);

export function templateRows(name) {
  return range(0, 7).map(day => {
    const { wake, bed, leave, back } = TEMPLATES[name][day < 5 ? 'weekday' : 'weekend'];
    return range(0, SLOTS).map(slot => {
      const hour = slot / 4;
      if (hour < wake || hour >= bed) return CODES.sleep;
      return hour >= leave && hour < back ? CODES.away : CODES.home;
    }).join('');
  });
}
