// Draws a dial on a <canvas>, using the same maths as the watch.
const SCREEN = 480, HALF = 240;
const clamp = (v, min, max) => Math.min(max, Math.max(min, v));

// Simulated tilt, in degrees. The mouse leads; when idle, it wanders by itself.
const wrist = {
  x: 0, y: 0, targetX: 0, targetY: 0, last: -1e9,
  point(x, y) { this.targetX = x; this.targetY = y; this.last = performance.now(); },
  move(t) {
    if (t - this.last > 2500) { this.targetX = 34 * Math.sin(t / 1500); this.targetY = 34 * Math.cos(t / 2100); }
    this.x += (this.targetX - this.x) * 0.1;
    this.y += (this.targetY - this.y) * 0.1;
  },
};
addEventListener('pointermove', e => wrist.point((e.clientX / innerWidth - 0.5) * 90, (e.clientY / innerHeight - 0.5) * 90));

const loadImage = url => new Promise((resolve, reject) => {
  const i = new Image();
  i.onload = () => resolve(i);
  i.onerror = () => reject(new Error('Invalid image'));
  i.src = url;
});

// The formulas of motion.py. They come from the program itself, never from a file.
const compile = formula => new Function('tx', 'ty', 't', `const { sin, cos, abs, floor } = Math, fract = v => v - floor(v); return ${formula};`);

class Dial {
  static language = navigator.language;

  constructor(canvas) {
    canvas.width = canvas.height = SCREEN;
    this.x = canvas.getContext('2d');
    this.buffer = document.createElement('canvas');
    this.buffer.width = this.buffer.height = SCREEN;
    this.a = this.buffer.getContext('2d');
    this.d = null;
    // the editor uses these to move and resize parts before they are drawn again
    this.offset = () => [0, 0];
    this.zoom = () => 1;
  }

  async load(data) {
    const names = Object.keys(data.images);
    const ready = await Promise.all(names.map(n => loadImage(data.images[n])));
    this.img = Object.fromEntries(names.map((n, i) => [n, ready[i]]));
    this.d = data;
    this.moves = new Map();
  }

  // t runs by the real clock, so the effects go on even when the hands are stopped
  now() {
    const limit = v => clamp(v / this.d.light.max_tilt, -1, 1);
    return [limit(wrist.x), limit(wrist.y), Date.now() / 1000 % 60];
  }

  // (cx, cy) is the center of a part as it was drawn
  shift(c, id, cx, cy) {
    const [dx, dy] = this.offset(id), zoom = this.zoom(id);
    c.translate(cx + dx, cy + dy);
    c.scale(zoom, zoom);
    c.translate(-cx, -cy);
  }

  sprite(c, s, at, brightness = 1, [dx, dy] = [0, 0], zoom = 1) {
    const now = {};
    for (const [name, formula] of Object.entries(s.move)) {
      if (!this.moves.has(formula)) this.moves.set(formula, compile(formula));
      now[name] = this.moves.get(formula)(...at);
    }
    const alpha = clamp(now.alpha ?? 1, 0, 1) * brightness, scale = (now.scale ?? 1) * zoom;
    if (alpha <= 0) return;
    c.save();
    c.globalAlpha = alpha;
    c.translate((now.x ?? s.x) + dx + s.width / 2, (now.y ?? s.y) + dy + s.height / 2);
    c.rotate((now.angle ?? s.angle) * Math.PI / 180);
    c.scale(scale, scale);
    c.drawImage(this.img[s.resource], -s.width / 2, -s.height / 2);
    c.restore();
  }

  clean() {
    const { a } = this;
    a.globalAlpha = 1;
    a.globalCompositeOperation = 'source-over';
    a.clearRect(0, 0, SCREEN, SCREEN);
    return a;
  }

  effects(place) {
    const { x, a } = this, at = this.now();
    for (const e of this.d.effects[place]) {
      const shift = this.offset(`effects.${e.number}`);
      if (!e.mask) {
        for (const s of e.sprites) this.sprite(x, s, at, 1, shift);
        continue;
      }
      this.clean();
      for (const s of e.sprites) this.sprite(a, s, at, 1, shift);
      a.globalCompositeOperation = 'destination-in';
      const layer = e.mask.resource.match(/^layer_(\d+)/);
      this.sprite(a, e.mask, at, 1, layer ? this.offset(`layers.${layer[1]}`) : [0, 0], layer ? this.zoom(`layers.${layer[1]}`) : 1);
      a.globalCompositeOperation = 'source-over';
      x.globalAlpha = 1;
      x.drawImage(this.buffer, 0, 0);
    }
  }

