/* Ready-made weekly programs with a small preview of a weekday and a weekend day. */
import { foldable } from './components.js';
import { h } from './dom.js';
import { glyph } from './icons.js';
import { PROFILES, TEMPLATE_NAMES, blocks, isProgram, templateRows, timeLabel } from './program-model.js';

const ICONS = { office: 'away', remote: 'home', early: 'away', evening: 'sleep' };

export function templates(panel, { editable, folded = false }) {
  const { t } = panel;
  const content = [
    h('div.templateGrid', null, TEMPLATE_NAMES.map(name => templateCard(panel, name, editable))),
    h('div.templateLegend', null, PROFILES.map(profile => h('span.' + profile, null, h('i.dot', null), t.profile[profile]))),
    panel.feedback.at('templates'),
    h('p.templateHelp', null, folded ? t.templates.help : t.templates.previewHelp),
  ];
  if (folded) return foldable(panel, 'templates', t.templates.heading, h('section.surface', null, content));
  return h('section.surface', null, h('h2', null, t.templates.heading), content);
}

function templateCard(panel, name, editable) {
  const { t } = panel;
  const rows = templateRows(name);
  const apply = () => {
    const { admin, busy, view, draft } = panel;
    if (admin && !busy && view?.available && view.editable === true && isProgram(view.rows)) {
      draft.edit(rows, t.program.nothingApplied, 'templates');
    }
  };
  return h('button.template', {
    type: 'button', id: 'template-' + name, 'data-template': name, 'aria-label': t.templates[name].name,
    disabled: !editable, onclick: apply,
  },
  glyph(ICONS[name]),
  h('b', null, t.templates[name].name),
  h('p', null, t.templates[name].description),
  preview(t, t.program.weekdays, rows[0]),
  preview(t, t.program.weekend, rows[5]));
}

function preview(t, caption, row) {
  const parts = blocks(row).map(({ start, end, profile }) => ({
    profile, length: end - start, time: `${timeLabel(start)}–${timeLabel(end)}`, name: t.profile[profile],
  }));
  return [
    h('span.miniLabel', null, caption),
    h('div.miniBar', { role: 'img', 'aria-label': `${caption}: ${parts.map(({ time, name }) => `${time} ${name}`).join(', ')}` },
      parts.map(({ profile, length, time, name }) => h('span.' + profile, {
        style: `flex-grow: ${length};`, title: `${time} · ${name}`,
      }))),
    h('div.miniAxis', null, ['00', '12', '24'].map(hour => h('span', null, hour))),
  ];
}
