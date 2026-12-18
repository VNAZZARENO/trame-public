"""P7-20 — décision A : parcours complet dans le vrai Workspace (vrai import par l'API, Edge, données synthétiques).
Import → rendu → sauvegarde → F5 → texte rallongé → sauvegarde → F5 → export PowerPoint : les cellules vides de la source
restent vides à chaque étape, sans « Non renseigné » artificiel ; les lignes gardent la hauteur de la source ; un texte
rallongé agrandit bien le tableau (P7-20 intact)."""
import io
import json
import os
import tempfile
from pathlib import Path

from fastapi.testclient import TestClient
from pptx import Presentation
from pptx.oxml.ns import qn

from test_slides_masquees_import import importer, trame  # noqa: F401
from test_task10_import_dimensions import LIRE, enregistrer, noeud, tableau
from tests.test_p7_20_import_cellules_vides import H, source_pptx

from config import Settings
from trame import projets
from trame_api import creer_app

VIDES = [("r1", "c1"), ("r2", "c1"), ("r3", "c4"), ("r3", "c2"), ("r5", "c1"), ("r5", "c2"), ("r5", "c3"), ("r5", "c4")]
LONG = "Commentaire ajouté après l'import " + "avec un texte assez long " * 4 + "fin."


def mesure(page, eid, largeur_pt):
    """Mesures en pt : échelle tirée de la largeur RÉELLE de la slide (slideSize du projet ; une source 4:3 fait 720 pt)."""
    return page.evaluate("""([id, w]) => { const s = document.querySelector('.dm-workspace-slide').getBoundingClientRect().width / w;
      const n = document.querySelector(`.dm-workspace-slide [data-dm-element-id='${id}']`), cel = {};
      n.querySelectorAll('td').forEach(td => { cel[td.dataset.dmRow + '|' + td.dataset.dmCol] = { texte: td.textContent,
        absent: td.classList.contains('dm-workspace-table__missing') }; });
      return { lignes: [...n.querySelectorAll('tr')].map(t => +(t.getBoundingClientRect().height / s).toFixed(2)),
               cadre: +(n.getBoundingClientRect().height / s).toFixed(2), cellules: cel }; }""", [eid, largeur_pt])


def valeurs(e):
    return {(r["rowKey"], k): c["value"] for r in e["content"]["rows"] for k, c in r["cells"].items()}


def test_import_vides_restent_vides_jusqu_a_l_export(importer, tmp_path):
    page, importe, _, _ = importer
    src = tmp_path / "vides.pptx"
    source_pptx(src)
    m = importe(src.read_bytes(), "Vides.pptx")
    projet = page.evaluate(LIRE, m["projet_id"])
    e, w = tableau(projet), projet["slideSize"]["widthPt"]
    noeud(page, e["elementId"]).wait_for()
    r0 = mesure(page, e["elementId"], w)
    for rc in VIDES:                                                       # rendu : vide, jamais « Non renseigné »
        c = r0["cellules"]["|".join(rc)]
        assert c["texte"] == "" and not c["absent"], (rc, c)
    assert r0["cellules"]["r1|c2"]["texte"] == "Non renseigné" and not r0["cellules"]["r1|c2"]["absent"]   # littéral
    assert all(abs(h - H) <= 0.6 for h in [r0["lignes"][k] for k in (2, 3, 5)]), r0["lignes"]          # hauteurs source
    enregistrer(page); page.reload(); noeud(page, e["elementId"]).wait_for()                               # F5
    e1 = tableau(page.evaluate(LIRE, m["projet_id"]))
    assert all(valeurs(e1)[rc] == "" for rc in VIDES) and mesure(page, e["elementId"], w)["lignes"] == r0["lignes"]
    td = noeud(page, e["elementId"]).locator("td[data-dm-row='r3'][data-dm-col='c1']")                     # modification
    td.click()
    fx = page.get_by_role("textbox", name="Contenu de la cellule", exact=True)
    fx.fill(LONG); page.keyboard.press("Enter")
    enregistrer(page); page.reload(); noeud(page, e["elementId"]).wait_for()                               # F5
    e2 = tableau(page.evaluate(LIRE, m["projet_id"]))
    r2 = mesure(page, e["elementId"], w)
    assert valeurs(e2)[("r3", "c1")] == LONG and all(valeurs(e2)[rc] == "" for rc in VIDES)
    assert r2["lignes"][3] > r0["lignes"][3] and e2["layout"]["height"] > e1["layout"]["height"]          # le tableau grandit
    assert all(abs(r2["lignes"][k] - r0["lignes"][k]) <= 0.1 for k in (2, 5)), (r0, r2)   # vides : inchangées (arrondi sous le pixel)
    # export PowerPoint du projet obtenu (vrai export, dossier temporaire) : vides toujours vides
    with tempfile.TemporaryDirectory() as tmp:
        r = Settings(data_dir=Path(tmp) / "data", dataloader_url="http://127.0.0.1:9/api", export_pptx=True)
        (r.data_dir / "images").mkdir(parents=True)
        p = projets.creer(r, page.evaluate(LIRE, m["projet_id"]), "Export vides")
        rep = TestClient(creer_app(r)).post(f"/api/projets/{p['projectId']}/export.pptx",
                                            json={"revision": p["trame"]["revision"], "confirmations": ["origine-indisponible"]})
        assert rep.status_code == 200, rep.text
        t = next(sh for sh in Presentation(io.BytesIO(rep.content)).slides[0].shapes if sh.has_table).table
        texte = lambda i, j: "".join(x.text or "" for x in t.cell(i, j)._tc.iter(qn("a:t")))
        assert all(texte(int(rk[1:]), int(ck[1:]) - 1) == "" for rk, ck in VIDES)
        assert "Non renseigné" not in [texte(5, j) for j in range(4)] and texte(3, 0) == LONG
    if os.environ.get("TRAME_CAPTURES"):
        d = os.environ["TRAME_CAPTURES"]
        page.locator(".dm-workspace-slide").screenshot(path=os.path.join(d, "vides_trame_apres_f5.png"))
        with open(os.path.join(d, "vides_trame.json"), "w", encoding="utf-8") as f:
            json.dump({"avant_modification": r0, "apres_modification": r2}, f, ensure_ascii=False, indent=1)
