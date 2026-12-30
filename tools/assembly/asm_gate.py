#!/usr/bin/env python3
"""The assembly gate: `gate.py assembly [STEP ...]` (globs of step names; none = the whole build).

It plays the instruction from the first step to the last on the real meshes and asks of every step: does each part get into its
place past what is already there, does each screw get into its hole, does a tool stand on its head and turn. Rules and tool sizes:
rules/assembly.json. Which plan: gate/settings.json

    "assembly": {"plan": "buildbook-v2/assets/plan.json",               default assembly/plan.json
                 "refresh": ["cmd", "arg"],                               run first (a book that writes its own plan); without it the plan
                                                                          is made from assembly/steps.json (asm_plan.py; --export reads Fusion anew)
                 "rules": {"tools": {"power_body": {"r": 18}}},           merged over rules/assembly.json: your own tools
                 "built": [{"steps": ["glob"], "why": "..."}],            assembled already: its findings are told, they do not fail
                 "accept": [{"steps": ["glob"], "parts": ["glob"], "codes": ["tool_hand"], "why": "who decided it and why"}]}

Findings: part_blocked, screw_blocked, tool_none, hardware_blocked, belt_blocked, iron_blocked, not_joined_yet, screw_early, screw_length, part_in_no_step,
hardware_in_no_step, left_on_bench = it does not go together like that. tool_hand / tool_ball / tool_l_key = it goes, but not with the power
driver: change the order first, then the model, else accept it by name. Results: gate/results/assembly/_summary.json (+ steps.json: every
way in, every tool; a book draws them). Exit 0 / 1 findings / 4 not run. A step is judged again only when something in it changed."""
import fnmatch, hashlib, json, os, shutil, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__)); PLUGIN = os.path.dirname(os.path.dirname(HERE))
NEED = 'trimesh,scipy,networkx,numpy,numba,manifold3d'
TOOL = {'hand': 'tool_hand', 'hand_ball': 'tool_ball', 'l_long': 'tool_l_key', 'l_short': 'tool_l_key'}
FIX = {'screw_length': 'draw the screw at its real length, then look at what its end meets',
       'play_overlap': 'the drawn motion is wrong, not the order: a bug of asm_play.py, or a way the gate let through',
       'part_blocked': 'put the part in before what blocks it (move the step), or build it into a unit on the bench; else open the model on its way in',
       'screw_blocked': 'an earlier step for this screw, or free the room behind its head', 'tool_none': 'an earlier step for this screw, or free the room over its head, or turn the screw round',
       'tool_l_key': 'an earlier step (on the bench) usually frees the head; else accept it by name', 'tool_ball': 'an earlier step usually frees the head; else accept it by name', 'tool_hand': 'a slimmer bit, an earlier step; else accept it by name'}


def ensure():
    try:
        import numba, manifold3d, trimesh, scipy  # noqa: F401
        return
    except ImportError:
        if not shutil.which('uv') or os.environ.get('ASM_UV'): sys.exit('the assembly gate needs uv (https://docs.astral.sh/uv/) or a Python with ' + NEED)
        os.environ['ASM_UV'] = '1'
        os.execvp('uv', ['uv', 'run', '-q', '--no-project', '--python', '3.12', '--with', NEED, 'python', '-W', 'ignore'] + sys.argv)


