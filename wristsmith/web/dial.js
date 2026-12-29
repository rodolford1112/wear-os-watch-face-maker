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

class Dial {
  static language = navigator.language;

  constructor(canvas) {
    canvas.width = canvas.height = SCREEN;
    this.x = canvas.getContext('2d');
    this.buffer = document.createElement('canvas');
    this.buffer.width = this.buffer.height = SCREEN;
    this.a = this.buffer.getContext('2d');
    this.d = null;
  }

  async load(data) {
    const names = Object.keys(data.images);
    const ready = await Promise.all(names.map(n => loadImage(data.images[n])));
    this.img = Object.fromEntries(names.map((n, i) => [n, ready[i]]));
    this.d = data;
  }

  draw(now, ambient = false) {
    if (!this.d) return;
    const { x, d, img } = this, brightness = ambient ? d.ambient.art : 1;
    x.globalAlpha = 1;
    x.fillStyle = '#000';
    x.fillRect(0, 0, SCREEN, SCREEN);
    this.art(brightness);
    if (!ambient) this.info(now);
    x.globalAlpha = ambient ? d.ambient.time : 1;
    if (d.time.digital) this.digital(now);
    if (d.time.analog) this.analog(now, ambient);
    x.globalAlpha = 1;
  }

  art(brightness) {
    const { x, a, d, img } = this;
    x.globalAlpha = brightness;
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
    const { x, d } = this, { items, y, color, background, opacity } = d.info;
    const day = now.toLocaleDateString(Dial.language, { weekday: 'short' }).replace('.', '').toUpperCase();
    const texts = { date: `${day} ${now.getDate()}`, battery: '87%', steps: `6241 ${d.info.steps_text}`.trim() };
    x.font = '600 18px system-ui, sans-serif';
    x.textAlign = 'center';
    x.textBaseline = 'middle';
    for (const [kind, px, width] of items) {
      x.globalAlpha = opacity;
      x.fillStyle = background;
      x.beginPath();
      x.roundRect(px, y - 15, width, 30, 15);
      x.fill();
      x.globalAlpha = 1;
      x.fillStyle = color;
      x.fillText(texts[kind], px + width / 2, y + 1);
    }
  }

  digital(now) {
    const { x, d, img } = this;
    let h = now.getHours();
    if (d.time.format === '12') h = h % 12 || 12;
    const glyphs = [...`${String(h).padStart(2, '0')}:${String(now.getMinutes()).padStart(2, '0')}`]
      .map(c => img['digit_' + (c === ':' ? 'colon' : c)]);
    let px = HALF - glyphs.reduce((s, i) => s + i.width, 0) / 2;
    for (const i of glyphs) { x.drawImage(i, px, d.time.y - i.height / 2); px += i.width; }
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
