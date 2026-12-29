const $ = id => document.getElementById(id);
const SECTIONS = {
  art: 'Artwork', background: 'Background', light: 'Light', time: 'Time', hands: 'Hands',
  numerals: 'Numerals', widgets: 'Widgets', info: 'Information', ambient: 'Always-on', general: 'Name',
};
// options that do nothing because of another choice stay hidden
const SOFT = ['color', 'strength', 'shade', 'size', 'travel', 'max_tilt', 'rest_tilt', 'on_background', 'invert_x', 'invert_y'];
const VISIBLE = {
  art: (o, c) => o === 'file' || (c.file && (o !== 'tolerance' || c.remove_background)),
  background: (o, c) => o === 'image' ? c.style === 'image' : o === 'color' ? c.style !== 'image'
    : o === 'color2' ? !['solid', 'sunburst', 'image'].includes(c.style) : o !== 'tick_color' || c.ticks !== 'none',
  light: (o, c) => o === 'effect' || (c.effect === 'soft' && (SOFT.includes(o) || o === 'smoothing'))
    || (c.effect === 'holo' && (o.startsWith('holo') || o === 'smoothing')),
  time: (o, c) => o === 'type' || (c.type !== 'hands' && usesColor(o, c)),
  numerals: (o, c) => o === 'show' || (c.show !== 'none' && usesColor(o, c)
    && (!['disc_radius', 'disc_color'].includes(o) || c.disc !== 'none')),
  info: (o, c) => o !== 'steps_text' || c.steps,
  widgets: (o, c) => o === 'names' ? c.style === 'dial' : o === 'icon' ? kinds.kinds[c.kind].icon && !['window', 'moon', 'slot'].includes(c.style)
    : o === 'label' ? !['moon', 'slot'].includes(c.style) : o === 'text_color' ? c.style !== 'moon'
      : o === 'background' ? !['text', 'bar', 'moon'].includes(c.style) : o === 'opacity' ? !['text', 'bar'].includes(c.style)
        : o === 'style' ? kinds.kinds[c.kind].styles.length > 1 : o !== 'kind',
};
function usesColor(o, c) {
  if (o === 'color2') return ['chrome', 'hollow', 'striped', 'stars'].includes(c.finish);
  return o !== 'color' || c.finish !== 'holo';
}
const SAMPLES = { 'hands.style': 'hands', 'background.style': 'background', 'time.font': 'font', 'numerals.font': 'font', 'time.finish': 'finish', 'numerals.finish': 'finish' };

let schema, faces, cfg, section = 'art', changed = false;
let language = 'en', catalog = {};
let kinds, selected = '';  // selected: what is marked on the screen, such as "widgets.0" or "art"
const dial = new Dial($('screen'));
const widgetNumber = () => selected.startsWith('widgets.') ? +selected.split('.')[1] : -1;
const target = () => section === 'widgets' ? cfg.widgets[widgetNumber()] : cfg[section];

const t = text => catalog[text] || text;
const pretty = name => (name[0].toUpperCase() + name.slice(1)).replaceAll('_', ' ');

async function ask(path, body, signal) {
  const options = { headers: { 'X-Wristsmith': '1', 'X-Language': language }, signal };
  if (body !== undefined) Object.assign(options, { method: 'POST', body: body instanceof Blob ? body : JSON.stringify(body) });
  const response = await fetch(path, options).catch(e => {
    throw e.name === 'AbortError' ? e : new Error(t('The editor was closed. Open the program again.'));
  });
  const data = await response.json();
  if (data.error) throw new Error(data.error);
  return data;
}

async function setLanguage(chosen) {
  catalog = await ask(`/api/locale?language=${encodeURIComponent(chosen)}`);
  language = chosen;
  localStorage.setItem('language', chosen);
  document.documentElement.lang = Dial.language = chosen;
  document.querySelectorAll('[data-t]').forEach(e => { e.textContent = t(e.dataset.t); });
  document.querySelectorAll('[data-hint]').forEach(e => { e.placeholder = t(e.dataset.hint); e.setAttribute('aria-label', t(e.dataset.hint)); });
  document.querySelectorAll('[data-label]').forEach(e => e.setAttribute('aria-label', t(e.dataset.label)));
}