def load(path):
    import numpy as np
    p = json.load(open(path, encoding='utf-8')); raw = open(os.path.join(os.path.dirname(path), p['bin']), 'rb').read()
    P = np.frombuffer(raw, '<f4', count=p['pos_bytes'] // 4).reshape(-1, 3); I = np.frombuffer(raw, '<u4', offset=p['pos_bytes']).astype(np.int64)
    Vs, Is, n, ni = [], [], 0, 0                                     # a body of several colour groups becomes one mesh
    for b in p['bodies']:
        b['v0'], b['i0'], m = n, ni, 0
        for v0, vn, i0, i_n in b.pop('groups'): Vs.append(P[v0:v0 + vn]); Is.append(I[i0:i0 + i_n] + m); m += vn; ni += i_n
        b['vn'] = m; b['in'] = ni - b['i0']; n += m
    return p, np.vstack(Vs).astype(float), np.concatenate(Is)


def g(name, pats): return any(fnmatch.fnmatchcase(name or '', p) for p in pats)


def check(root, only, gate, as_json=False, export=False):
    ensure(); import asm_sim, asm_plan
    sp = os.path.join(root, 'gate', 'settings.json'); mine = (json.loads(gate.text(sp)) if os.path.exists(sp) else {}).get('assembly') or {}
    rules_all = gate.load_rules('assembly'); rules = gate.merge(rules_all, mine.get('rules')); path = os.path.join(root, mine.get('plan', 'assembly/plan.json'))
    if mine.get('refresh'):
        r = subprocess.run(mine['refresh'], cwd=root)
        if r.returncode: print('the plan could not be made: %s' % ' '.join(mine['refresh'])); return 4
    elif os.path.exists(os.path.join(root, 'assembly', 'steps.json')):
        import fusion_rpc
        try:
            if export or not os.path.exists(os.path.join(root, 'assembly', 'model.json')): asm_plan.export(root, fusion_rpc, HERE)
        except fusion_rpc.FusionError as e: print('the gate could not run: %s' % e); return 4
        asm_plan.make(root)
    if not os.path.exists(path): print('no plan: %s (write assembly/steps.json, see the build-book skill)' % path); return 4
    plan, V, I = load(path); out = os.path.join(root, 'gate', 'results', 'assembly'); os.makedirs(out, exist_ok=True); t0 = time.time()
    cp = os.path.join(out, 'steps.json'); cache = {}
    if os.path.exists(cp):
        try: cache = {s['key']: s for s in json.load(open(cp, encoding='utf-8'))['steps']}
        except (ValueError, KeyError): pass
    code = hashlib.sha256(b''.join(open(os.path.join(HERE, f), 'rb').read() for f in ('asm_core.py', 'asm_sim.py', 'asm_play.py'))).hexdigest() + json.dumps(rules, sort_keys=True)
    say = None if as_json else lambda r: r['step'] and (r['finds'] or r['secs'] > 15) and print('  %s: %d finding(s), %.0f s' % (r['step'], len(r['finds']), r['secs']), flush=True)
    sim, steps, book, fresh = asm_sim.run(plan, V, I, rules, only or None, say, cache, code)
    name = {b['id']: b['name'] for b in plan['bodies']}
    finds = [f for f in book if not g(name.get(f['part'], ''), plan.get('ignore') or [])] if not only else []; title = {s['name']: s.get('title', '') for s in plan['steps']}
    for s in steps:
        finds += s['finds']
        for q in s['screws']:
            if q['tool'] in TOOL: finds.append(dict(step=s['step'], code=TOOL[q['tool']], part=q['id'], blockers=q['blockers'], what=rules['tools']['names'][q['tool']], note=q.get('note')))
    fail, accepted, built, used = [], [], [], set()
    for f in finds:
        f['name'] = name.get(f['part'], f['part']); f['title'] = title.get(f['step'], '')
        host = next((b.get('host') for b in plan['bodies'] if b['id'] == f['part']), None) if f['code'] == 'iron_blocked' else None
        a = next((i for i, a in enumerate(mine.get('accept') or []) if g(f['step'] or '-', a.get('steps', ['*'])) and (g(f['name'], a.get('parts', ['*'])) or g(name.get(host), a.get('parts', ['*']))) and f['code'] in a['codes']), None)
        b = None if f['code'] == 'play_overlap' else next((b for b in mine.get('built') or [] if g(f['step'] or '-', b.get('steps', [])) or g(name.get(host), b.get('parts', []))), None)
        if a is not None: used.add(a); accepted.append(dict(f, why=mine['accept'][a]['why']))
        elif b: built.append(dict(f, why=b['why']))
        else: fail.append(f)
    stamp = dict(project=os.path.basename(root), gate='assembly', gate_version=gate.plugin_version(), rules_sha=gate.sha(rules_all), settings_sha=gate.sha(mine), plan=os.path.relpath(path, root), plan_sha=plan_sha(path),
                 doc=plan.get('doc'), doc_version=plan.get('doc_version'), checked_at=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()))
    tools = {}
    for s in steps:
        for q in s['screws']: tools[q['tool'] or 'none'] = tools.get(q['tool'] or 'none', 0) + 1
    soft = sorted(b.name for b in sim.B.values() if b.kind in ('belt', 'soft')); openm = sorted(b.name for b in sim.B.values() if b._m is not None and not b.solid)
    summ = dict(stamp, verdict='fail' if fail else 'pass', steps=len([s for s in steps if s['step']]), judged_again=fresh, screws=tools, findings=fail, accepted=accepted, built=built, soft=soft, secs=round(time.time() - t0, 1))
    json.dump(summ, open(os.path.join(out, '_last_run.json' if only else '_summary.json'), 'w', encoding='utf-8'), indent=1, ensure_ascii=False)
    done = {s['key'] for s in steps}; keep = [s for k, s in cache.items() if only and k not in done and k in sim.keys]
    json.dump(dict(stamp, steps=steps + keep), open(cp, 'w', encoding='utf-8'), indent=0, ensure_ascii=False)
    if as_json: print(json.dumps(summ, indent=1, ensure_ascii=False)); return 1 if fail else 0
    print('assembly gate %s: %d steps, %d judged now, %d screws  [%.0f s]' % (stamp['gate_version'], summ['steps'], fresh, sum(tools.values()), summ['secs']))
    print('tools: ' + ', '.join('%s %d' % (rules['tools']['names'].get(k, k), v) for k, v in sorted(tools.items(), key=lambda kv: -kv[1])))
    print('NOT CHECKED how soft things bend (only that a belt comes off its pulleys): %s' % ', '.join(soft[:8]) + (' ...' if len(soft) > 8 else ''))
    if openm: print('NOT CHECKED exactly, open mesh: ' + ', '.join(openm))
    show = lambda fs, head: [print(l) for l in lines(fs, head)]
    show(built, 'BUILT ALREADY '); show(accepted, 'accepted '); show(fail, '')
    for i, a in enumerate(mine.get('accept') or []):
        if i not in used and not only: print('UNUSED accept: %s %s' % (a.get('steps'), a['codes']))
    print('%s: %d finding(s), %d accepted, %d in what is built already. Results: %s' % ('FAIL' if fail else 'PASS', len(fail), len(accepted), len(built), os.path.relpath(out, root)))
    return 1 if fail else 0


