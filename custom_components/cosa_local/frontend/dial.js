/* The dial of the target temperature: a slider for the keyboard and a handle to drag. Nothing is sent while it moves;
   letting go sends ONE command, Escape leaves everything as it was. */
import { LIMITS } from './components.js';
import { h } from './dom.js';
import { TARGET } from './temperature-input.js';

const CENTRE = 132; // of a square of 264
const RADIUS = 112;
const START = 135; // degrees: bottom left, clockwise to the bottom right
const SWEEP = 270;
const COARSE = 0.5; // a finger cannot aim at a tenth of a degree
const LONGEST_JUMP = 9; // °C; more in one move is the finger crossing the gap at the bottom

const shareOf = value => (Math.min(LIMITS.high, Math.max(LIMITS.low, value)) - LIMITS.low) / (LIMITS.high - LIMITS.low);

function pointAt(value, radius) {
  const angle = ((START + SWEEP * shareOf(value)) * Math.PI) / 180;
  return [CENTRE + radius * Math.cos(angle), CENTRE + radius * Math.sin(angle)];
}

function arcTo(value) {
  const large = SWEEP * shareOf(value) > 180 ? 1 : 0;
  return `M${pointAt(LIMITS.low, RADIUS).join(' ')}A${RADIUS} ${RADIUS} 0 ${large} 1 ${pointAt(value, RADIUS).join(' ')}`;
}

export class TargetDial {
  #panel;
  #drag = null;

  constructor(panel) {
    this.#panel = panel;
  }

  get isActive() {
    // Without the dial, as when the thermostat has just gone offline, no event ends the drag.
    if (this.#drag && !this.#drag.ring.isConnected) this.forget();
    return this.#drag !== null;
  }

  forget() {
    this.#drag = null;
  }

  /** What the dial shows: the temperature under the finger, on its way, or reported. */
  shown(reported) {
    return this.#drag?.value ?? this.#panel.temperatures.shown(TARGET, reported);
  }

  // ---- drawing

  /** ``allowed``: the temperature can be changed now. ``text`` is what stands in the middle. */
  draw({ value, room, profile, allowed, ...text }) {
    const { t, format } = this.#panel;
    const [x, y] = pointAt(value, RADIUS);
    const percent = at => `${(100 * at) / (2 * CENTRE)}%`;
    return h('div.dial', { class: allowed ? profile : 'unknown', key: 'dial' },
      h('div.dialRing', {
        id: 'target-dial',
        role: 'slider',
        tabindex: 0,
        'aria-label': t.general.target,
        'aria-valuemin': LIMITS.low,
        'aria-valuemax': LIMITS.high,
        'aria-valuenow': value,
        'aria-valuetext': `${format.celsius(value)}, ${t.profile[profile]}`,
        'aria-disabled': allowed ? undefined : 'true',
        onkeydown: event => this.#key(event, value, allowed),
        onpointerdown: allowed ? this.#down : undefined,
        onpointermove: this.#move,
        onpointerup: this.#end,
        onpointercancel: this.#end,
        onlostpointercapture: this.#end,
      },
      h('svg', { viewBox: `0 0 ${2 * CENTRE} ${2 * CENTRE}`, 'aria-hidden': 'true' },
        h('path.track', { d: arcTo(LIMITS.high) }),
        value > LIMITS.low && h('path.filled', { d: arcTo(value) }),
        Number.isFinite(room) && h('path.roomMark', { d: `M${pointAt(room, 97).join(' ')}L${pointAt(room, 86).join(' ')}` })),
      allowed && h('i.dialHandle', { class: this.isActive ? 'held' : '', style: `left: ${percent(x)}; top: ${percent(y)};` })),
      h('div.dialText', null, text.content));
  }

  // ---- the keyboard: like the − and + buttons, one command a moment after the last key

  #key(event, value, allowed) {
    const { temperatures, dialStep } = this.#panel;
    if (event.key === 'Escape') {
      if (!this.isActive && !temperatures.isWaiting()) return;
      event.preventDefault();
      this.forget();
      temperatures.takeBack();
      return;
    }
    const step = { ArrowUp: dialStep, ArrowRight: dialStep, ArrowDown: -dialStep, ArrowLeft: -dialStep, PageUp: 1, PageDown: -1 }[event.key];
    if (!step) return;
    event.preventDefault();
    const next = Math.round(Math.min(LIMITS.high, Math.max(LIMITS.low, value + step)) * 10) / 10;
    if (allowed && !this.isActive && next !== value) temperatures.change(TARGET, next);
  }

  // ---- dragging, only from the handle: a finger anywhere else scrolls the page

  #down = event => {
    if (!event.target.closest('.dialHandle') || event.button !== 0 || !this.#panel.commands.isPossible()) return;
    event.preventDefault();
    const before = this.shown(this.#panel.view.control.target);
    const ring = event.currentTarget;
    this.#drag = { ring, id: event.pointerId, before, value: before };
    ring.focus({ preventScroll: true }); // for Escape
    ring.setPointerCapture(event.pointerId);
    this.#panel.render();
  };

  #move = event => {
    const drag = this.#drag;
    if (drag?.id !== event.pointerId) return;
    const value = this.#valueAt(event);
    if (value === drag.value || Math.abs(value - drag.value) > LONGEST_JUMP) return;
    drag.value = value;
    this.#panel.render();
  };

  #end = event => {
    const drag = this.#drag;
    if (drag?.id !== event.pointerId) return;
    this.#drag = null;
    if (event.type === 'pointerup' && drag.value !== drag.before) {
      this.#panel.temperatures.change(TARGET, drag.value);
      this.#panel.temperatures.sendNow();
    }
    this.#panel.render();
  };

  #valueAt({ currentTarget, clientX, clientY }) {
    const box = currentTarget.getBoundingClientRect();
    const angle = Math.atan2(clientY - box.top - box.height / 2, clientX - box.left - box.width / 2) * (180 / Math.PI);
    const turned = (angle - START + 720) % 360;
    const degrees = turned > SWEEP ? (turned < SWEEP + (360 - SWEEP) / 2 ? SWEEP : 0) : turned;
    const step = Math.max(COARSE, this.#panel.dialStep);
    const value = LIMITS.low + ((LIMITS.high - LIMITS.low) * degrees) / SWEEP;
    return Math.min(LIMITS.high, Math.max(LIMITS.low, Math.round(value / step) * step));
  }
}
