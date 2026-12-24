const { sin, cos, PI } = Math,
  TAU = 2 * PI;
function sculpture(c, t) {
  const ring = (u, v) => {
    const twist = 1.5 * u + t * 0.27,
      a = 0.34 * cos(v),
      b = 0.17 * sin(v),
      r = 0.595 + 0.045 * sin(u * 3 + t * 0.48) + a * cos(twist) - b * sin(twist),
      z = a * sin(twist) + b * cos(twist) + 0.15 * sin(2 * u + t * 0.35);
    const x = r * cos(u),
      y = r * sin(u) * 0.87 - z * 0.49,
      depth = z * 0.87 + r * sin(u) * 0.49;
    return [(x * 0.89 + y * 0.45) * 244, (y * 0.89 - x * 0.45) * 244, depth];
  };
  const grad = c.createLinearGradient(-170, -110, 156, 138);
  grad.addColorStop(0, '#182482');
  grad.addColorStop(0.4, '#155afe');
  grad.addColorStop(0.7, '#00b7bf');
  grad.addColorStop(1, '#033872');
  c.strokeStyle = grad;
  c.fillStyle = grad;
  for (let i = 0; i < 64; i++) {
    c.beginPath();
    for (let j = 0; j <= 260; j++) {
      let [x, y] = ring((TAU * j) / 260, (TAU * i) / 64);
      c.lineTo(x, y);
    }
    c.globalAlpha = 0.19;
    c.lineWidth = 0.68;
    c.stroke();
  }
  for (let i = 0; i < 125; i++) {
    let u = (TAU * i) / 125;
    for (let j = 0; j < 42; j++) {
      let [x, y, z] = ring(u, (TAU * j) / 42);
      c.globalAlpha = 0.44 + 0.41 * z;
      let sz = 1.45 + z * 0.94;
      c.fillRect(x, y, sz, sz);
    }
  }
  for (let j = 0; j < 6; j++) {
    let [x, y, z] = ring((j * TAU) / 6 + t * 0.095, j * PI + 0.65);
    c.globalAlpha = 1;
    c.beginPath();
    c.arc(x, y, 6 + 2 * z, 0, TAU);
    c.fill();
    c.save();
    c.strokeStyle = '#fff';
    c.lineWidth = 2;
    c.stroke();
    c.restore();
  }
}
function motif(c, t, n) {
  const col = ['#174bce', '#08786f', '#1755c6', '#5d45ab', '#0c678e', '#156064'][n];
  c.strokeStyle = col;
  c.fillStyle = col;
  c.lineCap = 'round';
  c.lineJoin = 'round';
  c.lineWidth = 2.4;
  function line(points, w = 2.4) {
    c.lineWidth = w;
    c.beginPath();
    for (let p of points) c.lineTo(...p);
    c.stroke();
  }
  function box(x, y, w, h, r) {
    c.beginPath();
    c.roundRect(x, y, w, h, r);
    c.stroke();
  }
  function dot(x, y, r) {
    c.beginPath();
    c.arc(x, y, r, 0, TAU);
    c.fill();
  }
  // Fine orbit lines echo the six points of the hero without depicting data.
  c.save();
  c.globalAlpha = 0.17;
  c.lineWidth = 0.8;
  for (let orbit = 0; orbit < 4; orbit++) {
    c.beginPath();
    const angle = 0.13 * sin(t * 0.37 + n) + 0.05 * orbit;
    c.ellipse(0, 0, 104 + orbit * 8, 58 + orbit * 5, angle, 0, TAU);
    c.stroke();
  }
  c.globalAlpha = 0.45;
  for (let side of [-1, 1]) {
    let a = t * 0.26 + n * 0.84;
    dot(side * 104 * cos(a), side * 58 * sin(a), 2.4);
  }
  c.restore();
  if (n === 0) {
    for (let j = -18; j <= 18; j++) {
      const amp = 3 + Math.exp((-j * j) / 110) * (5 + 26 * (0.5 + 0.5 * sin(t * 3 - j * 0.75)));
      line(
        [
          [j * 5, -amp],
          [j * 5, amp],
        ],
        2.8,
      );
    }
  } else if (n === 1) {
    box(-37, -44, 74, 88, 9);
    for (let j = 0; j < 5; j++)
      line(
        [
          [-23, j * 13 - 26],
          [-23 + (j == 4 ? 27 : 44) * (0.8 + 0.2 * sin(t * 2 - j)), j * 13 - 26],
        ],
        3,
      );
    for (let j = 0; j < 5; j++) dot(53 + 5 * j, 22 * sin(t * 2 + j * 0.8), 2);
  } else if (n === 2) {
    line([
      [-17, -42],
      [-17, -10],
      [-43, 33],
      [-39, 41],
      [39, 41],
      [43, 33],
      [17, -10],
      [17, -42],
    ]);
    line([
      [-24, -42],
      [24, -42],
    ]);
    let wave = [];
    for (let x = -28; x <= 28; x++) wave.push([x, 13 + 2 * sin(t * 2 + x / 7)]);
    line(wave);
    for (let i = 0; i < 7; i++) {
      let y = (t * 12 + i * 13) % 50;
      c.globalAlpha = 1 - y / 55;
      dot(12 * sin(i * 7 + t), 31 - y, 2 + (i % 3));
    }
    c.globalAlpha = 1;
  } else if (n === 3) {
    c.rotate(-0.68);
    box(-57, -22, 114, 44, 22);
    line([
      [0, -22],
      [0, 22],
    ]);
    for (let i = 0; i < 8; i++) {
      let x = 5 + i * 5,
        h = 14 - Math.max(0, x - 33) * 0.7;
      line(
        [
          [x, -h],
          [x, h],
        ],
        2 + sin(t * 2 + i / 2),
      );
    }
  } else if (n === 4) {
    for (let k of [-1, 1]) {
      let curve = [];
      for (let i = 0; i <= 100; i++) {
        let a = (PI * i) / 100;
        curve.push([k * 62 * cos(a), k * 32 * sin(a)]);
      }
      line(curve, 1.8);
      dot(...curve[Math.floor(50 - 50 * cos(t * 0.95))], 5);
      dot(62 * k, 0, 9);
    }
  } else {
    line([
      [-52, 0],
      [0, -42],
      [52, 0],
    ]);
    line([
      [-40, -7],
      [-40, 39],
      [40, 39],
      [40, -7],
    ]);
    line(
      [
        [-16, 6],
        [-4, 18],
        [17, -7],
      ],
      4,
    );
    c.globalAlpha = 0.3 + 0.18 * sin(t * 2);
    c.beginPath();
    c.arc(0, 5, 25 + 2 * sin(t * 2), 0, TAU);
    c.stroke();
  }
}

