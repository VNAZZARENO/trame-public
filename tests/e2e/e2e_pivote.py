"""Double-clic sur un mot de textes pivotés importés (projet FUND_H)."""
import json, re, sys
from urllib.request import urlopen
from playwright.sync_api import sync_playwright
BASE, PID = 'http://127.0.0.1:7031', 'prj-c77e3924454c'
projet = json.load(urlopen(f'{BASE}/api/projets/{PID}'))
JS_MOT = open(sys.argv[1], encoding='utf-8').read().split('JS_MOT = """')[1].split('"""')[0]
cas = [(i, e) for i, s in enumerate(projet['slides']) for e in s['elements']
       if e['kind'] == 'text' and (e['layout'].get('rotation') or 0) and re.search(r'[A-Za-zÀ-ÿ]{4,}', e['content']['text'])]
ok = 0; essais = []
with sync_playwright() as p:
    b = p.chromium.launch(channel='msedge'); pg = b.new_page(viewport={'width': 1600, 'height': 1000})
    pg.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('t'))")
    pg.goto(f'{BASE}/projets/{PID}'); pg.wait_for_selector('.dm-workspace-slide .dm-workspace-el--text')
    for i, e in cas[:10]:
        pg.locator('[data-ref=thumbList] .dm-workspace-thumb').nth(i).click(); pg.wait_for_timeout(200)
        mot = re.findall(r'[A-Za-zÀ-ÿ]{4,}', e['content']['text'])[0]
        pt = pg.evaluate(JS_MOT, [e['elementId'], mot])
        if not pt or not pt['ok']:
            essais.append((i + 1, e['layout']['rotation'], mot, 'non cliquable (recouvert)')); continue
        pg.mouse.dblclick(pt['x'], pt['y'])
        sel = pg.evaluate("() => String(getSelection())")
        ok += sel == mot; essais.append((i + 1, e['layout']['rotation'], mot, sel))
        pg.keyboard.press('Escape')
    b.close()
print(f'textes pivotés dans le projet : {len(cas)} ; testés : {len(essais)} ; mot sélectionné : {ok}')
for x in essais: print('  ', x)
