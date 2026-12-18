"""Host side of the screw gate: what `gate.py check --gate screw [PART ...]` runs.

One read-only Fusion call (screw_fusion.py) measures every modelled screw at its seat; screw_core.judge() decides.
Findings belong to the printed part under the head. Settings of a project (gate/settings.json, optional):

    "screw": {"limits": {...},                                          merged over rules/screw.json, key by key
              "skip": ["part", ...],
              "accept": [{"part", "near": [x, y, z], "within_mm", "codes": ["no_recess"], "why": who decided it and why}]}

Results: gate/results/screw/<part>.json and _summary.json. Exit 0 every checked part passes, 1 findings, 4 not run."""
import json, os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import screw_core  # noqa: E402


def check(root, names, gate, as_json=False):
    import fusion_rpc
    rules_all = gate.load_rules('screw')
    sp = os.path.join(root, 'gate', 'settings.json')
    settings = json.loads(gate.text(sp)) if os.path.exists(sp) else {}
    mine = settings.get('screw') or {}
    rules = gate.merge(rules_all, {k: v for k, v in mine.items() if k not in ('accept', 'skip')})
    with open(os.path.join(root, 'fusion', 'parts.json'), encoding='utf-8') as f:
        pcfg = json.load(f)
    here = {n: p for n, p in pcfg['parts'].items() if not p.get('doc') or p['doc'] == pcfg.get('doc')}
    unknown = [n for n in names if n not in pcfg['parts']]
    if unknown:
        print('not in fusion/parts.json: %s' % ', '.join(unknown)); return 4
    for n in names or pcfg['parts']:
        if n not in here:
            print('%s is in document %s: the gate reads one document per run (%s); skipped' % (n, pcfg['parts'][n]['doc'], pcfg.get('doc')))
    skip = set(settings.get('skip') or []) | set(mine.get('skip') or [])
    todo = [n for n in (names or here) if n in here and n not in skip]
    specs = [dict({k: v for k, v in p.items() if k in ('component', 'path', 'body')}, name=n) for n, p in here.items()]
    t0 = time.time()
    try:
        facts = fusion_rpc.run_job(gate.text(os.path.join(HERE, 'screw_fusion.py')), {'doc': pcfg.get('doc'), 'all_parts': specs,
                                   'names': todo if names else None, 'rules': rules}, write=False, timeout=180, name='screw')
    except fusion_rpc.FusionError as e:
        print('the gate could not run: %s' % e); return 4
    t_fusion = time.time() - t0
    errors = [e for e in facts['errors'] if e['part'] in todo]
    todo = [n for n in todo if n in facts['bodies']]
    mine_screws = [s for s in facts['screws'] if s.get('host') in todo or (not s.get('host') and (not names or s.get('touches') in todo))]
    res = screw_core.judge(mine_screws, rules, mine.get('accept') or [])
    stamp = {'project': os.path.basename(root), 'gate': 'screw', 'gate_version': gate.plugin_version(), 'rules_sha': gate.sha(rules_all),
             'settings_sha': gate.sha(mine), 'doc': facts['doc'], 'doc_version': facts['version'], 'doc_modified': facts['modified'],
             'checked_at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}
    out_dir = os.path.join(root, 'gate', 'results', 'screw'); os.makedirs(out_dir, exist_ok=True)
    keep = ('name', 'seat', 'out', 'washers', 'seat_off', 'under', 'wall', 'top', 'rim')
    failed = 0
    for n in todo:
        fs = [f for f in res['findings'] if f['part'] == n]; failed += bool(fs)
        rec = dict(stamp, part=n, body=facts['bodies'][n], verdict='fail' if fs else 'pass', findings=fs,
                   accepted=[f for f in res['accepted'] if f['part'] == n],
                   screws=[{k: s.get(k) for k in keep} for s in mine_screws if s.get('host') == n])
        with open(os.path.join(out_dir, n + '.json'), 'w', encoding='utf-8') as fh:
            json.dump(rec, fh, indent=1, ensure_ascii=False); fh.write('\n')
    codes, why = {}, {}
    for f in res['findings']:
        codes[f['code']] = codes.get(f['code'], 0) + 1
    for s in res['not_checked']:
        why.setdefault(s['why'], []).append(s['screw'])
    summary = dict(stamp, parts=len(todo), failed=failed, screws=len(mine_screws), findings=len(res['findings']), codes=codes,
                   accepted=len(res['accepted']), not_checked=res['not_checked'], no_shank=facts['odd'], errors=errors, fusion_s=round(t_fusion, 2))
    with open(os.path.join(out_dir, '_last_run.json' if names else '_summary.json'), 'w', encoding='utf-8') as fh:
        json.dump(summary, fh, indent=1, ensure_ascii=False); fh.write('\n')
    if as_json:
        print(json.dumps({'summary': summary, 'findings': res['findings']}, indent=1, ensure_ascii=False))
    else:
        print('screw gate %s on %s v%d%s: %d parts, %d screws, %d not checked  [Fusion %.1f s]' % (
            stamp['gate_version'], facts['doc'], facts['version'], ' + unsaved changes' if facts['modified'] else '', len(todo),
            len(mine_screws), len(res['not_checked']), t_fusion))
        for e in errors:
            print('ERROR %s: %s' % (e['part'], e['error']))
        if facts['odd']:
            print('NOT CHECKED %d screw(s) with no shank found: %s' % (len(facts['odd']), '; '.join(facts['odd'][:5])))
        for w, ss in sorted(why.items(), key=lambda kv: -len(kv[1])):
            print('NOT CHECKED x%-3d %s (%s)' % (len(ss), w, ss[0]))
        for line in gate.group_lines(res['findings']):
            print(line)
        for f in res['accepted']:
            print('%s  accepted %s at (%s): %s' % (f['part'], f['code'], ', '.join('%.2f' % x for x in f['at']), f['accepted']))
        print('PASS %d, FAIL %d of %d parts; %d findings (%s). Results: %s' % (len(todo) - failed, failed, len(todo), len(res['findings']),
              ', '.join('%s %d' % kv for kv in sorted(codes.items())), os.path.relpath(out_dir, root)))
    if errors:
        return 4
    return 1 if res['findings'] else 0
