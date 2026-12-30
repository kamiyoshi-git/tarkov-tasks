#!/usr/bin/env python3
"""tarkov.dev の JSON API に wiki.json(Wiki 由来の廃止・追加・解放条件)を重ねて ../tasks.json と ../maps.json、../maps/*.svg を生成する。  使い方: python3 tools/build.py"""
import json, os, re, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
FILES = 'tasks tasks_ja tasks_en traders traders_ja maps maps_ja maps_en items_ja items_en hideout hideout_ja hideout_en'.split()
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
VAGUE = re.compile(r'(アイテム|注射器|生地|装備品|テープ|ナイフ) を渡す')
def objective(o, d, en, maps, item, foes):
    # wiki.json の ja は、公式の日本語文の誤りや不足を直したもの。直したときも原文(英語)を添える
    r = dict(d=WIKI['ja'].get(d) or TR.get(d, d), c=o.get('count') or 0, q=o['optional'])
    if r['d'] != d: r['e'] = en if d in WIKI['ja'] and en else d
    # 「アイテム を渡す」だけでは何か分からないので、品物が1つに決まっていれば名前を入れる
    if VAGUE.fullmatch(d) and len(o.get('items') or []) == 1: r['d'] = item(o['items'][0]) + ' を渡す'
    # 地図上の位置: [地図, 横, 縦, 階の番号, 階の名前]
    z = [[z['map'], z['position']] for z in o.get('zones') or []] + [[l['map'], p] for l in o.get('possibleLocations') or [] for p in l['positions']]
    z = [[maps[i].key] + maps[i].pin(p) for i, p in z if i in maps]
    z = [list(p) for p in sorted(set(map(tuple, z))) if inside(p)]   # 元データの順番は毎回変わるので、並べ直して差分を減らす
    if z: r['z'] = z
    # 必要な鍵: [[いずれか1本でよい鍵, ...], ...] / 倒す相手(ボスなど特定の敵だけ)
    if o.get('requiredKeys'): r['k'] = [[[i, item(i)] for i in g] for g in o['requiredKeys']]
    who = o.get('targetNames') or []
    foe = list(dict.fromkeys(foes[n] for n in who if n in foes))
    if foe and not {'Marksman', 'Savage'} & set(who): r['b'] = foe
    return r
def merge(api, item):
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
        for i, (d, e) in W['text'].get(t['id'], {}).items(): t['o'][int(i)].update(d=d, e=e)   # 目標の文の訂正(目標の番号ごと)
        for i, n in W['more'].get(t['id'], []):   # tarkov.dev にまだない納品アイテム(レイド内発見が1個ずつ)
            if all(x[0] != item(i) for x in t['i']):
                t['o'].append(dict(d=f'レイド内で見つけた {item(i)} を渡す', c=1, q=False, e=f'Hand over the found in raid item: {n}')); t['i'].append([item(i), 1, 1, True])
        if t['id'] in W['eod']: t.update(ed=1, tag='EoD限定')
        for i, z in W['pos'].get(t['id'], {}).items(): t['o'][int(i)]['z'] = z   # 地図上の位置の訂正(目標の番号ごと)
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
        if t['id'] in W['diff']: t['df'] = W['diff'][t['id']]   # 出典どうしで食い違う点や、未確認の点
        t['p'] = [[alias.get(i, i), s] for i, s in t['p']]
        t['a'] = [alias.get(i, i) for i in t['a'] if i not in W['removed']]
    return out
# 地図に出す敵: 内部名 → (表示名, boss か mob か, 補足)。ここにないもの(サンタなど)は出さない。補足はWikiによる
MOB = {'bossBully': ('Reshala', 'boss', ''), 'bossKilla': ('Killa', 'boss', ''), 'bossKojaniy': ('Shturman', 'boss', ''), 'bossGluhar': ('Glukhar', 'boss', ''),
       'bossSanitar': ('Sanitar', 'boss', ''), 'bossTagilla': ('Tagilla', 'boss', ''), 'bossKnight': ('Knight(Goons)', 'boss', '出現するマップは3.5〜5時間ごとに入れ替わる'), 'bossZryachiy': ('Zryachiy', 'boss', '護衛2人'),
       'bossBoar': ('Kaban', 'boss', ''), 'bossKolontay': ('Kollontay', 'boss', ''), 'bossPartisan': ('Partisan', 'boss', ''),
       'sectantPriest': ('カルト', 'mob', 'ゲーム内時間の22:00〜7:00だけ出現'), 'exUsecFree': ('ローグ', 'mob', ''), 'PmcBot': ('レイダー', 'mob', ''),
       'blackDivision': ('Black Division', 'mob', ''), 'vsRF': ('RUAF(ロシア軍)', 'mob', ''), 'vsRFSniper': ('RUAF(ロシア軍)', 'mob', ''), 'Sentry': ('RUAF(ロシア軍)', 'mob', '')}
