/* The timetable: a line for each day, a cell for each quarter hour. Selecting works with the mouse, a finger or
   the keyboard and only marks cells; see program-draft.js for what happens to them. */
import { h } from './dom.js';
import { SLOTS, WEEK, blocks, profileOf, range, timeLabel } from './program-model.js';

const DRAG_FROM = 8; // pixels
const HOURS = [0, 4, 8, 12, 16, 20, 24];
const NAMED_FROM = 11; // quarters of an hour; a name does not fit into a shorter block

export function programGrid(panel, rows, editable) {
  const { draft, t, view } = panel;
  const conflicts = new Set(draft.conflicts(view));
  const drag = panel.gridDrag;
  return h('div.timeline.draftGrid', {
    key: 'grid',
    onpointerdown: drag.down,
    onpointermove: drag.move,
    onpointerup: drag.end,
    onpointercancel: drag.end,
    onlostpointercapture: drag.end,
    onkeydown: event => moveFocus(panel, event),
  },
  h('span', null),
  h('div.axis', { 'aria-hidden': 'true' }, HOURS.map(hour => h('span', null, String(hour).padStart(2, '0')))),
  t.days.map((name, day) => [
    h('button.day', {
      id: 'grid-day-' + day, class: day === draft.day ? 'current' : '', title: name, 'aria-label': name, disabled: !editable,
      onclick: () => draft.toggleDay(day),
    }, t.shortDays[day]),
    h('div.dayLine', { class: day === draft.day ? 'current' : '' },
      dayBar(panel, day, rows[day], editable, conflicts),
      blockNames(panel, day, rows[day])),
  ]));
}

// A day is drawn again only when something in it changed.
function dayBar(panel, day, codes, editable, conflicts) {
  const { draft, t, view } = panel;
  const slots = range(day * SLOTS, (day + 1) * SLOTS);
  const marks = slots.map(slot => (draft.chosen.has(slot) ? 1 : 0)).join('');
  const focusSlot = slots.includes(draft.focusSlot) ? draft.focusSlot : -1;
  // Only a day with a conflict depends on what the thermostat has now.
  const device = slots.some(slot => conflicts.has(slot)) ? view.rows[day] : null;
  return panel.cache.get('day-' + day, [codes, draft.base?.[day], marks, focusSlot, editable, t, device], () => h(
    'div.bar', { key: 'bar-' + day, role: 'group', 'aria-label': t.days[day] },
    slots.map((slot, i) => {
      const profile = profileOf(codes[i]);
      const changed = draft.base && codes[i] !== draft.base[day][i];
      const chosen = marks[i] === '1';
      const conflict = device !== null && conflicts.has(slot);
      const label = `${t.days[day]} ${timeLabel(i)}–${timeLabel(i + 1)} · ${t.profile[profile]}`
        + (conflict ? ` · ${t.program.onDevice(t.profile[profileOf(device[i])])}` : '');
      return h('button.cell.segment', {
        key: slot,
        class: profile + (changed ? ' changed' : '') + (chosen ? ' selected' : '') + (conflict ? ' conflict' : ''),
        'data-cell': slot,
        'data-slots': 1,
        title: label,
        'aria-label': label,
        'aria-pressed': chosen,
        tabindex: slot === focusSlot ? 0 : -1,
        disabled: !editable,
        style: conflict ? `--theirs: var(--${profileOf(device[i])});` : undefined,
        onclick: event => {
          if (event.detail !== 0) return; // the mouse and a finger select while dragging
          draft.block = null;
          draft.toggleSlot(slot);
        },
      });
    }),
  ));
}

/** The names on top of the cells, where there is room. The cells say the same to a screen reader. */
function blockNames({ cache, t }, day, codes) {
  return cache.get('names-' + day, [codes, t], () => h('div.blockNames', { key: 'names', 'aria-hidden': 'true' },
    blocks(codes).map(({ start, end, profile }) => h('span.' + profile, { style: `flex-grow: ${end - start};` },
      end - start >= NAMED_FROM && t.profile[profile]))));
}

