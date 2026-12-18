"""P12-01 : mesure des colonnes du vrai chart-render.js (données synthétiques)."""
import contextlib
import json
import os
import time
import tempfile
from calendar import monthrange
from datetime import date, timedelta
from pathlib import Path

from playwright.sync_api import sync_playwright

RACINE = Path(__file__).resolve().parents[2]
VERROU = Path(os.environ.get("TRAME_VERROU_NAVIGATEUR", str(Path(tempfile.gettempdir()) / "TRAME-campagne-navigateur.lock")))
PROPRIETAIRE = f"p12-01 | graphiques-combines | pid {os.getpid()} | {time.strftime('%Y-%m-%d %H:%M:%S')}"
SCRIPTS = ("contrats.js", "axis-x.js", "chart-render.js")

MESURE = r"""
(elt) => {
  const body = document.createElement('div');
  document.body.appendChild(body);
  DeckMaker.workspace.charts.render(body, elt);
  const root = body.firstChild;
  const vb = root.getAttribute('viewBox').split(' ').map(Number);
  const parts = JSON.parse(root.getAttribute('data-chart-parts') || '{}');
  const W = vb[2], H = vb[3];
  const plot = parts.plot ? { L: parts.plot[0] * W, T: parts.plot[1] * H, R: (parts.plot[0] + parts.plot[2]) * W, B: (parts.plot[1] + parts.plot[3]) * H } : null;
  const cols = [...root.querySelectorAll('rect[data-chart-part="series"]')].map(r => ({
    k: r.getAttribute('data-chart-key'), x: +r.getAttribute('x'), w: +r.getAttribute('width'), h: +r.getAttribute('height')
  }));
  const lines = [...root.querySelectorAll('path[data-chart-part="series"]')].filter(p => p.getAttribute('fill') === 'none').map(p => {
    const nums = [...(p.getAttribute('d') || '').matchAll(/[ML]([-\d.]+) ([-\d.]+)/g)].map(m => [+m[1], +m[2]]);
    return { k: p.getAttribute('data-chart-key'), n: nums.length, first: nums[0] || null, last: nums[nums.length - 1] || null };
  });
  body.remove();
  return { W, H, plot, cols, lines };
}
"""


@contextlib.contextmanager
def verrou():
    # Un orchestrateur peut déléguer son verrou au processus enfant direct, sans seconde acquisition.
    parent = os.environ.get("TRAME_VERROU_NAVIGATEUR_PID")
    delegue = False
    if parent == str(os.getppid()):
        try:
            owner = json.loads(VERROU.read_text(encoding="utf-8"))
            delegue = isinstance(owner, dict) and str(owner.get("pid")) == parent
        except (OSError, ValueError):
            pass
    if delegue:
        yield
        return
    debut = time.time()
    while True:
        try:
            fd = os.open(str(VERROU), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, PROPRIETAIRE.encode())
            os.close(fd)
            break
        except FileExistsError:
            if time.time() - debut > 120:
                raise TimeoutError(VERROU.read_text(encoding="utf-8", errors="replace"))
            time.sleep(5)
    try:
        yield
    finally:
        with contextlib.suppress(OSError):
            if VERROU.read_text(encoding="utf-8") == PROPRIETAIRE:
                VERROU.unlink()


def fins(y1, m1, n):
    out, y, m = [], y1, m1
    for _ in range(n):
        out.append(f"{y:04d}-{m:02d}-{monthrange(y, m)[1]:02d}")
        m += 1
        if m == 13:
            m, y = 1, y + 1
    return out


def element(chart_type, series, st=None, w=0.48, h=0.42):
    return {"id": "g1", "type": "chart", "layout": {"x": 0.1, "y": 0.1, "width": w, "height": h},
            "style": {"fontSizePt": 11, "showTitle": True, "title": "Nouveau graphique", "showLegend": False,
                      "axisX": {"show": True, "timeScale": "time", "labelFormat": "monthYear"},
                      "axisY": {"show": True, "min": 0, "max": 500}, **(st or {})},
            "content": {"chartType": chart_type, "xKind": "date",
                        "series": [{"seriesKey": k, "label": k, "cachedPoints": [{"x": a, "y": b} for a, b in pts]}
                                   for k, pts in series]}}


