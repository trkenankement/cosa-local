/* Draws the panel. A drawing is a tree of plain objects made with h(); patch() compares it with the previous one
   and changes only what differs. Elements stay the same between drawings, so focus, scroll position, open lists and
   half-typed input survive the redraw after every poll. */
const SVG = 'http://www.w3.org/2000/svg';
const PROPERTIES = new Set(['value', 'hass', 'narrow']);

/** h('div.card', { id: 'x', onclick }, 'text', h('b', null, 'child')). Children may be nested lists; empty ones are skipped. */
export function h(type, props, ...children) {
  const [tag, ...classes] = type.split('.');
  const { key, class: more, ...rest } = props ?? {};
  if (more) classes.push(more);
  if (classes.length) rest.class = classes.join(' ');
  return { type, tag, key: key ?? rest.id, props: rest, children: toNodes(children) };
}

function toNodes(children) {
  return children.flat(Infinity)
    .filter(child => child !== null && child !== undefined && child !== false && child !== '')
    .map(child => (typeof child === 'object' ? child : { type: '#text', text: String(child) }));
}

/** Changes the children of ``parent`` from the drawing ``before`` to the drawing ``after``. */
export function patch(parent, before, after) {
  const reuse = matchOld(before, after);
  const kept = new Set(reuse);
  for (const old of before) if (!kept.has(old)) old.node.remove();
  let position = parent.firstChild;
  after.forEach((next, i) => {
    if (reuse[i]) update(reuse[i], next);
    else create(next, parent.namespaceURI === SVG);
    // Moving an element would drop its focus, so only what is new or out of order is inserted.
    if (next.node === position) position = position.nextSibling;
    else parent.insertBefore(next.node, position);
  });
}

// The old drawing of each new child: by key (or id), otherwise the next one of the same type.
function matchOld(before, after) {
  const keyed = new Map(before.filter(old => old.key !== undefined).map(old => [old.key, old]));
  const others = before.filter(old => old.key === undefined);
  return after.map(next => {
    if (next.key !== undefined) {
      const old = keyed.get(next.key);
      keyed.delete(next.key);
      return old?.tag === next.tag ? old : undefined;
    }
    const index = others.findIndex(old => old.type === next.type);
    return index < 0 ? undefined : others.splice(index, 1)[0];
  });
}

function create(vnode, insideSvg) {
  if (vnode.type === '#text') {
    vnode.node = document.createTextNode(vnode.text);
    return;
  }
  const node = insideSvg || vnode.tag === 'svg'
    ? document.createElementNS(SVG, vnode.tag) : document.createElement(vnode.tag);
  vnode.node = node;
  patch(node, [], vnode.children);
  for (const [name, value] of Object.entries(vnode.props)) setProp(node, name, value);
}

function update(old, next) {
  if (old === next) return;
  const node = next.node = old.node;
  if (next.type === '#text') {
    if (old.text !== next.text) node.data = next.text;
    return;
  }
  patch(node, old.children, next.children);
  for (const name of Object.keys(old.props)) if (!(name in next.props)) setProp(node, name, undefined);
  for (const [name, value] of Object.entries(next.props)) {
    // A list can show something else than drawn: the user chose it, but the choice was not accepted.
    if (old.props[name] !== value || (node.tagName === 'SELECT' && name === 'value')) setProp(node, name, value);
  }
}

function setProp(node, name, value) {
  if (name.startsWith('on')) node[name] = value ?? null;
  else if (PROPERTIES.has(name)) {
    if (node[name] !== value) node[name] = value;
  } else if (value === undefined || value === null || (value === false && !/^(aria|data)-/.test(name))) {
    node.removeAttribute(name);
  } else node.setAttribute(name, value === true && !/^(aria|data)-/.test(name) ? '' : String(value));
}

/** Draws a part again only when one of its ``inputs`` changed; otherwise the previous drawing is used. */
export class Cache {
  #parts = new Map();

  get(name, inputs, draw) {
    const old = this.#parts.get(name);
    if (old && old.inputs.length === inputs.length && old.inputs.every((value, i) => value === inputs[i])) return old.part;
    const part = draw();
    this.#parts.set(name, { inputs, part });
    return part;
  }

  clear() {
    this.#parts.clear();
  }
}

/** Remembers the control in use. The browser takes the focus from a control while it is disabled (a command is running). */
export class FocusKeeper {
  #root;
  #rest;
  #last = null;
  #drawing = false;

  /** ``rest`` focuses the place for the keyboard when the control in use is gone. */
  constructor(root, rest) {
    this.#root = root;
    this.#rest = rest;
    root.addEventListener('focusin', event => { this.#last = event.target; });
    root.addEventListener('focusout', event => {
      const left = !event.target.disabled && !(event.relatedTarget && root.contains(event.relatedTarget));
      if (!this.#drawing && left) this.#last = null;
    });
  }

  /** Runs ``draw`` and puts the focus back where it was, unless the user is somewhere else by now. */
  around(draw) {
    if (this.#root.activeElement) this.#last = this.#root.activeElement;
    this.#drawing = true;
    try { draw(); } finally { this.#drawing = false; }
    const last = this.#last;
    const elsewhere = document.activeElement && document.activeElement !== document.body;
    if (!last || elsewhere) return;
    const control = last.isConnected ? last : last.id && this.#root.getElementById(last.id);
    if (!control) this.#rest();
    else if (!control.disabled) control.focus({ preventScroll: true });
  }
}
