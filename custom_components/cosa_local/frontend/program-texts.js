/* A program and its changes in words. */
import { SLOTS, joinSlots, timeLabel } from './program-model.js';

const NAMED = 3; // more than that is only counted

const times = ({ start, end }) => `${timeLabel(start)}–${timeLabel(end)}`;

/** The changes of a draft: each one while they are few, otherwise the days and the time in total. */
export function changeLines({ t, format }, changes) {
  const names = days => days.map(day => (days.length === 1 ? t.days : t.shortDays)[day]).join(', ');
  if (changes.length <= NAMED) {
    return changes.map(change => `${names(change.days)} ${times(change)}: ${t.profile[change.from]} → ${t.profile[change.to]}`);
  }
  const days = [...new Set(changes.flatMap(change => change.days))].sort();
  const quarters = changes.reduce((sum, { days: { length }, start, end }) => sum + length * (end - start), 0);
  return [t.program.changedDays(days.length, names(days), format.duration(quarters * 900))];
}

/** Slots as "Mon 06:30–08:00, Tue 10:00–11:00 and 2 more". */
export function slotNames({ t }, slots) {
  const places = joinSlots(slots);
  const named = places.slice(0, NAMED).map(place => `${t.shortDays[place.day]} ${times(place)}`);
  if (places.length > NAMED) named.push(t.program.conflictMore(places.length - NAMED));
  return named.join(', ');
}

/** A selection in the timetable: the same hours on several days are named once. */
export function selectionName({ t, format }, chosen) {
  const places = joinSlots([...chosen].sort((a, b) => a - b));
  const hours = new Set(places.map(times));
  const days = [...new Set(places.map(place => place.day))];
  if (hours.size !== 1 || places.length !== days.length) return t.program.selectedTime(format.duration(chosen.size * 900));
  const isFull = places[0].end - places[0].start === SLOTS;
  return [t.program.dayGroup[days.join('')] ?? days.map(day => t.shortDays[day]).join(', '), !isFull && [...hours][0]].filter(Boolean).join(' ');
}