  layers(place, brightness) {
    const { x, a, d, img } = this, at = this.now();
    for (const { sprite, lit } of d.layers[place]) {
      const id = `layers.${sprite.resource.split('_')[1]}`, shift = this.offset(id), zoom = this.zoom(id);
      this.sprite(x, sprite, at, brightness, shift, zoom);
      if (!lit) continue;
      this.clean();
      this.sprite(a, lit, at, 1, shift, zoom);
      a.globalCompositeOperation = 'destination-in';
      const corner = HALF - img.spot.width / 2;
      a.drawImage(img.spot, corner + at[0] * d.light.travel, corner + at[1] * d.light.travel);
      a.globalCompositeOperation = 'source-over';
      x.globalAlpha = brightness;
      x.drawImage(this.buffer, 0, 0);
    }
    x.globalAlpha = brightness;
    if (place === 'float' && img.numerals) x.drawImage(img.numerals, 0, 0);
  }

  draw(now, ambient = false) {
    if (!this.d) return;
    const { x, d, img } = this, brightness = ambient ? d.ambient.art : 1;
    x.globalAlpha = 1;
    x.fillStyle = '#000';
    x.fillRect(0, 0, SCREEN, SCREEN);
    this.art(brightness);
    if (!ambient) this.effects('background');
    this.layers('float', brightness);
    if (!ambient) this.effects('under');
    x.globalAlpha = 1;
    if (!ambient) this.info(now);
    this.widgets(now, ambient ? d.ambient.widgets : 1);
    x.globalAlpha = ambient ? d.ambient.time : 1;
    if (d.time.digital) this.digital(now);
    if (d.time.analog) this.analog(now, ambient);
    this.layers('top', brightness);
    if (!ambient) this.effects('over');
    x.globalAlpha = 1;
  }

  art(brightness) {
    const { x, a, d, img } = this;
    x.globalAlpha = brightness;
    const [dx, dy] = this.offset('art');
    if (img.figure && (dx || dy || this.zoom('art') !== 1)) {  // being moved by hand: no light until it is drawn again
      x.drawImage(img.backdrop, 0, 0);
      x.save();
      this.shift(x, 'art', ...d.boxes.art);
      x.drawImage(img.figure, 0, 0);
      x.restore();
      x.drawImage(img.above, 0, 0);
      return;
    }
    x.drawImage(img.frame_0, 0, 0);
    if (d.frames > 1) {
      const angle = wrist.x * 1.6 + wrist.y * 0.6, turn = ((angle + 90) / 360 % 1 + 1) % 1;
      const pose = (1 - Math.abs(2 * turn - 1)) * d.poses;
      for (let i = 1; i <= d.poses; i++) {
        x.globalAlpha = clamp(pose - i + 1, 0, 1) * brightness;
        if (x.globalAlpha) x.drawImage(img['frame_' + i % d.poses], 0, 0);
      }
    }
    x.globalAlpha = brightness;
    const shift = v => clamp(v / d.light.max_tilt, -1, 1) * d.light.travel;
    for (const [name, side] of [['lit_background', -1], ['lit', 1]]) {
      if (!img[name]) continue;
      const corner = HALF - img.spot.width / 2;
      a.globalCompositeOperation = 'copy';
      a.drawImage(img.spot, corner + side * shift(wrist.x), corner + side * shift(wrist.y));
      a.globalCompositeOperation = 'source-in';
      a.drawImage(img[name], 0, 0);
      x.drawImage(this.buffer, 0, 0);
    }
  }

  info(now) {
    const { x, d } = this, { items, color, background, opacity } = d.info;
    const [dx, dy] = this.offset('info'), y = d.info.y + dy;
    const day = now.toLocaleDateString(Dial.language, { weekday: 'short' }).replace('.', '').toUpperCase();
    const texts = { date: `${day} ${now.getDate()}`, battery: '87%', steps: `6241 ${d.info.steps_text}`.trim() };
    x.font = '600 18px system-ui, sans-serif';
    x.textAlign = 'center';
    x.textBaseline = 'middle';
    for (const [kind, px, width] of items) {
      x.globalAlpha = opacity;
      x.fillStyle = background;
      x.beginPath();
      x.roundRect(px + dx, y - 15, width, 30, 15);
      x.fill();
      x.globalAlpha = 1;
      x.fillStyle = color;
      x.fillText(texts[kind], px + dx + width / 2, y + 1);
    }
  }

