"""Le texte ne bouge pas en entrant en édition (F2), sur les 6 premières slides de 2 vrais projets importés."""
import json, sys
from urllib.request import urlopen
from playwright.sync_api import sync_playwright
BASE = 'http://127.0.0.1:7031'
MESURE = """id => { const i = document.querySelector(`.dm-workspace-slide [data-dm-element-id="${id}"] .dm-workspace-text__inner`);
  if (!i) return null; const r = i.getBoundingClientRect(); const g = document.createRange(); g.selectNodeContents(i);
  return [r.left, r.top, r.width, r.height, g.getClientRects().length].map(v => Math.round(v * 10) / 10); }"""
total = bouge = 0; exemples = []
with sync_playwright() as p:
    b = p.chromium.launch(channel='msedge'); pg = b.new_page(viewport={'width': 1600, 'height': 1000})
    pg.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('t'))")
    for pid in ('prj-758241a2d47c', 'prj-c77e3924454c'):
        projet = json.load(urlopen(f'{BASE}/api/projets/{pid}'))
        pg.goto(f'{BASE}/projets/{pid}'); pg.wait_for_selector('.dm-workspace-slide .dm-workspace-el--text')
        for i in range(6):
            pg.locator('[data-ref=thumbList] .dm-workspace-thumb').nth(i).click(); pg.wait_for_timeout(200)
            for e in projet['slides'][i]['elements']:
                if e['kind'] != 'text' or not e['content']['text'].strip():
                    continue
                avant = pg.evaluate(MESURE, e['elementId'])
                pg.locator(f'.dm-workspace-slide [data-dm-element-id="{e["elementId"]}"]').focus()
                pg.keyboard.press('F2')
                pendant = pg.evaluate(MESURE, e['elementId'])
                pg.keyboard.press('Escape')
                total += 1
                if any(abs(a - b_) > 1 for a, b_ in zip(avant, pendant)):
                    bouge += 1; exemples.append((pid[-6:], i + 1, e['content']['text'][:25], avant, pendant))
        print(pid, 'état final :', pg.evaluate("() => document.querySelector('[data-ref=saveText]').textContent"))
    b.close()
print(f'textes mesurés : {total} ; déplacés ou redimensionnés en édition : {bouge}')
for x in exemples[:6]: print('  ', x)
sys.exit(1 if bouge else 0)