// the last choice, else the browser's language, else English
function firstLanguage(languages) {
  const wanted = [localStorage.getItem('language'), ...navigator.languages].filter(Boolean);
  for (const w of wanted) {
    const match = Object.keys(languages).find(l => l === w) || Object.keys(languages).find(l => l.split('-')[0] === w.split('-')[0]);
    if (match) return match;
  }
  return 'en';
}

function say(text, isError = false, where = 'status') {
  $(where).textContent = text;
  $(where).classList.toggle('error', isError);
}

let timer, pending;
function redraw(now = false) {
  clearTimeout(timer);
  timer = setTimeout(async () => {
    pending?.abort();
    pending = new AbortController();
    const mine = pending, sent = JSON.stringify(cfg), places = positions();
    try {
      const data = await ask('/api/draw', new Blob([sent]), mine.signal);
      if (mine !== pending) return;
      await dial.load(data);
      drawn = places;
      say('');
    } catch (e) {
      if (e.name !== 'AbortError') say(e.message, true);
    }
  }, now ? 0 : 160);
}

function change(option, value, rebuild = false) {
  remember(`${section}.${option.name}.${selected}`);
  const item = target();
  if (section === 'widgets' && option.name === 'style') restyle(item, value);
  item[option.name] = value;
  changed = true;
  if (rebuild) buildPanel();
  redraw();
}

function make(tag, attributes = {}, ...children) {
  const e = Object.assign(document.createElement(tag), attributes);
  e.append(...children);
  return e;
}

function field(o) {
  const value = target()[o.name], id = `c-${o.name}`, label = t(pretty(o.name));
  const head = make('div', { className: 'head' }, make('label', { htmlFor: id, textContent: label }));
  const box = make('div', { className: 'field' }, head);
  const sample = SAMPLES[`${section}.${o.name}`];

  if (o.type === 'number' || o.type === 'integer') {
    const step = o.type === 'integer' ? 1 : 0.01;
    const slider = make('input', { type: 'range', id, min: o.low, max: o.high, step, value });
    const number = make('input', { type: 'number', min: o.low, max: o.high, step, value });
    number.setAttribute('aria-label', label);
    slider.oninput = () => { number.value = slider.value; change(o, +slider.value); };
    number.onchange = () => {
      const v = clamp(+number.value || 0, o.low, o.high);
      number.value = slider.value = v;
      change(o, v);
    };
    head.append(number);
    box.append(slider);
  } else if (o.type === 'switch') {
    const tick = make('input', { type: 'checkbox', id, checked: value });
    tick.onchange = () => change(o, tick.checked, true);
    head.append(tick);
  } else if (o.type === 'color') {
    const color = make('input', { type: 'color', id, value });
    color.oninput = () => change(o, color.value);
    head.append(color);
  } else if (sample) {
    const grid = make('div', { className: `swatches ${sample}` });
    for (const c of o.choices) {
      const button = make('button', { type: 'button' });
      button.dataset.value = c;
      if (c !== 'image') button.append(make('img', { src: `/sample/${sample}/${c}`, alt: '' }));
      button.append(t(pretty(c)));
      button.setAttribute('aria-pressed', c === value);
      button.onclick = () => change(o, c, true);
      grid.append(button);
    }
    box.append(grid);
  } else if (o.type === 'choice') {
    const list = make('select', { id }, ...choices(o).map(c => new Option(t(pretty(c)), c, false, c === value)));
    list.onchange = () => change(o, list.value, true);
    box.append(list);
  } else if (o.type === 'file') {
    const input = make('input', { type: 'file', id, accept: '.png,.webp,.jpg,.jpeg', hidden: true });
    const choose = make('button', { type: 'button', textContent: t('Choose…'), onclick: () => input.click() });
    const remove = make('button', { type: 'button', textContent: t('Remove'), hidden: !value, onclick: () => change(o, '', true) });
    input.onchange = async () => {
      const f = input.files[0];
      if (!f) return;
      try {
        change(o, (await ask('/api/art?name=' + encodeURIComponent(f.name), f)).file, true);
      } catch (e) { say(e.message, true); }
    };
    box.append(make('div', { className: 'file' }, make('span', { textContent: value.split(/[\\/]/).pop() || t('No picture') }), remove, choose, input));
  } else if (o.type === 'positions') {
    const text = make('input', { type: 'text', id, value: Object.entries(value).map(([h, p]) => `${h}: ${p.join(',')}`).join('; '), placeholder: '6: 240,373; 3: 443,236' });
    text.onchange = () => {
      const found = [...text.value.matchAll(/(\d+)\s*:\s*(-?\d+)\s*,\s*(-?\d+)/g)];
      change(o, Object.fromEntries(found.map(a => [a[1], [+a[2], +a[3]]])));
    };
    box.append(text);
  } else {
    const text = make('input', { type: 'text', id, value });
    text.oninput = () => change(o, text.value);
    box.append(text);
  }
  box.append(make('p', { textContent: t(o.type === 'positions' ? 'Moves single numerals. Write hour: x,y and separate them with semicolons.' : o.help) }));
  return box;
}

