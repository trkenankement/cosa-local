/* The unsaved weekly program: the edits, the selected slots and the steps to undo. Nothing here reaches the
   thermostat until save(). */
import { CODES, SLOTS, conflicts, isProgram, range, rebase, splitWeek } from './program-model.js';
import { forget, recall, remember } from './storage.js';

const UNDO_STEPS = 30;

export class ProgramDraft {
  #panel;

  constructor(panel) {
    this.#panel = panel;
    this.reset();
  }

  reset() {
    this.rows = null; // the edited program
    this.base = null; // the device's program it was made from
    this.isRestored = false;
    this.chosen = new Set(); // selected slots, 0 to 671
    this.undoSteps = [];
    this.focusSlot = 0; // the one slot that Tab reaches
    this.block = null; // being selected with Shift and the arrow keys: { from, before }
    this.rangeDays = new Set([0]);
    this.rangeStart = 32;
    this.rangeEnd = 70;
    this.copySource = 0;
    this.copyDays = new Set(); // chosen by the user, a copy must never overwrite days by surprise
  }

  isDirty() {
    return Boolean(this.rows && this.base) && this.rows.join('') !== this.base.join('');
  }

  changedSlots() {
    if (!this.rows || !this.base) return 0;
    const before = this.base.join('');
    return [...this.rows.join('')].filter((code, slot) => code !== before[slot]).length;
  }

  /** The draft follows the device program until something is changed in it, and again once the device has it. */
  follow(view) {
    if (!view?.available || !isProgram(view.rows)) return;
    const device = view.rows.join('');
    const dirty = this.isDirty();
    if (dirty && this.rows.join('') !== device) return;
    if (this.base?.join('') !== device) {
      this.chosen = new Set();
      this.undoSteps = [];
    }
    this.base = [...view.rows];
    this.rows = [...view.rows];
    if (dirty) this.store();
  }

  /** Only a different program on the device needs a comparison; mode, profile and temperatures do not matter. */
  isOutdated(view) {
    return this.isDirty() && isProgram(view?.rows) && view.rows.join('') !== this.base.join('');
  }

  /** The slots where the thermostat has got something else than this draft wants. */
  conflicts(view) {
    return this.isOutdated(view) ? conflicts(this.base, this.rows, view.rows) : [];
  }

  // ---- kept while the user is away

