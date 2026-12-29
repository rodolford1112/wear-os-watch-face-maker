// Everything that is moved by hand: on the screen, from the panel and from the computer's folders.
const screenCanvas = $('screen');
const HANDLE = 9;  // radius of the corner that resizes
let drawn = {};  // where each part was when the server last drew it
let grabbed = null, hovered = '', guides = [];

function place(id) {
  const [part, key] = id.split('.');
  if (LISTS.includes(part)) return cfg[part][key] && [cfg[part][key].x, cfg[part][key].y];
  if (part === 'numerals') return cfg.numerals.positions[key] || dial.d?.boxes[id]?.slice(0, 2);
  return [cfg[part].x, cfg[part].y];
}

function limits(id) {
  const [part] = id.split('.');
  if (LISTS.includes(part) || part === 'numerals') return [0, SCREEN];
  const o = schema[part].find(o => o.name === 'x');
  return [o.low, o.high];
}

function put(id, x, y) {
  const [part, key] = id.split('.'), [low, high] = limits(id);
  x = Math.round(clamp(x, low, high));
  y = Math.round(clamp(y, low, high));
  if (part === 'numerals') cfg.numerals.positions[key] = [x, y];
  else Object.assign(LISTS.includes(part) ? cfg[part][key] : cfg[part], { x, y });
}

function sizeOwner(id) {
  const [part, key] = id.split('.');
  return part === 'widgets' || part === 'layers' ? cfg[part][key] : ['art', 'time'].includes(id) ? cfg[id] : null;
}

// these are painted into the picture, so only the server can show them in their new place
const isPainted = id => id === 'art' || id.startsWith('numerals.') || (id.startsWith('layers.') && !floats(cfg.layers[id.split('.')[1]]));

function positions() {
  const all = { counts: LISTS.map(l => cfg[l].length), sizes: {} };
  for (const id of ['art', 'time', 'info', ...LISTS.flatMap(l => cfg[l].map((_, i) => `${l}.${i}`)), ...Object.keys(cfg.numerals.positions).map(h => `numerals.${h}`)]) {
    all[id] = place(id);
    all.sizes[id] = sizeOwner(id)?.size;
  }
  return structuredClone(all);
}

function moved(id) {
  const now = place(id), before = drawn[id] || (id.startsWith('numerals.') && dial.d?.boxes[id]);
  const list = LISTS.indexOf(id.split('.')[0]);
  if (!now || !before || (list >= 0 && drawn.counts?.[list] !== cfg[LISTS[list]].length)) return [0, 0];
  return [now[0] - before[0], now[1] - before[1]];
}
dial.offset = moved;

// how much bigger a part is now than when it was drawn
function grown(id) {
  const list = LISTS.indexOf(id.split('.')[0]), before = drawn.sizes?.[id], now = place(id) && sizeOwner(id)?.size;
  return !now || !before || (list >= 0 && drawn.counts[list] !== cfg[LISTS[list]].length) ? 1 : now / before;
}
dial.zoom = grown;

function box(id) {
  const b = dial.d?.boxes[id];
  if (!b || !place(id)) return null;
  const [dx, dy] = moved(id), zoom = grown(id);
  return { x: b[0] + dx, y: b[1] + dy, w: b[2] * zoom, h: b[3] * zoom };
}

const corner = b => [clamp(b.x + b.w / 2, HANDLE, SCREEN - HANDLE), clamp(b.y + b.h / 2, HANDLE, SCREEN - HANDLE)];

function under(x, y) {
  const order = ['widgets', 'time', 'info', 'numerals', 'layers', 'art', 'effects'];
  // what is already chosen wins over the big parts, so a glow behind the artwork can be moved too
  const rank = id => id === selected ? 3.5 : order.indexOf(id.split('.')[0]);
  return Object.keys(dial.d?.boxes || {}).filter(id => {
    const b = box(id), room = rank(id) > 3 ? 0 : 5;
    return b && Math.abs(x - b.x) <= b.w / 2 + room && Math.abs(y - b.y) <= b.h / 2 + room;
  }).sort((a, b) => rank(a) - rank(b) || (+b.split('.')[1] || 0) - (+a.split('.')[1] || 0))[0] || '';
}

function point(e) {
  const r = screenCanvas.getBoundingClientRect();
  return [(e.clientX - r.left) * SCREEN / r.width, (e.clientY - r.top) * SCREEN / r.height];
}

