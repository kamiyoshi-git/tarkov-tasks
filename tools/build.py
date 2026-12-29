#!/usr/bin/env python3
"""tarkov.dev の JSON API に wiki.json(Wiki 由来の廃止・追加・解放条件)を重ねて ../tasks.json と ../maps.json、../maps/*.svg を生成する。  使い方: python3 tools/build.py"""
import json, os, re, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
FILES = 'tasks tasks_ja tasks_en traders traders_ja maps maps_ja maps_en items_ja'.split()
GH = 'https://raw.githubusercontent.com/the-hideout/'
def fetch(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'task-list-builder'}), timeout=60).read()
def get(name):
    return json.loads(fetch('https://json.tarkov.dev/regular/' + name))['data']
HERE = os.path.dirname(os.path.abspath(__file__))
# 公式の日本語訳がない目標の対訳(英語 → 日本語)。原文は e に残す
TR = json.load(open(os.path.join(HERE, 'objectives_ja.json'), encoding='utf-8'))
WIKI = json.load(open(os.path.join(HERE, 'wiki.json'), encoding='utf-8'))
FLOOR = {'2nd Floor': '2階', '3rd Floor': '3階', '4th Floor': '4階', '5th Floor': '5階', 'Second Level': '2階', 'Underground': '地下', 'Garage': '地下',
         'Tunnels': '地下', 'Bunkers': '地下', 'Technical': '地下'}
# The Lab は SVG に合う座標が公開されていないので、鍵付き扉と容器の位置から合わせた値を使う(数mずれることがある)
LAB = {'svgPath': '/Labs.svg', 'svgLayer': 'First_Level', 'svgBounds': [[-291.6, -446.5], [-94.0, -214.6]], 'coordinateRotation': 270}
LAB_FLOOR = {'Second Level': 'Second_Level', 'Technical': 'Technical_Level'}
plain = lambda s: re.sub(r'\W', '', (s or '').lower().replace("smugglers'", "smuggler's"))
class Map:
    """tarkov.dev の地図1枚。ゲーム内の座標を、SVG 上の位置(左上を0、右下を1000とした千分率)と階に直す"""
    def __init__(s, key, d):
        s.key, s.d, s.rot = key, d, d['coordinateRotation']
        s.svg = d['svgPath'].rsplit('/', 1)[1]
        a, b = (s.turn(*p) for p in d.get('svgBounds') or d['bounds'])
        s.x0, s.y0, s.x1, s.y1 = min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1])
        s.floors = [['1階' if key == 'the-lab' else '地上', d['svgLayer']]]
        s.levels = []   # (階の番号, 階の名前, 高さと範囲)
        for l in d.get('layers') or []:
            n = FLOOR[l['name']]
            if l.get('svgLayer'): s.floors.append([n, l['svgLayer']])
            s.levels.append((len(s.floors) - 1 if l.get('svgLayer') else 0, n, l['extents']))
    def turn(s, x, z):
        return {90: (-z, -x), 180: (-x, z), 270: (z, x)}[s.rot]
    def at(s, p):
        X, Y = s.turn(p['x'], p['z'])
        return [round((X - s.x0) / (s.x1 - s.x0) * 1000), round((Y - s.y0) / (s.y1 - s.y0) * 1000)]
    def floor(s, p):
        for i, n, ex in s.levels:
            for e in ex:
                if e['height'][0] <= p['y'] < e['height'][1] and (not e.get('bounds') or any(
                        min(a[0], b[0]) <= p['x'] <= max(a[0], b[0]) and min(a[1], b[1]) <= p['z'] <= max(a[1], b[1]) for a, b, *_ in e['bounds'])):
                    return [i, n]
        return [0, '']
    def pin(s, p):
        i, n = s.floor(p)
        return s.at(p) + [i, n]
def inside(p):
    return -30 <= p[1] <= 1030 and -30 <= p[2] <= 1030
