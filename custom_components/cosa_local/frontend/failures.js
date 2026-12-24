/* Why something asked of Home Assistant failed. The user gets a sentence, the browser's console the technical side,
   both without ids, names or the text of the error. */
const CONNECTION_LOST = 3; // error number of Home Assistant's own connection

export class InvalidAnswer extends Error {}
export class ReadTimeout extends Error {}

/** One of the keys of the texts in ``shell.failure``. */
export function reasonOf(error) {
  if (error === CONNECTION_LOST || error?.code === CONNECTION_LOST || error?.error?.code === CONNECTION_LOST) return 'lost';
  if (error instanceof ReadTimeout) return 'timeout';
  if (error instanceof InvalidAnswer) return 'invalid';
  return error?.code === 'not_found' ? 'notLoaded' : 'unavailable';
}

const isPlainCode = code => typeof code === 'number' || /^[a-z_]{1,40}$/.test(code ?? '');

/** ``what`` is a short English phrase such as "reading the device". Returns the reason. */
export function reportFailure(what, error) {
  const reason = reasonOf(error);
  const code = error?.error?.code ?? error?.code ?? error;
  const detail = isPlainCode(code) ? code : error?.name ?? typeof error;
  console.warn(`Cosa Local: ${what} failed (${reason}, ${detail})`);
  return reason;
}