ALSO = {'ExUsec': 'exUsecFree', 'sectantWarrior': 'sectantPriest'}   # タスクの対象名では別名になっているもの
VARIANT = {'factory': '昼', 'night-factory': '夜', 'ground-zero-21': 'レベル21以上'}
PLACE = {('reserve', 'Glukhar'): 'Wikiでは White Queen にも出現(位置のデータなし)', ('factory', 'Tagilla'): 'マップのどこにでもいる可能性がある',
         ('factory', 'カルト'): 'マップのどこにでもいる可能性がある', ('ground-zero', 'カルト'): 'マップのどこにでもいる可能性がある'}   # マップごとの補足(Wikiによる)
NAMED = ('followerBigPipe', 'followerBirdEye', 'followerBoarClose1', 'followerBoarClose2')
def leaders(api):
    """タスクで倒す相手の内部名 → 地図での表示名。護衛は、そのボスの名前にする"""
    r = {}
    for m in api.values():
        for e in m['bosses']:
            if MOB.get(e['mob'], ('', ''))[1] == 'boss':
                for x in e['escorts']: r[x['mob']] = MOB[e['mob']][0]
    return {**r, **{k: MOB[v][0] for k, v in ALSO.items()}, **{k: v[0] for k, v in MOB.items()}}
def variants(m, base):
    return [k for k in dict.fromkeys([m.key, *(m.d.get('altMaps') or [])]) if k in base and (k == m.key or k in VARIANT)]
def chance(es, end):
    """同じ場所に出る条件をまとめる。例: 昼 35%、夜 60% / 60%(開始約15分後)"""
    g = {}
    for v, e in es:
        t = e['spawnTime'] or 0
        when = 'スイッチ作動時' if e['spawnTrigger'] else '時刻は不明' if t > end * 60 else f'開始約{round(t / 60)}分後' if t >= 60 else ''
        g.setdefault((v, when), []).append(round(e['spawnChance'] * 100))
    r = []
    for (v, when), c in g.items():
        note = '、'.join(x for x in (when, f'{len(c)}グループ' if len(c) > 1 else '') if x)
        r.append(f"{v + ' ' if v else ''}{min(c)}{f'〜{max(c)}' if max(c) > min(c) else ''}%{f'({note})' if note else ''}")
    return '、'.join(dict.fromkeys(r))
def guards(es, D):
    names, lo, hi = {}, [], []
    for e in es:
        a = [(x['mob'], [c['count'] for c in x['amount']] or [0]) for x in e['escorts']]
        names.update({D['maps_ja'].get(D['maps']['mobs'][m]['name'], m): 1 for m, _ in a if m in NAMED})
        lo.append(sum(min(c) for m, c in a if m not in NAMED)); hi.append(sum(max(c) for m, c in a if m not in NAMED))
    boss = MOB[es[0]['mob']][1] == 'boss'
    lo, hi = min(lo) + (not boss), max(hi) + (not boss)
    n = f"{lo}{f'〜{hi}' if hi > lo else ''}人"
    return '、'.join([*names, *([f'護衛{n}'] if hi else [])]) if boss else f'1グループ{n}' if hi > 1 else ''
def enemies(m, api, base, D):
    zones, roam = {}, {}
    for key in variants(m, base):
        for e in api[base[key]]['bosses']:
            if e['mob'] not in MOB: continue
            n = MOB[e['mob']][0]
            if not e['spawnLocations']: roam.setdefault(n, []).append((VARIANT.get(key, ''), e))
            for z in e['spawnLocations']: zones.setdefault((n, z['name']), []).append((VARIANT.get(key, ''), e, z))
    out, end = [], api[base[m.key]]['raidDuration']
    for (n, _), es in zones.items():
        e, z = es[0][1:]
        ps = list({(p['x'], p['z']): p for _, _, z in es for p in z['positions']}.values())
        if not ps: continue
        cx, cz = (sum(p[k] for p in ps) / len(ps) for k in 'xz')
        mid = min(ps, key=lambda p: (p['x'] - cx) ** 2 + (p['z'] - cz) ** 2)   # 代表点は、実際の出現地点のうち中央に近いもの
        note = '。'.join(x for x in ('ボスは1レイドに1人だけ出現' if m.key == 'terminal' and MOB[e['mob']][1] == 'boss' else MOB[e['mob']][2], PLACE.get((m.key, n), '')) if x)
        floor = m.pin(mid)[2:] if len({m.pin(p)[2] for p in ps}) == 1 else [-1, '複数の階']
        out.append([MOB[e['mob']][1], n, chance([(v, e) for v, e, _ in es], end), round(z['chance'] * 100), note, guards([e for _, e, _ in es], D), *m.at(mid), *floor, [m.at(p) for p in ps]])
    return sorted(out, key=lambda b: (b[0], b[1], b[6:8])), [f'{n} {chance(es, end)}' for n, es in sorted(roam.items())]
