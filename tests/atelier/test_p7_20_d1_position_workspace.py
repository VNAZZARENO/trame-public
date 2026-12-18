"""P7-20 — D1 après contre-audit, dans le vrai Workspace (vrai import par l'API, Edge) : le tableau agrandi par son texte
garde sa position PowerPoint d'origine à l'affichage, les objets voisins ne bougent pas, rien ne change après Save / F5."""
import pytest

from test_slides_masquees_import import importer, trame  # noqa: F401
from test_task10_import_dimensions import LIRE, enregistrer, noeud
from tests.test_p7_20_d1_position import TABLEAU, VOISINS, source_bas_de_slide

POSITIONS = """w => { const s = document.querySelector('.dm-workspace-slide'), r0 = s.getBoundingClientRect(), k = r0.width / w, out = {};
  s.querySelectorAll('[data-dm-element-id]').forEach(n => { const r = n.getBoundingClientRect();
    out[n.dataset.dmElementId] = [(r.left - r0.left) / k, (r.top - r0.top) / k].map(v => +v.toFixed(1)); });
  return out; }"""


def test_position_affichee_conservee_voisins_immobiles(importer, tmp_path):
    page, importe, _, _ = importer
    src = tmp_path / "bas.pptx"
    source_bas_de_slide(src)
    m = importe(src.read_bytes(), "Bas.pptx")
    projet = page.evaluate(LIRE, m["projet_id"])
    els = {e["name"]: e for e in projet["slides"][0]["elements"]}
    noeud(page, els["Tableau bas"]["elementId"]).wait_for()
    vu = page.evaluate(POSITIONS, projet["slideSize"]["widthPt"])
    assert vu[els["Tableau bas"]["elementId"]] == pytest.approx(list(TABLEAU[:2]), abs=1.0)   # position PowerPoint
    for nom, (x, y, _, _) in VOISINS.items():
        assert vu[els[nom]["elementId"]] == pytest.approx([x, y], abs=1.0), nom
    enregistrer(page); page.reload(); noeud(page, els["Tableau bas"]["elementId"]).wait_for()          # Save / F5
    apres = page.evaluate(LIRE, m["projet_id"])
    assert {e["name"]: e["layout"] for e in apres["slides"][0]["elements"]} == {n: e["layout"] for n, e in els.items()}
    assert page.evaluate(POSITIONS, projet["slideSize"]["widthPt"]) == vu
