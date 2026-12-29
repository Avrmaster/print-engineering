"""The picture instruction of a project, from the same plan the assembly gate judged: `gate.py assembly-book` -> assembly/book.html, one file.

Grey is built, colour is what the step adds. Each picture plays: the parts come in the way the gate found free, the screws go in with the tool
that reaches them. HARD GATE: no book while the assembly gate has an open finding, or judged another plan than this one."""
import base64, collections, html, json, math, os, re, sys

COL = ['#3f8f8b', '#c26a2d', '#5b6fb5', '#8a5a9e', '#5d8a3c', '#b0485a']; GREY = '#b9bec6'
KIND = {'screw': '#c0392b', 'washer': '#8d949e', 'nut': '#8d949e', 'dowel': '#8d949e', 'insert': '#c9963a', 'belt': '#2b2e33', 'soft': '#2b2e33'}
CSS = """
:root{--bg:#f3f4f6;--card:#fff;--ink:#1b1f26;--mute:#5c6470;--line:#d9dde3;--pic:#e9ecf0}
@media(prefers-color-scheme:dark){:root:not([data-theme=light]){--bg:#14171c;--card:#1c2027;--ink:#eceff3;--mute:#a0a8b4;--line:#2d333d;--pic:#dfe3e8}}
:root[data-theme=dark]{--bg:#14171c;--card:#1c2027;--ink:#eceff3;--mute:#a0a8b4;--line:#2d333d;--pic:#dfe3e8}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 system-ui,sans-serif}.wrap{max-width:900px;margin:0 auto;padding:32px 16px 64px}
h1{font-size:30px;line-height:1.2;margin:0 0 8px}h2{font-size:21px;margin:40px 0 12px}p{margin:0 0 8px;max-width:70ch}.mute{color:var(--mute);font-size:14px}
ol{list-style:none;margin:0;padding:0}li{background:var(--card);border:1px solid var(--line);border-radius:10px;margin:0 0 16px;overflow:hidden}
.h{display:flex;gap:12px;padding:14px 16px 10px}.n{flex:none;width:30px;height:30px;border-radius:50%;color:#fff;font-weight:700;display:grid;place-items:center}.t{font-weight:650}.d{color:var(--mute);font-size:15px}
.step-img{position:relative;aspect-ratio:16/9;background:var(--pic)}.off{position:absolute;inset:0;display:grid;place-items:center;padding:24px;text-align:center;font-size:14px;color:#5c6470}.live .off{display:none}
.v3d{position:absolute;inset:0;width:100%;height:100%;touch-action:pan-y}
.v3d-bar{position:absolute;right:8px;top:8px;display:flex;gap:6px;font-size:12px;color:#444b55}.v3d-bar button{font:inherit;border:1px solid #b9bec6;border-radius:6px;background:#fff;color:#1b1f26;padding:2px 8px;cursor:pointer}
.c{display:flex;flex-wrap:wrap;gap:6px;padding:10px 16px 14px}.c span{border:1px solid var(--line);border-radius:6px;padding:2px 8px;font-size:13px}.c .tool{color:var(--mute)}
table{border-collapse:collapse;font-size:14px}td,th{text-align:left;padding:4px 14px 4px 0;border-bottom:1px solid var(--line)}
"""


def data(plan, V, I, recs, dims):
    """(book3d.json, base64 of the meshes) for viewer.html"""
    import numpy as np
    import asm_view
    from asm_core import unit
    B = {b['id']: b for b in plan['bodies']}; order, index, steps = [], {}, []
    chs = list(dict.fromkeys(s.get('ch', '') for s in plan['steps'])); pts = lambda i: V[B[i]['v0']:B[i]['v0'] + B[i]['vn']]
    held = collections.defaultdict(list)
    for b in plan['bodies']:
        if b['kind'] == 'insert' and b.get('host'): held[b['host']].append(b['id'])
    for s in plan['steps']:
        rec = recs.get(s['name']); ways = asm_view.ways(rec); rows = []; col = COL[chs.index(s.get('ch', '')) % len(COL)]
        def row(i, style, c, mo=None):
            if i not in index: index[i] = len(order); order.append(i)
            rows.append([index[i], style, c] + ([mo] if mo else []))
        slide = {}
        for i in s['new']:
            w = ways.get(i); d = unit(w['d']) if w else -unit(s['into']) if s.get('into') else np.array([0., 0, 1]); z = pts(i) @ d; slide[i] = (d, float(np.ptp(z)), w)
        far = max([25.0] + [L + 10 for _, L, _ in slide.values()])
        for i in s['old']:
            if i in slide: continue
            for k in [i] + held[i]: row(k, 'old', GREY)
        for i in s['new']:
            d, _, w = slide[i]; mo = dict(s=[round(float(x) * far, 2) for x in d], **{k: w[k] for k in ('w', 'o', 'l') if w and k in w})
            b = B[i]; row(i, 'new', KIND.get(b['kind']) or (b.get('color') if not b.get('printed') else None) or col, mo)
            for k in held[i]: row(k, 'new', KIND['insert'], mo)
        for i in s['hw']:
            b = B[i]; a = unit(b['axis']); p = np.asarray(b['pos'], float); tool = asm_view.tool_at(rec, b['pos']) if b['kind'] == 'screw' else None
            ex = 14.0 if b['kind'] == 'screw' else 9.0; P = (p - a * ex).round(2).tolist()
            row(i, 'fast', KIND[b['kind']] if b['kind'] in KIND else '#8d949e', dict(m=(a * ex).round(2).tolist(), p=P, a=a.round(4).tolist(), k=b['kind'], s=[0, 0, 0], x=1, **({'t': tool} if tool else {})))
        v = s.get('view')
        if not v:                                                    # look at the side the parts come from, a little from above
            d = next(iter(slide.values()))[0] if slide else np.array([0., 0, 1]); v = [round(math.degrees(math.atan2(d[1], d[0]))) + 35 if abs(d[2]) < .9 else -50, 25 if d[2] > -.5 else -25]
        steps.append(dict(name=s['name'], ch=s.get('ch', ''), view=dict(az=v[0], el=v[1], room=0.17, focus='all' if len(s['old']) < 3 else 'new'), items=rows))
    A = np.vstack([pts(i) for i in order]); org = A.min(0); scale = np.maximum(A.max(0) - org, 1e-6) / 65535.0; blob, table = bytearray(), []
    for i in order:
        b = B[i]; q = (np.round((pts(i) - org) / scale) - 32768).astype('<i2').tobytes(); q += b'\0' * (-len(q) % 4); big = b['vn'] >= 65536
        t = I[b['i0']:b['i0'] + b['in']].astype('<u4' if big else '<u2').tobytes(); t += b'\0' * (-len(t) % 4)
        table.append(dict(id=i, v=len(blob), nv=b['vn'], i=len(blob) + len(q), ni=b['in'], i32=big)); blob += q + t
    return dict(org=org.tolist(), scale=scale.tolist(), meshes=table, steps=steps, tools=dims), base64.b64encode(bytes(blob)).decode()