def doors(m, api, base, D, item, mapname):
    """鍵で開く扉: [種類, 鍵のid, 鍵の名前, 英語名, Wikiに載っているか, 横, 縦, 階の番号, 階の名前]"""
    en = lambda i: D['items_en'].get(i + ' Name', '')
    here, known = {plain(n) for n in WIKI['keys'].get(mapname(base[m.key]), [])}, {plain(n) for v in WIKI['keys'].values() for n in v}
    out = {}
    for key in variants(m, base):
        for l in api[base[key]]['locks']:
            k = plain(en(l['key']))
            # Wikiで「別のマップの鍵」「使う扉がない鍵」とされているものは、使われていない扉とみなして出さない
            if k in known and k not in here: continue
            at = m.pin(l['position'])
            out.setdefault((l['key'], *at), [l['lockType'], l['key'], item(l['key']), en(l['key']), k in here, *at])
    ids, have = {plain(v): k[:-5] for k, v in D['items_en'].items() if k.endswith(' Name')}, {plain(d[3]) for d in out.values()}
    lost = [n for n in WIKI['keys'].get(mapname(base[m.key]), []) if plain(n) not in have]
    return list(out.values()), [item(ids[plain(n)]) if plain(n) in ids else n for n in lost]
def write_maps(charts, api, base, D, mapname, item):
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
        foes, roam = enemies(m, api, base, D)
        locks, nokey = doors(m, api, base, D, item, mapname)
        out.append(dict(k=m.key, n=mapname(base[m.key]), s=m.svg, w=float(w), h=float(h), f=m.floors, x=ex, l=lb, u=[known[k] for k in lost], b=foes, br=roam, d=locks, du=nokey))
    out.sort(key=lambda m: m['n'])
    with open(os.path.join(root, 'maps.json'), 'w', encoding='utf-8') as f:
        f.write('[\n' + ',\n'.join(json.dumps(m, ensure_ascii=False, separators=(',', ':')) for m in out) + '\n]\n')
    print(len(out), 'maps')
MONEY = ('5449016a4bdc2d6f028b456f', '569668774bdc2da2298b4568', '5696686a4bdc2da3298b456a')
def write_hideout(D, item, slug, trader):
    """hideout.json: items = {id: [日本語名, 英語名, お金なら1]}、st = 設備。lv[n] が Lv.n+1 の条件(i 素材 [id, 個数, レイド内発見か]、s 設備、q LL、k スキル、h 建設の秒数)"""
    ja, en, H, W = D['hideout_ja'], D['hideout_en'], D['hideout'], WIKI['hideout']
    items, out = {}, []
    for s in H.values():
        k, lv = s['normalizedName'], []
        assert [l['level'] for l in s['levels']] == list(range(1, len(s['levels']) + 1)), k
        for l in s['levels']:
            for r in l['itemRequirements']: items[r['item']] = [item(r['item']), D['items_en'].get(r['item'] + ' Name', '')] + [1] * (r['item'] in MONEY)
            lv.append(dict(i=[[r['item'], r['count'], int(bool(r['attributes'].get('foundInRaid')))] for r in sorted(l['itemRequirements'], key=lambda r: (r['item'] in MONEY, -r['count']))],
                s=[[H[r['station']]['normalizedName'], r['level']] for r in l['stationLevelRequirements'] if r['station'] != s['id']],
                q=[[slug(r['trader']), trader(r['trader']), r['value']] for r in l['traderRequirements']],
                k=[[ja.get(r['skill'], r['skill']), r['level']] for r in l['skillRequirements']], h=l['constructionTime'], w=W['hours'].get(f"{k} {l['level']}", 0)))
        out.append(dict(k=k, n=ja.get(s['name']) or en[s['name']], e=en[s['name']], min=W['min'].get(k, 0), ed=int(k in W['edition']), nt=W['note'].get(k, ''), lv=lv))
    out.sort(key=lambda s: s['k'] == 'christmas-tree')
    J = lambda x: json.dumps(x, ensure_ascii=False, separators=(',', ':'))
    with open(os.path.join(HERE, '..', 'hideout.json'), 'w', encoding='utf-8') as f:
        f.write('{"items":' + J(items) + ',"st":[\n' + ',\n'.join(map(J, out)) + '\n]}\n')
    print(len(out), 'hideout stations', sum(len(s['lv']) for s in out), 'levels')
    return [s['k'] for s in out], [i for i in items if i not in MONEY]
