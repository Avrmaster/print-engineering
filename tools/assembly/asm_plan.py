"""The generic way to a plan, for a project without a book of its own: Fusion bodies + assembly/steps.json -> assembly/plan.json

assembly/steps.json, written by hand (or by Claude) in the order of the build:
  {"doc": "Robot Arm Toolheads", "title": "...", "lede": "...", "skip": ["regex of body paths to leave out"], "printed": ["glob"],
   "kinds": {"glob of body name": "belt" | "soft" | "part" | "screw" ...},
   "fits": [{"parts": ["glob"], "tol": 1.6, "why": "snaps into its clip"}],
   "joints": [{"name", "at": [x,y,z], "axis": [x,y,z], "angles": [..], "moves": ["glob"]}],
   "steps": [{"name": "s1", "chapter": "Tool mount", "title": "...", "text": "...",
              "on": ["glob: what is built and takes the new part"], "add": ["glob: new parts"], "with": ["glob: screws, washers, nuts of this step"],
              "into": [0, 0, -1], "view": [az, el]}]}
A glob matches the body name or its path (component:1/body)."""
import fnmatch, json, os, re
import numpy as np

HARDWARE = [('insert', r'(?i)^insert|heat.?set'), ('washer', r'(?i)washer|shim DIN|DIN 125|DIN 9021|DIN 988'), ('nut', r'(?i)\bM\d+ nut\b|\bnut M\d|DIN 934|DIN 985'), ('dowel', r'(?i)^dowel|DIN 6325|DIN 7\b'),
            ('screw', r'(?i)\bM\d+(\.\d)?x\d+|wood screw|self-tapper'), ('belt', r'(?i)GT2.*belt|belt.*GT2|timing belt'), ('soft', r'(?i)cable tie|sleeve \(|leads|wire')]
HEAD = [('socket', r'DIN 912|ISO 4762'), ('button', r'ISO 7380'), ('set', r'DIN 913|DIN 914|DIN 916|set screw'), ('flat', r'ISO 10642|DIN 7991'), ('countersunk', r'(?i)wood|countersunk'), ('pan', r'ISO 7049|DIN 7981'), ('hex', r'DIN 933|DIN 931|ISO 4017')]


def match(b, pats): return any(fnmatch.fnmatchcase(b['name'], p) or fnmatch.fnmatchcase(b['id'], p) for p in pats)


def fastener(b, V):
    """seat, axis (the way it goes in), length, head: from the mesh along the axis Fusion gave"""
    a = np.array(b['ax']); o = np.array(b['on']); q = V - o; z = q @ a; r = np.sqrt(np.maximum(0, (q * q).sum(1) - z * z)); lo, hi = z.min(), z.max()
    rec = dict(axis=a.tolist(), pos=(o + a * (lo + hi) / 2).tolist(), len=round(float(hi - lo), 2), od=round(float(2 * r.max()), 2))
    m = re.search(r'\bM(\d+(?:\.\d)?)', b['name']); rec['size'] = 'M' + m.group(1) if m else None
    if b['kind'] == 'screw':
        n = re.search(r'x(\d+(?:\.\d)?)', b['name'][m.start():] if m else b['name']); L = float(n.group(1)) if n else hi - lo
        top = r[z > hi - 0.6].max(), r[z < lo + 0.6].max(); head = next((h for h, p in HEAD if re.search(p, b['name'])), 'socket')
        if head == 'set': top = (z > hi - 1.2).sum(), (z < lo + 1.2).sum()        # no head: the socket end has more corners
        if top[0] > top[1]: a = -a; lo, hi = -hi, -lo                        # the wide end is the head; the axis points to the tip
        rec.update(axis=a.tolist(), len=L, head=head, wood=bool(re.search('(?i)wood', b['name'])), pos=(o + a * (hi - (L if head not in ('flat', 'countersunk') else hi - lo))).tolist())
    return rec