function onCorner(x, y) {
  const b = selected && sizeOwner(selected) && box(selected);
  return b && Math.hypot(x - corner(b)[0], y - corner(b)[1]) < HANDLE * 1.8;
}

// lines up with the middle of the screen and with the other parts
function snap(id, x, y) {
  guides = [];
  const shift = id === 'art' ? HALF : 0, others = Object.keys(dial.d.boxes).filter(o => o !== id && o !== 'art' && !o.startsWith('effects.')).map(box).filter(Boolean);
  const near = (v, options) => options.find(o => Math.abs(o - v) < 5);
  const nx = near(x + shift, [HALF, ...others.map(b => b.x)]), ny = near(y + shift, [HALF, ...others.map(b => b.y)]);
  if (nx !== undefined) { x = nx - shift; guides.push(['x', nx]); }
  if (ny !== undefined) { y = ny - shift; guides.push(['y', ny]); }
  return [x, y];
}

function choose(id) {
  selected = id;
  if (id) section = id.split('.')[0];
  buildSections();
  buildPanel();
  if (LISTS.includes(section)) $('panel').scrollTop = 0;
}

screenCanvas.addEventListener('pointerdown', e => {
  if (e.button || !dial.d) return;
  const [x, y] = point(e), resize = onCorner(x, y), id = resize ? selected : under(x, y);
  screenCanvas.focus({ preventScroll: true });
  if (id !== selected) choose(id);
  if (!id) return;
  screenCanvas.setPointerCapture(e.pointerId);
  const b = box(id);
  grabbed = { id, resize, x, y, start: [...place(id)], size: sizeOwner(id)?.size, reach: Math.hypot(x - b.x, y - b.y), moving: false };
});

screenCanvas.addEventListener('pointermove', e => {
  if (!dial.d) return;
  const [x, y] = point(e);
  if (!grabbed) {
    hovered = under(x, y);
    screenCanvas.style.cursor = onCorner(x, y) ? 'nwse-resize' : hovered ? 'grab' : '';
    return;
  }
  const g = grabbed;
  if (!g.moving && Math.hypot(x - g.x, y - g.y) < 3) return;
  if (!g.moving) { remember(`drag ${performance.now()}`); g.moving = changed = true; }
  screenCanvas.style.cursor = g.resize ? 'nwse-resize' : 'grabbing';
  if (g.resize) {
    const b = box(g.id), part = g.id.split('.')[0], o = (part === 'widgets' ? kinds.options : schema[part]).find(o => o.name === 'size');
    sizeOwner(g.id).size = Math.round(clamp(g.size * Math.hypot(x - b.x, y - b.y) / Math.max(12, g.reach), o.low, o.high));
    redraw();
  } else {
    const free = [g.start[0] + x - g.x, g.start[1] + y - g.y];
    guides = [];
    put(g.id, ...(e.altKey ? free : snap(g.id, ...free)));
    if (isPainted(g.id)) redraw();
  }
  follow(g.id);
});

// the numbers in the panel go along with the hand
function follow(id) {
  if (id.startsWith('numerals.')) return;
  const [x, y] = place(id);
  for (const [name, value] of Object.entries({ x, y, size: sizeOwner(id)?.size })) {
    const slider = $(`c-${name}`);
    if (slider && value !== undefined) slider.value = slider.closest('.field').querySelector('input[type=number]').value = value;
  }
}

function release() {
  if (grabbed?.moving) { buildPanel(); redraw(true); }
  grabbed = null;
  guides = [];
  screenCanvas.style.cursor = '';
}
screenCanvas.addEventListener('pointerup', release);
screenCanvas.addEventListener('pointercancel', release);
screenCanvas.addEventListener('pointerleave', () => { hovered = ''; });

function drawMarks() {
  const { x } = dial;
  const outline = (id, strong) => {
    const b = box(id);
    if (!b) return;
    x.strokeStyle = strong ? '#ffc861' : '#ffffff90';
    x.lineWidth = strong ? 2 : 1.5;
    x.setLineDash(strong ? [] : [5, 4]);
    x.beginPath();
    x.roundRect(b.x - b.w / 2 - 3, b.y - b.h / 2 - 3, b.w + 6, b.h + 6, 6);
    x.stroke();
    x.setLineDash([]);
    if (strong && sizeOwner(id)) {
      x.beginPath();
      x.arc(...corner(b), HANDLE, 0, 7);
      x.fillStyle = '#ffc861';
      x.fill();
      x.strokeStyle = '#1c1608';
      x.stroke();
    }
  };
  x.save();
  x.strokeStyle = '#63d2ff';
  x.lineWidth = 1;
  for (const [axis, v] of guides) {
    x.beginPath();
    x.moveTo(axis === 'x' ? v : 0, axis === 'x' ? 0 : v);
    x.lineTo(axis === 'x' ? v : SCREEN, axis === 'x' ? SCREEN : v);
    x.stroke();
  }
  if (hovered && hovered !== selected && !grabbed) outline(hovered, false);
  if (selected) outline(selected, true);
  x.restore();
}

