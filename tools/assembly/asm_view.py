"""What a book draws from the assembly gate: the real way in of every part, the tool on every screw, one line of words about them."""
import json, math, os


def read(root):
    p = os.path.join(root, 'gate', 'results', 'assembly', 'steps.json')
    return {s['step']: s for s in json.load(open(p, encoding='utf-8'))['steps'] if s['step']} if os.path.exists(p) else {}


def dims(rules):
    """tool shapes for viewer.html"""
    T = rules['tools']; tip = T['bit']['tip_len']; pb, hh = T['power_body'], T['hand_handle']; k = T['keys']['2.5']
    return dict(power=dict(seg=[[1.45, tip], [T['bit']['r_shank'], 50 - tip], [pb['r'], pb['len']]]), power_long=dict(seg=[[1.45, tip], [T['bit']['r_shank'], 100 - tip], [pb['r'], pb['len']]]),
                hand=dict(seg=[[1.45, T['hand_blade_len']], [hh['r'], hh['len']]]), hand_ball=dict(seg=[[1.45, T['hand_blade_len']], [hh['r'], hh['len']]]),
                l_long=dict(up=k[0], arm=k[1], r=1.45), l_short=dict(up=k[1], arm=k[0], r=1.45))


def ways(rec):
    """{body id: dict(d = straight way out, w = the bends before it, o = when it comes in)}"""
    out = {}; sc = [q for q in (rec or {}).get('screws', []) if q.get('tool') and not q.get('again')]; ps = [p for p in (rec or {}).get('parts', []) if p.get('ok')]
    for o, p in enumerate(reversed(ps)):
        if not p.get('dir'): continue
        w = dict(d=p['dir'], o=o)
        if sc and all(p['name'] in (q.get('before') or []) for q in sc): w['l'] = 1      # it covers the screws: it comes after them
        if p['how'] in ('turn', 'tilt'): w['w'] = dict(p=[[round(x, 3) for x in q] for q in p['path'][:-1]], c=p.get('c', [0, 0, 0]))
        for i in p['ids']: out.setdefault(i, w)
    return out


def tool_at(rec, seat):
    """the tool of the screw whose head sits here: dict(k, p = head top, d = where the tool stands, o = order)"""
    qs = [q for q in (rec or {}).get('screws', []) if q.get('tool') and q.get('seat')]
    if not qs: return None
    o, q = min(enumerate(reversed(qs)), key=lambda iq: math.dist(iq[1]['seat'], seat))
    if math.dist(q['seat'], seat) > 0.3: return None
    return dict(k=q['tool'], p=q['at'], d=(q['note'] or {}).get('dir') or [0, 0, 1], o=o)


def words(rec, rules):
    """['power driver, 50 mm bit x 4', 'hand hex driver, ball end, tilted x 2 (up to 15 deg)', ...]"""
    by, turn = {}, []
    for q in (rec or {}).get('screws', []):
        if not q.get('tool'): continue
        n = q['note'] or {}; b = by.setdefault(q['tool'], [0, 0]); b[0] += 1; b[1] = max(b[1], n.get('tilt') or 0)
        if n.get('turn') and n['turn'][0] not in turn: turn.append(n['turn'][0])
    names = rules['tools']['names']; order = rules['tools']['order']
    return ['%s x %d%s' % (names[k], n, ' (up to %d deg)' % t if t else '') for k, (n, t) in sorted(by.items(), key=lambda kv: order.index(kv[0]))] + ['turn %s by hand to reach them' % j for j in turn]
