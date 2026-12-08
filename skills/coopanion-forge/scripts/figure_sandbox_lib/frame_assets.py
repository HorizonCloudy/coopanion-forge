"""Sandboxed /figure-frame HTML and JS (Coopanion api=2 postMessage protocol)."""
from __future__ import annotations

FIGURE_FRAME_HTML = """<!doctype html>
<html>
<head>
<meta charset="utf-8">
<style>
html, body { margin: 0; height: 100%; background: transparent; overflow: hidden; }
#root { position: absolute; inset: 0; }
</style>
</head>
<body>
<div id="root" aria-hidden="true"></div>
<script type="module" src="/web/figure-frame.js"></script>
</body>
</html>
"""

FIGURE_FRAME_JS = """import * as kit from './kit/body.js';

const root = document.getElementById('root');
let body = null;
let dead = false;
let bounds = { W: 0, H: 0, floorY: 0, S: 0.42 };
let desk = null;
let events = [];
let sounds = [];

const setBounds = (b) => {
  bounds = desk ? { ...b, ...desk } : { ...b };
};
const post = (m) => parent.postMessage(m, '*');

function fail(err) {
  if (dead) return;
  dead = true;
  const msg = String(err && err.message !== undefined ? err.message : err);
  post({ t: 'error', message: msg.slice(0, 300) });
}

addEventListener('error', (e) => fail(e.error ?? e.message));
addEventListener('unhandledrejection', (e) => fail(e.reason));

function loadImage(url) {
  return new Promise((ok, bad) => {
    const im = new Image();
    im.crossOrigin = 'anonymous';
    im.onload = () => ok(im);
    im.onerror = () => bad(new Error('figure.imageFailed: ' + String(url)));
    im.src = String(url);
  });
}

const host = {
  root,
  bounds: () => bounds,
  emit: (kind, detail) => events.push({ kind, detail }),
  sound: (name, kind, ...args) => sounds.push({ name, kind, args }),
};

addEventListener('message', async (e) => {
  if (e.source !== parent || dead) return;
  const m = e.data || {};
  try {
    if (m.t === 'windows') {
      const ok = Array.isArray(m.ledges) && Array.isArray(m.windows);
      desk = ok ? { ledges: m.ledges, windows: m.windows } : null;
      const { ledges: _l, windows: _w, ...rest } = bounds;
      setBounds(rest);
    } else if (m.t === 'init') {
      setBounds(m.bounds);
      document.documentElement.dataset.theme = m.theme || 'dark';
      const mod = await import(m.entry);
      const make = mod[m.export];
      if (typeof make !== 'function') throw new Error('figure.notFunction: ' + m.export);
      const base = new URL(m.entry);
      body = await make(base, {
        model: m.model ?? undefined,
        scheme: m.scheme,
        kit,
        loadImage,
        asset: (p) => new URL(p, base),
        host: { ...host, start: m.start },
      });
      for (const fn of ['step', 'layout', 'do']) {
        if (typeof body?.[fn] !== 'function') throw new Error('figure.missingMethod: ' + fn);
      }
      const words = Array.isArray(body.words)
        ? body.words.filter((w) => typeof w === 'string')
        : null;
      post({ t: 'ready', z: body.z ?? null, words });
    } else if (!body) {
      return;
    } else if (m.t === 'tick') {
      const draw = m.draw !== false;
      body.step(m.dt, draw);
      post({ t: 'frame', layout: body.layout(), events, sounds, z: body.z ?? null });
      events = [];
      sounds = [];
    } else if (m.t === 'scheme') {
      await body.setScheme?.(m.id, { fade: m.fade });
      post({ t: 'scheme', seq: m.seq, z: body.z ?? null });
    } else if (m.t === 'do') {
      body.do(m.word);
    } else if (m.t === 'walk') {
      if (!body.walk?.(m.x, m.run, m.id)) {
        events.push({ kind: 'interrupted', detail: { walkId: m.id, by: 'busy' } });
      }
    } else if (m.t === 'move') {
      if (!body.move?.(m.args, m.id)) {
        events.push({ kind: 'interrupted', detail: { walkId: m.id, by: 'busy' } });
      }
    } else if (m.t === 'stop-walk') {
      body.stopWalk?.(m.id);
    } else if (m.t === 'pointer') {
      body.pointer?.(m.type, m.p);
    } else if (m.t === 'drop') {
      body.drop?.(m.p);
    } else if (m.t === 'shift') {
      body.shift?.(m.dx, m.dy);
    } else if (m.t === 'place') {
      body.place?.(m.x, m.facing, m.y);
    } else if (m.t === 'set') {
      if (m.state?.bounds) {
        setBounds(m.state.bounds);
        body.resize?.();
      }
      body.set?.(m.state);
    } else if (m.t === 'cue') {
      body.cue?.(m.kind);
    } else if (m.t === 'talk') {
      body.talk?.();
    }
  } catch (err) {
    fail(err);
  }
});

post({ t: 'loaded' });
"""
