/* The unsaved weekly program: the edits, the selected slots and the steps to undo. Nothing here reaches the
   thermostat until save(). */
import { CODES, SLOTS, changeBlock, changes, conflicts, isProgram, plannedNow, range, rebase, removeBlock, splitWeek } from './program-model.js';
import { changeLines } from './program-texts.js';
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
    this.shownDay = null; // in the day editor; today until the user chooses
    this.heldDay = null; // today, but kept after midnight while the user works on it
    this.blockEdit = null; // the open block: { row, start, end } before it was changed and { now } as it is wanted
    this.rangeDays = null; // the shown day until the user chooses
    this.rangeStart = 32;
    this.rangeEnd = 70;
    this.rangeProfile = 'home';
    this.copyDays = new Set(); // chosen by the user, a copy must never overwrite days by surprise
  }

  get day() {
    return this.shownDay ?? this.heldDay ?? plannedNow(this.rows, this.#panel.hass?.config?.time_zone)?.day ?? 0;
  }

  /** At midnight an edit must not move from one day to the next. */
  holdDay(isEditorOpen) {
    this.heldDay = isEditorOpen || this.blockEdit || this.isDirty() ? this.day : null;
  }

  showDay(day) {
    if (day !== this.day) {
      this.blockEdit = null;
      this.rangeDays = null;
      this.copyDays = new Set();
    }
    this.shownDay = day;
  }

  isDirty() {
    return Boolean(this.rows && this.base) && this.rows.join('') !== this.base.join('');
  }

  changes() {
    return this.rows && this.base ? changes(this.base, this.rows) : [];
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
      this.blockEdit = null;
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
    const { shownDay } = this;
    this.reset();
    this.shownDay = shownDay;
    this.follow(this.#panel.view);
    this.store();
    this.#panel.render();
  }

  // ---- selecting

  select(slots) {
    this.chosen = new Set(slots);
    this.#panel.feedback.dropSuccess();
    this.#panel.render();
  }

  selectDays(days) {
    this.select(days.flatMap(slotsOfDay));
  }

  toggleDay(day) {
    this.showDay(day);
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

  /** Without an effect there is no step to undo, the selection stays and ``unchanged`` says so. True when it changed. */
  edit(rows, unchanged, slot = 'program') {
    if (!isProgram(rows) || !this.rows) return false;
    if (rows.join('') === this.rows.join('')) {
      this.#panel.feedback.succeed(unchanged, { slot, tab: this.#panel.tab });
      this.#panel.render();
      return false;
    }
    this.blockEdit = null;
    this.#apply(rows, true);
    return true;
  }

  #apply(rows, isNewStep) {
    if (isNewStep) this.undoSteps.push(this.rows);
    if (this.undoSteps.length > UNDO_STEPS) this.undoSteps.shift();
    this.rows = rows;
    this.chosen = new Set();
    this.block = null;
    this.store();
    this.#panel.feedback.dropSuccess();
    this.#panel.render();
  }

  #withDay(day, row) {
    return this.rows.map((old, i) => (i === day ? row : old));
  }

  // ---- one block of the shown day

  toggleBlock({ start, end, profile }) {
    const isOpen = this.blockEdit?.now.start === start;
    this.blockEdit = isOpen ? null : { row: this.rows[this.day], start, end, now: { start, end, profile } };
    this.#panel.feedback.dropSuccess();
    this.#panel.render();
  }

  /** Always worked out from the day as it was when the block was opened: going back in a list of times brings back
      what was overwritten on the way. All of it is one step to undo. */
  changeBlock(change) {
    const edit = this.blockEdit;
    edit.now = { ...edit.now, ...change };
    const row = changeBlock(edit.row, edit, edit.now);
    const isNewStep = !edit.hasStep;
    edit.hasStep = true;
    this.#apply(this.#withDay(this.day, row), isNewStep);
  }

  removeBlock() {
    const rows = this.#withDay(this.day, removeBlock(this.rows[this.day], this.blockEdit.now));
    if (rows.join('') !== this.rows.join('')) this.edit(rows, '');
    else {
      this.blockEdit = null; // like its neighbour already
      this.#panel.render();
    }
  }

  /** "Add a time range" with its days, times and profile. True when it is done. */
  addRange() {
    const { feedback, t: { program } } = this.#panel;
    const days = this.rangeDays ?? new Set([this.day]);
    const problem = !days.size ? program.noDay : this.rangeStart >= this.rangeEnd ? program.invalidRange : null;
    if (problem) {
      feedback.say('error', problem, { slot: 'range' });
      this.#panel.render();
      return false;
    }
    feedback.dropAt('range');
    const block = { start: this.rangeStart, end: this.rangeEnd };
    const rows = this.rows.map((row, day) => (days.has(day) ? changeBlock(row, block, { ...block, profile: this.rangeProfile }) : row));
    return this.edit(rows, program.nothingPainted, 'range');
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
    this.edit(this.rows.map((row, day) => (this.copyDays.has(day) ? this.rows[this.day] : row)),
      program.nothingCopied, 'copy');
  }

  undo() {
    this.rows = this.undoSteps.pop();
    this.chosen = new Set();
    this.blockEdit = null;
    this.store();
    this.#panel.feedback.dropSuccess();
    this.#panel.render();
  }

  // ---- the device

  /** ``deviceWins``: what the user decided for the slots that were changed on both sides. */
  merge(deviceWins = false) {
    const { view, feedback } = this.#panel;
    if (!view?.editable || !this.rows) return;
    this.rows = rebase(this.base, this.rows, view.rows, deviceWins);
    this.base = [...view.rows];
    this.undoSteps = [];
    this.chosen = new Set();
    this.blockEdit = null;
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
    const { program, common } = panel.t;
    if (!this.canSave()) return;
    const agreed = await panel.dialogs.ask({
      title: program.saveQuestion, lines: [...changeLines(panel, this.changes()), program.saveNote], confirm: common.save,
    });
    if (!agreed || !this.canSave()) return;
    if (panel.temperatures.isWaiting() && (!await panel.temperatures.sendFirst() || !this.canSave())) return;
    const rows = [...this.rows];
    const wanted = rows.join('');
    await panel.commands.run(
      { type: 'cosa_local/program/draft', revision: panel.view.program_revision ?? panel.view.revision, rows },
      {
        operation: 'program', slot: 'program', retry: () => this.save(), okText: program.saved, sameText: program.same, quiet: true,
        wanted: view => view.rows.join('') === wanted,
      },
    );
  }
}

const slotsOfDay = day => range(day * SLOTS, (day + 1) * SLOTS);
const ordered = (a, b) => [Math.min(a, b), Math.max(a, b)];