  // Real calendar, sample data for everything that only the watch knows.
  live(now) {
    const words = o => now.toLocaleDateString(Dial.language, o).replace('.', '');
    const days = Math.floor((now - new Date(now.getFullYear(), 0, 1)) / 864e5);
    const week = Math.floor((days + new Date(now.getFullYear(), 0, 1).getDay()) / 7);
    const moon = ((now - Date.UTC(2000, 0, 6, 18, 14)) / 864e5 / 29.530588 % 1 + 1) % 1;
    const phases = ['New Moon', 'Evening Crescent', 'First Quarter', 'Waxing Gibbous', 'Full Moon', 'Waning Gibbous', 'Last Quarter', 'Morning Crescent'];
    return {
      ...this.d.samples, weekday: words({ weekday: 'short' }), weekday_long: words({ weekday: 'long' }), day: now.getDate(),
      month: words({ month: 'short' }), year: now.getFullYear(), week: week + 1, day_of_year: days + 1,
      seconds: String(now.getSeconds()).padStart(2, '0'), am_pm: now.getHours() < 12 ? 'AM' : 'PM', moon: phases[Math.round(moon * 8) % 8],
      'weekday amount': now.getDay() / 7, 'day amount': (now.getDate() - 1) / 31, 'month amount': now.getMonth() / 12,
      'week amount': week / 53, 'day_of_year amount': days / 366, 'seconds amount': now.getSeconds() / 60,
      'hour_24 amount': (now.getHours() * 60 + now.getMinutes()) / 1440, 'moon amount': moon,
    };
  }

  widgets(now, brightness) {
    if (!this.d.widgets.length || !brightness) return;
    const { x, d, img } = this, live = this.live(now), turn = degrees => degrees * Math.PI / 180;
    d.widgets.forEach((widget, number) => {
      x.save();
      this.shift(x, `widgets.${number}`, widget.x, widget.y);
      for (const p of widget.parts) {
        const amount = p.source ? live[`${p.source} amount`] : 1;
        x.globalAlpha = brightness * (p.opacity ?? 1);
        if (p.part === 'image') {
          if (p.frame !== undefined && p.frame !== Math.floor(live['moon amount'] * 28 / 2)) continue;
          x.save();
          x.translate(p.x + p.width / 2, p.y + p.height / 2);
          if (p.source) x.rotate(turn(p.start + p.sweep * amount));
          x.drawImage(img[p.resource], -p.width / 2, -p.height / 2);
          x.restore();
        } else if (p.part === 'arc') {
          x.beginPath();
          x.arc(p.x + p.side / 2, p.y + p.side / 2, p.diameter / 2, turn(p.start - 90), turn(p.start + p.sweep * amount - 90));
          x.lineWidth = p.thickness;
          x.lineCap = 'round';
          x.strokeStyle = p.color;
          x.stroke();
        } else if (p.part === 'box') {
          x.beginPath();
          x.roundRect(p.x, p.y, Math.max(p.width * amount, p.source ? 2 * p.radius : 0), p.height, p.radius);
          x.fillStyle = p.color;
          x.fill();
        } else {
          let token = 0;
          const text = p.text.replace(/%[s%]/g, m => m === '%%' ? '%' : live[p.tokens[token++]]).toUpperCase();
          x.font = `600 ${p.size}px system-ui, sans-serif`;
          x.textAlign = 'center';
          x.textBaseline = 'middle';
          x.fillStyle = p.color;
          x.fillText(text, p.x + p.width / 2, p.y + p.height / 2 + p.size * .05, p.width);
        }
      }
      x.restore();
    });
  }

  digital(now) {
    const { x, d, img } = this;
    let h = now.getHours();
    if (d.time.format === '12') h = h % 12 || 12;
    const glyphs = [...`${String(h).padStart(2, '0')}:${String(now.getMinutes()).padStart(2, '0')}`]
      .map(c => img['digit_' + (c === ':' ? 'colon' : c)]);
    let px = d.time.x - glyphs.reduce((s, i) => s + i.width, 0) / 2;
    x.save();
    this.shift(x, 'time', d.time.x, d.time.y);
    for (const i of glyphs) { x.drawImage(i, px, d.time.y - i.height / 2); px += i.width; }
    x.restore();
  }

  analog(now, ambient) {
    const { x, d, img } = this;
    const s = now.getSeconds() + now.getMilliseconds() / 1000, m = now.getMinutes() + s / 60;
    const degrees = { hour: (now.getHours() % 12 + m / 60) * 30, minute: m * 6, second: s * 6 };
    for (const name of ['hour', 'minute', 'second']) {
      const i = img['hand_' + name];
      if (!i || (ambient && name === 'second')) continue;
      x.save();
      x.translate(HALF, HALF);
      x.rotate(degrees[name] * Math.PI / 180);
      x.drawImage(i, -i.width / 2, -d.pivots[name]);
      x.restore();
    }
    x.drawImage(img.cap, HALF - 17, HALF - 17);
  }
}