  store() {
    const name = 'draft:' + this.#panel.entry;
    this.isRestored = false;
    if (!this.isDirty()) forget(name);
    else remember(name, { user: this.#panel.hass.user.id, entry: this.#panel.entry, rows: this.rows, base: this.base });
  }

  restore() {
    this.reset();
    const kept = this.#panel.entry && recall('draft:' + this.#panel.entry);
    if (!kept || kept.user !== this.#panel.hass.user.id || !isProgram(kept.rows) || !isProgram(kept.base)) return;
    this.rows = kept.rows;
    this.base = kept.base;
    this.isRestored = true;
  }

  discard() {
    this.reset();
    this.follow(this.#panel.view);
    this.store();
    this.#panel.render();
  }

  // ---- selecting

  select(slots) {
    this.chosen = new Set(slots);
    this.#panel.render();
  }

  selectDays(days) {
    this.select(days.flatMap(slotsOfDay));
  }

  toggleDay(day) {
    const slots = slotsOfDay(day);
    const chosen = new Set(this.chosen);
    const remove = slots.every(slot => chosen.has(slot));
    for (const slot of slots) remove ? chosen.delete(slot) : chosen.add(slot);
    this.select(chosen);
  }

  toggleSlot(slot) {
    const chosen = new Set(this.chosen);
    if (!chosen.delete(slot)) chosen.add(slot);
    this.select(chosen);
  }

  /** Shift and an arrow key: a block from where Shift was first used to ``to``. */
  extendBlock(from, to) {
    this.block ??= { from, before: this.chosen };
    this.selectRectangle(this.block.from, to, this.block.before, false);
  }

  /** The rectangle between two slots is added to (or removed from) the selection ``before``. */
  selectRectangle(from, to, before, remove) {
    const chosen = new Set(before);
    const [firstDay, lastDay] = ordered(Math.floor(from / SLOTS), Math.floor(to / SLOTS));
    const [first, last] = ordered(from % SLOTS, to % SLOTS);
    for (const day of range(firstDay, lastDay + 1)) {
      for (const slot of range(first, last + 1)) remove ? chosen.delete(day * SLOTS + slot) : chosen.add(day * SLOTS + slot);
    }
    this.select(chosen);
  }

  // ---- editing

  /** Without an effect there is no step to undo, the selection stays and ``unchanged`` says so. */
  edit(rows, unchanged, slot = 'program') {
    if (!isProgram(rows) || !this.rows) return;
    if (rows.join('') === this.rows.join('')) {
      this.#panel.feedback.succeed(unchanged, { slot, tab: this.#panel.tab });
      this.#panel.render();
      return;
    }
    this.undoSteps.push(this.rows);
    if (this.undoSteps.length > UNDO_STEPS) this.undoSteps.shift();
    this.rows = rows;
    this.chosen = new Set();
    this.block = null;
    this.store();
    this.#panel.feedback.dropSuccess();
    this.#panel.render();
  }

  paint(profile) {
    if (!this.chosen.size || !this.rows) return;
    const codes = [...this.rows.join('')];
    for (const slot of this.chosen) codes[slot] = CODES[profile];
    this.edit(splitWeek(codes), this.#panel.t.program.nothingPainted);
  }

  copyDay() {
    const { feedback, t: { program } } = this.#panel;
    if (!this.copyDays.size) {
      feedback.say('error', program.noTargetDay, { slot: 'copy' });
      this.#panel.render();
      return;
    }
    feedback.dropAt('copy');
    this.edit(this.rows.map((row, day) => (this.copyDays.has(day) ? this.rows[this.copySource] : row)),
      program.nothingCopied, 'copy');
  }

  undo() {
    this.rows = this.undoSteps.pop();
    this.chosen = new Set();
    this.store();
    this.#panel.render();
  }

  // ---- the device

  /** The program on the device changed meanwhile, in other slots: put the edits on top of the new one. */
  compare() {
    if (window.confirm(this.#panel.t.program.compareQuestion)) this.merge();
  }

  /** ``deviceWins``: what the user decided for the slots that were changed on both sides. */
  merge(deviceWins = false) {
    const { view, feedback } = this.#panel;
    if (!view?.editable || !this.rows) return;
    this.rows = rebase(this.base, this.rows, view.rows, deviceWins);
    this.base = [...view.rows];
    this.undoSteps = [];
    this.chosen = new Set();
    this.store();
    feedback.dropAt('program');
    this.#panel.render();
  }

  canSave() {
    const { busy, admin, view } = this.#panel;
    return !busy && admin && view?.editable === true && this.isDirty() && isProgram(this.rows) && !this.isOutdated(view);
  }

  async save() {
    const panel = this.#panel;
    const { program } = panel.t;
    if (!this.canSave() || !window.confirm(program.saveQuestion(this.changedSlots()))) return;
    if (panel.temperatures.isWaiting() && (!await panel.temperatures.sendFirst() || !this.canSave())) return;
    const rows = [...this.rows];
    const wanted = rows.join('');
    await panel.commands.run(
      { type: 'cosa_local/program/draft', revision: panel.view.program_revision ?? panel.view.revision, rows },
      {
        operation: 'program', slot: 'program', okText: program.saved, sameText: program.same, quiet: true,
        wanted: view => view.rows.join('') === wanted,
      },
    );
  }
}

const slotsOfDay = day => range(day * SLOTS, (day + 1) * SLOTS);
const ordered = (a, b) => [Math.min(a, b), Math.max(a, b)];
