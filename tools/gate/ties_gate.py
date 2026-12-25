"""Host side of the tie-slot gate: what `gate.py check --gate ties [PART ...]` runs.

One read-only Fusion call (ties_core.py + ties_fusion.py) finds and measures every cable tie slot; ties_core.judge()
decides. Settings of a project (gate/settings.json, optional):

    "ties": {"limits": {...},                                       merged over rules/ties.json, key by key
             "skip": ["part", ...],
             "expect": {"part": 2},                                 how many slots the part has: a lost slot is a finding
             "not_a_slot": [{"part", "near": [x, y, z], "within_mm", "why"}],      a passage of that size for something else
             "accept": [{"part", "near", "within_mm", "codes": ["mouth_blocked"], "why": who decided it and why}]}

Results: gate/results/ties/<part>.json (its slots with them: overhang-slice looks for support inside each) and
_summary.json. Exit 0 every checked part passes, 1 findings, 4 not run."""
import json, os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import overhang_core, ties_core  # noqa: E402

OWN = ('accept', 'skip', 'expect', 'not_a_slot', 'why')


def check(root, names, gate, as_json=False):
    import fusion_rpc
    rules_all = gate.load_rules('ties')
    sp = os.path.join(root, 'gate', 'settings.json')
    settings = json.loads(gate.text(sp)) if os.path.exists(sp) else {}
    mine = settings.get('ties') or {}
    rules = gate.merge(rules_all, {k: v for k, v in mine.items() if k not in OWN})
    with open(os.path.join(root, 'fusion', 'parts.json'), encoding='utf-8') as f:
        pcfg = json.load(f)
    allp = pcfg['parts']; unknown = [n for n in names if n not in allp]
    if unknown:
        print('not in fusion/parts.json: %s' % ', '.join(unknown)); return 4
    skip = set(settings.get('skip') or []) | set(mine.get('skip') or []); specs = []
    for n in names or allp:
        p = allp[n]
        if n in skip:
            continue
        if p.get('doc') and p['doc'] != pcfg.get('doc'):
            print('%s is in document %s: the gate reads one document per run (%s); skipped' % (n, p['doc'], pcfg.get('doc'))); continue
        face, _ = overhang_core.bed_faces(p)
        specs.append(dict({k: v for k, v in p.items() if k in ('component', 'path', 'body')}, name=n, down=overhang_core.AXES[face] if face else None))
    src = ''.join(gate.text(os.path.join(HERE, f)) + '\n' for f in ('ties_core.py', 'ties_fusion.py'))
    t0 = time.time()
    try:
        facts = fusion_rpc.run_job(src, {'doc': pcfg.get('doc'), 'parts': specs, 'rules': rules}, write=False, timeout=300, name='ties')
    except fusion_rpc.FusionError as e:
        print('the gate could not run: %s' % e); return 4
    t_fusion = time.time() - t0; todo = [s['name'] for s in specs if s['name'] in facts['bodies']]
    res = ties_core.judge(facts['slots'], rules, mine.get('accept') or [], mine.get('not_a_slot') or [], mine.get('expect'), todo)
    stamp = {'project': os.path.basename(root), 'gate': 'ties', 'gate_version': gate.plugin_version(), 'rules_sha': gate.sha(rules_all),
             'settings_sha': gate.sha(mine), 'doc': facts['doc'], 'doc_version': facts['version'], 'doc_modified': facts['modified'],
             'checked_at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}
    out_dir = os.path.join(root, 'gate', 'results', 'ties'); os.makedirs(out_dir, exist_ok=True)
    others = [(s['part'], s['at']) for s in res['not_a_slot']]; failed, codes = 0, {}
    for n in todo:
        fs = [f for f in res['findings'] if f['part'] == n]; failed += bool(fs)
        rec = dict(stamp, part=n, body=facts['bodies'][n], verdict='fail' if fs else 'pass', findings=fs,
                   accepted=[f for f in res['accepted'] if f['part'] == n],
                   slots=[s for s in facts['slots'] if s['part'] == n and (n, s['at']) not in others],
                   not_a_slot=[s for s in res['not_a_slot'] if s['part'] == n])
        with open(os.path.join(out_dir, n + '.json'), 'w', encoding='utf-8') as fh:
            json.dump(rec, fh, indent=1, ensure_ascii=False); fh.write('\n')
    for f in res['findings']:
        codes[f['code']] = codes.get(f['code'], 0) + 1
    summary = dict(stamp, parts=len(todo), failed=failed, slots=res['slots'], findings=len(res['findings']), codes=codes, accepted=len(res['accepted']),
                   not_a_slot=len(res['not_a_slot']), errors=facts['errors'], fusion_s=round(t_fusion, 2),
                   setup_s=facts['times'].get('around'), probes_s=round(facts['times'].get('probes', 0), 1),
                   slowest=sorted(((n, t) for n, t in facts['times'].items() if isinstance(t, list)), key=lambda q: -sum(q[1][:2]))[:8])
    with open(os.path.join(out_dir, '_last_run.json' if names else '_summary.json'), 'w', encoding='utf-8') as fh:
        json.dump(summary, fh, indent=1, ensure_ascii=False); fh.write('\n')
    if as_json:
        print(json.dumps({'summary': summary, 'findings': res['findings'], 'slots': facts['slots']}, indent=1, ensure_ascii=False))
    else:
        print('tie-slot gate %s on %s v%d%s: %d parts, %d slots in %d parts  [Fusion %.1f s]' % (
            stamp['gate_version'], facts['doc'], facts['version'], ' + unsaved changes' if facts['modified'] else '', len(todo),
            sum(res['slots'].values()), len(res['slots']), t_fusion))
        for e in facts['errors']:
            print('ERROR %s: %s' % (e['part'], e['error']))
        if res['slots']:
            print('slots: %s' % ', '.join('%s %d' % kv for kv in sorted(res['slots'].items())))
        for s in facts['slots']:
            if s.get('hidden'):
                print('NOT CHECKED %s: hidden in the document, but in the way of the tie at (%s): %s. Show it if it belongs to the machine' % (
                    s['part'], ', '.join('%.1f' % x for x in s['at']), ', '.join(s['hidden'])))
        for line in gate.group_lines(res['findings']):
            print(line)
        for f in res['accepted']:
            print('%s  accepted %s at (%s): %s' % (f['part'], f['code'], ', '.join('%.2f' % x for x in f['at']), f['accepted']))
        print('PASS %d, FAIL %d of %d parts; %d findings (%s). Results: %s' % (len(todo) - failed, failed, len(todo), len(res['findings']),
              ', '.join('%s %d' % kv for kv in sorted(codes.items())), os.path.relpath(out_dir, root)))
    if facts['errors']:
        return 4
    return 1 if res['findings'] else 0