// ---- adding and removing ----

function fits(list, extra) {
  const most = { layers: layerInfo, effects: effectKinds, widgets: kinds }[list].limit;
  if (cfg[list].length + extra <= most) return true;
  say(t('There is no room for more. Remove one first.'), true);
  return false;
}

function addItem(list, item) {
  if (!fits(list, 1)) return;
  remember(`add ${performance.now()}`);
  cfg[list].push(structuredClone(item));
  changed = true;
  choose(`${list}.${cfg[list].length - 1}`);
  redraw(true);
}

async function addPictures(files) {
  if (!fits('layers', files.length)) return;
  try {
    for (const file of files) {
      const answer = await ask('/api/art?name=' + encodeURIComponent(file.name), file);
      // the first one is the scenery and the others stand in front of it
      const first = !cfg.layers.length && !cfg.art.file && files.length > 1;
      addItem('layers', { ...layerInfo.defaults, file: answer.file, ...(first ? { size: 540, depth: -14, shadow: 0 } : { depth: 14 + 6 * cfg.layers.length }) });
    }
  } catch (e) { say(e.message, true); }
}

function floatArtwork() {
  if (!fits('layers', 1)) return;
  remember(`add ${performance.now()}`);
  const { art } = cfg, same = ['file', 'size', 'crop', 'remove_background', 'tolerance', 'brightness', 'contrast', 'saturation', 'shadow'];
  cfg.layers.push({ ...layerInfo.defaults, ...Object.fromEntries(same.map(name => [name, art[name]])), x: HALF + art.x, y: HALF + art.y, depth: 20 });
  Object.assign(art, { file: '', x: 0, y: 0 });
  changed = true;
  choose(`layers.${cfg.layers.length - 1}`);
  redraw(true);
}

function reorder(list, number, step) {
  remember(`order ${performance.now()}`);
  const [item] = cfg[list].splice(number, 1);
  cfg[list].splice(number + step, 0, item);
  changed = true;
  drawn = {};  // the numbers changed owner; wait for the next drawing
  epoch++;
  choose(`${list}.${number + step}`);
  redraw(true);
}

function addKind(list, name, at) {
  if (list === 'effects') {
    const item = { ...effectKinds.kinds[name].defaults };
    if (at && effectKinds.kinds[name].uses.includes('x')) [item.x, item.y] = at.map(Math.round);
    return addItem(list, item);
  }
  const free = [[240, 120], [128, 240], [352, 240], [240, 352], [160, 150], [320, 150], [160, 330], [320, 330], [240, 240]];
  const [x, y] = at || free.find(p => !cfg.widgets.some(w => Math.hypot(w.x - p[0], w.y - p[1]) < 50)) || [240, 240];
  const kind = kinds.kinds[name];
  addItem('widgets', { ...kind.defaults[kind.styles[0]], x: Math.round(x), y: Math.round(y) });
}

function addSet(list, items) {
  if (!fits(list, items.length)) return;
  remember(`add ${performance.now()}`);
  cfg[list].push(...structuredClone(items));
  if (list === 'widgets') cfg.info.date = cfg.info.battery = cfg.info.steps = false;  // the set takes its place
  changed = true;
  choose('');
  redraw(true);
}

function removeItem(list, number) {
  remember(`remove ${performance.now()}`);
  cfg[list].splice(number, 1);
  epoch++;
  if (dial.d && list === 'widgets') {  // disappears at once, before the server answers
    dial.d.widgets.splice(number, 1);
    delete dial.d.boxes[`widgets.${number}`];
    for (let i = number; i < cfg.widgets.length; i++) { dial.d.boxes[`widgets.${i}`] = dial.d.boxes[`widgets.${i + 1}`]; drawn[`widgets.${i}`] = drawn[`widgets.${i + 1}`]; }
    delete dial.d.boxes[`widgets.${cfg.widgets.length}`];
    if (drawn.counts) drawn.counts[LISTS.indexOf('widgets')]--;
  }
  hovered = '';
  changed = true;
  choose('');
  redraw(true);
}