def objective(o, d, maps):
    r = dict(d=TR.get(d, d), c=o.get('count') or 0, q=o['optional'])
    if r['d'] != d: r['e'] = d
    # 地図上の位置: [地図, 横, 縦, 階の番号, 階の名前]
    z = [[z['map'], z['position']] for z in o.get('zones') or []] + [[l['map'], p] for l in o.get('possibleLocations') or [] for p in l['positions']]
    z = [[maps[i].key] + maps[i].pin(p) for i, p in z if i in maps]
    z = [list(p) for p in dict.fromkeys(map(tuple, z)) if inside(p)]
    if z: r['z'] = z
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
def write_maps(charts, api, base, D, mapname):
    root = os.path.join(HERE, '..'); os.makedirs(os.path.join(root, 'maps'), exist_ok=True)
    en, ja = D['maps_en'], D['maps_ja']
    out = []
    for m in charts:
        svg = fetch(GH + 'tarkov-dev-svg-maps/main/' + m.svg).decode('utf-8')
        assert not re.search(r'<script|<foreignObject|<image|\son\w+\s*=|href\s*=\s*"(?!#)', svg), m.svg
        assert all(f'id="{g}"' in svg for _, g in m.floors), m.svg
        w, h = re.search(r'viewBox="0 0 ([\d.]+) ([\d.]+)"', svg).groups()
        with open(os.path.join(root, 'maps', m.svg), 'w', encoding='utf-8', newline='') as f: f.write(svg)
        # tarkov.dev には使われていない出口も入っているので、Wiki に載っている名前だけを残す
        a, ex, known = api[base[m.key]], [], {plain(n): n for n in WIKI['exits'][m.key]}
        for e in a['extracts']:
            n, j = en.get(e['name'], e['name']), ja.get(e['name'], '')
            if plain(n) not in known: continue
            # 日本語データの出口名は古い英語名のことがある。違うときだけ j に残す
            ex.append([e['faction'], n, j if plain(j) != plain(n) else ''] + m.pin(e['position']))
        lost = sorted(set(known) - {plain(e[1]) for e in ex})
        ex += [['transit', mapname(t['map']), ''] + m.pin(t['position']) for t in a['transits']]
        lb = [[l['text'], *m.at({'x': l['position'][0], 'z': l['position'][1]})] for l in m.d.get('labels') or []]
        out.append(dict(k=m.key, n=mapname(base[m.key]), s=m.svg, w=float(w), h=float(h), f=m.floors, x=ex, l=lb, u=[known[k] for k in lost]))
    out.sort(key=lambda m: m['n'])
    with open(os.path.join(root, 'maps.json'), 'w', encoding='utf-8') as f:
        f.write('[\n' + ',\n'.join(json.dumps(m, ensure_ascii=False, separators=(',', ':')) for m in out) + '\n]\n')
    print(len(out), 'maps')
def main():
    with ThreadPoolExecutor(8) as ex: D = dict(zip(FILES, ex.map(get, FILES)))
    ja, en, items = D['tasks_ja'], D['tasks_en'], D['items_ja']
    # 日本語名の欄にIDだけが入っていることがあるので、そのときは英語を使う
    txt = lambda k: next((v for v in (ja.get(k), en.get(k)) if v and not re.fullmatch('[0-9a-f]{24}', v)), k)
    trader = lambda i: D['traders_ja'][D['traders'][i]['name']]
    slug = lambda i: D['traders'][i]['normalizedName']
    mapname = lambda i: D['maps_ja'][D['maps']['maps'][i]['name']]
    item = lambda i: items.get(i + ' Name', i)
    api = D['maps']['maps']
    base = {m['normalizedName']: i for i, m in api.items()}
    chart, charts = {}, []
    for g in json.loads(fetch(GH + 'tarkov-dev/main/src/data/maps.json')):
        for d in g['maps']:
            if g['normalizedName'] == 'the-lab' and d.get('projection') == 'interactive':
                d = {**d, **LAB, 'layers': [{**l, 'svgLayer': LAB_FLOOR[l['name']]} for l in d['layers']]}
            if d.get('projection') == 'interactive' and d.get('svgPath'):
                m = Map(g['normalizedName'], d); charts.append(m)
                for k in [m.key, *(d.get('altMaps') or [])]:
                    if k in base: chart[base[k]] = m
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
            o=[objective(o, txt(o['description']), chart) for o in ob],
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
    write_maps(charts, api, base, D, mapname)
    for d in {o['d'] for t in out for o in t['o'] if not re.search('[ぁ-んァ-ヶ一-龠]', o['d'])}: print('未翻訳:', d)
main()
