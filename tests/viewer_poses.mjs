// node viewer_poses.mjs <folder with node_modules/three> <viewer.html> <book3d.json> <book3d.b64.txt> <out.json>
// Runs the very code of viewer.html without a browser and writes the poses it gives every body, for tests/viewer_overlaps.py.
import fs from 'node:fs'; import path from 'node:path'; import { pathToFileURL } from 'node:url';
const [, , lib, html, json, b64, out] = process.argv, meta = JSON.parse(fs.readFileSync(json, 'utf8'));
const code = fs.readFileSync(html, 'utf8').match(/<script type="module">([\s\S]*?)<\/script>/)[1]
  .replace("from 'three'", `from '${pathToFileURL(path.resolve(lib, 'node_modules/three/build/three.module.js'))}'`).replace(/import \{ OrbitControls \}.*\n/, '');
const el = name => ({ dataset: { step: name }, querySelector: () => null });
globalThis.matchMedia = () => ({ matches: false }); globalThis.addEventListener = () => {}; globalThis.requestAnimationFrame = () => {};
globalThis.IntersectionObserver = class { observe() {} };
globalThis.document = { querySelectorAll: () => meta.steps.map(s => el(s.name)), addEventListener: () => {}, getElementById: id => ({ textContent: fs.readFileSync(id === 'book3d' ? json : b64, 'utf8') }) };
const f = path.join(path.dirname(out), '_viewer_' + process.pid + '.mjs'); fs.writeFileSync(f, code); await import(pathToFileURL(f)); fs.unlinkSync(f);
const res = {};
for (const s of meta.steps) {
  const T = await book3dTimes(s.name), ts = [0], frames = [];
  for (const e of T.ev) for (let i = 0; i <= 10; i++) ts.push(e.at + e.dur * i / 10 * 0.9999);
  ts.push(T.built + 0.3, T.built + 0.6, T.end);
  for (const t of ts) { const P = book3dPose(s.name, t), o = {}; for (const [k, v] of Object.entries(P)) { const m = v.m.map(x => +x.toFixed(3)); const rest = m.every((x, i) => Math.abs(x - (i % 5 ? 0 : 1)) < 1e-3); if (!v.v) o[k] = 0; else if (!rest) o[k] = m; } frames.push([+t.toFixed(3), o]); }
  res[s.name] = frames;
}
fs.writeFileSync(out, JSON.stringify(res)); console.log(Object.keys(res).length, 'steps,', Object.values(res).reduce((a, f) => a + f.length, 0), 'poses');
