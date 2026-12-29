#!/usr/bin/env python3
"""tarkov.dev の JSON API に wiki.json(Wiki 由来の廃止・追加・解放条件)を重ねて ../tasks.json を生成する。  使い方: python3 tools/build.py"""
import json, os, re, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
FILES = 'tasks tasks_ja tasks_en traders traders_ja maps maps_ja items_ja'.split()
def get(name):
    r = urllib.request.Request('https://json.tarkov.dev/regular/' + name, headers={'User-Agent': 'task-list-builder'})
    return json.load(urllib.request.urlopen(r, timeout=60))['data']
HERE = os.path.dirname(os.path.abspath(__file__))
# 公式の日本語訳がない目標の対訳(英語 → 日本語)。原文は e に残す
TR = json.load(open(os.path.join(HERE, 'objectives_ja.json'), encoding='utf-8'))
WIKI = json.load(open(os.path.join(HERE, 'wiki.json'), encoding='utf-8'))
def objective(o, d):
    r = dict(d=TR.get(d, d), c=o.get('count') or 0, q=o['optional'])
    if r['d'] != d: r['e'] = d
    return r
def merge(api):
    W = WIKI
    out = [t for t in api if t['id'] not in W['removed']]
    for t in out:
        ll, n = W['gate'].get(t['id'], [0, 0])
        if ll: t['gl'] = ll
        if n: t['c'] = n
        if ll > 1 and not any(q[0] == t['t'] and q[2] == 'level' for q in t['q']):
            t['q'].append([t['t'], t['tn'], 'level', '>=', ll])
        if ll: t['g'] = t['g'] == 'dialogue'   # 進行カウンターの条件は gate で判定できる
        t['g'] = bool(t['g'])
        if not t['p']: t['p'] = W['prev'].get(t['id'], [])
        if t['id'] in W['note']: t['nt'] = W['note'][t['id']]
        t.update(W['override'].get(t['id'], {}))
        m = re.search(r'New_Beginning_\(Prestige_(\d)\)', urllib.parse.unquote(t['w']))
        if m: t['n'] = t['e'] = f'New Beginning (Prestige {m[1]})'
    # API 側に正式追加されたタスクは API を優先し、進捗を引き継ぐため旧 ID を was に残す
    by = {t['e']: t for t in out}
    alias = {}
    for a in W['add']:
        if a['e'] in by:
            by[a['e']]['was'] = a['id']; alias[a['id']] = by[a['e']]['id']
        else: out.append(a)
    for t in out:
        t['p'] = [[alias.get(i, i), s] for i, s in t['p']]
        t['a'] = [alias.get(i, i) for i in t['a'] if i not in W['removed']]
    return out
def main():
    with ThreadPoolExecutor(8) as ex: D = dict(zip(FILES, ex.map(get, FILES)))
    ja, en, items = D['tasks_ja'], D['tasks_en'], D['items_ja']
    # 日本語名の欄にIDだけが入っていることがあるので、そのときは英語を使う
    txt = lambda k: next((v for v in (ja.get(k), en.get(k)) if v and not re.fullmatch('[0-9a-f]{24}', v)), k)
    trader = lambda i: D['traders_ja'][D['traders'][i]['name']]
    slug = lambda i: D['traders'][i]['normalizedName']
    mapname = lambda i: D['maps_ja'][D['maps']['maps'][i]['name']]
    item = lambda i: items.get(i + ' Name', i)
    out = []
    for t in D['tasks']['tasks'].values():
        fr, ob = t['finishRewards'] or {}, t['objectives']
        # 昼夜などの別バージョンは同名なので、マップは表示名でまとめる
        maps = dict.fromkeys(mapname(i) for i in [t['map']] + [m for o in ob for m in o.get('maps') or []] if i)
        out.append(dict(
            id=t['id'], n=txt(t['name']), e=en.get(t['name'], ''), t=slug(t['trader']), tn=trader(t['trader']),
            m=list(maps), l=t['minPlayerLevel'] or 0, x=t['experience'] or 0, f=t['factionName'], k=t['kappaRequired'], w=t['wikiLink'],
            p=[[r['task'], r['status']] for r in t['taskRequirements']],
            q=[[slug(r['trader']), trader(r['trader']), r['requirementType'], r['compareMethod'], r['value']] for r in t['traderRequirements']],
            g=next((o['type'] for o in t.get('otherRequirements') or []), ''), pr=bool(t.get('requiredPrestige')),
            a=[c['task'] for c in t['failConditions'] if c['type'] == 'taskStatus' and 'complete' in c['status']],
            o=[objective(o, txt(o['description'])) for o in ob],
            i=[[item(o['items'][0]), len(o['items']), o['count'], o['foundInRaid']] for o in ob if o['type'] == 'giveItem' and o['items'] and not o['optional']],
            r=dict(s=[[trader(s['trader']), s['standing']] for s in fr.get('traderStanding') or []],
                   i=[[item(i['item']), i['count']] for i in fr.get('items') or []],
                   u=[[trader(u['trader']), u['level'], item(u['item'])] for u in fr.get('offerUnlock') or []],
                   t=[trader(i) for i in fr.get('traderUnlock') or []],
                   c=[item(c['item']) for c in fr.get('craftUnlock') or []])))
    out = merge(out)
    assert len(out) > 200, len(out)
    p = os.path.join(HERE, '..', 'tasks.json')
    # LL1〜4に必要なPMCレベル(解放順の計算に使う)
    ll = {t['normalizedName']: [l['requiredPlayerLevel'] for l in t['levels']] for t in D['traders'].values() if [l['level'] for l in t['levels']] == [1, 2, 3, 4]}
    head = json.dumps({'patch': WIKI['version'], 'date': WIKI['checked'], 'll': ll}, ensure_ascii=False)[:-1]
    with open(p, 'w', encoding='utf-8') as f:
        f.write(head + ', "tasks": [\n' + ',\n'.join(json.dumps(t, ensure_ascii=False, separators=(',', ':')) for t in out) + '\n]}\n')
    print(len(out), 'tasks', os.path.getsize(p), 'bytes')
    for d in {o['d'] for t in out for o in t['o'] if not re.search('[ぁ-んァ-ヶ一-龠]', o['d'])}: print('未翻訳:', d)
main()
