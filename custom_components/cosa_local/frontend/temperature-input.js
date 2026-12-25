/* The − and + buttons of temperatures. The shown value changes at once; ONE write goes out 0.8 s after the last
   press. The revision is taken at the first press, so a change on the device in between makes the write stale. */
import { reportFailure } from './failures.js';

const DELAY = 800;
const RETRY_WHILE_BUSY = 300;

/** A setting is { key, operation, parameters }: the target ('target') or a profile ('profile:home'). */
export const TARGET = { key: 'target', operation: 'manual_target', parameters: {} };
export const profileSetting = profile => ({ key: 'profile:' + profile, operation: 'temperature', parameters: { profile } });

export class TemperatureInput {
  #panel;
  #waiting = null;
  #sending = null;

  constructor(panel) {
    this.#panel = panel;
  }

  isWaiting() {
    return Boolean(this.#waiting && !this.#sending);
  }

  isActive() {
    return Boolean(this.#waiting || this.#sending);
  }

  /** The value on its way to the device, otherwise the one it reported. */
  shown(setting, reported) {
    return this.#find(setting)?.value ?? reported;
  }

  isSending(setting) {
    return this.#find(setting) !== undefined;
  }

  #find({ key }) {
    return [this.#waiting, this.#sending].find(input => input?.entry === this.#panel.entry && input.setting.key === key);
  }

  change(setting, value) {
    const panel = this.#panel;
    if (!panel.commands.isPossible()) return;
    const other = this.#waiting;
    if (other && other.entry !== panel.entry) this.#cancel();
    else if (other && other.setting.key !== setting.key) {
      this.#cancel();
      void this.#send(other);
    }
    this.#waiting ??= { setting, entry: panel.entry, revision: panel.busy ? undefined : panel.view.revision };
    const input = this.#waiting;
    input.value = value;
    this.#sendLater(input, DELAY);
    panel.render();
  }

  #sendLater(input, delay) {
    clearTimeout(input.timer);
    input.timer = setTimeout(() => void this.#send(input), delay);
  }

  #cancel() {
    clearTimeout(this.#waiting?.timer);
    this.#waiting = null;
  }

  async #send(input) {
    const panel = this.#panel;
    if (panel.busy) {
      this.#sendLater(input, RETRY_WHILE_BUSY);
      return false;
    }
    if (this.#waiting === input) this.#waiting = null;
    if (input.entry !== panel.entry || !panel.isConnected || !panel.admin) {
      if (panel.isConnected) panel.render();
      return false;
    }
    this.#sending = input;
    try {
      const { operation, parameters } = input.setting;
      return await panel.commands.control(operation, { ...parameters, value: input.value }, { revision: input.revision });
    } finally {
      if (this.#sending === input) this.#sending = null;
      if (panel.isConnected) panel.render();
    }
  }

  /** The user changed their mind before it was sent. */
  takeBack() {
    this.#cancel();
    this.#panel.render();
  }

  /** Before another command, so the temperature is not lost. False when it failed or the user went elsewhere. */
  async sendFirst() {
    const panel = this.#panel;
    const { entry, epoch, hass: { connection, user } } = panel;
    const input = this.#waiting;
    clearTimeout(input.timer);
    const sent = await this.#send(input);
    return sent && panel.isCurrent(epoch + 1) && panel.entry === entry
      && panel.hass.connection === connection && panel.hass.user.id === user.id;
  }

  /** The page is about to go away: nothing may wait any longer. */
  sendNow() {
    const input = this.#waiting;
    if (!input) return;
    clearTimeout(input.timer);
    void this.#send(input);
  }

  /** The element is already gone: nobody can show the answer. */
  sendUnseen() {
    const input = this.#waiting;
    this.forget();
    if (!input || !this.#panel.admin) return;
    const { operation, parameters } = input.setting;
    this.#panel.hass.callWS({
      type: 'cosa_local/control', entry_id: input.entry, revision: input.revision, operation, ...parameters, value: input.value,
    }).catch(error => reportFailure('the last temperature change', error));
  }

  forget() {
    this.#cancel();
    this.#sending = null;
  }
}
