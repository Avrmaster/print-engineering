"""What a book draws from the assembly gate: the checked motion of a step, the tools, one line of words about them."""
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


def play(rec, plan):
    """the checked motion of a step (asm_play.py) with the joints it turns, for viewer.html"""
    p = (rec or {}).get('play')
    if not p: return None
    used = {e['turn'][0] for e in p['seq'] if e.get('turn')}
    return dict(p, joints={j['name']: dict(at=j['at'], axis=j['axis'], ids=j['moves']) for j in plan.get('joints', []) if j['name'] in used}) if used else p


def words(rec, rules):
    """['power driver, 50 mm bit x 4', 'hand hex driver, ball end, tilted x 2 (up to 15 deg)', ...]"""
    by, turn = {}, []
    for q in (rec or {}).get('screws', []):
        if not q.get('tool'): continue
        n = q['note'] or {}; b = by.setdefault(q['tool'], [0, 0]); b[0] += 1; b[1] = max(b[1], n.get('tilt') or 0)
        if n.get('turn') and n['turn'][0] not in turn: turn.append(n['turn'][0])
    names = rules['tools']['names']; order = rules['tools']['order']
    return ['%s x %d%s' % (names[k], n, ' (up to %d deg)' % t if t else '') for k, (n, t) in sorted(by.items(), key=lambda kv: order.index(kv[0]))] + ['turn %s by hand to reach them' % j for j in turn]