function dragFromPanel(button, add) {
  let start = null, ghost = null;
  const stop = () => { ghost?.remove(); start = ghost = null; };
  button.addEventListener('pointerdown', e => {
    if (e.button) return;
    start = [e.clientX, e.clientY];
    button.setPointerCapture(e.pointerId);  // at once: a quick move leaves the button before the next event
  });
  button.addEventListener('pointermove', e => {
    if (!start) return;
    if (!ghost && Math.hypot(e.clientX - start[0], e.clientY - start[1]) > 5) {
      ghost = make('img', { src: button.querySelector('img').src, className: 'ghost', alt: '' });
      document.body.append(ghost);
    }
    if (ghost) Object.assign(ghost.style, { left: `${e.clientX}px`, top: `${e.clientY}px` });
  });
  button.addEventListener('pointerup', e => {
    if (!start) return;
    const dragged = !!ghost, [x, y] = point(e);
    stop();
    button.dataset.dragged = dragged ? '1' : '';
    if (dragged && Math.hypot(x - HALF, y - HALF) <= HALF) add([x, y]);
  });
  button.addEventListener('pointercancel', stop);
  button.onclick = () => {
    if (!button.dataset.dragged) add();
    button.dataset.dragged = '';
  };
}

// ---- pictures dropped from a folder ----

const holdsFile = e => [...(e.dataTransfer?.types || [])].includes('Files');
addEventListener('dragover', e => { if (holdsFile(e)) { e.preventDefault(); document.querySelector('main').classList.add('dropping'); } });
addEventListener('dragleave', e => { if (!e.relatedTarget) document.querySelector('main').classList.remove('dropping'); });
addEventListener('drop', async e => {
  if (!holdsFile(e)) return;
  e.preventDefault();
  document.querySelector('main').classList.remove('dropping');
  const files = [...e.dataTransfer.files], [file] = files;
  if (!file) return;
  if (section === 'layers' || files.length > 1) return addPictures(files);
  try {
    const answer = await ask('/api/art?name=' + encodeURIComponent(file.name), file);
    remember(`art ${performance.now()}`);
    cfg.art.file = answer.file;
    changed = true;
    choose('art');
    redraw(true);
  } catch (error) { say(error.message, true); }
});

// ---- undo ----

const past = [], future = [];
let lastKey = '', lastTime = 0;

// call it before changing cfg; quick changes to the same option count as one
function remember(key) {
  const now = performance.now();
  if (key !== lastKey || now - lastTime > 900) {
    past.push(JSON.stringify(cfg));
    if (past.length > 100) past.shift();
    future.length = 0;
  }
  lastKey = key;
  lastTime = now;
  historyButtons();
}

function forget() {
  past.length = future.length = 0;
  lastKey = '';
  historyButtons();
}

function historyButtons() {
  $('undo').disabled = !past.length;
  $('redo').disabled = !future.length;
}

function travel(from, to) {
  if (!from.length || grabbed) return;
  to.push(JSON.stringify(cfg));
  cfg = JSON.parse(from.pop());
  lastKey = '';
  changed = true;
  if (LISTS.includes(section) && !target()) selected = '';
  drawn = {};
  epoch++;
  hovered = '';
  historyButtons();
  buildPanel();
  redraw(true);
}
$('undo').onclick = () => travel(past, future);
$('redo').onclick = () => travel(future, past);

addEventListener('keydown', e => {
  if ($('connection').open || e.target.matches('input:not([type=range], [type=checkbox], [type=color]), select')) return;
  const key = e.key.toLowerCase();
  if ((e.ctrlKey || e.metaKey) && (key === 'z' || key === 'y')) {
    e.preventDefault();
    return key === 'y' || e.shiftKey ? travel(future, past) : travel(past, future);
  }
  if (e.target !== screenCanvas || !selected) return;
  const step = { arrowleft: [-1, 0], arrowright: [1, 0], arrowup: [0, -1], arrowdown: [0, 1] }[key];
  if (step) {
    e.preventDefault();
    const [x, y] = place(selected), by = e.shiftKey ? 10 : 1;
    remember(`nudge ${selected}`);
    put(selected, x + step[0] * by, y + step[1] * by);
    changed = true;
    buildPanel();
    redraw();
  } else if ((key === 'delete' || key === 'backspace') && LISTS.includes(section) && target()) {
    e.preventDefault();
    removeItem(section, itemNumber(section));
    screenCanvas.focus({ preventScroll: true });
  } else if (key === 'escape') choose('');
});