// spares people from changing a part that is not on screen and thinking the editor is stuck
function note() {
  if (section !== 'hands' || cfg.time.type !== 'digital') return [];
  const use = make('button', { type: 'button', textContent: t('Use hands'), onclick: () => { remember('time.type'); cfg.time.type = 'hands'; changed = true; buildPanel(); redraw(); } });
  return [make('div', { className: 'note' }, make('p', { textContent: t('This watch face is digital, so the hands are not shown.') }), use)];
}

const choices = o => section === 'widgets' && o.name === 'style' ? kinds.kinds[target().kind].styles : o.choices;

// what still had the usual value of the old style takes the usual value of the new one
function restyle(item, style) {
  const all = kinds.kinds[item.kind].defaults;
  for (const [name, value] of Object.entries(all[style])) if (!['kind', 'style', 'x', 'y'].includes(name) && item[name] === all[item.style][name]) item[name] = value;
}

function widgetPanel() {
  const parts = [], number = widgetNumber(), chosen = cfg.widgets[number];
  if (cfg.widgets.length) {
    parts.push(make('div', { className: 'placed' }, ...cfg.widgets.map((w, i) => {
      const b = make('button', { type: 'button', textContent: t(pretty(w.kind)), onclick: () => choose(`widgets.${i}`) });
      b.setAttribute('aria-pressed', i === number);
      return b;
    })));
  }
  if (chosen) {
    parts.push(make('div', { className: 'chosen' },
      make('div', { className: 'row' }, make('button', { type: 'button', textContent: t('Add another'), onclick: () => choose('') }),
        make('button', { type: 'button', textContent: t('Remove'), onclick: () => removeWidget(number) }),
        make('button', { type: 'button', textContent: t('Duplicate'), onclick: () => addWidget({ ...chosen, x: Math.min(460, chosen.x + 24), y: Math.min(460, chosen.y + 24) }) })),
      ...kinds.options.filter(o => VISIBLE.widgets(o.name, chosen)).map(field)));
  }
  parts.push(make('p', { textContent: t('Drag one to the screen, or click to add it.') }), make('h3', { textContent: t('Ready-made sets') }),
    make('div', { className: 'sets' }, ...Object.entries(kinds.sets).map(([name, items]) =>
      make('button', { type: 'button', textContent: t(pretty(name)), onclick: () => addSet(items) }))));
  for (const [title, names] of Object.entries(kinds.groups)) {
    parts.push(make('h3', { textContent: t(title) }), make('div', { className: 'swatches widget' }, ...names.map(name => {
      const b = make('button', { type: 'button' }, make('img', { src: `/sample/widget/${name}`, alt: '', draggable: false }), t(pretty(name)));
      b.dataset.kind = name;
      dragFromPanel(b, name);
      return b;
    })));
  }
  return parts;
}

function buildPanel() {
  const scroll = $('panel').scrollTop, focused = document.activeElement?.id;
  const visible = VISIBLE[section] || (() => true);
  $('panel').replaceChildren(make('h2', { textContent: t(SECTIONS[section]) }), ...note(),
    ...(section === 'widgets' ? widgetPanel() : schema[section].filter(o => visible(o.name, cfg[section])).map(field)));
  $('panel').scrollTop = scroll;
  if (focused) $(focused)?.focus({ preventScroll: true });
}