def short(n): return re.sub(r'\s*\(.*\)|\s*#\d+$', '', n).strip()


def main(root, gate):
    import asm_gate
    asm_gate.ensure(); import asm_view
    sp = os.path.join(root, 'gate', 'settings.json'); mine = (json.loads(gate.text(sp)) if os.path.exists(sp) else {}).get('assembly') or {}
    path = os.path.join(root, mine.get('plan', 'assembly/plan.json'))
    if not os.path.exists(path): print('no plan: run gate.py assembly first'); return 4
    ok, why = asm_gate.verdict(root, path, gate.plugin_version())
    if not ok: print('NO BOOK: %s. Run gate.py assembly.' % why); return 1
    plan, V, I = asm_gate.load(path); recs = asm_view.read(root); rules = gate.merge(gate.load_rules('assembly'), mine.get('rules')); e = html.escape
    meta, b64 = data(plan, V, I, recs, asm_view.dims(rules)); B = {b['id']: b for b in plan['bodies']}; s0 = json.load(open(os.path.join(root, 'gate', 'results', 'assembly', '_summary.json'), encoding='utf-8'))
    out = ['<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>%s</title><style>%s</style></head><body><div class="wrap">' % (e(plan.get('title') or 'Build book'), CSS),
           '<h1>%s</h1><p>%s</p><p class="mute">Grey is built, colour is what the step adds. Drag a picture to turn it. Assembly gate %s, %s: %d steps, every part has a way in, every screw takes a tool%s.</p>'
           % (e(plan.get('title') or 'Build book'), e(plan.get('lede') or ''), e(s0['gate_version']), s0['checked_at'][:10], s0['steps'], ', %d named exceptions' % len(s0['accepted']) if s0['accepted'] else '')]
    ins = collections.Counter((B[b['host']]['name'], short(b['name'])) for b in plan['bodies'] if b['kind'] == 'insert' and b.get('host') and B[b['host']].get('printed', True))
    if ins: out.append('<h2>First: heat-set inserts</h2><p>On the bench, into the bare parts.</p><table><tr><th>Part</th><th>Inserts</th></tr>%s</table>' % ''.join('<tr><td>%s</td><td>%d × %s</td></tr>' % (e(p), n, e(k)) for (p, k), n in sorted(ins.items())))
    ch, n = None, 0; chs = list(dict.fromkeys(s.get('ch', '') for s in plan['steps']))
    for s in plan['steps']:
        if s.get('ch', '') != ch:
            if ch is not None: out.append('</ol>')
            ch = s.get('ch', ''); out.append('<h2>%s</h2><ol>' % e(ch)); n = 0
        n += 1; hw = collections.Counter(short(B[i]['name']) for i in s['hw'])
        chips = ''.join('<span>%d × %s</span>' % (c, e(k)) for k, c in sorted(hw.items())) + ''.join('<span class="tool">%s</span>' % e(w.replace(' x ', ' × ')) for w in asm_view.words(recs.get(s['name']), rules))
        out.append('<li><div class="h"><div class="n" style="background:%s">%d</div><div><div class="t">%s</div><div class="d">%s</div></div></div><div class="step-img" data-step="%s"><div class="off">The 3D pictures load three.js from the web: open the page with internet access.</div></div>%s</li>'
                   % (COL[chs.index(ch) % len(COL)], n, e(s['title']), e(s.get('text', '')), e(s['name']), '<div class="c">%s</div>' % chips if chips else ''))
    out.append('</ol></div><script id="book3d" type="application/json">%s</script><script id="book3d-b64" type="text/plain">%s</script>' % (json.dumps(meta, separators=(',', ':')).replace('</', '<\\/'), b64))
    out.append(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'viewer.html'), encoding='utf-8').read() + '</body></html>')
    p = os.path.join(root, 'assembly', 'book.html'); os.makedirs(os.path.dirname(p), exist_ok=True); open(p, 'w', encoding='utf-8').write(''.join(out))
    print('%s: %d steps, %.1f MB' % (os.path.relpath(p, root), len(plan['steps']), os.path.getsize(p) / 1e6)); return 0
