"""The judge of the screw gate: pure Python, no Fusion. judge(screws, rules, accept) takes the facts of
screw_fusion.py and returns {"findings", "accepted", "not_checked"}; every finding names one screw at one place.

Per screw whose head sits on a printed part: recess = how high the part stands round the head (or its washer) minus the
head's top. Below 0 the head stands proud."""


def _dist(a, b):
    return sum((x - y) ** 2 for x, y in zip(a, b)) ** 0.5


def why_not(s, rules):
    """Why a screw is not judged, or None."""
    L = rules['limits']
    if not s.get('host'):
        if s.get('on'):
            return 'on a body that is no printed part of fusion/parts.json: %s' % s['on'][0]
        return 'less than half of the ring under the head is plastic of %s' % s['touches'] if s.get('touches') else 'nothing of the printed parts under the head'
    if s.get('seat_off') is None or s['seat_off'] < -L['seat_far']:
        return 'the head does not rest on %s (something else is between)' % s['host']
    if s.get('rim', 1.0) < 0.5:
        return 'the head is wider than the end of %s it sits on (a sleeve): no room for a counterbore' % s['host']
    return None


def judge(screws, rules, accept=()):
    L = rules['limits']; tol = L['tolerance']; lo, hi = L['recess_min'], L['recess_max']
    findings, accepted, skipped = [], [], []
    for s in screws:
        w = why_not(s, rules)
        if w:
            skipped.append({'screw': s['name'], 'at': s['seat'], 'why': w}); continue
        out = []

        def add(code, value, measured, expected, fix):
            out.append({'part': s['host'], 'code': code, 'screw': s['name'], 'at': s['seat'], 'out': s['out'], 'value_mm': value,
                        'measured': measured, 'expected': expected, 'fix': fix})

        size = '%s %s head D%.1f x %.2f' % (s['size'], s['std'], s['head_d'], s['head_h'])
        buried = s['seat_off'] >= rules['probe']['seat_look']
        if buried:
            add('head_in_plastic', s['seat_off'], '%s stands in the plastic of %s' % (size, s['host']), 'free room for the whole head',
                'cut the counterbore, or delete the screw if it is a leftover of an old version')
        elif abs(s['seat_off']) > L['seat_tolerance']:
            add('seat_off', s['seat_off'], 'the head is drawn %.2f %s its real seat' % (abs(s['seat_off']), 'below' if s['seat_off'] > 0 else 'above'),
                'the head touches the seat (+-%.1f)' % L['seat_tolerance'], 'move the screw body onto the seat and check that its length still fits the insert')
        if not buried:
            hits = [h[0] for h in s.get('hits') or []]
            if hits:
                add('head_clash', None, '%s + %.1f of clearance meets plastic of %s' % (size, rules['probe']['radial_clearance'], ', '.join(hits)),
                    'nothing within %.1f of the head' % rules['probe']['radial_clearance'], 'widen the counterbore or move the screw')
            recess = round(s['wall'] - s['top'], 2)
            if not (s['washers'] and not L['recess_on_washer']):
                want = 'head top %.1f..%.1f below the surface' % (lo, hi)
                deep = 'counterbore %.2f deep (head %.2f + %.1f), the seat stays where it is' % (s['top'] + lo, s['top'], lo)
                if s['wall'] <= tol:
                    add('no_recess', recess, 'no counterbore: the %s stands %.2f proud' % (size, -recess), want,
                        deep + ': raise the part round the head, or sink the seat if %.1f stays under it and the screw length fits' % L['under_min'])
                elif recess < -tol:
                    add('head_proud', recess, 'counterbore %.2f deep, the %s stands %.2f proud' % (s['wall'], size, -recess), want, deep)
                elif recess < lo - tol:
                    add('recess_short', recess, 'head top only %.2f below the surface' % recess, want, deep)
                elif recess > hi + tol:
                    add('recess_deep', recess, 'head top %s%.2f below the surface' % ('more than ' if s['wall'] >= rules['probe']['wall_max'] - rules['probe']['step'] else '', recess), want, 'a longer standard screw with the seat raised by the same amount')
            if s['under'] < L['under_min'] - tol:
                add('thin_under_head', s['under'], '%.2f of plastic under the %s' % (s['under'], size), 'at least %.1f' % L['under_min'],
                    'raise the seat or thicken the part under it')
        for f in out:
            a = next((a for a in accept if a.get('part') == f['part'] and f['code'] in (a.get('codes') or [])
                      and _dist(a['near'], f['at']) <= a.get('within_mm', 1.0)), None)
            if a:
                accepted.append(dict(f, accepted=a.get('why', '')))
            else:
                findings.append(f)
    return {'findings': findings, 'accepted': accepted, 'not_checked': skipped}