function moveFocus(panel, event) {
  const cell = event.target.closest('[data-cell]');
  if (!cell || cell.disabled) return;
  const slot = Number(cell.dataset.cell);
  const day = slot - (slot % SLOTS);
  const next = {
    ArrowLeft: slot - 1,
    ArrowRight: slot + 1,
    ArrowUp: slot - SLOTS,
    ArrowDown: slot + SLOTS,
    Home: day,
    End: day + SLOTS - 1,
  }[event.key];
  if (next === undefined) return;
  event.preventDefault();
  if (next < 0 || next >= WEEK) return; // the edge of the week
  if (event.shiftKey) panel.draft.extendBlock(slot, next);
  else panel.draft.block = null;
  focusCell(panel, next);
}

export function focusCell(panel, slot) {
  panel.draft.showDay(Math.floor(slot / SLOTS));
  panel.draft.focusSlot = slot;
  panel.render();
  panel.shadowRoot.querySelector(`[data-cell="${slot}"]`)?.focus({ preventScroll: true });
}

/** Selecting by dragging. A finger may be about to scroll the page: it selects only after moving sideways, or with a tap. */
export class GridDrag {
  #panel;
  #drag = null;

  constructor(panel) {
    this.#panel = panel;
  }

  get isActive() {
    return this.#drag !== null;
  }

  forget() {
    this.#drag = null;
  }

  down = event => {
    const cell = event.target.closest('[data-cell]');
    if (!cell || cell.disabled || event.button !== 0) return;
    const { draft } = this.#panel;
    const { chosen } = draft;
    draft.block = null;
    const from = Number(cell.dataset.cell);
    const finger = event.pointerType === 'touch';
    if (!finger) event.preventDefault();
    this.#drag = {
      from, finger, before: chosen, remove: chosen.has(from), id: event.pointerId, x: event.clientX, y: event.clientY,
    };
    if (!finger) this.#start(event.currentTarget);
  };

  move = event => {
    const drag = this.#drag;
    if (drag?.id !== event.pointerId) return;
    if (!drag.started) {
      const sideways = Math.abs(event.clientX - drag.x);
      if (sideways < DRAG_FROM || sideways <= Math.abs(event.clientY - drag.y)) return;
      this.#start(event.currentTarget);
    }
    const to = slotAt(event.currentTarget, event.clientX, event.clientY);
    if (to !== null) this.#panel.draft.selectRectangle(drag.from, to, drag.before, drag.remove);
  };

  end = event => {
    const drag = this.#drag;
    if (drag?.id !== event.pointerId) return;
    this.#drag = null;
    const moved = Math.hypot(event.clientX - drag.x, event.clientY - drag.y);
    if (event.type === 'pointerup' && !drag.started && moved < DRAG_FROM) this.#select(drag);
    // The browser took over to scroll: nothing was meant to be selected.
    if (event.type === 'pointercancel' && drag.finger && drag.started) this.#panel.draft.select(drag.before);
  };

  #start(grid) {
    this.#drag.started = true;
    if (!this.#drag.finger) grid.setPointerCapture(this.#drag.id); // a finger is captured by itself
    this.#select(this.#drag);
  }

  #select({ from, before, remove }) {
    this.#panel.draft.selectRectangle(from, from, before, remove);
    focusCell(this.#panel, from);
  }
}

function slotAt(grid, x, y) {
  const bars = [...grid.querySelectorAll('.bar')];
  for (const [day, bar] of bars.entries()) {
    const box = bar.getBoundingClientRect();
    if (y < box.top || y > box.bottom || !box.width) continue;
    const slot = Math.floor(((x - box.left) * SLOTS) / box.width);
    return day * SLOTS + Math.max(0, Math.min(SLOTS - 1, slot));
  }
  return null;
}
