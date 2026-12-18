"""Double-clic sur des mots de vrais textes importés, à 2 niveaux de zoom, sans rien enregistrer."""
import json, re, sys
from urllib.request import urlopen
from playwright.sync_api import sync_playwright
BASE, PID = 'http://127.0.0.1:7031', 'prj-c77e3924454c'   # « 6 - MODELE FUND_H »
projet = json.load(urlopen(f'{BASE}/api/projets/{PID}'))
JS_MOT = open(sys.argv[1], encoding='utf-8').read().split('JS_MOT = """')[1].split('"""')[0]
ok = ko = 0; echecs = []
with sync_playwright() as p:
    b = p.chromium.launch(channel='msedge'); pg = b.new_page(viewport={'width': 1600, 'height': 1000})
    pg.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('t'))")
    pg.goto(f'{BASE}/projets/{PID}'); pg.wait_for_selector('.dm-workspace-slide .dm-workspace-el--text')
    for zoom in ('ajusté', '200 %'):
        if zoom == '200 %':
            pg.evaluate("() => { const s = document.querySelector('.dm-workspace-statusbar select, [data-ref=status] select'); if (s) { const o=[...s.options].find(o=>/200/.test(o.textContent)); if (o) { s.value=o.value; s.dispatchEvent(new Event('change',{bubbles:true})); } } }")
            pg.wait_for_timeout(400)
        for i in range(4):
            pg.locator('[data-ref=thumbList] .dm-workspace-thumb').nth(i).click(); pg.wait_for_timeout(250)
            for e in projet['slides'][i]['elements']:
                if e['kind'] != 'text':
                    continue
                mots = re.findall(r'[A-Za-zÀ-ÿ]{4,}', e['content']['text'])
                if not mots:
                    continue
                pt = pg.evaluate(JS_MOT, [e['elementId'], mots[0]])
                if not pt or not pt['ok'] or not (0 < pt['x'] < 1600 and 0 < pt['y'] < 1000):
                    continue
                pg.mouse.dblclick(pt['x'], pt['y'])
                s = pg.evaluate("() => ({sel: String(getSelection()), ed: !!document.activeElement && document.activeElement.isContentEditable})")
                if s['ed'] and s['sel'] == mots[0]: ok += 1
                else: ko += 1; echecs.append((zoom, i + 1, mots[0], s))
                pg.keyboard.press('Escape')
    sale = pg.evaluate("() => document.querySelector('[data-ref=saveText]').textContent")
    b.close()
rot = sum(1 for s in projet['slides'] for e in s['elements'] if e['kind'] == 'text' and (e['layout'].get('rotation') or 0))
print(f'mots sélectionnés au double-clic : {ok} réussis, {ko} échecs ; état après Échap : {sale} ; textes pivotés dans le projet : {rot}')
for x in echecs[:8]: print('  ECHEC', x)