def resume(nom, m):
    cols = m["cols"]
    ws = [c["w"] for c in cols]
    xs = sorted(c["x"] + c["w"] / 2 for c in cols if c["k"] == (cols[0]["k"] if cols else ""))
    pitch = [round(xs[i + 1] - xs[i], 2) for i in range(len(xs) - 1)]
    plot_w = round(m["plot"]["R"] - m["plot"]["L"], 2) if m["plot"] else None
    return {"nom": nom, "plotW": plot_w, "n": len(ws), "wMin": round(min(ws), 2) if ws else None,
            "wMax": round(max(ws), 2) if ws else None, "pitchMin": min(pitch) if pitch else None,
            "pitchMax": max(pitch) if pitch else None,
            "ratio": round(min(ws) / min(pitch), 3) if ws and pitch else None,
            "line": m["lines"], "plot": m["plot"]}


def cas():
    d = fins(2025, 5, 13)
    col = [(x, 410) for x in d]
    ligne = [(x, 310) for x in d]
    styles = {"seriesStyles": {"s1": {"chartType": "column", "color": "#2A78D6"},
                               "s2": {"chartType": "line", "color": "#1BAF7A", "showMarkers": False}}}
    out = [("mensuel-combo", element("column", [("s1", col), ("s2", ligne)], styles))]
    out.append(("mensuel-colonnes", element("column", [("s1", col)])))
    out.append(("courbe-seule", element("line", [("s2", ligne)])))
    heb = [(date(2025, 5, 5) + timedelta(weeks=i)).isoformat() for i in range(13)]
    out.append(("hebdo-combo", element("column", [("s1", [(x, 410) for x in heb]), ("s2", [(x, 310) for x in heb])], styles)))
    irreg = ["2025-05-04", "2025-05-11", "2025-07-02", "2025-11-19", "2026-01-08", "2026-05-29"]
    out.append(("irregulier", element("column", [("s1", [(x, 410) for x in irreg]), ("s2", [(x, 310) for x in irreg])], styles)))
    out.append(("une-obs", element("column", [("s1", [("2025-05-31", 410)]), ("s2", [("2025-05-31", 310)])], styles)))
    # colonne en fin de mois, courbe le lendemain : le plus petit écart du graphique vaut 1 jour
    decale = [(x, 310) for x in d[1:]] + [("2025-06-01", 300)]
    out.append(("ecart-1j", element("column", [("s1", col), ("s2", decale)], styles)))
    return out


def main():
    dest = RACINE / "docs" / "verification" / "p12_01" / "avant"
    dest.mkdir(parents=True, exist_ok=True)
    items = cas()
    with verrou():
        with sync_playwright() as pw:
            nav = pw.chromium.launch()
            page = nav.new_page(viewport={"width": 1100, "height": 740})
            page.set_content("<!doctype html><meta charset=utf-8><body style='margin:0;background:#fff'></body>")
            for s in SCRIPTS:
                page.add_script_tag(path=str(RACINE / "static" / "js" / "atelier" / s))
            rows = []
            for nom, elt in items:
                m = page.evaluate(MESURE, elt)
                rows.append(resume(nom, m))
                if nom == "mensuel-combo":
                    page.evaluate("(e) => { document.body.innerHTML=''; const b=document.createElement('div'); document.body.appendChild(b); DeckMaker.workspace.charts.render(b, e); const s=b.firstChild; s.setAttribute('width', s.viewBox.baseVal.width); s.setAttribute('height', s.viewBox.baseVal.height); s.style.background='#fff'; }", elt)
                    page.locator("svg").screenshot(path=str(dest / "mensuel-combo.png"))
            nav.close()
    (dest / "mesures.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    print(json.dumps(rows, indent=2))


if __name__ == "__main__":
    main()