function buildSections() {
  $('sections').replaceChildren(...Object.entries(SECTIONS).map(([key, name]) => {
    const b = make('button', { textContent: t(name), onclick: () => { section = key; selected = ''; buildSections(); buildPanel(); $('panel').scrollTop = 0; } });
    b.dataset.section = key;
    b.setAttribute('aria-current', key === section);
    return b;
  }));
}

function buildFaces(chosen = '') {
  $('face').replaceChildren(new Option(t('Blank watch face'), ''));
  for (const [group, title] of [['mine', 'Your watch faces'], ['examples', 'Examples']]) {
    const items = faces.filter(f => f.group === group);
    if (items.length) $('face').append(make('optgroup', { label: t(title) }, ...items.map(f => new Option(f.name, f.file))));
  }
  $('face').value = chosen;
}

function buildVariants(face, chosen) {
  $('variant').replaceChildren(...(face?.variants || []).map(v => new Option(t(pretty(v)), v)));
  $('variant').hidden = !face?.variants.length;
  if (chosen) $('variant').value = chosen;
}

let opened = { face: '', variant: '' }, defaults;
async function open(newFace) {
  if (changed && !confirm(t('You have unsaved changes. Open another one anyway?'))) {
    $('face').value = opened.face;
    $('variant').value = opened.variant;
    return;
  }
  const face = faces.find(f => f.file === $('face').value);
  if (newFace) buildVariants(face);
  try {
    cfg = face ? await ask(`/api/open?file=${encodeURIComponent(face.file)}&variant=${encodeURIComponent($('variant').value)}`) : structuredClone(defaults);
    opened = { face: $('face').value, variant: $('variant').value };
    changed = false;
    selected = '';
    forget();
    buildPanel();
    redraw(true);
  } catch (e) { say(e.message, true); }
}

async function busy(progress, task, where = 'status') {
  const buttons = [...document.querySelectorAll('header button, dialog button:not(.close)')];
  buttons.forEach(b => { b.disabled = true; });
  say(t(progress), false, where);
  try { say((await task()).message, false, where); } catch (e) { say(e.message, true, where); }
  buttons.forEach(b => { b.disabled = false; });
}

$('face').onchange = () => open(true);
$('variant').onchange = () => open(false);
$('language').onchange = async () => {
  try {
    await setLanguage($('language').value);
    buildFaces(opened.face);
    buildVariants(faces.find(f => f.file === opened.face), opened.variant);
    buildSections();
    buildPanel();
    say('');
  } catch (e) { say(e.message, true); }
};
$('save').onclick = () => busy('Saving…', async () => {
  const r = await ask('/api/save', cfg);
  faces = r.faces;
  changed = false;
  buildFaces(opened.face);
  return r;
});
$('apk').onclick = () => busy('Building the APK…', () => ask('/api/apk', cfg));
$('wear').onclick = () => { say('', false, 'notice'); $('connection').showModal(); };
$('pair').onclick = () => busy('Pairing…', () => ask('/api/pair', { address: $('pair-address').value.trim(), code: $('pair-code').value.trim() }), 'notice');
$('connect').onclick = () => busy('Connecting…', () => ask('/api/connect', { address: $('connect-address').value.trim() }), 'notice');
$('install').onclick = () => busy('Building and installing…', () => ask('/api/install', cfg), 'notice');
addEventListener('beforeunload', e => { if (changed) e.preventDefault(); });

async function start() {
  const initial = await ask('/api/start');
  ({ schema, faces, defaults, widgets: kinds } = initial);
  $('language').replaceChildren(...Object.entries(initial.languages).map(([code, name]) => new Option(name, code)));
  await setLanguage($('language').value = firstLanguage(initial.languages));
  cfg = structuredClone(defaults);
  buildFaces();
  buildSections();
  const first = faces.find(f => f.group === 'examples');
  if (first) { $('face').value = first.file; await open(true); } else { buildPanel(); redraw(true); }
}

function frame(time) {
  wrist.move(time || 0);
  const now = new Date();
  if ($('frozen').checked) now.setHours(10, 8, 32, 0);
  dial.draw(now, $('ambient').checked);
  drawMarks();
  requestAnimationFrame(frame);
}

// drag.js is loaded after this file
addEventListener('DOMContentLoaded', () => { start().catch(e => say(e.message, true)); frame(); });
