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

/** One day as blocks of the same profile: [{ start, end, profile }]. */
export function blocks(row) {
  const found = [];
  for (let start = 0; start < SLOTS;) {
    let end = start + 1;
    while (end < SLOTS && row[end] === row[start]) end++;
    found.push({ start, end, profile: profileOf(row[start]) });
    start = end;
  }
  return found;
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

/** The edits of ``draft`` (made on ``base``) on top of ``current``; null when both changed the same slot. */
export function rebase(base, draft, current) {
  if (![base, draft, current].every(isProgram)) return null;
  const [before, mine, theirs] = [base, draft, current].map(rows => rows.join(''));
  const merged = [];
  for (let i = 0; i < WEEK; i++) {
    const changed = mine[i] !== before[i];
    if (changed && theirs[i] !== before[i] && theirs[i] !== mine[i]) return null;
    merged.push(changed ? mine[i] : theirs[i]);
  }
  return splitWeek(merged);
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