def write_ids(new):
    """ids.json: 進捗をQRコードに詰めるときの番号表(t タスク、h 設備、i 素材)。番号は端末どうしで共通なので、並びは変えず、増えた分を後ろに足すだけにする"""
    p = os.path.join(HERE, '..', 'ids.json')
    ids = json.load(open(p, encoding='utf-8')) if os.path.exists(p) else {}
    ids = {k: list(dict.fromkeys(ids.get(k, []) + v)) for k, v in new.items()}
    with open(p, 'w', encoding='utf-8') as f:
        f.write('{' + ',\n'.join(json.dumps(k) + ':' + json.dumps(v, separators=(',', ':')) for k, v in ids.items()) + '}\n')
    print('ids', {k: len(v) for k, v in ids.items()})
def main():
    with ThreadPoolExecutor(8) as ex: D = dict(zip(FILES, ex.map(get, FILES)))
    ja, en, items = D['tasks_ja'], D['tasks_en'], D['items_ja']
    # 日本語名の欄にIDだけが入っていることがあるので、そのときは英語を使う
    txt = lambda k: next((v for v in (ja.get(k), en.get(k)) if v and not re.fullmatch('[0-9a-f]{24}', v)), k)
    trader = lambda i: D['traders_ja'][D['traders'][i]['name']]
    slug = lambda i: D['traders'][i]['normalizedName']
    # チュートリアル用の Ground Zero は、別のマップとして扱わない
    mapname = lambda i: D['maps_ja'][D['maps']['maps'][i]['name']].replace(' チュートリアル', '')
    # 武器の標準構成の名前に付く「デフォルト」は、ゲーム内の表記にないので省く
    item = lambda i: re.sub(r' (デフォルト|Default)$', '', items.get(i + ' Name') or D['items_en'].get(i + ' Name', i))
    api = D['maps']['maps']
    base = {m['normalizedName']: i for i, m in api.items()}
    chart, charts, foes = {}, [], leaders(api)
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
            o=[objective(o, txt(o['description']), en.get(o['description'], ''), chart, item, foes) for o in ob],
            i=[[item(o['items'][0]), len(o['items']), o['count'], o['foundInRaid']] for o in ob if o['type'] == 'giveItem' and o['items'] and not o['optional']],
            r=dict(s=[[trader(s['trader']), s['standing']] for s in fr.get('traderStanding') or []],
                   i=[[item(i['item']), i['count']] for i in fr.get('items') or []],
                   u=[[trader(u['trader']), u['level'], item(u['item'])] for u in fr.get('offerUnlock') or []],
                   t=[trader(i) for i in fr.get('traderUnlock') or []],
                   c=[item(c['item']) for c in fr.get('craftUnlock') or []])))
    out = merge(out, item)
    assert len(out) > 200, len(out)
    p = os.path.join(HERE, '..', 'tasks.json')
    # LL1〜4に必要なPMCレベル(解放順の計算に使う)
    ll = {t['normalizedName']: [l['requiredPlayerLevel'] for l in t['levels']] for t in D['traders'].values() if [l['level'] for l in t['levels']] == [1, 2, 3, 4]}
    head = json.dumps({'patch': WIKI['version'], 'date': WIKI['checked'], 'll': ll}, ensure_ascii=False)[:-1]
    with open(p, 'w', encoding='utf-8') as f:
        f.write(head + ', "tasks": [\n' + ',\n'.join(json.dumps(t, ensure_ascii=False, separators=(',', ':')) for t in out) + '\n]}\n')
    print(len(out), 'tasks', os.path.getsize(p), 'bytes')
    for d in set(WIKI['ja']) - set(ja.values()): print('不要になった訳の訂正:', d)
    write_maps(charts, api, base, D, mapname, item)
    h, i = write_hideout(D, item, slug, trader)
    write_ids(dict(t=[t['id'] for t in out], h=h, i=i))
    for d in {o['d'] for t in out for o in t['o'] if not re.search('[ぁ-んァ-ヶ一-龠]', o['d'])}: print('未翻訳:', d)
main()
