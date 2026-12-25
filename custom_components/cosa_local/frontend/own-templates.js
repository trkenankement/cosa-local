/* The user's own weekly programs, kept by Home Assistant. Nothing here reaches the thermostat. */
import { reportFailure } from './failures.js';
import { isProgram } from './program-model.js';

const LONGEST_NAME = 40;
const KNOWN_ERRORS = ['invalid', 'limit', 'not_found', 'storage'];

export class OwnTemplates {
  list = []; // [{ id, name, rows }]
  isKnown = false; // read from Home Assistant; false with a backend that has no templates
  isBusy = false;
  form = null; // being named: { id: of the template or null for a new one, name: as typed }
  #panel;
  #readFor = null;

  constructor(panel) {
    this.#panel = panel;
  }

  get isFormOpen() {
    return this.form !== null && (this.form.id === null || this.list.some(item => item.id === this.form.id));
  }

  forget() {
    this.list = [];
    this.isKnown = false;
    this.isBusy = false;
    this.form = null;
    this.#readFor = null;
  }

  /** Once for each visit of a device. */
  async read() {
    const panel = this.#panel;
    if (!panel.entry || !panel.admin || this.#readFor === panel.entry) return;
    this.#readFor = panel.entry;
    await this.#ask('list', {});
  }

  openForm(template) {
    this.form = template ? { id: template.id, name: template.name } : { id: null, name: '' };
    this.#panel.feedback.dropAt('templates');
    this.#panel.render();
  }

  rename(name) {
    this.form.name = name;
    this.#panel.feedback.dropAt('templates');
    this.#panel.render();
  }

  closeForm() {
    this.form = null;
    this.#panel.feedback.dropAt('templates');
    this.#panel.render();
  }

  /** A new template from ``rows``, or a new name for the open one. */
  async saveForm(rows) {
    const { dialogs, t: { templates, common } } = this.#panel;
    const name = this.form.name.trim();
    if (!name || [...name].length > LONGEST_NAME) { // characters as the backend counts them, an emoji is one
      this.#fail('invalid');
      return;
    }
    const renamed = this.list.find(item => item.id === this.form.id);
    const same = this.list.find(item => item.name === name && item !== renamed);
    if (same && renamed) {
      this.#fail('taken');
      return;
    }
    if (same && !await dialogs.ask({ title: templates.replaceQuestion(name), confirm: common.save, danger: true })) return;
    await this.#save({ id: renamed?.id ?? same?.id, name, rows: renamed?.rows ?? rows });
  }

  async overwrite({ id, name }, rows) {
    const { dialogs, t: { templates, common } } = this.#panel;
    if (await dialogs.ask({ title: templates.replaceQuestion(name), confirm: common.save, danger: true })) {
      await this.#save({ id, name, rows });
    }
  }

  async remove({ id, name }) {
    const { dialogs, t: { templates } } = this.#panel;
    if (!await dialogs.ask({ title: templates.removeQuestion(name), confirm: templates.remove, danger: true })) return;
    if (await this.#ask('delete', { template_id: id })) this.#done(templates.removed);
  }

  async #save({ id, name, rows }) {
    if (await this.#ask('save', { name, rows, ...(id ? { template_id: id } : {}) })) this.#done(this.#panel.t.templates.saved);
  }

  #done(text) {
    this.form = null;
    this.#panel.feedback.succeed(text, { slot: 'templates', tab: 'program' });
    this.#panel.render();
  }

  #fail(problem) {
    this.#panel.feedback.say('error', this.#panel.t.templates.problem[problem], { slot: 'templates', tab: 'program' });
    this.#panel.render();
  }

  async #ask(command, parameters) {
    const panel = this.#panel;
    if (this.isBusy) return false;
    const { entry } = panel;
    const { connection, user } = panel.hass;
    const isStillHere = () => panel.isConnected && panel.entry === entry && panel.hass.connection === connection
      && panel.hass.user?.id === user.id && this.#readFor === entry;
    this.isBusy = true;
    panel.render();
    let problem = null;
    try {
      const answer = await panel.read({ type: 'cosa_local/templates/' + command, entry_id: entry, ...parameters });
      if (!isStillHere()) return false;
      this.list = answer.templates.filter(item => typeof item?.name === 'string' && isProgram(item.rows));
      this.isKnown = true;
    } catch (error) {
      if (error?.code !== 'unknown_command') reportFailure('the templates', error);
      if (!isStillHere()) return false;
      problem = KNOWN_ERRORS.includes(error?.code) ? error.code : 'unavailable';
      this.isKnown ||= command === 'list' && error?.code === 'storage'; // say it, instead of hiding the templates
    }
    this.isBusy = false;
    if (problem && this.isKnown) this.#fail(problem);
    panel.render();
    if (problem === 'not_found') void this.#ask('list', {}); // changed elsewhere, also by another user
    return problem === null;
  }
}
