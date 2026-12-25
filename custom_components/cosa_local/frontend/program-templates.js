/* Ready-made weekly programs and the user's own, each with a bar for a weekday and for the weekend. */
import { foldable } from './components.js';
import { h } from './dom.js';
import { TEMPLATE_NAMES, isProgram, templateRows } from './program-model.js';
import { dayText, profileBar } from './program-week.js';

export function templates(panel, { editable, folded = false }) {
  const { t, ownTemplates: own } = panel;
  const readyMade = TEMPLATE_NAMES.map(name => ({ id: name, rows: templateRows(name), ...t.templates[name] }));
  const content = [
    h('p.small', null, folded ? t.templates.help : t.templates.previewHelp),
    own.isKnown && ownPart(panel, editable),
    !own.isFormOpen && panel.feedback.at('templates'), // otherwise beside the name
    readyMade.map(template => templateRow(panel, template, editable)),
  ];
  if (folded) return h('section.surface.folded.templates', null, foldable(panel, 'templates', t.templates.heading, content));
  return h('section.surface.stack.templates', null, h('h2', null, t.templates.heading), content);
}

function templateRow(panel, { id, name, description, rows }, editable, extra) {
  const { t } = panel;
  return h('div.template', { key: 'template-' + id },
    h('div.templateHead', null,
      h('div.templateName', null, h('b', null, name), description && h('div.small', null, description)),
      h('div.actions', null, extra, h('button', {
        id: 'template-' + id, 'data-template': id, 'aria-label': `${t.templates.apply}: ${name}`, disabled: !editable,
        onclick: () => void apply(panel, { id, name, rows }),
      }, t.templates.apply))),
    panel.feedback.at('template-' + id),
    dayBar(t, t.program.weekdays, rows[0]),
    dayBar(t, t.program.weekend, rows[5]));
}

const dayBar = (t, caption, row) => h('div.miniBar', { role: 'img', 'aria-label': `${caption}: ${dayText(t, row)}` },
  h('span.small', null, caption), profileBar(row));

/** Only into the draft. Unsaved changes are not replaced without asking. */
async function apply(panel, { id, name, rows }) {
  const { draft, dialogs, t } = panel;
  const replaces = draft.isDirty() && draft.rows.join('') !== rows.join('');
  if (replaces && !await dialogs.ask({
    title: t.templates.applyQuestion(name), lines: [t.templates.applyNote], confirm: t.templates.apply,
  })) return;
  const { admin, busy, view } = panel;
  if (admin && !busy && view?.available && view.editable === true && isProgram(view.rows)) {
    draft.edit(rows, t.program.nothingApplied, 'template-' + id);
  }
}

// ---- the user's own

function ownPart(panel, editable) {
  const { ownTemplates: own, draft, view, t: { templates: text } } = panel;
  const rows = [draft.rows, view?.rows].find(isProgram);
  const editButton = item => h('button.quiet', {
    id: 'own-edit-' + item.id, 'aria-label': `${text.edit}: ${item.name}`, 'aria-expanded': own.form?.id === item.id, disabled: own.isBusy,
    onclick: () => (own.form?.id === item.id ? own.closeForm() : own.openForm(item)),
  }, text.edit);
  return [
    own.list.map(item => [
      templateRow(panel, item, editable, editButton(item)),
      own.form?.id === item.id && nameForm(panel, rows, item),
    ]),
    own.form?.id === null ? nameForm(panel, rows)
      : rows && h('div.actions', null, h('button', { id: 'own-new', disabled: own.isBusy, onclick: () => own.openForm() }, text.saveCurrent)),
  ];
}

function nameForm(panel, rows, item) {
  const { ownTemplates: own, feedback, t: { templates: text, common } } = panel;
  return h('form.ownForm.stack', {
    key: 'own-form',
    onsubmit: event => {
      event.preventDefault();
      void own.saveForm(rows);
    },
  },
  h('label.field', null, text.name, h('input', {
    id: 'own-name', type: 'text', autocomplete: 'off', value: own.form.name,
    oninput: event => own.rename(event.target.value),
  })),
  feedback.at('templates'),
  h('div.actions', null,
    h('button.primary', { id: 'own-save', type: 'submit', disabled: own.isBusy }, item ? text.rename : common.save),
    h('button.quiet', { id: 'own-cancel', type: 'button', onclick: () => own.closeForm() }, common.cancel)),
  item && h('div.actions', null,
    rows && h('button', { id: 'own-overwrite', type: 'button', disabled: own.isBusy, onclick: () => void own.overwrite(item, rows) }, text.overwrite),
    h('button.quiet.danger', { id: 'own-remove', type: 'button', disabled: own.isBusy, onclick: () => void own.remove(item) }, text.remove)));
}
