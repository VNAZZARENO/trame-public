"""P11-38 : banc de mesure du rendu SVG des courbes (vrai chart-render.js dans Chromium sans interface, données synthétiques).

Charge contrats.js, axis-x.js et chart-render.js dans une page vide, rend un élément graphique et retourne les coordonnées (pt) de la zone de
tracé (data-chart-parts › plot) et de chaque série (premier / dernier point du tracé). Le verrou navigateur commun est pris par l'appelant
(`verrou_navigateur`) : une seule campagne simultanée pour les trois agents.
"""
import contextlib
import json
import os
import re
import time
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
VERROU = Path(r"C:\dev\TRAME-campagne-navigateur.lock")
PROPRIETAIRE = f"agent3 | P11-38 | pid {os.getpid()} | {time.strftime('%H:%M:%S')}"
SCRIPTS = ("contrats.js", "axis-x.js", "chart-render.js")


@contextlib.contextmanager
def verrou_navigateur(attente_max=1800):
    """Création atomique du verrou commun ; libération seulement si le contenu est encore le nôtre (un tiers l'a déjà supprimé une fois)."""
    debut = time.time()
    while True:
        try:
            fd = os.open(str(VERROU), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, PROPRIETAIRE.encode("utf-8"))
            os.close(fd)
            break
        except FileExistsError:
            if VERROU.exists() and time.time() - VERROU.stat().st_mtime > 7200:
                raise RuntimeError("verrou orphelin (> 2 h) : à signaler, jamais supprimé par un tiers")
            if time.time() - debut > attente_max:
                raise TimeoutError("verrou navigateur occupé")
            time.sleep(15)
    try:
        yield
    finally:
        with contextlib.suppress(OSError):
            if VERROU.read_text(encoding="utf-8") == PROPRIETAIRE:
                VERROU.unlink()


def element(chart_type, series, st=None, w=0.6, h=0.6, x_kind="date"):
    """Élément graphique minimal. series = [(clé, [(date, valeur), ...]), ...] ; st = style (axisX, seriesStyles, ...)."""
    return {"id": "g1", "type": "chart", "layout": {"x": 0.1, "y": 0.1, "width": w, "height": h},
            "style": {"fontSizePt": 11, **(st or {})},
            "content": {"chartType": chart_type, "xKind": x_kind,
                        "series": [{"seriesKey": k, "label": k, "cachedPoints": [{"x": a, "y": b} for a, b in pts]} for k, pts in series]}}


MESURE_JS = r"""
(elt) => {
  const body = document.createElement('div'); document.body.appendChild(body);
  DeckMaker.workspace.charts.render(body, elt);
  const root = body.firstChild, vb = root.getAttribute('viewBox').split(' ').map(Number);
  const parts = JSON.parse(root.getAttribute('data-chart-parts') || '{}');
  const W = vb[2], H = vb[3];
  const series = {};
  root.querySelectorAll('path[data-chart-part="series"]').forEach(p => {
    const d = p.getAttribute('d') || '';
    if (p.getAttribute('fill') !== 'none') return;
    const nums = [...d.matchAll(/([ML])([-\d.]+) ([-\d.]+)/g)].map(m => [parseFloat(m[2]), parseFloat(m[3])]);
    if (nums.length) series[p.getAttribute('data-chart-key')] = { first: nums[0], last: nums[nums.length - 1], n: nums.length, pts: nums };
  });
  const rects = [...root.querySelectorAll('rect')].map(r => ['x', 'y', 'width', 'height'].map(a => parseFloat(r.getAttribute(a))));
  const plot = parts.plot ? { L: parts.plot[0] * W, T: parts.plot[1] * H, R: (parts.plot[0] + parts.plot[2]) * W, B: (parts.plot[1] + parts.plot[3]) * H } : null;
  const ticks = [...root.querySelectorAll('[data-dm-tick]')].map(t => ({ i: t.getAttribute('data-dm-tick'), x: parseFloat(t.getAttribute('x')), t: t.textContent }));
  const xlabels = plot ? [...root.querySelectorAll('g.dm-workspace-chart__label > text')].filter(t => parseFloat(t.getAttribute('y')) >= plot.B + 8)
    .map(t => { const b = t.getBBox(); return { t: t.textContent, x0: b.x, x1: b.x + b.width, anchor: t.getAttribute('text-anchor') }; }) : [];
  return { W, H, plot, series, ticks, xlabels, rects: rects.slice(0, 3) };
}
"""


def mesurer(elements, capture=None):
    """Rend chaque élément (liste) et retourne la liste des mesures. capture = dossier PNG optionnel (SVG intégré dans une page blanche)."""
    from playwright.sync_api import sync_playwright
    sorties = []
    with sync_playwright() as pw:
        nav = pw.chromium.launch()
        page = nav.new_page(viewport={"width": 1000, "height": 700}, device_scale_factor=2)
        page.set_content("<!doctype html><meta charset=utf-8><body style='margin:0;background:#fff'></body>")
        page.evaluate("() => { window.TRAME_PARIS_TODAY = undefined; }")
        for css in ("jetons.css", "workspace-theme.css", "workspace.css", "tableaux-graphiques.css"):
            page.add_style_tag(path=str(RACINE / "static" / "css" / "atelier" / css))
        for s in SCRIPTS:
            page.add_script_tag(path=str(RACINE / "static" / "js" / "atelier" / s))
        for i, elt in enumerate(elements):
            m = page.evaluate(MESURE_JS, elt)
            sorties.append(m)
            if capture:
                Path(capture).mkdir(parents=True, exist_ok=True)
                nom = elt.get("_nom") or f"cas{i}"
                page.evaluate("(e) => { document.body.innerHTML=''; const b=document.createElement('div'); document.body.appendChild(b); DeckMaker.workspace.charts.render(b, e); const s=b.firstChild; s.setAttribute('width', s.viewBox.baseVal.width); s.setAttribute('height', s.viewBox.baseVal.height); s.style.background='#fff'; s.style.display='block'; s.id='cible'; }", elt)
                page.locator("#cible").screenshot(path=str(Path(capture) / f"{re.sub(r'[^A-Za-z0-9_-]', '_', nom)}.png"))
        nav.close()
    return sorties


if __name__ == "__main__":
    import sys
    elts = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    with verrou_navigateur():
        print(json.dumps(mesurer(elts, sys.argv[2] if len(sys.argv) > 2 else None), indent=1))