def hosts(bodies, V):
    """which part an insert sits in: the part with most surface round it"""
    from scipy.spatial import cKDTree
    parts = [b for b in bodies if b['kind'] == 'part']; box = [(V[b['v0']:b['v0'] + b['vn']].min(0), V[b['v0']:b['v0'] + b['vn']].max(0)) for b in parts]
    for b in bodies:
        if b['kind'] != 'insert': continue
        W = V[b['v0']:b['v0'] + b['vn']]; c = (W.min(0) + W.max(0)) / 2; best = (0, None)
        for p, (lo, hi) in zip(parts, box):
            if np.all(c > lo - 1) and np.all(c < hi + 1):
                n = int((np.linalg.norm(V[p['v0']:p['v0'] + p['vn']] - c, axis=1) < 4.5).sum())
                if n > best[0]: best = (n, p['id'])
        b['host'] = best[1]


def export(root, rpc, here):
    s = json.load(open(os.path.join(root, 'assembly', 'steps.json'), encoding='utf-8')); out = os.path.join(root, 'assembly')
    facts = rpc.run_job(open(os.path.join(here, 'asm_fusion.py'), encoding='utf-8').read(), dict(doc=s['doc'], skip=s.get('skip'), hardware=HARDWARE, bin=os.path.join(out, 'model.bin')), write=False, timeout=300, name='assembly')
    json.dump(facts, open(os.path.join(out, 'model.json'), 'w', encoding='utf-8'), ensure_ascii=False)
    return facts


def make(root):
    """model.json + steps.json -> plan.json; a glob that finds nothing stops it"""
    d = os.path.join(root, 'assembly'); s = json.load(open(os.path.join(d, 'steps.json'), encoding='utf-8')); m = json.load(open(os.path.join(d, 'model.json'), encoding='utf-8'))
    P = np.fromfile(os.path.join(d, 'model.bin'), '<f4', count=m['pos_bytes'] // 4).reshape(-1, 3); bs = m['bodies']
    for b in bs:
        b['kind'] = next((k for g, k in (s.get('kinds') or {}).items() if match(b, [g])), b['kind']); b['printed'] = b['kind'] == 'part' and not b['name'].startswith('ref ') and '/' in b['id'] and not b['id'].startswith('ref ')
        g = b['groups'][0]; b['v0'], b['vn'] = g[0], g[1]
        if b['kind'] not in ('part', 'belt', 'soft') and 'ax' in b: b.update(fastener(b, P[g[0]:g[0] + g[1]].astype(float)))
        elif b['kind'] not in ('part', 'belt', 'soft'): b['kind'] = 'part'
    hosts(bs, P.astype(float)); bad = []
    def ids(pats, where):
        out = []
        for p in pats or []:
            f = [b['id'] for b in bs if match(b, [p]) and b['kind'] != 'insert']
            if not f: bad.append('%s: "%s" matches no body' % (where, p))
            out += [x for x in f if x not in out]
        return out
    steps = [dict(name=x['name'], ch=x.get('chapter', ''), title=x['title'], text=x.get('text', ''), view=x.get('view'), old=ids(x.get('on'), x['name']), new=ids(x.get('add'), x['name']),
                  hw=ids(x.get('with'), x['name']), **({'into': x['into']} if x.get('into') else {})) for x in s['steps']]
    joints = [dict(j, moves=ids(j['moves'], 'joint ' + j['name'])) for j in s.get('joints', [])]
    units = {}                                                       # a bought thing of several bodies in one component is one piece
    for b in bs:
        if b['kind'] in ('part', 'soft') and b['comp'].startswith('ref ') and not b['comp'].startswith('ref HW'): units.setdefault(b['id'].rsplit('/', 1)[0], []).append(b['id'])
    if bad: raise SystemExit('\n'.join(bad))
    p = dict(format=1, title=s.get('title'), lede=s.get('lede'), doc=m['doc'], doc_version=m['version'], bin='model.bin', pos_bytes=m['pos_bytes'], bodies=bs, steps=steps, joints=joints, fits=s.get('fits', []), ignore=s.get('ignore', []), units=[u for u in units.values() if len(u) > 1])
    json.dump(p, open(os.path.join(d, 'plan.json'), 'w', encoding='utf-8'), ensure_ascii=False); return p
