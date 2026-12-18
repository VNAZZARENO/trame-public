"""P8-06 (retouches du contre-audit) — étiquette « Groupe » du cadre orange : texte foncé contrasté, et étiquette placée
dans le cadre quand elle serait coupée en haut (zoom fort, vue défilée jusqu'au bord supérieur de la slide) ; cadre,
poignées, groupe et projet inchangés."""
import copy

from test_panneau_donnees import trame  # noqa: F401
from test_selection_alignement import atelier, els_serveur, vider  # noqa: F401
from test_personnalisation import noeud
from test_task07_avance import serveur
from test_bordures_visibles_task07 import zoom

ENCRE = "rgb(16, 24, 40)"
MESURE = """n => { const s = getComputedStyle(n, '::before'), f = n.getBoundingClientRect(),
  c = document.querySelector('.dm-workspace-canvas').getBoundingClientRect();
  const h = parseFloat(s.height) || 18, top = s.top !== 'auto' ? f.top + 2 + parseFloat(s.top) : f.top + 2 - 4 - h;
  return { color: s.color, content: s.content, top: top, canvasTop: c.top, inside: n.classList.contains('dm-group-frame--label-inside') }; }"""


def test_p8_06_etiquette_groupe_contraste_et_haut_de_slide(atelier):
    page, pid = atelier
    model = serveur(page, pid)
    m = copy.deepcopy(model)
    els = {e["elementId"]: e for e in m["slides"][0]["elements"]}
    for i in ("shape-a", "shape-b"):                                      # groupe collé au bord supérieur
        els[i]["layout"]["y"] = 0.0
        els[i]["groupId"] = "grp-haut"
    r = page.request.put(page.url.split("/projets/")[0] + "/api/projets/" + pid,
                         data={"projet": m, "base": model["trame"]["revision"], "auteur": "Test"})
    assert r.ok, r.text()[:300]
    page.reload()
    page.wait_for_selector("[data-dm-element-id='shape-dessus']")
    avant = els_serveur(page, pid)

    # 1. Vue par défaut : marge visible au-dessus de la slide, étiquette au-dessus du cadre, texte foncé
    vider(page)
    noeud(page, "shape-a").click(position={"x": 10, "y": 30})
    cadre = page.locator(".dm-group-frame")
    cadre.wait_for()
    e = cadre.evaluate(MESURE)
    assert e["content"] == '"Groupe"' and e["color"] == ENCRE
    assert not e["inside"] and e["top"] >= e["canvasTop"]

    # 2. Zoom 150 % et vue défilée jusqu'au bord supérieur de la slide : l'étiquette passe dans le cadre, toujours visible
    zoom(page, 1.5)
    noeud(page, "shape-a").click(position={"x": 10, "y": 30})
    cadre.wait_for()
    page.evaluate("""() => { const c = document.querySelector('.dm-workspace-canvas'), s = document.querySelector('.dm-workspace-slide');
      c.scrollTop += s.getBoundingClientRect().top - c.getBoundingClientRect().top + 4; }""")
    page.wait_for_function("() => document.querySelector('.dm-group-frame').classList.contains('dm-group-frame--label-inside')")
    e = cadre.evaluate(MESURE)
    assert e["inside"] and e["top"] >= e["canvasTop"] and e["color"] == ENCRE
    # 3. Retour en haut : l'étiquette reprend sa place au-dessus du cadre
    page.evaluate("() => { document.querySelector('.dm-workspace-canvas').scrollTop = 0; }")
    page.wait_for_function("() => !document.querySelector('.dm-group-frame').classList.contains('dm-group-frame--label-inside')")
    assert els_serveur(page, pid) == avant                                 # repères seulement : projet inchangé
