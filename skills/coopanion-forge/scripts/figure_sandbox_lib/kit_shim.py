"""Lightweight builtin kit/body.js & kit/rig.js shim for zero-host sandbox mode."""
from __future__ import annotations

KIT_RIG_JS = """export function createRig() {
  return {
    parts: new Map(),
    setPart() {},
    draw() {},
  };
}
"""

KIT_BODY_JS = """export { createRig } from './rig.js';
export const f = (n) => Math.round(n * 10) / 10;
export const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
export const HIPS = [[104, 212], [150, 212]];
export const LEG_W = 30;
export const STAND = HIPS.map((h) => [h[0], h[1], h[0], 256]);
export const KIT_EXPRESSIONS = [
  'neutral', 'happy', 'wink', 'love', 'shy', 'surprised', 'angry', 'sad', 'sleepy', 'thinking',
];
export const KIT_MOTIONS = [
  'stand', 'jump', 'hop', 'look', 'turn', 'nod', 'shake', 'spin', 'sit', 'sleep', 'dizzy', 'walk', 'run',
];

export function createBody(host, opts = {}) {
  const fig = opts.figure;
  const b0 = host.bounds();
  let x = host.start?.x ?? b0.W * 0.5;
  let y = host.start?.y ?? b0.floorY;
  let facing = host.start?.facing ?? 1;
  let mode = 'idle';
  let face = 'neutral';
  let targetX = null;
  let walkId = null;
  let walkRun = false;
  let drag = false;
  let t = 0;
  const root = host.root;
  const boxEl = document.createElement('div');
  boxEl.style.cssText = 'position:absolute;inset:0;pointer-events:none;';
  root.appendChild(boxEl);
  if (fig && typeof fig.mount === 'function') fig.mount(boxEl);
  return {
    z: opts.z ?? '#6ea8ff',
    words: opts.words ?? [...KIT_EXPRESSIONS, ...KIT_MOTIONS],
    step(dt, draw = true) {
      t += dt;
      const b = host.bounds();
      if (targetX !== null && !drag) {
        const spd = (walkRun ? 240 : 120) * b.S;
        const dx = targetX - x;
        if (Math.abs(dx) <= spd * dt + 1) {
          x = targetX;
          targetX = null;
          mode = 'idle';
          const id = walkId;
          walkId = null;
          host.emit('arrived', { walkId: id, x, y });
        } else {
          facing = dx >= 0 ? 1 : -1;
          x += Math.sign(dx) * spd * dt;
          mode = walkRun ? 'run' : 'walk';
        }
      }
      if (draw && fig && typeof fig.draw === 'function') {
        fig.draw({ x, y, facing, mode, face, t, dt, bounds: b });
      }
    },
    layout() {
      const b = host.bounds();
      const w = 256 * b.S;
      const h = 256 * b.S;
      const box = { x: x - w * 0.5, y: y - h, w, h };
      return {
        x, y, facing, mode, busy: mode !== 'idle', moving: targetX !== null,
        pressing: drag, cursor: drag ? 'grabbing' : 'grab',
        box, hit: [{ x, y: y - h * 0.5, r: w * 0.42 }],
        bubble: { x, y: y - h - 10 }, side: facing,
      };
    },
    do(word) {
      if (KIT_EXPRESSIONS.includes(word)) face = word;
      else mode = word;
      host.emit('done', { word });
    },
    walk(tx, run, id) {
      if (drag) return false;
      targetX = tx; walkRun = Boolean(run); walkId = id;
      mode = walkRun ? 'run' : 'walk';
      return true;
    },
    stopWalk(id) {
      if (targetX !== null && (!id || id === walkId)) {
        targetX = null;
        const old = walkId; walkId = null; mode = 'idle';
        host.emit('interrupted', { walkId: old, x, y, by: 'stop' });
      }
    },
    pointer(type, p) {
      if (type === 'down') {
        if (targetX !== null || walkId !== null) {
          const old = walkId;
          targetX = null; walkId = null; mode = 'idle';
          host.emit('interrupted', { walkId: old, x, y, by: 'drag' });
        }
        drag = true;
        host.emit('touch', { kind: 'grab' });
      }
      else if (type === 'move' && drag && p) { x = p.x; y = p.y; }
      else if (type === 'up' && drag) {
        drag = false; y = host.bounds().floorY;
        host.emit('touch', { kind: 'drop' });
      }
    },
    drop() { drag = false; y = host.bounds().floorY; host.emit('touch', { kind: 'drop' }); },
    place(nx, nf, ny) { x = nx; if (nf) facing = nf; if (ny !== undefined) y = ny; },
    setScheme() {},
    resize() {},
    talk() {},
    dispose() { boxEl.remove(); },
  };
}
"""