def lines(fs, head):
    by = {}
    for f in fs: by.setdefault((f['step'] or '-', f['code'], tuple((f.get('blockers') or {}))[:3] if f['code'] in ('part_blocked', 'screw_blocked', 'tool_none') else ''), []).append(f)
    for (s, c, _), v in by.items():
        yield '%s%s  %s x%d  %s: %s%s' % (head, s, c, len(v), v[0]['name'], v[0]['what'], ' (%s)' % v[0]['why'] if v[0].get('why') else '')
        if v[0].get('blockers'): yield '      in the way: ' + ', '.join('%s %.1f mm' % kv for kv in v[0]['blockers'].items())
        if c in FIX and not head: yield '      fix: ' + FIX[c]


def plan_sha(path):
    h = hashlib.sha256(open(path, 'rb').read()); h.update(open(os.path.join(os.path.dirname(path), json.load(open(path, encoding='utf-8'))['bin']), 'rb').read()); return h.hexdigest()[:16]


def verdict(root, plan, version=None):
    """for a book generator: (ok, why not) - the last whole run is of this very plan and has no open finding"""
    p = os.path.join(root, 'gate', 'results', 'assembly', '_summary.json')
    if not os.path.exists(p): return False, 'the assembly gate never ran'
    s = json.load(open(p, encoding='utf-8'))
    if version and s['gate_version'] != version: return False, 'the last run was by version %s of the gate' % s['gate_version']
    if s['plan_sha'] != plan_sha(plan): return False, 'the plan or the model changed after the last run of the assembly gate'
    return (s['verdict'] == 'pass'), '%d open finding(s) of the assembly gate' % len(s['findings'])