// One geometry per tool. These illustrations never read patient or microphone data.
const shapes = ['diagnofast', 'clinscribe', 'lablens', 'prescription', 'referrals', 'discharge'];

export function paint(canvas, time = 0) {
  const key = canvas.dataset.shape;
  const ctx = canvas.getContext('2d');
  const w = canvas.clientWidth,
    h = canvas.clientHeight;
  if (!w || !h || !ctx) return;
  const ratio = Math.min(devicePixelRatio, 1.5);
  if (canvas.width !== Math.round(w * ratio) || canvas.height !== Math.round(h * ratio)) {
    canvas.width = Math.round(w * ratio);
    canvas.height = Math.round(h * ratio);
  }
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  const scale = ratio * (key === 'record' ? Math.min(w / 510, h / 510) : Math.min(w / 205, h / 140));
  ctx.save();
  ctx.setTransform(scale, 0, 0, scale, canvas.width / 2, canvas.height / 2);
  if (key === 'record') sculpture(ctx, time);
  else if (shapes.includes(key)) motif(ctx, time, shapes.indexOf(key));
  ctx.restore();
}

// Public illustrations share one clock. A paused scene is still repainted on
// resize or filter changes. The workspace uses paint() alone, without a loop.
export function animate(onScroll) {
  const button = document.querySelector('#motion');
  const elements = [...document.querySelectorAll('canvas[data-shape]')];
  const visible = new Set();
  const preference = matchMedia('(prefers-reduced-motion: reduce)');
  let playing = !preference.matches,
    time = 0,
    last = 0,
    frame = 0;
  function draw(now) {
    frame = 0;
    if (document.hidden || !visible.size) return;
    const active = playing && !document.querySelector('.auth-card:focus-within');
    if (!active || now - last >= 40) {
      if (active) time += Math.min(64, now - last) / 1000;
      last = now;
      for (const element of visible) paint(element, time);
    }
    if (active) request();
  }
  function request() {
    if (!frame) frame = requestAnimationFrame(draw);
  }
  function update() {
    document.documentElement.classList.toggle('playing', playing);
    button.textContent = playing ? 'Pause motion' : 'Play motion';
    onScroll?.(playing);
    request();
  }
  const observer = new IntersectionObserver((entries) => {
    for (const item of entries) {
      if (item.isIntersecting) visible.add(item.target);
      else visible.delete(item.target);
    }
    request();
  });
  for (const el of elements) observer.observe(el);
  button.hidden = false;
  button.addEventListener('click', () => {
    playing = !playing;
    update();
  });
  preference.addEventListener('change', () => {
    playing = !preference.matches;
    update();
  });
  document.addEventListener('visibilitychange', request);
  document.addEventListener('focusout', request);
  window.addEventListener('resize', update);
  if (onScroll) {
    let pending = false;
    window.addEventListener(
      'scroll',
      () => {
        if (playing && !pending) {
          pending = true;
          requestAnimationFrame(() => {
            pending = false;
            if (playing) onScroll(true);
          });
        }
      },
      { passive: true },
    );
  }
  update();
}
